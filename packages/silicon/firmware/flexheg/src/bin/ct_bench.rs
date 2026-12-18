//! `ct-bench`: dudect-style timing check of `crypto::ct_eq` and of the PUF key reconstruction (checklist item
//! #29).
//!
//! Two input classes are interleaved at random: class 0 compares two equal buffers, class 1 two buffers that
//! differ in their first byte. Welch's t statistic of the per-batch times separates the classes when the
//! comparison's running time depends on where (or whether) the inputs differ. The same measurement of an
//! early-exit comparison (slice `==`, i.e. `memcmp`) is the positive control: it must separate on this host,
//! otherwise the method could not see a leak at all.
//!
//! `puf_reconstruct` times `puf::reconstruct`, which decodes the secret seed bit by bit: class 0 reconstructs one
//! fixed enrolled seed, class 1 one of 64 random enrolled seeds (dudect's fixed-versus-random classes, which make
//! secret-dependent branches mispredict and so show up). Before each timed batch the class's helper data is
//! copied, untimed, into the one buffer that is reconstructed, and both classes copy from 64 buffers in the same
//! rotation (class 0's hold copies of the fixed seed's helper data), so the classes differ only in the secret.
//! (Until commit 1133acf class 0 copied from one buffer: on some CI hosts that alone moved |t| past 10, with no
//! secret involved; see `puf_null_control` and `evidence/phase6_silicon`.) `puf_branchy_control` times the same
//! reconstruction, with the same sources, by a decoder that branches on every majority vote (the code LLVM had
//! once made of a mask-only decoder): it must separate, so that a quiet `puf_reconstruct` is not for want of
//! sensitivity.
//!
//! `[CALIBRATED_SIMULATION_ONLY]`: host timings on a Windows / WSL2-class machine with scheduler and VM jitter,
//! not those of the target secure processor. The slowest 10 % of each class is cropped (interrupts).
//!
//! usage: `ct-bench <len> <samples> <batch> <seed> [diag]`; one `CTBENCH` line per measurement.
//!
//! `diag` adds three controls of the PUF measurement itself, after the four lines above (which it leaves as they
//! are). They separate the possible causes of a large `puf_reconstruct` |t|:
//! * `puf_aa_control`: both classes copy from the fixed seed's one buffer, so the classes differ in nothing.
//!   Under random interleaving its t is about N(0, 1) whatever the host's noise; a large |t| here would mean the
//!   statistic itself is broken.
//! * `puf_null_control`: class 0 copies from the fixed seed's one buffer, class 1 from 64 copies of it. The
//!   classes then differ only in where the untimed copy reads from (one buffer or 64), in nothing secret.
//! * `puf_single_source`: the harness up to commit 1133acf, fixed versus random seeds with class 0 copying from
//!   the one buffer. It differs from `puf_reconstruct` only in where class 0 copies from.

use std::hint::black_box;
use std::process::ExitCode;
use std::time::Instant;

use flexheg_fw::crypto::{ct_eq, sha256};
use flexheg_fw::puf::{
    enroll, reconstruct, HelperData, PufSource, SimulatedPuf, REPETITION, SEED_BYTES,
};

/// A byte-string comparison under test.
type Compare = fn(&[u8], &[u8]) -> bool;

/// A PUF key reconstruction under test: whether it recovered the enrolled seed.
type Reconstruct = fn(&mut SimulatedPuf, &HelperData) -> bool;

struct XorShift(u64);

impl XorShift {
    fn next(&mut self) -> u64 {
        let mut x = self.0;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        self.0 = x;
        x
    }
}

fn early_exit(a: &[u8], b: &[u8]) -> bool {
    a == b
}

fn constant_time(puf: &mut SimulatedPuf, helper: &HelperData) -> bool {
    reconstruct(puf, helper).is_ok()
}

/// `puf::reconstruct` with a decoder that branches on each vote (the positive control). The opaque store in the
/// taken arm keeps the compiler from turning the branch into a select.
fn branchy(puf: &mut SimulatedPuf, helper: &HelperData) -> bool {
    let response = puf.response();
    let mut seed = [0u8; SEED_BYTES];
    for bit in 0..SEED_BYTES * 8 {
        let mut ones = 0usize;
        for rep in 0..REPETITION {
            let index = bit * REPETITION + rep;
            let noisy = response[index / 8] ^ helper.offset[index / 8];
            ones += usize::from((noisy >> (7 - index % 8)) & 1);
        }
        if ones > REPETITION / 2 {
            seed[bit / 8] |= black_box(0x80u8 >> (bit % 8));
        }
    }
    ct_eq(&sha256(&[b"flexheg/puf-check", &seed]), &helper.check)
}

