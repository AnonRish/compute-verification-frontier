//! Every signed message the firmware accepts, changed at random and exhaustively, against rules written down here a
//! second time (evidence/redteam/RESIDUALS.md, T5-FW: the signature-list checks had been read, never fuzzed).
//!
//! The seeds are fixed, so a failure repeats. `FLEXHEG_FUZZ_ROUNDS=20 cargo test --release --test signed_messages`
//! runs twenty times as many random rounds.

use std::collections::BTreeSet;

use ed25519_dalek::SigningKey;
use flexheg_fw::counter::RamFuseBank;
use flexheg_fw::crypto::sign_ed25519;
use flexheg_fw::heartbeat::HeartbeatPolicy;
use flexheg_fw::lease::{EnforcementMode, KeyProfile, LeaseAuthority};
use flexheg_fw::nvstore::{RamLeaseStore, RECORD_SIZE};
use flexheg_fw::puf::{enroll, SimulatedPuf};
use flexheg_fw::quorum::{AuthoritySet, SignatureList, MAX_SIGNERS};
use flexheg_fw::state::Status;
use flexheg_fw::tamper::SensorLimits;
use flexheg_fw::ticket::ClassifierRegistry;
use flexheg_fw::wire::{
    CTX_FWUPDATE, CTX_HEARTBEAT, CTX_LEASE, CTX_LICENSE, CTX_SUSPEND, CTX_WINDOW,
};
use flexheg_fw::{DeviceConfig, FwError, SecureProcessor};

type Device = SecureProcessor<RamFuseBank, RamLeaseStore>;

const PARTIES: u8 = 5;
const THRESHOLD: usize = 3;
const NOW: u64 = 1_000;
const FW: u32 = 7;

/// `SplitMix64`: small, seeded, and no new dependency.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    fn below(&mut self, n: usize) -> usize {
        usize::try_from(self.next() % n as u64).unwrap()
    }

    fn byte(&mut self) -> u8 {
        self.next().to_be_bytes()[7]
    }

    fn chance(&mut self, percent: usize) -> bool {
        self.below(100) < percent
    }

    fn pick<T: Copy>(&mut self, from: &[T]) -> T {
        from[self.below(from.len())]
    }
}

fn rounds(default: usize) -> usize {
    std::env::var("FLEXHEG_FUZZ_ROUNDS").map_or(default, |n| default * n.parse::<usize>().unwrap())
}

fn key(id: u8) -> SigningKey {
    SigningKey::from_bytes(&[id; 32])
}

fn public(ids: std::ops::Range<u8>) -> Vec<[u8; 32]> {
    ids.map(|i| key(i).verifying_key().to_bytes()).collect()
}

