//! RB04 — external red-team attacker against flexheg-fw signed-message handling (Phase 18, Target 4).
//!
//! Independent crate with a path dependency on flexheg-fw; the firmware crate is NOT modified.
//! Each check ASSERTS the SECURE behaviour (the attack is refused). PASS = refused as required.
//! Any FAIL (an attack that succeeded) prints FAIL and the process exits 1.
//!
//! Goals attacked (brief Target 4):
//!   G1 a message accepted with fewer valid signers than its threshold
//!   G2 a signature that counts for another kind of message or another authority
//!   G3 a replay
//!   G4 a persisted state after a power cut that the doc comments rule out
//! WHITE-BOX: public API learned from flexheg source.

use ed25519_dalek::SigningKey;
use flexheg_fw::crypto::sign_ed25519;
use flexheg_fw::heartbeat::{verify_heartbeat, HeartbeatPolicy};
use flexheg_fw::license::{verify_license, LicenseContext, SnapshotBinding};
use flexheg_fw::nvstore::PersistedLeaseState;
use flexheg_fw::quorum::{AuthoritySet, SignatureList};
use flexheg_fw::replay::ReplayWindow;
use flexheg_fw::wire::{Heartbeat, License, CTX_HEARTBEAT, CTX_LICENSE};

fn sk(n: u8) -> SigningKey {
    SigningKey::from_bytes(&[n; 32])
}
fn pk(k: &SigningKey) -> [u8; 32] {
    k.verifying_key().to_bytes()
}
/// body || count u8 || (signer u8 || sig[64])*
fn framed(body: &[u8], entries: &[(u8, [u8; 64])]) -> Vec<u8> {
    let mut m = body.to_vec();
    m.push(entries.len() as u8);
    for (idx, sig) in entries {
        m.push(*idx);
        m.extend_from_slice(sig);
    }
    m
}

struct Report {
    fails: u32,
}
impl Report {
    fn check(&mut self, goal: &str, name: &str, secure: bool) {
        // `secure` must be true: the attack was refused / the control behaved.
        if secure {
            println!("  PASS [{goal}] {name}");
        } else {
            println!("  FAIL [{goal}] {name}  <<< attack succeeded / control broke");
            self.fails += 1;
        }
    }
}

