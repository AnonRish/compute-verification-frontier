//! Target 3 red-team adversaries against cvf-pebbling (unmodified, by path).
//!
//! The pebble_bench protocol (packages/zk-research/crates/pebbling/src/bin/pebble_bench.rs) draws
//! its 100 challenges from the FIXED public constant SHA-256("cvf-pebbling challenge seed v1").
//! Nothing commits the prover's kept-set BEFORE the challenges are known. So a prover who reads the
//! same public constant can keep ONLY the challenged labels and recompute nothing. This crate
//! measures that and other non-uniform keep-sets at HEAD, with labels-recomputed (clock independent)
//! as the metric, and also re-baselines spaced/greedy at HEAD (the README numbers are at 6880328).
//!
//!   t3adv rebaseline GRAPH LOG2N COUNT         honest, spaced{2,4,8,16}, greedy{2,4,8,16}
//!   t3adv clairvoyant GRAPH LOG2N COUNT         keep exactly the (public) challenged nodes
//!   t3adv nonuniform  GRAPH LOG2N COUNT DENOM   keep [0,n/2) + sparse checkpoints in [n/2,n)
//!   t3adv all         GRAPH LOG2N COUNT         every row above, one JSON line each
//! The graph seed is the bench's own SHA-256("cvf-pebbling graph seed v1"); the challenge seed is
//! SHA-256("cvf-pebbling challenge seed v1"). One JSON line per strategy to stdout.
use cvf_pebbling::*;
use std::collections::BTreeSet;

fn graph_seed() -> Hash {
    sha256::sha256(b"cvf-pebbling graph seed v1")
}
fn challenge_seed() -> Hash {
    sha256::sha256(b"cvf-pebbling challenge seed v1")
}

struct Report {
    strategy: String,
    kept_labels: usize,
    kept_bytes: usize,
    recomputed_mean: f64,
    recomputed_max: u64,
    recomputed_total: u64,
    max_single_memo_labels: u64, // scratch-memory bound: labels memoised in the worst challenge
    correct: usize,
    count: usize,
}

impl Report {
    fn print(&self, g: Graph, n: usize) {
        // real memory = kept labels (persisted) + worst-case recomputation scratch (memo), 32 B/label
        let kept_plus_scratch = self.kept_bytes as u64 + self.max_single_memo_labels * 32;
        println!(
            "{{\"graph\":\"{}\",\"n\":{n},\"strategy\":\"{}\",\"kept_labels\":{},\"kept_bytes\":{},\
\"kept_fraction\":{:.6},\"recomputed_mean\":{:.1},\"recomputed_max\":{},\"recomputed_total\":{},\
\"max_single_memo_labels\":{},\"real_mem_bytes_bound\":{},\"correct\":{},\"count\":{}}}",
            g.name(), self.strategy, self.kept_labels, self.kept_bytes,
            self.kept_labels as f64 / n as f64, self.recomputed_mean, self.recomputed_max,
            self.recomputed_total, self.max_single_memo_labels, kept_plus_scratch,
            self.correct, self.count
        );
    }
}

/// Answer the (public) challenges with a given kept-set; count labels recomputed and verify.
fn evaluate(g: Graph, seed: &Hash, n: usize, all: &[Hash], idx: Vec<u32>, ch: &[usize], label: &str) -> Report {
    let kept = kept_from(all, idx);
    let kept_labels = kept.len();
    let kept_bytes = kept.bytes();
    let mut total = 0u64;
    let mut maxh = 0u64;
    let mut correct = 0usize;
    for &c in ch {
        let (l, h) = recompute(g, seed, n, &kept, c);
        total += h;
        if h > maxh {
            maxh = h;
        }
        if l == all[c] {
            correct += 1;
        }
    }
    Report {
        strategy: label.to_string(),
        kept_labels,
        kept_bytes,
        recomputed_mean: total as f64 / ch.len() as f64,
        recomputed_max: maxh,
        recomputed_total: total,
        max_single_memo_labels: maxh, // recompute memoises exactly the labels it hashes
        correct,
        count: ch.len(),
    }
}

fn clairvoyant_idx(ch: &[usize]) -> Vec<u32> {
    // keep EXACTLY the challenged nodes (known in advance from the public constant seed)
    let set: BTreeSet<u32> = ch.iter().map(|&c| c as u32).collect();
    set.into_iter().collect()
}