fn count(n: usize) -> f64 {
    f64::from(u32::try_from(n).unwrap_or(u32::MAX))
}

fn mean_var(xs: &[f64]) -> (f64, f64) {
    let n = count(xs.len());
    let mean = xs.iter().sum::<f64>() / n;
    let var = xs.iter().map(|x| (x - mean).powi(2)).sum::<f64>() / (n - 1.0);
    (mean, var)
}

fn cropped(xs: &[f64]) -> Vec<f64> {
    let mut sorted = xs.to_vec();
    sorted.sort_by(f64::total_cmp);
    sorted.truncate((sorted.len() * 9 / 10).max(2));
    sorted
}

fn median(xs: &[f64]) -> f64 {
    let mut sorted = xs.to_vec();
    sorted.sort_by(f64::total_cmp);
    sorted[sorted.len() / 2]
}

fn welch_t(a: &[f64], b: &[f64]) -> f64 {
    let (ma, va) = mean_var(a);
    let (mb, vb) = mean_var(b);
    (ma - mb) / (va / count(a.len()) + vb / count(b.len())).sqrt()
}

/// Nanoseconds per batch, split by class (0: equal inputs, 1: first byte differs).
fn measure(
    compare: Compare,
    len: usize,
    samples: usize,
    batch: usize,
    seed: u64,
) -> (Vec<f64>, Vec<f64>) {
    let reference = vec![0x5a_u8; len];
    let same = reference.clone();
    let mut differ = reference.clone();
    differ[0] ^= 1;
    let mut rng = XorShift(seed | 1);
    let (mut equal, mut different) = (Vec::with_capacity(samples), Vec::with_capacity(samples));
    for _ in 0..samples {
        let class1 = rng.next() & 1 == 1;
        let other = if class1 { &differ } else { &same };
        let start = Instant::now();
        for _ in 0..batch {
            black_box(compare(black_box(&reference), black_box(other)));
        }
        let ns = start.elapsed().as_secs_f64() * 1e9;
        if class1 {
            different.push(ns);
        } else {
            equal.push(ns);
        }
    }
    (equal, different)
}

/// Where the two classes of a PUF measurement copy their helper data from before each timed batch.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Sources {
    /// Class 0: 64 copies of the fixed seed's helper data; class 1: 64 random seeds; both in the same rotation
    /// (`puf_reconstruct`, `puf_branchy_control`).
    Rotating,
    /// Both classes copy from the fixed seed's one buffer (`puf_aa_control`).
    Same,
    /// Class 0: the fixed seed's one buffer; class 1: 64 copies of it (`puf_null_control`).
    Null,
    /// Class 0: the fixed seed's one buffer; class 1: 64 random seeds (`puf_single_source`, the harness up to
    /// commit 1133acf).
    Single,
}

/// Nanoseconds per batch of PUF reconstructions, split by class (0: a fixed seed, 1: a random seed from a pool).
fn measure_puf(run: Reconstruct, samples: usize, batch: usize, seed: u64) -> (Vec<f64>, Vec<f64>) {
    measure_puf_from(run, samples, batch, seed, Sources::Rotating)
}

