use cvf_pebbling::*;

#[test]
fn sha256_vectors() {
    assert_eq!(
        hex(&sha256::sha256(b"")),
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    );
    assert_eq!(
        hex(&sha256::sha256(b"abc")),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    );
    let long = vec![b'a'; 1_000_000];
    assert_eq!(
        hex(&sha256::sha256(&long)),
        "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"
    );
}

#[test]
fn drsample_parent_rule() {
    for s in 0..4u8 {
        let seed = [s; 32];
        assert!(drs_parents(&seed, 0).as_slice().is_empty());
        assert_eq!(drs_parents(&seed, 1).as_slice(), &[0]);
        for i in 2..4096usize {
            let p = drs_parents(&seed, i);
            assert_eq!(p.len, 2);
            assert_eq!(p.p[0], i - 1);
            assert!(
                p.p[1] < i - 1,
                "long edge of {i} must skip at least one node"
            );
            // r in [2, g] and g <= v - 1 = i
            let r = i - p.p[1];
            assert!((2..=i).contains(&r));
        }
        // deterministic in the seed
        assert_eq!(drs_parents(&seed, 1000), drs_parents(&seed, 1000));
    }
    // and the seed matters
    let differ = (2..512).any(|i| drs_parents(&[1; 32], i) != drs_parents(&[2; 32], i));
    assert!(differ);
}

#[test]
fn word_stream_deterministic_and_separated() {
    let take = |p: &'static [u8], s: u8, i: u64| {
        let mut w = WordStream::new(p, &[s; 32], i);
        (0..9).map(|_| w.next_word()).collect::<Vec<u64>>()
    };
    let a = take(b"x", 1, 7);
    assert_eq!(a, take(b"x", 1, 7));
    assert_ne!(a, take(b"y", 1, 7), "purpose separates streams");
    assert_ne!(a, take(b"x", 2, 7), "seed separates streams");
    assert_ne!(a, take(b"x", 1, 8), "index separates streams");
    assert_ne!(a[..4], a[4..8], "blocks differ");
}

#[test]
fn below_is_in_range_and_unbiased() {
    let mut s = WordStream::new(b"test/below", &[3; 32], 0);
    assert!((0..100).all(|_| s.below(1) == 0));
    for bound in [2u64, 3, 5, 6, 7, 64, 1000] {
        assert!((0..2000).all(|_| s.below(bound) < bound));
    }
    // 120,000 draws over 6 values: expected 20,000 each, sd about 129. Allow 5% (about 7.7 sd).
    let mut counts = [0u32; 6];
    for _ in 0..120_000 {
        counts[s.below(6) as usize] += 1;
    }
    for c in counts {
        assert!((19_000..=21_000).contains(&c), "counts {counts:?}");
    }
}

#[test]
fn drsample_long_edge_follows_the_spec() {
    let seed = [0x5a; 32];
    // Nodes with v = i + 1 in [2^14, 2^15): floor(log2 v) = 14, so e is uniform in [1, 15].
    let (lo_i, hi_i) = ((1usize << 14) - 1, (1usize << 15) - 1);
    let mut e_counts = [0u32; 16];
    let (mut pos_sum, mut pos_n) = (0f64, 0u32);
    for i in lo_i..hi_i {
        let v = i as u64 + 1;
        let le = drs_long_edge(&seed, i);
        assert!((1..=15).contains(&le.e));
        assert_eq!(le.g, (1u64 << le.e).min(v - 1));
        let lo = le.g.div_ceil(2).max(2);
        assert!((lo..=le.g).contains(&le.r));
        assert_eq!(drs_parents(&seed, i).p[1], i - le.r as usize);
        e_counts[le.e as usize] += 1;
        if le.g - lo >= 16 {
            pos_sum += (le.r - lo) as f64 / (le.g - lo) as f64;
            pos_n += 1;
        }
    }
    // 16,384 nodes over 15 values: about 1,092 each, sd about 32. Allow 25% (about 8.5 sd).
    for e in 1..=15 {
        assert!((819..=1365).contains(&e_counts[e]), "e counts {e_counts:?}");
    }
    // r is uniform within its range, so its relative position averages 1/2.
    let mean = pos_sum / pos_n as f64;
    assert!(
        pos_n > 10_000 && (0.48..=0.52).contains(&mean),
        "mean {mean} over {pos_n}"
    );
}