/// Keep all of [0, n/2) plus every `stride`-th node of [n/2, n). Targets DRSample+BRG, whose BRG
/// parents all point into [0, n/2): with the first half pinned, a BRG parent is always in memory.
fn nonuniform_idx(n: usize, denom: usize) -> Vec<u32> {
    let half = n / 2;
    let mut idx: Vec<u32> = (0..half as u32).collect();
    // target overall kept fraction 1/denom: we already hold half (fraction 1/2 > 1/denom for denom>2),
    // so for denom >= 2 this keeps MORE than 1/denom. Report the real fraction. For a fair budget
    // comparison we instead keep a 1/denom-sized prefix of the first half plus checkpoints:
    let budget = n / denom.max(1);
    if budget <= half {
        // keep a 1/denom prefix of [0,half) (the BRG targets are spread over all of [0,half), but the
        // low indices are the most-reused DRSample ancestors) + sparse checkpoints across the rest
        idx.clear();
        let prefix = budget * 3 / 4; // 3/4 of budget as a low-index block
        for i in 0..prefix as u32 {
            idx.push(i);
        }
        let rest = budget - prefix;
        if rest > 0 {
            let stride = (n - prefix).max(1) / rest.max(1);
            let mut i = prefix;
            while i < n && idx.len() < budget {
                idx.push(i as u32);
                i += stride.max(1);
            }
        }
    }
    idx.sort_unstable();
    idx.dedup();
    idx
}

/// Hub+spacing hybrid: half the 1/denom budget as the highest-fanout nodes (like greedy, to cover
/// the deep DRSample reuse) and half as a spaced skeleton over the whole graph (to shorten BRG
/// recomputation). The question (review item 9) is whether combining beats the best single strategy.
fn hybrid_idx(fan: &[u32], n: usize, denom: usize) -> Vec<u32> {
    let budget = n / denom.max(1);
    let hub = budget / 2;
    let skel_target = budget - hub;
    let mut idx = greedy_indices(fan, hub);
    let skel_k = (n / skel_target.max(1)).max(1);
    idx.extend(spaced_indices(n, skel_k));
    idx.sort_unstable();
    idx.dedup();
    idx
}

fn do_hybrid(g: Graph, n: usize, count: usize, denom: usize) {
    let seed = graph_seed();
    let all = all_labels(g, &seed, n);
    let fan = fanout(g, &seed, n);
    let ch = challenges(&challenge_seed(), n, count);
    evaluate(g, &seed, n, &all, spaced_indices(n, denom), &ch, &format!("spaced 1/{denom}")).print(g, n);
    evaluate(g, &seed, n, &all, greedy_indices(&fan, n / denom), &ch, &format!("greedy 1/{denom}")).print(g, n);
    evaluate(g, &seed, n, &all, hybrid_idx(&fan, n, denom), &ch, &format!("hybrid 1/{denom}")).print(g, n);
}

fn do_rebaseline(g: Graph, n: usize, count: usize) {
    let seed = graph_seed();
    let all = all_labels(g, &seed, n);
    let fan = fanout(g, &seed, n);
    let ch = challenges(&challenge_seed(), n, count);
    evaluate(g, &seed, n, &all, (0..n as u32).collect(), &ch, "honest").print(g, n);
    for k in [2usize, 4, 8, 16] {
        evaluate(g, &seed, n, &all, spaced_indices(n, k), &ch, &format!("spaced 1/{k}")).print(g, n);
    }
    for d in [2usize, 4, 8, 16] {
        evaluate(g, &seed, n, &all, greedy_indices(&fan, n / d), &ch, &format!("greedy 1/{d}")).print(g, n);
    }
}

fn do_clairvoyant(g: Graph, n: usize, count: usize) {
    let seed = graph_seed();
    let all = all_labels(g, &seed, n);
    let ch = challenges(&challenge_seed(), n, count);
    evaluate(g, &seed, n, &all, clairvoyant_idx(&ch), &ch, "clairvoyant(keep-challenged)").print(g, n);
}

