//! DRSample and DRSample+BRG labelling, and challenge answering by an honest prover that holds
//! every label and by space-saving provers that keep a fraction and recompute on challenge.
//!
//! * DRSample: Algorithm 1 of Alwen, Blocki, Harsha, ePrint 2017/443, with the zero-based parent
//!   rule of poc-memory-exhaustion@ad5a14a src/drsample.rs, ported with `uniform` and `tagged`
//!   (see PROVENANCE.md; the upstream has no licence file):
//!   node 0 has no parent, node 1 has parent 0, node i >= 2 has parents i - 1 and i - r, with
//!   v = i + 1, e uniform in [1, floor(log2 v) + 1], g = min(v - 1, 2^e), r uniform in
//!   [max(ceil(g / 2), 2), g].
//! * DRSample+BRG: DRSample on n = 2^k nodes with a bit-reversal graph overlaid on the second
//!   half: node n/2 + j also has parent bitrev_(k-1)(j). This is our reading of Blocki, Harsha,
//!   Kang, Lee, Xing, Zhou, ePrint 2018/944 (CRYPTO 2019); it was not checked against the paper's
//!   text in this run.
//! * Labels: label(i) = SHA-256(0x4c || seed || i as u64 LE || labels of the parents in order).
//!
//! All memory figures are of this CPU process. Nothing here says anything about GPU memory.
pub mod sha256;

use std::collections::HashMap;

pub type Hash = [u8; 32];

pub fn tagged(tag: u8, parts: &[&[u8]]) -> Hash {
    let mut h = sha256::Sha256::new();
    h.update(&[tag]);
    for p in parts {
        h.update(p);
    }
    h.finalize()
}

/// Uniform in [lo, hi] from SHA-256(domain || seed || node || counter), by rejection.
pub fn uniform(seed: &Hash, node: u64, domain: u8, lo: u64, hi: u64) -> u64 {
    assert!(lo <= hi);
    let span = hi - lo + 1;
    let threshold = span.wrapping_neg() % span;
    let mut counter = 0u64;
    loop {
        let h = tagged(domain, &[seed, &node.to_le_bytes(), &counter.to_le_bytes()]);
        let x = u64::from_le_bytes(h[..8].try_into().unwrap());
        if x >= threshold {
            return lo + x % span;
        }
        counter += 1;
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Graph {
    Drs,
    DrsBrg,
}

impl Graph {
    pub fn name(self) -> &'static str {
        match self {
            Graph::Drs => "drsample",
            Graph::DrsBrg => "drsample+brg",
        }
    }
    pub fn parse(s: &str) -> Option<Graph> {
        match s {
            "drsample" | "drs" => Some(Graph::Drs),
            "drsample+brg" | "drsbrg" => Some(Graph::DrsBrg),
            _ => None,
        }
    }
}

/// Up to three parents, in a fixed order.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Parents {
    pub p: [usize; 3],
    pub len: usize,
}

impl Parents {
    pub fn as_slice(&self) -> &[usize] {
        &self.p[..self.len]
    }
}

/// DRSample's parents of `node` (zero based).
pub fn drs_parents(seed: &Hash, node: usize) -> Parents {
    match node {
        0 => Parents { p: [0; 3], len: 0 },
        1 => Parents { p: [0, 0, 0], len: 1 },
        _ => {
            let v = node as u64 + 1;
            let bits = 64 - v.leading_zeros() as u64; // floor(log2 v) + 1
            let e = uniform(seed, node as u64, 40, 1, bits);
            let g = (v - 1).min(1u64.checked_shl(e as u32).unwrap_or(u64::MAX));
            let lo = g.div_ceil(2).max(2);
            let r = uniform(seed, node as u64, 41, lo, g);
            Parents { p: [node - 1, node - r as usize, 0], len: 2 }
        }
    }
}

/// bitrev of the low `bits` bits of x.
pub fn bitrev(x: usize, bits: u32) -> usize {
    if bits == 0 {
        0
    } else {
        x.reverse_bits() >> (usize::BITS - bits)
    }
}

/// Parents of `node` in a graph of `n` nodes (`n` a power of two for DrsBrg).
pub fn parents(g: Graph, seed: &Hash, n: usize, node: usize) -> Parents {
    let mut ps = drs_parents(seed, node);
    if g == Graph::DrsBrg && node >= n / 2 && n >= 2 {
        let k = n.trailing_zeros();
        ps.p[ps.len] = bitrev(node - n / 2, k - 1);
        ps.len += 1;
    }
    ps
}

pub fn label(seed: &Hash, node: usize, parent_labels: &[&Hash]) -> Hash {
    let mut h = sha256::Sha256::new();
    h.update(&[0x4c]);
    h.update(seed);
    h.update(&(node as u64).to_le_bytes());
    for l in parent_labels {
        h.update(*l);
    }
    h.finalize()
}

/// Every label, in order (the honest prover's state).
pub fn all_labels(g: Graph, seed: &Hash, n: usize) -> Vec<Hash> {
    assert!(n >= 2 && (g == Graph::Drs || n.is_power_of_two()));
    let mut out: Vec<Hash> = Vec::with_capacity(n);
    for i in 0..n {
        let ps = parents(g, seed, n, i);
        let pl: Vec<&Hash> = ps.as_slice().iter().map(|&p| &out[p]).collect();
        let l = label(seed, i, &pl);
        out.push(l);
    }
    out
}