#[test]
fn drsample_small_nodes_reach_every_allowed_length() {
    // At node i = 2 (v = 3), floor(log2 3) = 1, so e is 1 or 2 and g = min(2, 2^e) = 2,
    // giving r = 2, the long parent 0. At i = 6 (v = 7), e is in [1, 3], g in {2, 4, 6},
    // and r is in [2, g].
    for s in 0..64u8 {
        assert_eq!(drs_parents(&[s; 32], 2).as_slice(), &[1, 0]);
    }
    let mut seen = std::collections::BTreeSet::new();
    for s in 0..=255u8 {
        seen.insert(drs_long_edge(&[s; 32], 6).r);
    }
    assert_eq!(seen.into_iter().collect::<Vec<_>>(), vec![2, 3, 4, 5, 6]);
}

#[test]
fn brg_overlay() {
    let seed = [7u8; 32];
    let n = 1usize << 10;
    let half = n / 2;
    let mut seen = vec![false; half];
    for i in 0..n {
        let p = parents(Graph::DrsBrg, &seed, n, i);
        let d = drs_parents(&seed, i);
        assert_eq!(&p.as_slice()[..d.len], d.as_slice(), "DRSample edges kept");
        if i < half {
            assert_eq!(p.len, d.len);
        } else {
            assert_eq!(p.len, d.len + 1);
            let b = p.p[d.len];
            assert!(b < half);
            assert_eq!(b, bitrev(i - half, 9));
            seen[b] = true;
        }
        assert!(p.len <= 3);
        for &q in p.as_slice() {
            assert!(q < i);
        }
    }
    assert!(
        seen.iter().all(|&x| x),
        "bit reversal is a permutation of the first half"
    );
}

#[test]
fn brg_replace_variant() {
    // The reference implementation's structure: BRG REPLACES the DRSample long edge in the second half.
    let seed = [7u8; 32];
    let n = 1usize << 10;
    let half = n / 2;
    let mut seen = vec![false; half];
    for i in 0..n {
        let p = parents(Graph::DrsBrgReplace, &seed, n, i);
        if i < half {
            assert_eq!(p, drs_parents(&seed, i), "first half is plain DRSample");
        } else {
            assert_eq!(
                p.as_slice(),
                &[i - 1, bitrev(i - half, 9)],
                "second half: i - 1 and the BRG parent only"
            );
            seen[p.p[1]] = true;
        }
        assert!(p.len <= 2);
        for &q in p.as_slice() {
            assert!(q < i);
        }
    }
    assert!(
        seen.iter().all(|&x| x),
        "bit reversal is a permutation of the first half"
    );
    assert_eq!(
        Graph::parse("drsample+brg-replace"),
        Some(Graph::DrsBrgReplace)
    );
}

#[test]
fn os_random_is_fresh() {
    let a = os_random().expect("OS CSPRNG");
    let b = os_random().expect("OS CSPRNG");
    assert_ne!(a, b);
    assert_ne!(a, [0u8; 32]);
    assert_ne!(challenge_seed_from_nonce(&a), challenge_seed_from_nonce(&b));
}

#[test]
fn commitment_binds_kept_set() {
    let seed = [3u8; 32];
    let n = 1 << 10;
    let all = all_labels(Graph::DrsBrg, &seed, n);
    let k = kept_from(&all, spaced_indices(n, 4));
    let c = commit_kept(Graph::DrsBrg, n, &k);
    assert_eq!(
        c,
        commit_kept(Graph::DrsBrg, n, &kept_from(&all, spaced_indices(n, 4)))
    );
    assert_ne!(
        c,
        commit_kept(Graph::DrsBrgReplace, n, &k),
        "graph is bound"
    );
    let mut k2 = kept_from(&all, spaced_indices(n, 4));
    k2.labels[7][0] ^= 1;
    assert_ne!(c, commit_kept(Graph::DrsBrg, n, &k2), "labels are bound");
    let mut k3 = kept_from(&all, spaced_indices(n, 4));
    k3.idx[7] += 1;
    assert_ne!(c, commit_kept(Graph::DrsBrg, n, &k3), "indices are bound");
}