/// A message: body, count, then (index, signature) for each signer; `base + index` is the signing key.
fn signed(body: &[u8], context: &[u8], base: u8, signers: &[u8]) -> Vec<u8> {
    let mut out = body.to_vec();
    out.push(u8::try_from(signers.len()).unwrap());
    for &i in signers {
        out.push(i);
        out.extend_from_slice(&sign_ed25519(&key(base + i), context, body).unwrap());
    }
    out
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Kind {
    Lease,
    Suspend,
    Heartbeat,
    License,
    Update,
    Window,
}

const KINDS: [Kind; 6] = [
    Kind::Lease,
    Kind::Suspend,
    Kind::Heartbeat,
    Kind::License,
    Kind::Update,
    Kind::Window,
];

impl Kind {
    /// The signing context, and the first key of the authorities that sign this message.
    fn context(self) -> (&'static [u8], u8) {
        match self {
            Self::Lease => (CTX_LEASE, 10),
            Self::Suspend => (CTX_SUSPEND, 10),
            Self::Heartbeat => (CTX_HEARTBEAT, 20),
            Self::Window => (CTX_WINDOW, 20),
            Self::License => (CTX_LICENSE, 30),
            Self::Update => (CTX_FWUPDATE, 40),
        }
    }

    fn mode(self) -> EnforcementMode {
        match self {
            Self::Lease | Self::Suspend => EnforcementMode::VcadQuotaGated,
            _ => EnforcementMode::LegacyQuorumBrick,
        }
    }

    /// A body the fresh device accepts.
    fn body(self, chip: &[u8; 32]) -> Vec<u8> {
        let be = |v: u64| v.to_be_bytes();
        let parts: Vec<Vec<u8>> = match self {
            Self::Lease => return LeaseFields::plain(chip).body(),
            Self::Suspend => return suspension(chip, 1, 6, 9),
            Self::Heartbeat => vec![
                b"HBT1".to_vec(),
                vec![0xF1; 32],
                be(1).to_vec(),
                be(NOW).to_vec(),
                be(NOW + 100).to_vec(),
                1u32.to_be_bytes().to_vec(),
                vec![3; 16],
            ],
            Self::License => vec![
                b"LIC1".to_vec(),
                chip.to_vec(),
                be(1).to_vec(),
                be(NOW).to_vec(),
                be(NOW + 100).to_vec(),
                be(50).to_vec(),
                1u32.to_be_bytes().to_vec(),
                FW.to_be_bytes().to_vec(),
                vec![4; 16],
                vec![5; 32],
            ],
            Self::Update => vec![
                b"FWU1".to_vec(),
                (FW + 1).to_be_bytes().to_vec(),
                vec![6; 32],
            ],
            Self::Window => vec![
                b"WIN1".to_vec(),
                vec![0xA0; 16],
                1u32.to_be_bytes().to_vec(),
                be(NOW).to_vec(),
                60u32.to_be_bytes().to_vec(),
            ],
        };
        parts.concat()
    }

    fn send(self, device: &mut Device, message: &[u8]) -> Result<(), FwError> {
        match self {
            Self::Lease => device.install_lease(message).map(|_| ()),
            Self::Suspend => device.apply_suspension(message).map(|_| ()),
            Self::Heartbeat => device.accept_heartbeat(message),
            Self::License => device.install_license(message),
            Self::Update => device.apply_firmware_update(message).map(|_| ()),
            Self::Window => device.authorize_window(message).map(|_| ()),
        }
    }
}

fn authorities(base: u8) -> AuthoritySet {
    AuthoritySet::new(&public(base..base + PARTIES), THRESHOLD).unwrap()
}

fn config(mode: EnforcementMode) -> DeviceConfig {
    let lease = LeaseAuthority::new(KeyProfile::MultiPartyQuorum, authorities(10)).unwrap();
    DeviceConfig {
        heartbeat: HeartbeatPolicy {
            fleet_id: [0xF1; 32],
            authorities: authorities(20),
            max_period: 100,
        },
        license_issuers: authorities(30),
        release_authorities: authorities(40),
        classifiers: ClassifierRegistry::new(&[([7; 32], public(50..51)[0])]).unwrap(),
        model_id: [8; 32],
        pod_id: [0xA0; 16],
        limits: SensorLimits::default(),
        boot_counter: 1,
        fw_version: FW,
        min_policy_version: 1,
        mode,
        lease_authority: mode.uses_leases().then_some(lease),
    }
}

/// Boot and provision (also after a power cycle, with what survived it).
fn start(cfg: DeviceConfig, fuses: RamFuseBank, store: RamLeaseStore, now: u64) -> Device {
    let mut device = SecureProcessor::boot(cfg, fuses, store, now).unwrap();
    let mut puf = SimulatedPuf::new(&[9; 32], 0, 1);
    let helper = enroll(&mut puf, &[0x5E; 32]);
    device.provision(&mut puf, &helper).unwrap();
    device
}

fn fresh(kind: Kind) -> Device {
    let mut device = start(
        config(kind.mode()),
        RamFuseBank::new(64, 0),
        RamLeaseStore::new(),
        NOW,
    );
    if kind == Kind::License {
        device.snapshot_report([4; 16], [5; 32]).unwrap();
    }
    device
}

/// Everything a refusal must leave as it was. The event log is not in it: a refusal is logged.
fn state(device: &mut Device) -> (Status, Option<[u8; RECORD_SIZE]>) {
    assert!(device.log_intact());
    let mut status = device.status();
    status.log_head = [0; 32];
    (status, device.lease_store_mut().record().copied())
}

fn refused(kind: Kind, device: &mut Device, message: &[u8], what: &str) {
    let before = state(device);
    assert!(
        kind.send(device, message).is_err(),
        "{kind:?} accepted: {what}"
    );
    assert_eq!(state(device), before, "{kind:?} changed the state: {what}");
}

#[test]
fn one_changed_bit_or_length_is_refused_and_the_original_accepted() {
    for kind in KINDS {
        let mut device = fresh(kind);
        let body = kind.body(&device.device_id().unwrap());
        let (context, base) = kind.context();
        let message = signed(&body, context, base, &[0, 2, 4]);
        let mut no = |changed: &[u8], what: String| refused(kind, &mut device, changed, &what);
        for bit in 0..message.len() * 8 {
            let mut changed = message.clone();
            changed[bit / 8] ^= 1 << (bit % 8);
            no(&changed, format!("bit {bit} flipped"));
        }
        for length in 0..message.len() {
            no(&message[..length], format!("cut to {length}"));
        }
        // Grown by a fourth signer's valid entry, which the count does not mention, and by every part of it.
        let extra = signed(&body, context, base, &[1]);
        let mut longer = message.clone();
        for byte in &extra[body.len() + 1..] {
            longer.push(*byte);
            no(&longer, format!("grown to {}", longer.len()));
        }
        // Two signers, or two and one of them again, are not three.
        for signers in [&[0, 2][..], &[0, 2, 2], &[0, 2, 0, 2]] {
            let few = signed(&body, context, base, signers);
            no(&few, format!("signed by {signers:?}"));
        }
        kind.send(&mut device, &message).unwrap(); // the control: only the changes were refused
        if kind != Kind::Update {
            refused(kind, &mut device, &message, "sent twice"); // a release may be applied again
        }
    }
}

#[test]
fn a_signature_counts_for_one_kind_of_message_only() {
    for kind in KINDS {
        let mut device = fresh(kind);
        let chip = device.device_id().unwrap();
        let (own, base) = kind.context();
        let body = kind.body(&chip);
        let mut no = |message: &[u8], what: String| refused(kind, &mut device, message, &what);
        for other in KINDS.into_iter().filter(|k| *k != kind) {
            let (context, other_base) = other.context();
            let signers = [0, 1, 2];
            let crossed = signed(&body, context, base, &signers);
            no(&crossed, format!("signed as {other:?}"));
            let whole = signed(&other.body(&chip), context, other_base, &signers);
            no(&whole, format!("a whole {other:?} message"));
            if other_base != base {
                let strangers = signed(&body, own, other_base, &signers);
                no(&strangers, format!("signed by {other:?}'s parties"));
            }
        }
    }
}

#[test]
fn random_bytes_are_refused() {
    let mut rng = Rng(1);
    for kind in KINDS {
        let mut device = fresh(kind);
        let body = kind.body(&device.device_id().unwrap());
        for _ in 0..rounds(3_000) {
            let mut junk: Vec<u8> = (0..rng.below(500)).map(|_| rng.byte()).collect();
            if rng.chance(70) && junk.len() > body.len() {
                junk[..body.len()].copy_from_slice(&body); // a real body, then a list with a believable count
                let count = (junk.len() - body.len() - 1) / 65;
                junk[body.len()] = u8::try_from(count).unwrap();
                junk.truncate(body.len() + 1 + 65 * count);
            }
            refused(kind, &mut device, &junk, "random bytes");
        }
    }
}

#[test]
fn a_list_parses_only_at_its_exact_length() {
    for count in 0..=255u8 {
        let exact = 1 + 65 * usize::from(count);
        for length in [
            1,
            exact - 1,
            exact,
            exact + 1,
            exact + 64,
            exact + 65,
            exact + 66,
        ] {
            let mut list = vec![0xEE; length];
            list.iter_mut().take(1).for_each(|b| *b = count);
            let good = length == exact && usize::from(count) <= MAX_SIGNERS;
            let parsed = SignatureList::parse(&list);
            assert_eq!(parsed.is_ok(), good, "count {count}, length {length}");
            assert!(parsed.map_or(true, |l| l.len() == usize::from(count)));
        }
    }
    assert!(SignatureList::parse(&[]).is_err());
}

/// `S + L`: the same signature with its scalar not reduced, which a lax verifier would also accept.
fn not_reduced(signature: &[u8; 64]) -> [u8; 64] {
    const ORDER: [u8; 32] = [
        0xED, 0xD3, 0xF5, 0x5C, 0x1A, 0x63, 0x12, 0x58, 0xD6, 0x9C, 0xF7, 0xA2, 0xDE, 0xF9, 0xDE,
        0x14, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x10,
    ];
    let (mut out, mut carry) = (*signature, 0u16);
    for (s, l) in out[32..].iter_mut().zip(ORDER) {
        carry += u16::from(*s) + u16::from(l);
        *s = carry.to_le_bytes()[0];
        carry >>= 8;
    }
    out
}

#[test]
fn the_quorum_counts_each_party_with_a_valid_signature_once() {
    let mut rng = Rng(2);
    let (context, body, mut most) = (&b"CTX"[..], &b"a body"[..], 0);
    for _ in 0..rounds(1_500) {
        let n = 1 + rng.below(MAX_SIGNERS);
        let threshold = 1 + rng.below(n);
        let set = AuthoritySet::new(&public(60..60 + u8::try_from(n).unwrap()), threshold).unwrap();
        let entries = rng.below(MAX_SIGNERS + 1);
        let mut list = vec![u8::try_from(entries).unwrap()];
        let mut valid = BTreeSet::new();
        let honest = rng.chance(30);
        for position in 0..entries {
            // Mostly inside the set or just past it; sometimes any byte.
            let index = match rng.below(10) {
                _ if honest => position % n,
                0 => rng.below(256),
                _ => rng.below(n + 2),
            };
            let own = key(60 + u8::try_from(index % 100).unwrap());
            let sign = |k: &SigningKey, c: &[u8], b: &[u8]| sign_ed25519(k, c, b).unwrap();
            let good = sign(&own, context, body);
            let mut signature = good;
            match if honest { 9 } else { rng.below(9) } {
                0 => signature = sign(&key(200), context, body),
                1 => signature = sign(&own, b"OTHER", body),
                2 => signature = sign(&own, context, b"another body"),
                3 => signature[rng.below(64)] ^= 1 << rng.below(8),
                4 => signature = std::array::from_fn(|_| rng.byte()),
                5 => signature = [0; 64],
                6 => signature = not_reduced(&good),
                _ => {}
            }
            if signature == good && index < n {
                valid.insert(index);
            }
            list.push(u8::try_from(index).unwrap());
            list.extend_from_slice(&signature);
        }
        let parsed = SignatureList::parse(&list).unwrap();
        assert_eq!(set.count_valid(context, body, &parsed), valid.len());
        let quorum = set.verify_quorum(context, body, &parsed);
        assert_eq!(quorum.is_ok(), valid.len() >= threshold);
        most = most.max(valid.len());
    }
    assert_eq!(most, MAX_SIGNERS, "no list ever held a full set of signers");
}

/// The fields of an `ACL1` body as plain numbers, so that values no enum allows can be written too.
#[derive(Clone, Copy, Debug)]
struct LeaseFields {
    chip: [u8; 32],
    id: u64,
    profile: u8,
    mode: u8,
    mask: u8,
    lag: u8,
    cycles: u64,
    quota: u64,
    ruleset: u32,
    min_fw: u32,
    not_after: u64,
}

impl LeaseFields {
    fn plain(chip: &[u8; 32]) -> Self {
        Self {
            chip: *chip,
            id: 1,
            profile: 3,
            mode: 2,
            mask: 0xFF,
            lag: 0,
            cycles: 100,
            quota: 100,
            ruleset: 1,
            min_fw: FW,
            not_after: NOW + 50,
        }
    }

    fn body(&self) -> Vec<u8> {
        let mut out = b"ACL1".to_vec();
        out.extend_from_slice(&self.chip);
        out.extend_from_slice(&self.id.to_be_bytes());
        out.extend_from_slice(&[self.profile, self.mode, self.mask, self.lag]);
        out.extend_from_slice(&self.cycles.to_be_bytes());
        out.extend_from_slice(&self.quota.to_be_bytes());
        out.extend_from_slice(&[0xCC; 32]);
        out.extend_from_slice(&self.ruleset.to_be_bytes());
        out.extend_from_slice(&self.min_fw.to_be_bytes());
        out.extend_from_slice(&self.not_after.to_be_bytes());
        out
    }
}

fn suspension(chip: &[u8; 32], order: u64, article: u8, min_id: u64) -> Vec<u8> {
    let mut out = b"SUS1".to_vec();
    out.extend_from_slice(chip);
    out.extend_from_slice(&order.to_be_bytes());
    out.push(article);
    out.extend_from_slice(&NOW.to_be_bytes());
    out.extend_from_slice(&[0xDD; 32]);
    out.extend_from_slice(&min_id.to_be_bytes());
    out
}

/// What a device must remember about leases and orders, kept the slow and obvious way.
#[derive(Clone, Default, Debug)]
struct Memory {
    used: BTreeSet<u64>,
    ruleset: u32,
    last_order: u64,
    min_id: u64,
    suspended: bool,
}

impl Memory {
    /// ARCHITECTURE.md's rules for a lease, each on its own line.
    fn allows(&self, l: &LeaseFields, chip: &[u8; 32], device_mode: u8, now: u64) -> bool {
        let newest = self.used.last().copied().unwrap_or(0);
        let whole = l.mask == 0xFF && l.quota == l.cycles && l.lag == 0;
        l.chip == *chip
            && l.profile == 3
            && l.mode == device_mode
            && l.lag <= 3
            && l.id != 0
            && !self.used.contains(&l.id)
            && (l.id > newest || newest - l.id < 64)
            && l.id >= self.min_id
            && l.cycles != 0
            && l.quota <= l.cycles
            && (l.mode != 1 || whole)
            && l.ruleset >= self.ruleset
            && l.min_fw <= FW
            && l.not_after > now
    }
}

/// A run of random leases, orders, workloads, power cuts and storage faults against [`Memory`].
struct Run {
    rng: Rng,
    mode: EnforcementMode,
    device: Device,
    chip: [u8; 32],
    now: u64,
    boots: u64,
    ram: Memory,
    stored: Memory,
    /// Authorization ID, cycles left, end and workload mask of the running lease.
    running: Option<(u64, u64, u64, u8)>,
    accepted: [usize; 2],
    refused: usize,
}

impl Run {
    fn new(seed: u64, mode: EnforcementMode) -> Self {
        let mut device = start(
            config(mode),
            RamFuseBank::new(64, 0),
            RamLeaseStore::new(),
            NOW,
        );
        let chip = device.device_id().unwrap();
        assert!(device.lease_store_mut().record().is_none());
        Self {
            rng: Rng(seed),
            mode,
            device,
            chip,
            now: NOW,
            boots: 1,
            ram: Memory::default(),
            stored: Memory::default(),
            running: None,
            accepted: [0; 2],
            refused: 0,
        }
    }

    /// Usually three to five parties; sometimes two, or two with one of them twice.
    fn signers(&mut self) -> (Vec<u8>, bool) {
        let mut all: Vec<u8> = (0..PARTIES).collect();
        for i in (1..all.len()).rev() {
            all.swap(i, self.rng.below(i + 1));
        }
        all.truncate(if self.rng.chance(92) {
            3 + self.rng.below(3)
        } else {
            2
        });
        let quorum = all.len() >= THRESHOLD;
        if self.rng.chance(20) {
            all.push(all[0]);
        }
        (all, quorum)
    }

    fn chip_or_other(&mut self) -> [u8; 32] {
        if self.rng.chance(97) {
            self.chip
        } else {
            [0x11; 32]
        }
    }

    /// Now and then the store fails on a message the device would otherwise accept.
    fn storage_fault(&mut self, allowed: bool) -> bool {
        let fault = allowed && self.rng.chance(8);
        if fault {
            self.device.lease_store_mut().fail_next_commit();
        }
        fault
    }

    fn lease(&mut self) {
        let newest = self.ram.used.last().copied().unwrap_or(0);
        let r = &mut self.rng;
        let id = match r.below(10) {
            0..=5 => newest + 1 + r.next() % 3,
            6..=7 => newest.saturating_sub(r.next() % 70),
            8 => newest.saturating_sub(r.pick(&[63, 64, 65])), // the window's edge
            _ => self.ram.min_id.saturating_sub(r.next() % 2),
        };
        let cycles = r.pick(&[0, 1, 100, 100, 1_000, 1_000]);
        let mode = self.mode as u8;
        let fields = LeaseFields {
            id,
            profile: if r.chance(97) { 3 } else { r.byte() % 5 },
            mode: if r.chance(97) { mode } else { r.byte() % 4 },
            mask: if r.chance(90) { 0xFF } else { r.byte() },
            lag: if r.chance(90) { 0 } else { r.byte() % 5 },
            cycles,
            quota: if r.chance(85) {
                cycles
            } else {
                r.pick(&[0, 50, cycles + 1])
            },
            ruleset: (self.ram.ruleset + r.pick(&[0, 0, 0, 0, 1]))
                .saturating_sub(r.pick(&[0, 0, 0, 0, 1])),
            min_fw: r.pick(&[0, FW - 1, FW, FW, FW, FW, FW, FW + 1]),
            not_after: match r.below(12) {
                0 => 0,
                1 => self.now,
                2 => self.now + 1,
                _ => self.now + 40,
            },
            ..LeaseFields::plain(&self.chip_or_other())
        };
        let (who, quorum) = self.signers();
        let allowed = quorum && self.ram.allows(&fields, &self.chip, mode, self.now);
        let fault = self.storage_fault(allowed);
        let got = self
            .device
            .install_lease(&signed(&fields.body(), CTX_LEASE, 10, &who));
        assert_eq!(
            got.is_ok(),
            allowed && !fault,
            "{fields:?} by {who:?}: {got:?}, {:?}",
            self.ram
        );
        // A refusal comes from the rule it broke, not from the store catching it afterwards.
        assert_eq!(got.err() == Some(FwError::StorageFault), fault);
        if got.is_ok() {
            self.ram.used.insert(fields.id);
            self.ram.ruleset = fields.ruleset;
            self.ram.suspended = false;
            self.stored = self.ram.clone();
            self.running = Some((fields.id, fields.cycles, fields.not_after, fields.mask));
            self.accepted[0] += 1;
        } else {
            self.refused += 1;
        }
    }

    fn order(&mut self) {
        let newest = self.ram.used.last().copied().unwrap_or(0);
        let r = &mut self.rng;
        let order =
            (self.ram.last_order + r.pick(&[0, 1, 1, 1, 2])).saturating_sub(u64::from(r.chance(5)));
        let article = r.pick(&[6, 7, 8, 16, 6, 7, 8, 16, 0, 9]);
        // Seldom a floor near the newest ID: it voids the whole replay window, which must be tried too.
        let min_id = if r.chance(15) {
            newest + r.next() % 4
        } else {
            r.pick(&[0, 1, 1, 1, 1, 1])
        };
        let chip = self.chip_or_other();
        let (who, quorum) = self.signers();
        let allowed = quorum
            && chip == self.chip
            && order > self.ram.last_order
            && min_id != 0
            && matches!(article, 6 | 7 | 8 | 16);
        let fault = self.storage_fault(allowed);
        let body = suspension(&chip, order, article, min_id);
        let got = self
            .device
            .apply_suspension(&signed(&body, CTX_SUSPEND, 10, &who));
        assert_eq!(got.is_ok(), allowed && !fault, "order {order}: {got:?}");
        if allowed {
            // It holds at once, even when storing it failed; only a stored one outlives a power cut.
            self.ram.last_order = order;
            self.ram.min_id = self.ram.min_id.max(min_id);
            self.ram.suspended = true;
            self.running = None;
            if fault {
                assert_eq!(got.err(), Some(FwError::StorageFault));
            } else {
                self.stored = self.ram.clone();
                self.accepted[1] += 1;
            }
        } else {
            self.refused += 1;
        }
    }

    fn active(&self) -> bool {
        !self.ram.suspended
            && self
                .running
                .is_some_and(|(_, left, end, _)| left > 0 && self.now < end)
    }

    fn work(&mut self) {
        let want = 1 + self.rng.next() % 60;
        let got = self.device.run_cycles(0, &[0xCC; 32], want);
        assert_eq!(got.is_ok(), self.active(), "{got:?}");
        if let (Ok(outcome), Some((_, left, _, mask))) = (got, self.running.as_mut()) {
            // Every authorized cycle is used up, whether or not the lease allows this class of work.
            let used = want.min(*left);
            let ran = if *mask & 1 == 1 { used } else { 0 };
            assert_eq!((outcome.elapsed, outcome.executed), (used, ran));
            *left -= used;
        }
    }

    fn power_cut(self) -> Self {
        let mut cfg = config(self.mode);
        cfg.boot_counter = self.boots + 1;
        let (fuses, store) = self.device.power_off();
        Self {
            device: start(cfg, fuses, store, self.now),
            boots: self.boots + 1,
            ram: self.stored.clone(),
            running: None,
            ..self
        }
    }

    fn check(&mut self) {
        let status = self.device.status();
        let lease = status.lease;
        assert_eq!(status.interlock, self.active());
        assert_eq!(lease.authorization_id, self.running.map_or(0, |r| r.0));
        assert_eq!(lease.remaining_cycles, self.running.map_or(0, |r| r.1));
        assert_eq!(lease.suspended, self.ram.suspended);
        assert_eq!(lease.min_authorization_id, self.ram.min_id);
        assert_eq!(lease.ruleset_version, self.ram.ruleset);
        assert_eq!(lease.replay_hwm, self.ram.used.last().copied().unwrap_or(0));
        assert!(self.device.log_intact());
    }
}

#[test]
fn random_leases_orders_faults_and_power_cuts_follow_the_rules() {
    for (seed, mode) in [
        (3, EnforcementMode::AnnexCCycleLease),
        (4, EnforcementMode::VcadQuotaGated),
    ] {
        let mut run = Run::new(seed, mode);
        for _ in 0..rounds(6_000) {
            match run.rng.below(20) {
                0..=8 => run.lease(),
                9..=10 => run.order(),
                11..=16 => run.work(),
                17..=18 => {
                    run.now += run.rng.next() % 9;
                    run.device.set_time(run.now).unwrap();
                }
                _ => run = run.power_cut(),
            }
            run.device.tick();
            run.check();
        }
        assert!(
            run.accepted.iter().all(|&n| n > 100) && run.refused > 500,
            "too few of one kind: {:?} accepted, {} refused",
            run.accepted,
            run.refused
        );
    }
}
