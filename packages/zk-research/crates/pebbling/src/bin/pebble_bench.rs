//! CPU timing of challenge answering on DRSample and DRSample+BRG labels.
//!
//!   pebble_bench setup GRAPH LOG2N SEED_HEX DIR
//!       label every node; write DIR/labels.bin (n x 32 bytes) and DIR/fanout.bin (n x u32 LE)
//!   pebble_bench answer GRAPH LOG2N SEED_HEX DIR STRATEGY PARAM COUNT [REPLAY_CHALLENGE_SEED_HEX]
//!       GRAPH drsample | drsample+brg (overlay variant) | drsample+brg-replace (reference structure)
//!       STRATEGY honest (PARAM ignored) | spaced (keep every PARAM-th label)
//!              | greedy (keep the n / PARAM labels with the most children)
//!       load only the kept labels and COMMIT to them (SHA-256 over graph, n, kept indices and
//!       labels); only THEN draw a 32-byte nonce from the OS CSPRNG and derive the challenge seed
//!       SHA-256("cvf-pebbling challenge seed v2" || nonce); answer COUNT challenges, check every
//!       answer against labels.bin, print one JSON line with the commitment, the revealed nonce and
//!       seed, latencies, hashes and process memory.
//!       With REPLAY_CHALLENGE_SEED_HEX the given seed is used instead and the line is marked
//!       "challenge_source":"replay": only for reproducing a revealed seed from an earlier run.
//!   pebble_bench sweep OUTDIR LOG2N[,LOG2N..] COUNT
//!       one setup per graph and size, then one answer process per strategy (so that each peak
//!       working set is that of one configuration), each drawing its own fresh challenges; JSON
//!       lines to stdout and OUTDIR/pebbling.jsonl
//!
//! Challenge generation (Phase 2C, closes red-team R02 / T3-CLAIRVOYANT): until Phase 2C every
//! challenge came from the public constant SHA-256("cvf-pebbling challenge seed v1"), so a prover
//! could keep exactly the challenged labels before setup. Challenges are now unpredictable before
//! the prover's state is committed. In this benchmark the prover and the challenger share one
//! process, so "commit" means the kept set is fixed and hashed before the nonce exists; it is not a
//! two-party protocol.
//!
//! Clock: std::time::Instant (monotonic). One latency is one call of `recompute` for one
//! challenge, labels already in memory; reading the reference label for the check is outside it.
use cvf_pebbling::*;
use std::fs::File;
use std::io::{BufReader, BufWriter, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Instant;

fn die(msg: &str) -> ! {
    eprintln!("pebble_bench: {msg}");
    std::process::exit(2)
}

fn mem_json() -> String {
    match process_memory() {
        Some((peak, now)) => {
            format!("\"peak_working_set_bytes\":{peak},\"working_set_bytes_end\":{now}")
        }
        None => "\"peak_working_set_bytes\":null,\"working_set_bytes_end\":null".into(),
    }
}

fn setup(graph: Graph, log2n: u32, seed: &Hash, dir: &Path) {
    let n = 1usize << log2n;
    std::fs::create_dir_all(dir).unwrap_or_else(|e| die(&format!("mkdir: {e}")));
    let t = Instant::now();
    let all = all_labels(graph, seed, n);
    let label_ns = t.elapsed().as_nanos();
    let fan = fanout(graph, seed, n);
    let mut w = BufWriter::new(
        File::create(dir.join("labels.bin")).unwrap_or_else(|e| die(&e.to_string())),
    );
    for l in &all {
        w.write_all(l).unwrap();
    }
    w.flush().unwrap();
    let mut f = BufWriter::new(
        File::create(dir.join("fanout.bin")).unwrap_or_else(|e| die(&e.to_string())),
    );
    for c in &fan {
        f.write_all(&c.to_le_bytes()).unwrap();
    }
    f.flush().unwrap();
    let maxfan = fan.iter().max().copied().unwrap_or(0);
    println!(
        "{{\"phase\":\"setup\",\"graph\":\"{}\",\"log2n\":{log2n},\"n\":{n},\"label_all_ns\":{label_ns},\"last_label\":\"{}\",\"max_fanout\":{maxfan},{}}}",
        graph.name(),
        hex(&all[n - 1]),
        mem_json()
    );
}

fn read_label(file: &mut File, i: usize) -> Hash {
    let mut h = [0u8; 32];
    file.seek(SeekFrom::Start(32 * i as u64)).unwrap();
    file.read_exact(&mut h).unwrap();
    h
}

/// Labels of the (sorted) indices, in one sequential pass over labels.bin.
fn load_labels(path: &Path, idx: &[u32]) -> Vec<Hash> {
    let mut r = BufReader::with_capacity(
        1 << 20,
        File::open(path).unwrap_or_else(|e| die(&e.to_string())),
    );
    let mut out = Vec::with_capacity(idx.len());
    let mut pos = 0usize;
    let mut buf = [0u8; 32];
    for &i in idx {
        let i = i as usize;
        while pos < i {
            r.read_exact(&mut buf).unwrap();
            pos += 1;
        }
        r.read_exact(&mut buf).unwrap();
        pos += 1;
        out.push(buf);
    }
    out
}

/// The n / d nodes with the most children, ties by lower index, with O(n / d) memory: a histogram
/// pass and a selection pass over fanout.bin.
fn greedy_from_file(path: &Path, n: usize, d: usize) -> Vec<u32> {
    let m = n / d.max(1);
    let read_all = |f: &mut dyn FnMut(usize, u32)| {
        let mut r = BufReader::with_capacity(
            1 << 20,
            File::open(path).unwrap_or_else(|e| die(&e.to_string())),
        );
        let mut b = [0u8; 4];
        for i in 0..n {
            r.read_exact(&mut b).unwrap();
            f(i, u32::from_le_bytes(b));
        }
    };
    let mut hist: Vec<u64> = Vec::new();
    read_all(&mut |_, c| {
        let c = c as usize;
        if hist.len() <= c {
            hist.resize(c + 1, 0);
        }
        hist[c] += 1;
    });
    // threshold t: every node with fan-out > t is kept, and the first (m - above) with fan-out t
    let mut above = 0u64;
    let mut t = hist.len();
    while t > 0 && above + hist[t - 1] <= m as u64 {
        above += hist[t - 1];
        t -= 1;
    }
    let (thr, mut room) = if t == 0 {
        (0usize, 0u64)
    } else {
        (t - 1, m as u64 - above)
    };
    let mut keep = Vec::with_capacity(m);
    read_all(&mut |i, c| {
        let c = c as usize;
        if c > thr || (t == 0 && c >= thr) {
            keep.push(i as u32);
        } else if c == thr && room > 0 {
            keep.push(i as u32);
            room -= 1;
        }
    });
    keep
}

#[allow(clippy::too_many_arguments)]
fn answer(
    graph: Graph,
    log2n: u32,
    seed: &Hash,
    dir: &Path,
    strategy: &str,
    param: usize,
    count: usize,
    replay: Option<Hash>,
) {
    let n = 1usize << log2n;
    let labels_path = dir.join("labels.bin");
    let t_load = Instant::now();
    let idx: Vec<u32> = match strategy {
        "honest" => (0..n as u32).collect(),
        "spaced" => spaced_indices(n, param),
        "greedy" => greedy_from_file(&dir.join("fanout.bin"), n, param),
        _ => die("strategy: honest | spaced | greedy"),
    };
    let labels = load_labels(&labels_path, &idx);
    let kept = Kept { idx, labels };
    let load_ns = t_load.elapsed().as_nanos();
    // Commit first; the nonce does not exist until the kept set is fixed.
    let commitment = commit_kept(graph, n, &kept);
    let (source, nonce, chseed) = match replay {
        Some(s) => ("replay", None, s),
        None => {
            let nonce = os_random().unwrap_or_else(|e| die(&format!("OS CSPRNG: {e}")));
            (
                "os-csprng-after-commit",
                Some(nonce),
                challenge_seed_from_nonce(&nonce),
            )
        }
    };
    let ch = challenges(&chseed, n, count);
    let mut reference = File::open(&labels_path).unwrap_or_else(|e| die(&e.to_string()));
    let mut lat: Vec<u128> = Vec::with_capacity(count);
    let mut hashes: Vec<u64> = Vec::with_capacity(count);
    let mut correct = 0usize;
    for &c in &ch {
        let t = Instant::now();
        let (l, h) = recompute(graph, seed, n, &kept, c);
        lat.push(t.elapsed().as_nanos());
        hashes.push(h);
        if l == read_label(&mut reference, c) {
            correct += 1;
        }
    }
    let mut ls = lat.clone();
    ls.sort_unstable();
    let mut hs = hashes.clone();
    hs.sort_unstable();
    let q = |v: &[u128], p: f64| v[((v.len() - 1) as f64 * p).round() as usize];
    let qh = |v: &[u64], p: f64| v[((v.len() - 1) as f64 * p).round() as usize];
    let mean_ns = lat.iter().sum::<u128>() as f64 / count as f64;
    let total_h: u64 = hashes.iter().sum();
    println!(
        "{{\"phase\":\"answer\",\"graph\":\"{}\",\"log2n\":{log2n},\"n\":{n},\"strategy\":\"{strategy}\",\"param\":{param},\"challenge_source\":\"{source}\",\"kept_commitment\":\"{}\",\"nonce\":{},\"challenge_seed\":\"{}\",\"kept_labels\":{},\"kept_bytes\":{},\"kept_fraction\":{:.6},\"load_ns\":{load_ns},\"challenges\":{count},\"correct\":{correct},\"latency_ns\":{{\"min\":{},\"p10\":{},\"median\":{},\"p90\":{},\"max\":{},\"mean\":{:.1}}},\"hashes\":{{\"median\":{},\"p90\":{},\"max\":{},\"total\":{total_h},\"mean\":{:.2}}},{}}}",
        graph.name(),
        hex(&commitment),
        nonce.map_or("null".to_string(), |x| format!("\"{}\"", hex(&x))),
        hex(&chseed),
        kept.len(),
        kept.bytes(),
        kept.len() as f64 / n as f64,
        ls[0],
        q(&ls, 0.1),
        q(&ls, 0.5),
        q(&ls, 0.9),
        ls[count - 1],
        mean_ns,
        qh(&hs, 0.5),
        qh(&hs, 0.9),
        hs[count - 1],
        total_h as f64 / count as f64,
        mem_json()
    );
}

fn run_child(args: &[String], log: &mut File) -> bool {
    let exe = std::env::current_exe().unwrap_or_else(|e| die(&e.to_string()));
    let out = Command::new(exe)
        .args(args)
        .output()
        .unwrap_or_else(|e| die(&e.to_string()));
    let stdout = String::from_utf8_lossy(&out.stdout);
    let stderr = String::from_utf8_lossy(&out.stderr);
    let ok = out.status.success();
    for line in stdout.lines() {
        println!("{line}");
        writeln!(log, "{line}").unwrap();
    }
    if !ok {
        let last: Vec<&str> = stderr.lines().rev().take(5).collect();
        let msg = format!(
            "{{\"phase\":\"failed\",\"args\":\"{}\",\"exit\":\"{:?}\",\"stderr_last\":\"{}\"}}",
            args.join(" "),
            out.status.code(),
            last.join(" | ").replace('"', "'")
        );
        println!("{msg}");
        writeln!(log, "{msg}").unwrap();
    }
    ok
}

fn sweep(outdir: &Path, sizes: &[u32], count: usize) {
    std::fs::create_dir_all(outdir).unwrap_or_else(|e| die(&e.to_string()));
    let mut log =
        File::create(outdir.join("pebbling.jsonl")).unwrap_or_else(|e| die(&e.to_string()));
    let seed_hex = hex(&sha256::sha256(b"cvf-pebbling graph seed v1"));
    let configs: Vec<(&str, usize)> = vec![
        ("honest", 1),
        ("spaced", 2),
        ("spaced", 4),
        ("spaced", 8),
        ("spaced", 16),
        ("greedy", 2),
        ("greedy", 4),
        ("greedy", 8),
        ("greedy", 16),
    ];
    for graph in ["drsample", "drsample+brg", "drsample+brg-replace"] {
        for &log2n in sizes {
            let state: PathBuf = outdir.join(format!("state-{}-{log2n}", graph.replace('+', "-")));
            let s = |x: &str| x.to_string();
            if !run_child(
                &[
                    s("setup"),
                    s(graph),
                    log2n.to_string(),
                    seed_hex.clone(),
                    state.display().to_string(),
                ],
                &mut log,
            ) {
                continue;
            }
            for (strategy, param) in &configs {
                run_child(
                    &[
                        s("answer"),
                        s(graph),
                        log2n.to_string(),
                        seed_hex.clone(),
                        state.display().to_string(),
                        s(strategy),
                        param.to_string(),
                        count.to_string(),
                    ],
                    &mut log,
                );
            }
            let _ = std::fs::remove_dir_all(&state);
        }
    }
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let graph = |s: &str| Graph::parse(s).unwrap_or_else(|| die("graph: drsample | drsample+brg"));
    let seed = |s: &str| parse_hex32(s).unwrap_or_else(|| die("seed: 64 hex digits"));
    let num = |s: &str| s.parse::<usize>().unwrap_or_else(|_| die("not a number"));
    match a.iter().map(|s| s.as_str()).collect::<Vec<_>>().as_slice() {
        ["setup", g, l, sd, dir] => setup(graph(g), num(l) as u32, &seed(sd), Path::new(dir)),
        ["answer", g, l, sd, dir, st, p, c] => answer(
            graph(g),
            num(l) as u32,
            &seed(sd),
            Path::new(dir),
            st,
            num(p),
            num(c),
            None,
        ),
        ["answer", g, l, sd, dir, st, p, c, chs] => answer(
            graph(g),
            num(l) as u32,
            &seed(sd),
            Path::new(dir),
            st,
            num(p),
            num(c),
            Some(seed(chs)),
        ),
        ["sweep", out, sizes, c] => {
            let sizes: Vec<u32> = sizes.split(',').map(|x| num(x) as u32).collect();
            sweep(Path::new(out), &sizes, num(c))
        }
        _ => die("usage: setup | answer | sweep (see the source header)"),
    }
}