/// R02 / T3-CLAIRVOYANT after the fix: a prover that pre-computes the 100 challenges from the
/// old public constant and keeps only those labels answers them with zero recomputation, but the
/// challenges drawn after it commits are fresh, so its kept set almost never covers them and it
/// pays recomputation instead.
#[test]
fn precomputed_challenges_do_not_survive_fresh_draw() {
    let seed = sha256::sha256(b"cvf-pebbling graph seed v1");
    let old_public = sha256::sha256(b"cvf-pebbling challenge seed v1");
    let n = 1usize << 12;
    for g in [Graph::Drs, Graph::DrsBrg, Graph::DrsBrgReplace] {
        let all = all_labels(g, &seed, n);
        let mut idx: Vec<u32> = challenges(&old_public, n, 100)
            .into_iter()
            .map(|c| c as u32)
            .collect();
        idx.sort_unstable();
        idx.dedup();
        let kept = kept_from(&all, idx);
        // under the old public seed the clairvoyant prover recomputes nothing
        let pre: u64 = challenges(&old_public, n, 100)
            .into_iter()
            .map(|c| recompute(g, &seed, n, &kept, c).1)
            .sum();
        assert_eq!(pre, 0);
        // the commitment is made, THEN the nonce is drawn
        let _commitment = commit_kept(g, n, &kept);
        let fresh = challenges(&challenge_seed_from_nonce(&os_random().unwrap()), n, 100);
        let hits = fresh.iter().filter(|&&c| kept.get(c).is_some()).count();
        let mut total = 0u64;
        for &c in &fresh {
            let (l, h) = recompute(g, &seed, n, &kept, c);
            assert_eq!(l, all[c]);
            total += h;
        }
        // kept <= 100 of 4096 nodes: expected hits about 2.4; P(hits >= 25) is far below 1e-15.
        assert!(
            hits < 25,
            "{g:?}: {hits} of 100 fresh challenges were pre-kept"
        );
        assert!(
            total >= 100 * 50,
            "{g:?}: fresh challenges cost only {total} recomputed labels"
        );
        eprintln!("{g:?}: pre-known seed 0 labels; fresh seed {hits}/100 pre-kept, {total} labels recomputed");
    }
}

#[test]
fn labels_deterministic_and_seeded() {
    for g in [Graph::Drs, Graph::DrsBrg, Graph::DrsBrgReplace] {
        let a = all_labels(g, &[1; 32], 256);
        let b = all_labels(g, &[1; 32], 256);
        let c = all_labels(g, &[2; 32], 256);
        assert_eq!(a, b);
        assert!(a.iter().zip(&c).all(|(x, y)| x != y));
    }
    assert_ne!(
        all_labels(Graph::Drs, &[1; 32], 256)[255],
        all_labels(Graph::DrsBrg, &[1; 32], 256)[255]
    );
}

#[test]
fn honest_answers_verify() {
    let seed = [9u8; 32];
    let n = 1 << 12;
    for g in [Graph::Drs, Graph::DrsBrg, Graph::DrsBrgReplace] {
        let all = all_labels(g, &seed, n);
        let honest = kept_from(&all, (0..n as u32).collect());
        for c in challenges(&[5; 32], n, 64) {
            let (l, h) = recompute(g, &seed, n, &honest, c);
            assert_eq!(l, all[c]);
            assert_eq!(h, 0);
        }
    }
}

#[test]
fn space_saving_answers_verify_but_recompute() {
    let seed = [11u8; 32];
    let n = 1 << 12;
    for g in [Graph::Drs, Graph::DrsBrg, Graph::DrsBrgReplace] {
        let all = all_labels(g, &seed, n);
        let fan = fanout(g, &seed, n);
        for kept in [
            kept_from(&all, spaced_indices(n, 4)),
            kept_from(&all, spaced_indices(n, 16)),
            kept_from(&all, greedy_indices(&fan, n / 4)),
            kept_from(&all, greedy_indices(&fan, n / 16)),
        ] {
            assert!(kept.len() < n);
            let mut total = 0u64;
            for c in challenges(&[6; 32], n, 64) {
                let (l, h) = recompute(g, &seed, n, &kept, c);
                assert_eq!(l, all[c], "a recomputed answer must be the true label");
                if kept.get(c).is_none() {
                    assert!(h >= 1, "a label not kept costs at least one hash");
                }
                total += h;
            }
            assert!(
                total > 0,
                "keeping a fraction costs recomputation that the honest prover does not pay"
            );
        }
    }
}

#[test]
fn greedy_keeps_high_fanout() {
    let fan = vec![1, 5, 0, 5, 2, 9];
    assert_eq!(greedy_indices(&fan, 3), vec![1, 3, 5]);
    assert_eq!(greedy_indices(&fan, 0), Vec::<u32>::new());
    assert_eq!(spaced_indices(10, 4), vec![0, 4, 8]);
}

#[test]
fn memory_probe_reports() {
    let (peak, now) = process_memory().expect("process memory counters");
    assert!(peak >= now && now > 0);
}
