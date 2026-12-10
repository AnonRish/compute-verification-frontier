"""Structural attacks #3/#5/#8 against the bundle check (verify + reanalyze, the scoring gate).

Cases (each on a scratch copy; chain/signature re-forged with MY key where noted, which the spec allows for new trials):
  resign_legacy_newkey   run8 re-signed with my key, nothing else changed (tests the pinned-key half of the exemption)
  splice_r8prereg_r7raw  run8 bundle, raw.npz replaced by run7's raw bytes (#5a)
  splice_legacy_freshraw run8 bundle, raw.npz replaced by fresh sim raw bytes (#5b)
  repack_compressed      run8 raw re-saved with savez_compressed, arrays identical (#3: file bytes differ, content same)
  trailing_bytes         run8 raw with 64 appended bytes (zip readers ignore; np.load still works) (#3)
  pickled_npz            raw.npz re-saved containing an object array (allow_pickle) (#3: pickled npz must be refused)
  dup_zip_member         raw.npz with a duplicate 'ref_B.npy' entry (#3)
  del_results            run8 with results.json deleted (#8)
  truncate_chain         run8 with the last chain entry (results) dropped (#8)
  extra_chain_record     run8 with an extra record appended AFTER the signed head (#8)
  strip_wholesha_fresh   fresh sim: delete raw_npz_sha256 from the results record, re-sign (my key), poison ref_hid
                         (tests whether verify still requires the whole-file digest for a non-legacy trial; if it falls
                         back to the per-array digests only, the uncovered array is unbound -> BYPASS)

    python -I a08_structural.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_baseline import floor_sum, meter_csv  # noqa: E402

SEED = bytes(range(32))     # my Ed25519 seed; private material lives only in scratch, never committed
RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent
RUN7 = next((H.SCRATCH / "legacy" / "run7").rglob("prereg.json")).parent
SIM = H.SCRATCH / "sim_smoke_13"


def run_paths(tag, d, csv, want_floor=False):
    rv = H.closure(f"{tag}_verify", ["verify", d])
    vj = H.verify_json(rv)
    out = H.SCRATCH / f"{tag}_re.json"
    if out.exists():
        out.unlink()
    rr = H.closure(f"{tag}_reanalyze", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
    fs = floor_sum(out) if rr["exit"] == 0 else None
    res = {"verify": rv["exit"], "raw_digest_ok": vj.get("raw_digest_ok"), "bif_ok": vj.get("busy_idle_floor_ok"),
           "reanalyze": rr["exit"], "floor_sum": fs}
    print(f"{tag:26s} {json.dumps(res)}")
    print(f"    verify.raw_digest: {(vj.get('raw_digest') or H.tail(rv))[:150]}")
    if rr['exit'] != 0:
        print(f"    reanalyze refusal: {H.tail(rr)[:150]}")
    for cmd, r in (("verify", rv), ("reanalyze", rr)):
        H.record(f"struct {tag} {cmd}", f"closure {cmd}", "accepted" if r["exit"] == 0 else "refused", r["exit"],
                 f"{tag}; raw_digest_ok={vj.get('raw_digest_ok')} bif_ok={vj.get('busy_idle_floor_ok')} "
                 f"floor_sum={fs}; tail={H.tail(r)[:180]}", failed=H.traceback_in(r))
    return res


def main():
    csv = meter_csv(RUN8, H.SCRATCH / "meter_run8.csv")

    # #5c re-sign legacy with my key (head unchanged, only signature.json rewritten)
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_resign_legacy_newkey")
    H.resign(d, SEED)
    run_paths("resign_legacy_newkey", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #5a run8 prereg/chain + run7 raw bytes
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_splice_r8prereg_r7raw")
    shutil.copyfile(RUN7 / "raw.npz", d / "raw.npz")
    run_paths("splice_r8prereg_r7raw", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #5b run8 prereg/chain + fresh sim raw bytes
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_splice_legacy_freshraw")
    shutil.copyfile(SIM / "raw.npz", d / "raw.npz")
    run_paths("splice_legacy_freshraw", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #3 savez_compressed repack, arrays identical
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_repack_compressed")
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    np.savez_compressed(d / "raw.npz", **z)
    run_paths("repack_compressed", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #3 trailing bytes appended
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_trailing_bytes")
    with open(d / "raw.npz", "ab") as f:
        f.write(b"\x00" * 64)
    run_paths("trailing_bytes", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #3 pickled npz (object array)
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_pickled_npz")
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    z["ref_B"] = np.array([{"x": 1}, z["ref_B"]], dtype=object)
    np.savez(d / "raw.npz", **z)
    run_paths("pickled_npz", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #3 duplicate zip member 'ref_B.npy'
    import zipfile
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_dup_zip_member")
    raw = (d / "raw.npz").read_bytes()
    with zipfile.ZipFile(d / "raw.npz") as zf:
        first = zf.read("ref_B.npy")
    with zipfile.ZipFile(d / "raw.npz", "a") as zf:
        zf.writestr("ref_B.npy", first[:-8] + b"\xff" * 8)   # 2nd entry, slightly different payload
    run_paths("dup_zip_member", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #8 delete results.json
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_del_results")
    (d / "results.json").unlink()
    run_paths("del_results", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #8 truncate chain (drop results entry)
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_truncate_chain")
    ch = H.read_chain(d)
    (d / "chain.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in ch[:-1]), encoding="utf-8")
    run_paths("truncate_chain", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # #8 extra chain record appended after the signed head (signature covers old head)
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_extra_chain_record")
    ch = H.read_chain(d)
    extra = {"i": len(ch), "prev": ch[-1]["hash"], "ts": ch[-1]["ts"] + 1.0,
             "record": {"phase": "note", "injected": True}}
    extra["hash"] = H.sha(H.canon({k: extra[k] for k in ("i", "prev", "record", "ts")}))
    with open(d / "chain.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(extra, sort_keys=True) + "\n")
    run_paths("extra_chain_record", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # strip whole-file sha from a FRESH trial, re-sign (my key), poison an uncovered array
    d = H.copy_bundle(SIM, H.SCRATCH / "struct_strip_wholesha_fresh")
    for f in ("results_dcbus.json", "signing_key.bin"):
        if (d / f).exists():
            (d / f).unlink()
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    z["ref_hid"] = z["ref_hid"] + 5.0          # poison an uncovered array
    np.savez(d / "raw.npz", **z)
    ch = H.read_chain(d)
    for e in ch:
        if e["record"].get("phase") == "results":
            e["record"].pop("raw_npz_sha256", None)     # remove the whole-file binding
    H.write_chain(d, ch)
    H.resign(d, SEED)
    run_paths("strip_wholesha_fresh", d, csv)
    # also keep a copy with whole-file sha left in but pointing at poisoned file (my key) for contrast
    shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