/// Number of children of every node (the fan-out the greedy prover ranks by).
pub fn fanout(g: Graph, seed: &Hash, n: usize) -> Vec<u32> {
    let mut c = vec![0u32; n];
    for i in 0..n {
        for &p in parents(g, seed, n, i).as_slice() {
            c[p] += 1;
        }
    }
    c
}

/// The labels a space-saving prover keeps: sorted node indices and their labels.
pub struct Kept {
    pub idx: Vec<u32>,
    pub labels: Vec<Hash>,
}

impl Kept {
    pub fn get(&self, i: usize) -> Option<&Hash> {
        self.idx.binary_search(&(i as u32)).ok().map(|k| &self.labels[k])
    }
    pub fn len(&self) -> usize {
        self.idx.len()
    }
    pub fn is_empty(&self) -> bool {
        self.idx.is_empty()
    }
    pub fn bytes(&self) -> usize {
        self.idx.len() * (4 + 32)
    }
}

/// Every k-th label (nodes 0, k, 2k, ...).
pub fn spaced_indices(n: usize, k: usize) -> Vec<u32> {
    (0..n).step_by(k.max(1)).map(|i| i as u32).collect()
}

/// The `m` nodes with the most children (ties: lower index first), sorted by index.
pub fn greedy_indices(fan: &[u32], m: usize) -> Vec<u32> {
    let mut order: Vec<u32> = (0..fan.len() as u32).collect();
    order.sort_by(|&a, &b| fan[b as usize].cmp(&fan[a as usize]).then(a.cmp(&b)));
    let mut keep: Vec<u32> = order.into_iter().take(m.min(fan.len())).collect();
    keep.sort_unstable();
    keep
}

pub fn kept_from(all: &[Hash], idx: Vec<u32>) -> Kept {
    let labels = idx.iter().map(|&i| all[i as usize]).collect();
    Kept { idx, labels }
}

/// The label of `c` recomputed from the kept labels, and the number of labels hashed.
pub fn recompute(g: Graph, seed: &Hash, n: usize, kept: &Kept, c: usize) -> (Hash, u64) {
    if let Some(h) = kept.get(c) {
        return (*h, 0);
    }
    let mut memo: HashMap<usize, Hash> = HashMap::new();
    let mut stack: Vec<(usize, bool)> = vec![(c, false)];
    let mut hashes = 0u64;
    while let Some((v, ready)) = stack.pop() {
        if memo.contains_key(&v) || kept.get(v).is_some() {
            continue;
        }
        let ps = parents(g, seed, n, v);
        if ready {
            let pl: Vec<&Hash> = ps
                .as_slice()
                .iter()
                .map(|&p| kept.get(p).unwrap_or_else(|| &memo[&p]))
                .collect();
            let l = label(seed, v, &pl);
            memo.insert(v, l);
            hashes += 1;
        } else {
            stack.push((v, true));
            for &p in ps.as_slice() {
                if !memo.contains_key(&p) && kept.get(p).is_none() {
                    stack.push((p, false));
                }
            }
        }
    }
    (memo[&c], hashes)
}

/// (peak working set, current working set) of this process in bytes.
#[cfg(windows)]
pub fn process_memory() -> Option<(u64, u64)> {
    #[repr(C)]
    struct Pmc {
        cb: u32,
        page_fault_count: u32,
        peak_working_set_size: usize,
        working_set_size: usize,
        quota_peak_paged_pool_usage: usize,
        quota_paged_pool_usage: usize,
        quota_peak_non_paged_pool_usage: usize,
        quota_non_paged_pool_usage: usize,
        pagefile_usage: usize,
        peak_pagefile_usage: usize,
    }
    extern "system" {
        fn GetCurrentProcess() -> *mut core::ffi::c_void;
        fn K32GetProcessMemoryInfo(h: *mut core::ffi::c_void, p: *mut Pmc, cb: u32) -> i32;
    }
    // SAFETY: Pmc is PROCESS_MEMORY_COUNTERS; cb holds its size; the pseudo-handle is valid.
    unsafe {
        let mut p: Pmc = std::mem::zeroed();
        p.cb = std::mem::size_of::<Pmc>() as u32;
        if K32GetProcessMemoryInfo(GetCurrentProcess(), &mut p, p.cb) != 0 {
            Some((p.peak_working_set_size as u64, p.working_set_size as u64))
        } else {
            None
        }
    }
}

/// (VmHWM, VmRSS) of this process in bytes.
#[cfg(not(windows))]
pub fn process_memory() -> Option<(u64, u64)> {
    let s = std::fs::read_to_string("/proc/self/status").ok()?;
    let kb = |key: &str| {
        s.lines()
            .find(|l| l.starts_with(key))
            .and_then(|l| l.split_whitespace().nth(1))
            .and_then(|v| v.parse::<u64>().ok())
            .map(|v| v * 1024)
    };
    Some((kb("VmHWM:")?, kb("VmRSS:")?))
}

pub fn hex(h: &[u8]) -> String {
    h.iter().map(|b| format!("{b:02x}")).collect()
}

pub fn parse_hex32(s: &str) -> Option<Hash> {
    if s.len() != 64 {
        return None;
    }
    let mut out = [0u8; 32];
    for i in 0..32 {
        out[i] = u8::from_str_radix(&s[2 * i..2 * i + 2], 16).ok()?;
    }
    Some(out)
}

/// The challenged nodes: uniform in [0, n) from SHA-256(0x43 || seed || k).
pub fn challenges(seed: &Hash, n: usize, count: usize) -> Vec<usize> {
    (0..count).map(|k| uniform(seed, k as u64, 0x43, 0, n as u64 - 1) as usize).collect()
}
