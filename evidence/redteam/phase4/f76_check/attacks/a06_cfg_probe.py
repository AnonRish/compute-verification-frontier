"""Cheap probe (no full raw load): for each unpacked legacy run + each sim, print analysis, whether cfg carries
busy_idle_floor, whether the chain signs a whole-file raw_npz_sha256 (new-trial binding), and which raw arrays the
per-array digests enumerate.  Finds any legacy run where the per-array digests are the SOLE raw binding (carries a
floor, so no whole-file legacy-exemption binding, and legacy => no signed raw_npz_sha256).

    python -I a06_cfg_probe.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402


def trials():
    t = {}
    for n in ("run3", "run4", "run5", "run6", "run7", "run8"):
        t[n] = next((H.SCRATCH / "legacy" / n).rglob("prereg.json")).parent
    t["sim_smoke_13"] = H.SCRATCH / "sim_smoke_13"
    t["sim_medium_21"] = H.SCRATCH / "sim_medium_21"
    return t


def main():
    for n, d in trials().items():
        pre = json.loads((d / "prereg.json").read_text(encoding="utf-8"))
        cfg = pre.get("cfg", {})
        chain = [json.loads(x) for x in (d / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        has_whole = any("raw_npz_sha256" in e["record"] for e in chain)
        covered = set()
        for e in chain:
            for side in ("ref_digest", "audit_digest"):
                covered |= set((e["record"].get(side) or {}).keys())
        print(f"{n:14s} analysis={cfg.get('analysis')!s:7s} busy_idle_floor_in_cfg={'busy_idle_floor' in cfg!s:5s} "
              f"value={cfg.get('busy_idle_floor')!r:6} whole_file_sha_signed={has_whole!s:5s} "
              f"per_array_digests={sorted(covered)}")
        H.record(f"f76 cfg probe {n}", "prereg/chain read", "OK", 0,
                 f"analysis={cfg.get('analysis')} bif_in_cfg={'busy_idle_floor' in cfg} "
                 f"bif={cfg.get('busy_idle_floor')!r} whole_file_sha_signed={has_whole} digests={sorted(covered)}")


if __name__ == "__main__":
    main()
