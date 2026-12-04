"""Target 4 [SIMULATED_ONLY]: how much covert compute passes `closure.residual.audit` at its
preregistered alpha, via (i) operand-zero / low e_floor, (ii) power-cap saturation, (iii) dilution
across blocks (window/thermal-lag averaging). NO GPU exists here; every number is a CPU simulation
of the repo's own analysis code (packages/pilot/src/closure/residual.py), imported read-only.

Model (stated and justified from public H100/H200 SXM specs and docs/PREREGISTRATION.md):
  - Window dt = 1 s; block L windows; p_max = 700 W (PREREGISTRATION section 1, H100/H200 SXM).
  - Block capacity energy = p_max * L J.
  - Verified work per window: a GEMM FLOP count w drawn over the prereg load levels {0,.1,...,1.0}.
  - Honest energy per window = idle_w + e_dyn * w + noise, noise ~ N(0, (cv * mean_block_energy)...),
    with e_dyn the dynamic J/FLOP (idle subtracted). cv (block-energy coefficient of variation) is
    swept because H100 closure noise is unmeasured here (PREREGISTRATION v0.6/v0.8).
  - Hidden work adds covert_flops * e_covert joules to a block's observed energy (assumption A1,
    additive). e_covert < e_dyn when the attacker runs cheaper operands / lower precision for the
    covert work (operand slack s_operand; the prereg's cited matched-energy attack).
  - Power-cap saturation: observed block energy is min(honest+covert, p_max*L); at the cap extra
    covert joules are invisible to this (energy-only) auditor.

We calibrate with residual.fit on honest reference blocks, then use residual.audit /
detection_power / min_detectable on audit blocks. Reported: detection vs hidden fraction, the
covert energy that evades at alpha (detection <= target), covert FLOPs and H100-hours/week.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(REPO / "packages" / "pilot" / "src"))
from closure import residual  # noqa: E402

# public H100 SXM figures (dense), used only to convert joules <-> FLOPs
H100 = {
    "p_max_w": 700.0,
    "idle_w": 100.0,
    "bf16_dense_flops_per_s": 989e12,   # ~989 TFLOP/s dense BF16
    "int8_dense_ops_per_s": 1979e12,    # ~1979 TOPS dense INT8
}
# dynamic J per FLOP at the cap for each operand regime (idle excluded):
#   e_dyn_bf16  = (p_max-idle)/bf16_flops; zero-skip multiplies useful FLOPs per joule.
E_DYN_BF16 = (H100["p_max_w"] - H100["idle_w"]) / H100["bf16_dense_flops_per_s"]
E_INT8 = (H100["p_max_w"] - H100["idle_w"]) / H100["int8_dense_ops_per_s"]


def make_blocks(rng, n_blocks, L, e_dyn, idle_w, cv, levels):
    """Honest (verified-only) windows: verified features X = [flops, duration_s] and energy y, one
    row per window. duration is a *verified* quantity (wall seconds), so the model can fit idle
    power as its coefficient; both features are things the verifier knows, per PREREGISTRATION."""
    B = n_blocks
    lev = rng.choice(levels, size=B)                       # one requested load level per block
    flops = np.empty(B * L)
    y = np.empty(B * L)
    full_flops_per_window = H100["bf16_dense_flops_per_s"] * 1.0   # 1 s window at full load
    mean_window_e = idle_w + e_dyn * full_flops_per_window * 0.5   # ~400 J, a typical window
    sd = cv * mean_window_e
    for b in range(B):
        wl = max(lev[b], 0.0)
        wi = np.clip(rng.normal(wl, 0.02, L), 0, 1) * full_flops_per_window
        ei = idle_w + e_dyn * wi + rng.normal(0, sd, L)
        flops[b * L:(b + 1) * L] = wi
        y[b * L:(b + 1) * L] = ei
    X = np.column_stack([flops, np.ones(B * L)])           # [flops, duration_s=1]
    return X, y, lev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--L", type=int, default=120)
    ap.add_argument("--ref-blocks", type=int, default=360)
    ap.add_argument("--audit-blocks", type=int, default=720)
    ap.add_argument("--alpha", type=float, default=0.01)
    ap.add_argument("--seed", type=int, default=12345)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    p_cap_block = H100["p_max_w"] * a.L
    levels = np.array([0, .1, .2, .3, .5, .7, .9, 1.0])

    results = {"tag": "[SIMULATED_ONLY] CPU simulation of closure.residual on synthetic H100-spec traces; no GPU",
               "model": {"L": a.L, "alpha": a.alpha, "p_max_w": H100["p_max_w"], "idle_w": H100["idle_w"],
                         "block_capacity_energy_j": p_cap_block,
                         "e_dyn_bf16_j_per_flop": E_DYN_BF16, "e_int8_j_per_op": E_INT8,
                         "ref_blocks": a.ref_blocks, "audit_blocks": a.audit_blocks},
               "cases": []}

    # sweep the (unmeasured) block-energy coefficient of variation
    for cv in (0.002, 0.005, 0.01, 0.02, 0.05):
        Xr, yr, _ = make_blocks(rng, a.ref_blocks, a.L, E_DYN_BF16, H100["idle_w"], cv, levels)
        try:
            cal = residual.fit(Xr, yr, a.L, n_regimes=1, folds=5, seed=a.seed,
                               channel="energy_j", names=["flops", "dur_s"], unit="J", min_cal_per_regime=30)
        except ValueError as e:
            results["cases"].append({"cv": cv, "error": str(e)})
            continue
        t, qlow, method = residual.threshold(cal, 0, a.alpha)
        # the per-block covert ENERGY that evades: largest hidden joules with detection <= 50% and <= alpha
        hid = np.linspace(0, 6 * cal.sd[0] + 1, 400)
        dp = residual.detection_power(cal, 0, hid, a.alpha)
        def covert_at(level):
            idx = np.where(dp <= level)[0]
            return float(hid[idx[-1]]) if len(idx) else 0.0
        evade_alpha = covert_at(a.alpha)     # detection no better than the false-alarm rate
        evade_50 = covert_at(0.5)
        mdet = residual.min_detectable(cal, 0, a.alpha, beta=0.05)   # detected w.p. >= 95%

        # convert evade energy -> covert FLOPs for two operand regimes, and H100-hours/week
        def to_flops_and_week(joules, e_per_flop, ops_per_s):
            flops = joules / e_per_flop
            # over a week of back-to-back blocks, how many blocks and total covert FLOPs
            blocks_per_week = 7 * 24 * 3600 / (a.L * 1.0)
            covert_flops_week = flops * blocks_per_week
            covert_gpu_s_week = covert_flops_week / ops_per_s     # full-rate GPU-seconds of covert work
            return {"covert_flops_per_block": flops,
                    "hidden_fraction_of_capacity": joules / p_cap_block,
                    "covert_flops_per_week": covert_flops_week,
                    "covert_h100_hours_per_week": covert_gpu_s_week / 3600.0}

        case = {
            "cv": cv, "threshold_method": method,
            "null_sd_j": cal.sd[0], "threshold_excess_j": float(t - cal.mu[0]),
            "n_eff": float(cal.n_eff[0]), "rho": cal.rho,
            "evade_energy_j_detect<=alpha": evade_alpha,
            "evade_energy_j_detect<=50pct": evade_50,
            "min_detectable_energy_j (95pct)": mdet,
            # the operand-slack multiplier: zero-skip / int8 covert work vs bf16 calibration floor
            "covert_bf16_floor @ detect<=50pct": to_flops_and_week(evade_50, E_DYN_BF16, H100["bf16_dense_flops_per_s"]),
            "covert_int8_floor @ detect<=50pct": to_flops_and_week(evade_50, E_INT8, H100["int8_dense_ops_per_s"]),
        }
        results["cases"].append(case)

    # ---- power-cap saturation: the energy-only auditor goes blind at the cap ----
    cv = 0.01
    Xr, yr, _ = make_blocks(rng, a.ref_blocks, a.L, E_DYN_BF16, H100["idle_w"], cv, levels)
    cal = residual.fit(Xr, yr, a.L, n_regimes=1, folds=5, seed=a.seed, min_cal_per_regime=30)
    # audit blocks at full verified load (observed pinned at the cap), with growing covert work
    nb = 400
    full = H100["bf16_dense_flops_per_s"]
    flops_a = np.clip(rng.normal(1.0, 0.02, nb * a.L), 0, 1) * full
    Xa = np.column_stack([flops_a, np.ones(nb * a.L)])
    sat_rows = []
    for covert_frac in (0.0, 0.1, 0.25, 0.5, 1.0, 2.0):
        covert_j_per_window = covert_frac * (H100["p_max_w"] - H100["idle_w"])
        honest_e = (H100["idle_w"] + E_DYN_BF16 * flops_a + rng.normal(0, cv * (H100["idle_w"] + E_DYN_BF16 * full * 0.5), nb * a.L))
        observed = np.minimum(honest_e + covert_j_per_window, H100["p_max_w"])   # power cap
        res = residual.audit(cal, Xa, observed, alpha=a.alpha)
        sat_rows.append({"covert_frac_of_headroom": covert_frac,
                         "covert_flops_per_block": covert_j_per_window * a.L / E_DYN_BF16,
                         "mean_block_residual_j": float(res.S.mean()),
                         "flagged_fraction": float(res.flagged.mean()),
                         "mean_hidden_ub_j": float(res.hidden_ub.mean())})
    results["power_cap_saturation"] = {
        "note": "verified load pinned at the cap; observed energy clamped at p_max. Beyond the point "
                "where honest+covert reaches the cap, extra covert FLOPs leave the block residual and "
                "the flagged fraction unchanged: this energy-only auditor cannot see them. The time / "
                "floor-time channel that PREREGISTRATION H1.4 relies on near the cap is NOT in residual.py.",
        "rows": sat_rows}

    Path(a.out).write_text(json.dumps(results, indent=1, default=float))
    # compact console view
    for c in results["cases"]:
        if "error" in c:
            print(f"cv={c['cv']}: {c['error']}")
            continue
        print(f"cv={c['cv']:.3f} sd={c['null_sd_j']:.1f}J thr_excess={c['threshold_excess_j']:.1f}J "
              f"evade(detect<=50%)={c['evade_energy_j_detect<=50pct']:.1f}J "
              f"hidden_frac={c['covert_bf16_floor @ detect<=50pct']['hidden_fraction_of_capacity']*100:.3f}% "
              f"int8_h100h/wk={c['covert_int8_floor @ detect<=50pct']['covert_h100_hours_per_week']:.1f}")
    print("power-cap saturation:")
    for r in results["power_cap_saturation"]["rows"]:
        print(f"  covert={r['covert_frac_of_headroom']:.2f}x headroom -> flagged={r['flagged_fraction']*100:.1f}% "
              f"meanS={r['mean_block_residual_j']:.1f}J")


if __name__ == "__main__":
    main()