/// `measure_puf` with the class sources of `sources`. The seeds, the pool and the class sequence are drawn the
/// same way whatever `sources` is, so the measurements differ only in what is copied from where.
fn measure_puf_from(
    run: Reconstruct,
    samples: usize,
    batch: usize,
    seed: u64,
    sources: Sources,
) -> (Vec<f64>, Vec<f64>) {
    let mut puf = SimulatedPuf::new(&[0x11; 32], 0, 1);
    let mut rng = XorShift(seed | 1);
    let mut random_seed = || {
        let mut s = [0u8; SEED_BYTES];
        for chunk in s.chunks_mut(8) {
            chunk.copy_from_slice(&rng.next().to_le_bytes());
        }
        s
    };
    // The fixed class is one random-looking seed (not all zeros), reconstructed again and again.
    let fixed = enroll(&mut puf, &random_seed());
    let pool: Vec<HelperData> = (0..64).map(|_| enroll(&mut puf, &random_seed())).collect();
    let copies: Vec<HelperData> = (0..64).map(|_| fixed).collect();
    let (from0, from1): (&[HelperData], &[HelperData]) = match sources {
        Sources::Rotating => (&copies, &pool),
        Sources::Same => (std::slice::from_ref(&fixed), std::slice::from_ref(&fixed)),
        Sources::Null => (std::slice::from_ref(&fixed), &copies),
        Sources::Single => (std::slice::from_ref(&fixed), &pool),
    };
    let mut rng = XorShift(seed.rotate_left(17) | 1);
    let (mut fixed_ns, mut random_ns) = (Vec::with_capacity(samples), Vec::with_capacity(samples));
    // Both classes reconstruct from the same buffer: only the (secret) contents differ, not where they live
    // (helper data is public; which buffer is read must not be what the test measures).
    let mut slot = fixed;
    for sample in 0..samples {
        let class1 = rng.next() & 1 == 1;
        let source = if class1 {
            &from1[sample % from1.len()]
        } else {
            &from0[sample % from0.len()]
        };
        slot.offset.copy_from_slice(&source.offset);
        slot.check.copy_from_slice(&source.check);
        black_box(&mut slot); // the copy really happens, into the one buffer both classes read
        let start = Instant::now();
        for _ in 0..batch {
            assert!(
                black_box(run(&mut puf, black_box(&slot))),
                "reconstruction failed"
            );
        }
        let ns = start.elapsed().as_secs_f64() * 1e9;
        if class1 {
            random_ns.push(ns);
        } else {
            fixed_ns.push(ns);
        }
    }
    (fixed_ns, random_ns)
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let diag = args.len() == 5 && args[4] == "diag";
    let numbers: Vec<u64> = args.iter().filter_map(|a| a.parse().ok()).collect();
    let ([len, samples, batch, seed], 4 | 5) = (numbers.as_slice(), args.len()) else {
        eprintln!("usage: ct-bench <len> <samples> <batch> <seed> [diag]");
        return ExitCode::from(64);
    };
    if args.len() == 5 && !diag {
        eprintln!("usage: ct-bench <len> <samples> <batch> <seed> [diag]");
        return ExitCode::from(64);
    }
    let (Ok(len), Ok(samples), Ok(batch)) = (
        usize::try_from(*len),
        usize::try_from(*samples),
        usize::try_from(*batch),
    ) else {
        return ExitCode::from(64);
    };
    if len == 0 || samples < 4 || batch == 0 {
        eprintln!("ct-bench: len and batch must be positive, samples at least 4");
        return ExitCode::from(64);
    }
    let comparisons: [(&str, Compare); 2] = [("ct_eq", ct_eq), ("early_exit", early_exit)];
    for (name, compare) in comparisons {
        let (equal, different) = measure(compare, len, samples, batch, *seed);
        let t = welch_t(&cropped(&equal), &cropped(&different));
        println!(
            "CTBENCH {name} len={len} samples={samples} batch={batch} t={t:.3} median_equal_ns={:.1} \
             median_differ_ns={:.1}",
            median(&equal),
            median(&different)
        );
    }
    // A reconstruction costs some 10^4 comparisons: smaller batches (one reconstruction for up to 64 comparisons).
    let (puf_samples, puf_batch) = (samples, batch.div_ceil(64));
    let reconstructions: [(&str, Reconstruct); 2] = [
        ("puf_reconstruct", constant_time),
        ("puf_branchy_control", branchy),
    ];
    for (name, run) in reconstructions {
        let (fixed, random) = measure_puf(run, puf_samples, puf_batch, *seed);
        let t = welch_t(&cropped(&fixed), &cropped(&random));
        println!(
            "CTBENCH {name} samples={puf_samples} batch={puf_batch} t={t:.3} median_fixed_ns={:.1} \
             median_random_ns={:.1}",
            median(&fixed),
            median(&random)
        );
    }
    if diag {
        let controls = [
            ("puf_aa_control", Sources::Same),
            ("puf_null_control", Sources::Null),
            ("puf_single_source", Sources::Single),
        ];
        for (name, sources) in controls {
            let (fixed, other) =
                measure_puf_from(constant_time, puf_samples, puf_batch, *seed, sources);
            let t = welch_t(&cropped(&fixed), &cropped(&other));
            println!(
                "CTBENCH {name} samples={puf_samples} batch={puf_batch} t={t:.3} median_fixed_ns={:.1} \
                 median_other_ns={:.1}",
                median(&fixed),
                median(&other)
            );
        }
    }
    ExitCode::SUCCESS
}