fn main() {
    let mut r = Report { fails: 0 };
    println!("RB04 flexheg-fw signed-message red-team (asserts SECURE behaviour)\n");

    let k0 = sk(11);
    let k1 = sk(22);
    let k2 = sk(33);
    let kf = sk(99); // foreign (non-authority)
    let (p0, p1, p2, _pf) = (pk(&k0), pk(&k1), pk(&k2), pk(&kf));

    // ================= HEARTBEAT =================
    let fleet = [7u8; 32];
    let hb = Heartbeat {
        fleet_id: fleet,
        epoch: 5,
        issued_at: 100,
        valid_until: 200,
        policy_version: 3,
        nonce: [1u8; 16],
    };
    let hbody = hb.to_bytes();
    // correctly domained signatures by the three real authorities
    let hs0 = sign_ed25519(&k0, CTX_HEARTBEAT, &hbody).unwrap();
    let hs1 = sign_ed25519(&k1, CTX_HEARTBEAT, &hbody).unwrap();
    let hs2 = sign_ed25519(&k2, CTX_HEARTBEAT, &hbody).unwrap();
    // wrong-domain signatures (signed under the LICENSE context)
    let hw0 = sign_ed25519(&k0, CTX_LICENSE, &hbody).unwrap();
    let hw1 = sign_ed25519(&k1, CTX_LICENSE, &hbody).unwrap();
    let hw2 = sign_ed25519(&k2, CTX_LICENSE, &hbody).unwrap();
    // foreign authority signature (right domain, non-member key) filed under index 0
    let hf0 = sign_ed25519(&kf, CTX_HEARTBEAT, &hbody).unwrap();

    let pol3 = HeartbeatPolicy {
        fleet_id: fleet,
        authorities: AuthoritySet::new(&[p0, p1, p2], 3).unwrap(),
        max_period: 1000,
    };
    let now = 150u64;

    // control: a genuine 3-of-3, fresh epoch, in time, must be accepted (harness is not vacuous)
    let ok_msg = framed(&hbody, &[(0, hs0), (1, hs1), (2, hs2)]);
    r.check(
        "control",
        "genuine 3-of-3 fresh heartbeat accepted",
        verify_heartbeat(&pol3, &ok_msg, now, 4, 3).is_ok(),
    );

    // G1: one authority supplying three entries counts once (1 < 3)
    let one_thrice = framed(&hbody, &[(0, hs0), (0, hs0), (0, hs0)]);
    r.check(
        "G1",
        "one signer x3 entries != 3-of-3",
        verify_heartbeat(&pol3, &one_thrice, now, 4, 3).is_err(),
    );
    // G1: unknown signer indices are ignored (only index 0 real -> 1 < 3)
    let unknown_idx = framed(&hbody, &[(0, hs0), (7, hs0), (200, hs0)]);
    r.check(
        "G1",
        "unknown signer indices ignored (1 < 3)",
        verify_heartbeat(&pol3, &unknown_idx, now, 4, 3).is_err(),
    );
    // G1: two of three is not a 3-of-3 quorum
    let two_of_three = framed(&hbody, &[(0, hs0), (1, hs1)]);
    r.check(
        "G1",
        "2 distinct signers != 3-of-3",
        verify_heartbeat(&pol3, &two_of_three, now, 4, 3).is_err(),
    );
    // G1: a 2-of-3 policy still refuses one signer listed twice
    let pol2 = HeartbeatPolicy {
        fleet_id: fleet,
        authorities: AuthoritySet::new(&[p0, p1, p2], 2).unwrap(),
        max_period: 1000,
    };
    let dup_for_2 = framed(&hbody, &[(0, hs0), (0, hs0)]);
    r.check(
        "G1",
        "one signer twice != 2-of-3 quorum",
        verify_heartbeat(&pol2, &dup_for_2, now, 4, 3).is_err(),
    );
    // G1: AuthoritySet construction refuses a duplicated key (one party counting twice)
    r.check(
        "G1",
        "AuthoritySet::new refuses a duplicated key",
        AuthoritySet::new(&[p0, p1, p0], 2).is_err(),
    );

    // G2: signatures over the WRONG domain (LICENSE) do not satisfy a heartbeat (CTX_HEARTBEAT)
    let wrong_domain = framed(&hbody, &[(0, hw0), (1, hw1), (2, hw2)]);
    r.check(
        "G2",
        "license-domain sigs rejected as a heartbeat",
        verify_heartbeat(&pol3, &wrong_domain, now, 4, 3).is_err(),
    );
    // G2: a foreign (non-authority) signer, correctly domained, does not count
    let foreign = framed(&hbody, &[(0, hf0), (1, hs1), (2, hs2)]);
    r.check(
        "G2",
        "foreign authority signature does not count (2 < 3)",
        verify_heartbeat(&pol3, &foreign, now, 4, 3).is_err(),
    );

    // G3: replay — epoch must strictly increase
    r.check(
        "G3",
        "heartbeat epoch == last_epoch refused (replay)",
        verify_heartbeat(&pol3, &ok_msg, now, 5, 3).is_err(),
    );
    r.check(
        "G3",
        "heartbeat epoch < last_epoch refused (replay)",
        verify_heartbeat(&pol3, &ok_msg, now, 99, 3).is_err(),
    );

    // ================= LICENSE =================
    let device = [9u8; 32];
    let snap_nonce = [3u8; 16];
    let snap_digest = [4u8; 32];
    let lic = License {
        device_id: device,
        license_seq: 5,
        not_before: 100,
        not_after: 200,
        flop_budget_pflop: 10,
        policy_version: 3,
        min_fw_version: 1,
        snapshot_nonce: snap_nonce,
        snapshot_digest: snap_digest,
    };
    let lbody = lic.to_bytes();
    let ls0 = sign_ed25519(&k0, CTX_LICENSE, &lbody).unwrap();
    let ls1 = sign_ed25519(&k1, CTX_LICENSE, &lbody).unwrap();
    let lw0 = sign_ed25519(&k0, CTX_HEARTBEAT, &lbody).unwrap(); // wrong domain
    let lw1 = sign_ed25519(&k1, CTX_HEARTBEAT, &lbody).unwrap();
    let issuers = AuthoritySet::new(&[p0, p1, p2], 2).unwrap();
    let base_ctx = |last_seq: u64| LicenseContext {
        issuers: &issuers,
        device_id: device,
        now: 150,
        last_seq,
        fw_version: 1,
        min_policy_version: 3,
        snapshot: Some(SnapshotBinding {
            nonce: snap_nonce,
            digest: snap_digest,
        }),
    };
    let lic_ok = framed(&lbody, &[(0, ls0), (1, ls1)]);

    r.check(
        "control",
        "genuine 2-of-3 license accepted",
        verify_license(&base_ctx(4), &lic_ok).is_ok(),
    );
    // G3: license_seq must strictly increase
    r.check(
        "G3",
        "license seq == last_seq refused (replay)",
        verify_license(&base_ctx(5), &lic_ok).is_err(),
    );
    r.check(
        "G3",
        "license seq < last_seq refused (replay)",
        verify_license(&base_ctx(9), &lic_ok).is_err(),
    );
    // G2: wrong-domain signatures do not satisfy a license
    let lic_wrong = framed(&lbody, &[(0, lw0), (1, lw1)]);
    r.check(
        "G2",
        "heartbeat-domain sigs rejected as a license",
        verify_license(&base_ctx(4), &lic_wrong).is_err(),
    );
    // G2: snapshot binding mismatch refused (wrong authority/record binding surface)
    let mut ctx_badsnap = base_ctx(4);
    ctx_badsnap.snapshot = Some(SnapshotBinding {
        nonce: [0u8; 16],
        digest: snap_digest,
    });
    r.check(
        "G2",
        "license with mismatched snapshot nonce refused",
        verify_license(&ctx_badsnap, &lic_ok).is_err(),
    );

    // ================= ANNEX C REPLAY WINDOW (G3) =================
    let mut w = ReplayWindow::new();
    r.check("G3", "auth ID 0 never fresh", !w.commit(0));
    r.check("G3", "first commit(10) accepted", w.commit(10));
    r.check("G3", "replay of ID 10 refused", !w.commit(10));
    r.check("G3", "late in-window ID 7 accepted", w.commit(7));
    r.check("G3", "replay of late ID 7 refused", !w.commit(7));
    r.check("G3", "jump beyond window commit(210)", w.commit(210));
    r.check(
        "G3",
        "ID 64 below mark too old (210-64 refused)",
        !w.fresh(210 - 64),
    );
    r.check("G3", "ID 63 below mark still fresh", w.fresh(210 - 63));

    // ================= POWER-CUT / PERSISTED STATE (G4) =================
    // Build an "old" durable state with some consumed IDs and nonzero floors.
    let mut owin = ReplayWindow::new();
    for id in [10u64, 7, 12] {
        owin.commit(id);
    }
    let old = PersistedLeaseState {
        window: owin,
        last_order_id: 3,
        ruleset_floor: 2,
        min_authorization_id: 5,
        suspended: true,
    };
    // A legitimate advance must dominate (so real commits still work).
    let mut nwin = owin;
    nwin.commit(20);
    let newer = PersistedLeaseState {
        window: nwin,
        last_order_id: 4,
        ruleset_floor: 2,
        min_authorization_id: 6,
        suspended: false,
    };
    r.check("control", "legit advanced state dominates old", newer.dominates(&old));

    // G4: a "forgetful" window that un-uses a consumed ID must NOT dominate (commit refused).
    let bit_for_7 = 1u64 << (20 - 7);
    let forget = ReplayWindow::from_parts(nwin.hwm(), nwin.seen() & !bit_for_7).unwrap();
    let forgetful = PersistedLeaseState {
        window: forget,
        last_order_id: 4,
        ruleset_floor: 2,
        min_authorization_id: 6,
        suspended: false,
    };
    r.check(
        "G4",
        "state that re-enables a consumed ID does not dominate",
        !forgetful.dominates(&old),
    );
    // G4: lowering any monotone floor must NOT dominate.
    let lower_order = PersistedLeaseState {
        window: nwin,
        last_order_id: 2,
        ruleset_floor: 2,
        min_authorization_id: 6,
        suspended: false,
    };
    r.check("G4", "lower last_order_id does not dominate", !lower_order.dominates(&old));
    let lower_rule = PersistedLeaseState {
        window: nwin,
        last_order_id: 4,
        ruleset_floor: 1,
        min_authorization_id: 6,
        suspended: false,
    };
    r.check("G4", "lower ruleset_floor does not dominate", !lower_rule.dominates(&old));
    let lower_auth = PersistedLeaseState {
        window: nwin,
        last_order_id: 4,
        ruleset_floor: 2,
        min_authorization_id: 4,
        suspended: false,
    };
    r.check("G4", "lower min_authorization_id does not dominate", !lower_auth.dominates(&old));

    // G4: a tampered durable record must be refused at boot (integrity digest).
    let rec = old.to_record();
    let mut body_flip = rec;
    body_flip[8] ^= 0x01; // flip a byte in the body (hwm region)
    r.check(
        "G4",
        "tampered record body refused (digest)",
        PersistedLeaseState::from_record(&body_flip).is_err(),
    );
    let mut dig_flip = rec;
    let last = dig_flip.len() - 1;
    dig_flip[last] ^= 0x01; // flip a byte in the trailing digest
    r.check(
        "G4",
        "tampered record digest refused",
        PersistedLeaseState::from_record(&dig_flip).is_err(),
    );
    // G4: inconsistent window parts refused.
    r.check(
        "G4",
        "from_parts(0,1) inconsistent refused",
        ReplayWindow::from_parts(0, 1).is_err(),
    );
    r.check(
        "G4",
        "from_parts(hwm!=0, bit0 unset) refused",
        ReplayWindow::from_parts(5, 0b10).is_err(),
    );

    println!(
        "\nRB04 result: {} checks failed",
        r.fails
    );
    if r.fails > 0 {
        println!("OVERALL: FAIL");
        std::process::exit(1);
    }
    println!("OVERALL: PASS (every attack was refused; controls accepted)");
}