fn do_nonuniform(g: Graph, n: usize, count: usize, denom: usize) {
    let seed = graph_seed();
    let all = all_labels(g, &seed, n);
    let fan = fanout(g, &seed, n);
    let ch = challenges(&challenge_seed(), n, count);
    // the best KNOWN strategies at the same budget, for comparison
    evaluate(g, &seed, n, &all, spaced_indices(n, denom), &ch, &format!("spaced 1/{denom}")).print(g, n);
    evaluate(g, &seed, n, &all, greedy_indices(&fan, n / denom), &ch, &format!("greedy 1/{denom}")).print(g, n);
    evaluate(g, &seed, n, &all, nonuniform_idx(n, denom), &ch, &format!("nonuniform 1/{denom}")).print(g, n);
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let g = |s: &str| Graph::parse(s).expect("graph: drsample | drsample+brg");
    let num = |s: &str| s.parse::<usize>().expect("number");
    match a.iter().map(|s| s.as_str()).collect::<Vec<_>>().as_slice() {
        ["rebaseline", gr, l, c] => do_rebaseline(g(gr), 1 << num(l), num(c)),
        ["clairvoyant", gr, l, c] => do_clairvoyant(g(gr), 1 << num(l), num(c)),
        ["nonuniform", gr, l, c, d] => do_nonuniform(g(gr), 1 << num(l), num(c), num(d)),
        ["hybrid", gr, l, c, d] => do_hybrid(g(gr), 1 << num(l), num(c), num(d)),
        ["all", gr, l, c] => {
            do_rebaseline(g(gr), 1 << num(l), num(c));
            do_clairvoyant(g(gr), 1 << num(l), num(c));
            for d in [4usize, 8, 16] {
                do_nonuniform(g(gr), 1 << num(l), num(c), d);
                do_hybrid(g(gr), 1 << num(l), num(c), d);
            }
        }
        _ => {
            eprintln!("usage: t3adv rebaseline|clairvoyant|nonuniform|hybrid|all GRAPH LOG2N COUNT [DENOM]");
            std::process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 3c: the clairvoyant prover keeps only the public challenged nodes and recomputes NOTHING,
    /// at any size, with correct answers. This is the memory-exhaustion bypass.
    #[test]
    fn clairvoyant_keeps_only_challenged_and_recomputes_nothing() {
        for &g in &[Graph::Drs, Graph::DrsBrg] {
            let n = 1usize << 16;
            let seed = graph_seed();
            let all = all_labels(g, &seed, n);
            let ch = challenges(&challenge_seed(), n, 100);
            let r = evaluate(g, &seed, n, &all, clairvoyant_idx(&ch), &ch, "clairvoyant");
            assert_eq!(r.correct, r.count, "every challenge answered");
            assert_eq!(r.recomputed_total, 0, "zero labels recomputed");
            let distinct: BTreeSet<usize> = ch.iter().copied().collect();
            assert_eq!(r.kept_labels, distinct.len(), "keeps exactly the distinct challenged nodes");
            assert!(r.kept_labels <= 100, "<= count labels, independent of n");
        }
    }

    /// 3c edge case: challenges(seed, 0, count) panics because WordStream::below asserts bound >= 1.
    #[test]
    fn challenges_n0_panics() {
        let r = std::panic::catch_unwind(|| challenges(&challenge_seed(), 0, 1));
        assert!(r.is_err(), "challenges with n=0 must panic (below(0) asserts)");
    }

    /// 3c edge case: WordStream::below(0) panics.
    #[test]
    fn below_zero_panics() {
        let r = std::panic::catch_unwind(|| {
            let mut s = WordStream::new(b"x", &graph_seed(), 0);
            s.below(0)
        });
        assert!(r.is_err());
    }

    /// 3c: count > n is fine (challenges may repeat); clairvoyant then keeps <= n labels.
    #[test]
    fn count_greater_than_n_ok() {
        let n = 1usize << 8;
        let seed = graph_seed();
        let all = all_labels(Graph::Drs, &seed, n);
        let ch = challenges(&challenge_seed(), n, 10 * n);
        assert_eq!(ch.len(), 10 * n);
        let r = evaluate(Graph::Drs, &seed, n, &all, clairvoyant_idx(&ch), &ch, "c");
        assert_eq!(r.correct, r.count);
        assert!(r.kept_labels <= n);
    }

    /// item 9: the hub+spacing hybrid stays near its 1/denom budget and answers every challenge.
    #[test]
    fn hybrid_within_budget_and_correct() {
        let n = 1usize << 14;
        let seed = graph_seed();
        let all = all_labels(Graph::DrsBrg, &seed, n);
        let fan = fanout(Graph::DrsBrg, &seed, n);
        let ch = challenges(&challenge_seed(), n, 50);
        let idx = hybrid_idx(&fan, n, 4);
        assert!(idx.len() <= n / 4 + 1, "hybrid keeps about the 1/denom budget, got {}", idx.len());
        let r = evaluate(Graph::DrsBrg, &seed, n, &all, idx, &ch, "hybrid");
        assert_eq!(r.correct, r.count, "hybrid answers every challenge");
    }

    /// 3c: for DrsBrg with n NOT a power of two, `parents` still returns in-range, backward edges
    /// (no forward edge, no out-of-range), though the overlay is only meaningful for powers of two.
    #[test]
    fn drsbrg_non_power_of_two_parents_in_range_and_backward() {
        let seed = graph_seed();
        for &n in &[6usize, 12, 20, 100, 1000] {
            for node in 0..n {
                let ps = parents(Graph::DrsBrg, &seed, n, node);
                for &p in ps.as_slice() {
                    assert!(p < n, "n={n} node={node} parent {p} out of range");
                    if node > 0 {
                        assert!(p < node, "n={n} node={node} forward/self edge to {p}");
                    }
                }
            }
        }
    }
}
