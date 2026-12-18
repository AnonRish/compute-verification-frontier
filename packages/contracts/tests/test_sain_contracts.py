"""SAIN Plan receipts (cvf_contracts.sain), the census and tit-for-tat escrow (cvf_contracts.census), and the
moratorium-versus-regulation comparison (cvf_contracts.regime).

    python -m pytest -q packages/contracts/tests/test_sain_contracts.py

Every count and receipt here is invented for the test. The tests check the rules the modules state; no number is a
claim about any real chip population. The JSON Schema in schemas/sain/ is checked to accept and refuse the same
receipts as the code. The one measured input is read from this repository's evidence: the Kimpson monitor's
0 of 170 windows flagged for training hidden beside serving [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636].
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from cvf_contracts import census as C  # noqa: E402
from cvf_contracts import regime as G  # noqa: E402
from cvf_contracts import sain as S  # noqa: E402

REPO = Path(__file__).resolve().parents[3]

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "sain" / "sain_receipt.schema.json")
                    .read_text(encoding="utf-8"))


def mech(kind: str) -> dict:
    return {"id": kind.replace("_", "-"), "kind": kind, "defends_against": S.MECHANISMS[kind]}


def receipt(step: str, kinds: list, chips=1000, prev=None, utc="2027-01-01T00:00:00Z", evidence=None) -> dict:
    return {"schema": S.SCHEMA, "step": step, "population": {"id": "pop-a", "chips": chips},
            "mechanisms": [mech(k) for k in kinds],
            "evidence": evidence or [{"tag": "[SIMULATED_ONLY]", "ref": "benchmarks/verification_arena/capacity.py"}],
            "prev_receipt_sha256": prev, "issued_utc": utc}


def chain(*specs) -> list:
    out = []
    for i, (step, kinds, *rest) in enumerate(specs):
        ev = rest[0] if rest else None
        out.append(receipt(step, kinds, prev=S.receipt_sha256(out[-1]) if out else None,
                           utc=f"2027-0{i + 1}-01T00:00:00Z", chips=1000 - 100 * i, evidence=ev))
    return out


WHITELIST = [{"tag": "[SIMULATED_ONLY]", "ref": "whitelist:packages/pilot/external/weight-diode"}]


def test_a_full_sequence_with_the_optional_step_3_is_accepted():
    c = chain(("S1_exhaustive_attestation", ["exhaustive_attestation"]),
              ("S2_on_chip_mechanism", ["on_chip_mechanism", "tamper_responsive_enclosure"]),
              ("S3_inference_only", ["inference_only_silicon"], WHITELIST),
              ("S4_transitioned", ["international_custody", "inspection"]))
    assert S.check_chain(c) == []


def test_step_3_is_optional_and_step_2_is_not():
    assert S.check_chain(chain(("S1_unplug", ["national_technical_means"]),
                               ("S2_decommissioned", ["decommissioning_custody"]),
                               ("S4_destroyed", ["destruction"]))) == []
    probs = S.check_chain(chain(("S1_unplug", ["national_technical_means"]), ("S4_destroyed", ["destruction"])))
    assert any("skips a stage" in x for x in probs)


@pytest.mark.parametrize("edit, why", [
    (lambda c: c.reverse(), "a chain starts at Step 1"),
    (lambda c: c[1].update(prev_receipt_sha256="0" * 64), "does not match"),
    (lambda c: c[1]["population"].update(chips=5000), "chips rise"),
    (lambda c: c[1]["population"].update(id="pop-b"), "population changes"),
    (lambda c: c[1].update(issued_utc="2026-01-01T00:00:00Z"), "issued before"),
])
def test_a_broken_chain_is_refused(edit, why):
    c = chain(("S1_unplug", ["national_technical_means"]), ("S2_whole_lab_inspection", ["inspection"]))
    edit(c)
    assert any(why in x for x in S.check_chain(c)), S.check_chain(c)


def test_a_receipt_cannot_relabel_a_covert_mechanism_as_overt():
    r = receipt("S2_on_chip_mechanism", ["on_chip_mechanism"])
    r["mechanisms"][0]["defends_against"] = "overt"
    assert any("cannot relabel" in x for x in S.check_receipt(r))


@pytest.mark.parametrize("step, kinds, why", [
    ("S1_exhaustive_attestation", ["telemetry"], "needs one of ['exhaustive_attestation']"),
    ("S3_inference_only", ["on_chip_mechanism"], "needs one of ['inference_only_silicon']"),
    ("S4_transitioned", ["international_custody"], "needs one of ['inspection'"),
    ("S9_unknown", ["inspection"], "is not one of"),
])
def test_a_step_without_its_mechanism_is_refused(step, kinds, why):
    assert any(why in x for x in S.check_receipt(receipt(step, kinds))), S.check_receipt(receipt(step, kinds))


def test_inference_only_needs_the_whitelist_manifest():
    assert any("white-listed model manifest" in x
               for x in S.check_receipt(receipt("S3_inference_only", ["inference_only_silicon"])))
    assert S.check_receipt(receipt("S3_inference_only", ["inference_only_silicon"], evidence=WHITELIST)) == []


def test_covert_and_overt_are_reported_apart_and_physical_evidence_is_not_counted_as_verified():
    r = receipt("S2_on_chip_mechanism", ["on_chip_mechanism", "tamper_responsive_enclosure"],
                evidence=[{"tag": "[SBY_PROVED]", "ref": "packages/silicon/formal"},
                          {"tag": "[PHYSICAL]", "ref": "enclosure drawing"},
                          {"tag": "[GPU_REQUIRED_UNRUN]", "ref": "run_h200_redteam.sh"}])
    d = S.defection_report(r)
    assert d["covert"] == ["on_chip_mechanism"] and d["overt"] == ["tamper_responsive_enclosure"]
    assert d["barrier_to_overt_defection"]
    assert (d["evidence_measured_or_proved"], d["evidence_simulated"], d["evidence_outside_software"],
            d["evidence_not_run"]) == (1, 0, 1, 1)
    sw = S.defection_report(receipt("S1_exhaustive_attestation", ["exhaustive_attestation", "telemetry"]))
    assert not sw["barrier_to_overt_defection"] and sw["overt"] == []        # monitoring alone (p. 6)
    assert (sw["evidence_measured_or_proved"], sw["evidence_simulated"]) == (0, 1)   # simulated is not measured


def test_issue_times_are_compared_as_times_and_impossible_ones_are_refused():
    c = chain(("S1_unplug", ["national_technical_means"]), ("S2_whole_lab_inspection", ["inspection"]))
    c[0]["issued_utc"], c[1]["issued_utc"] = "2027-01-01T00:00:00Z", "2027-01-01T00:00:00.5Z"
    c[1]["prev_receipt_sha256"] = S.receipt_sha256(c[0])
    assert S.check_chain(c) == []                       # as strings, "...00.5Z" sorts before "...00Z"
    c[1]["issued_utc"] = "2026-12-31T23:59:59.9Z"
    assert any("issued before" in x for x in S.check_chain(c))
    for bad in ("2027-02-30T00:00:00Z", "2027-01-01T24:00:00Z"):  # the schema's pattern alone accepts these
        assert any("not a real time" in x for x in S.check_receipt(receipt("S1_unplug", ["national_technical_means"],
                                                                           utc=bad)))


@pytest.mark.parametrize("bad", [
    {"tag": "[MEASURED_HW]x", "ref": "a"}, {"tag": "MEASURED_HW", "ref": "a"}, {"tag": "[SIMULATED_ONLY]", "ref": ""},
    {"tag": "[INVENTED]", "ref": "a"}])
def test_evidence_needs_a_known_tag_and_a_ref(bad):
    assert S.check_receipt(receipt("S1_unplug", ["national_technical_means"], evidence=[bad]))


def test_the_json_schema_agrees_with_the_code():
    jsonschema = pytest.importorskip("jsonschema")
    v = jsonschema.Draft202012Validator(SCHEMA)
    jsonschema.Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["properties"]["step"]["enum"] == sorted(S.STEPS)
    pairs = {(o["properties"]["kind"]["const"], o["properties"]["defends_against"]["const"])
             for o in SCHEMA["properties"]["mechanisms"]["items"]["oneOf"]}
    assert pairs == set(S.MECHANISMS.items())
    good = receipt("S3_inference_only", ["inference_only_silicon"], evidence=WHITELIST)
    assert S.check_receipt(good) == [] and not list(v.iter_errors(good))
    for edit in (lambda r: r.update(step="S9"), lambda r: r.update(extra=1),
                 lambda r: r["mechanisms"][0].update(defends_against="sideways"),
                 lambda r: r["population"].update(chips=-1), lambda r: r.update(prev_receipt_sha256="AB" * 32),
                 lambda r: r["evidence"][0].update(tag="[INVENTED]")):
        bad = copy.deepcopy(good)
        edit(bad)
        assert S.check_receipt(bad) and list(v.iter_errors(bad)), bad


# ------------------------------------------------------------------------------------------------ census and escrow
def test_the_estimate_is_the_intersection_of_the_sources():
    e = C.estimate({"supplier-sales": C.Interval(900, 1200), "tax-records": C.Interval(1000, 1500),
                    "customs": C.Interval(950, 1100)})
    assert e["estimate"] == C.Interval(1000, 1100) and e["discrepancies"] == []
    assert C.declaration_consistent(1050, e["estimate"]) and not C.declaration_consistent(700, e["estimate"])
    assert C.declaration_consistent(1080 + 5, C.Interval(1000, 1080), tolerance=0.01)


def test_sources_that_cannot_both_hold_are_a_discrepancy_not_a_number():
    e = C.estimate({"supplier-sales": C.Interval(900, 1000), "tax-records": C.Interval(1500, 1600)})
    assert e["estimate"] is None and any("do not overlap" in x for x in e["discrepancies"])
    with pytest.raises(ValueError):
        C.Interval(5, 3)


EST = {"a": C.Interval(1000, 1100), "b": C.Interval(800, 900)}


def test_a_ledger_that_withholds_less_each_round_follows_the_rules():
    rounds = [C.Round({"a": 500, "b": 400}), C.Round({"a": 800, "b": 650}), C.Round({"a": 1100, "b": 900})]
    assert C.check_escrow(EST, rounds, schedule=[600, 300, 0]) == []


def test_withholding_more_than_the_other_was_shown_to_withhold_is_flagged():
    rounds = [C.Round({"a": 900, "b": 500}), C.Round({"a": 1000, "b": 500})]   # b keeps up to 400 back; a only 100
    probs = C.check_escrow(EST, rounds, schedule=[300, 0])
    assert any("W2 b withholds up to 400" in x for x in probs), probs


def test_taking_chips_back_or_withholding_more_is_flagged():
    rounds = [C.Round({"a": 900, "b": 800}), C.Round({"a": 700, "b": 900})]
    probs = C.check_escrow(EST, rounds, schedule=[400, 0])
    assert any("W1 a took back 200" in x for x in probs) and any("W3 a's withheld grows" in x for x in probs)


def test_the_schedule_must_fall_to_zero():
    rounds = [C.Round({"a": 1100, "b": 900})] * 2
    assert any("W4" in x for x in C.check_escrow(EST, rounds, schedule=[0, 10]))



# --------------------------------------------------------------------------------- moratorium versus regulation
def test_regulation_must_verify_everything_a_moratorium_does_and_more():
    assert set(G.REQUIRES["moratorium"]) < set(G.REQUIRES["regulation"])          # p. 2


GRID = [0.0, 1e-3, 0.0175, 0.1, 0.5, 0.9, 1.0]


@pytest.mark.parametrize("rounds", [1, 10, 100])
def test_regulation_never_catches_the_cheapest_violation_more_often(rounds):
    for ps in GRID:
        m = G.cheapest_violation("moratorium", ps, rounds=rounds)
        for po in GRID:
            r = G.cheapest_violation("regulation", ps, po, rounds=rounds)
            assert r["p_caught"] <= m["p_caught"]
            assert (r["p_caught"] < m["p_caught"]) == (po < ps and G.caught_within(po, rounds) < m["p_caught"])
            if po < ps:
                assert r["route"] == "inside a permitted project"


def test_the_measured_bound_on_training_hidden_beside_serving():
    """Kimpson monitor, panel-mixture-concurrent-0p25 (training beside serving at 0.25): 0 of 170 windows flagged.
    The 95 % bound treats the 170 windows of one run as independent, which they are not: read it as "no evidence
    that this route is caught at all", not as a measured rate."""
    mon = json.loads((REPO / "evidence/benchmarks/public_h200/kimpson_monitor.json").read_text(encoding="utf-8"))
    cond = mon["monitor"]["evasion_conditions"]["panel-mixture-concurrent-0p25"]
    flagged = round(cond["flagged"] * cond["windows"])
    assert (cond["windows"], flagged) == (170, 0)
    bound = G.upper_bound_zero_of(cond["windows"])
    assert bound == pytest.approx(0.0175, abs=5e-5)
    # Whatever the secret-project search achieves above the bound, a regulation that permits serving, monitored by
    # this detector, has a cheapest route caught at most `bound` per window.
    for ps in (0.05, 0.5, 0.99):
        r = G.cheapest_violation("regulation", ps, bound)
        assert r["route"] == "inside a permitted project" and r["p_round"] == bound
        assert G.cheapest_violation("moratorium", ps)["p_round"] == ps > bound
    assert G.rounds_needed(bound, 0.95) == 170                     # and at the bound itself, 170 windows for 95 %
    assert G.rounds_needed(0.0, 0.95) == math.inf


@pytest.mark.parametrize("rounds", [1, 10, 100])
def test_inference_only_chips_restore_the_moratorium_catch_rate_under_stated_assumptions(rounds):
    """SAIN Steps 2-3: permitted projects on inference-only chips with white-listed models. The permitted route is
    closed by the chip, not caught by monitoring, so the cheapest violation is the moratorium's, never worse than a
    monitored regulation's; the result names what that takes for granted."""
    assert set(G.REQUIRES["moratorium"]) < set(G.REQUIRES["regulation_inference_only"])
    assert G.REQUIRES["regulation_inference_only"][1] not in G.REQUIRES["regulation"]  # verifies chips, not workloads
    for ps in GRID:
        m = G.cheapest_violation("moratorium", ps, rounds=rounds)
        i = G.cheapest_violation("regulation_inference_only", ps, rounds=rounds)
        assert (i["route"], i["p_caught"]) == (m["route"], m["p_caught"]) == ("secret project", m["p_caught"])
        assert i["assumes"] == list(G.ASSUMES_INFERENCE_ONLY) and m["assumes"] == []
        assert all(i["p_caught"] >= G.cheapest_violation("regulation", ps, po, rounds=rounds)["p_caught"]
                   for po in GRID)


def test_with_the_measured_detector_inference_only_chips_need_far_fewer_rounds():
    """Monitored serving (the Kimpson bound, 0 of 170) needs 170 windows for 95 % against its cheapest route,
    whatever the secret-project search achieves; with inference-only chips the secret-project search alone sets it."""
    bound = G.upper_bound_zero_of(170)
    for ps, n in ((0.5, 5), (0.1, 29), (0.05, 59)):
        assert G.rounds_needed(G.cheapest_violation("regulation", ps, bound)["p_round"], 0.95) == 170
        assert G.rounds_needed(G.cheapest_violation("regulation_inference_only", ps)["p_round"], 0.95) == n
        assert G.rounds_needed(G.cheapest_violation("moratorium", ps)["p_round"], 0.95) == n


def test_rounds_needed_is_the_fewest_rounds_that_reach_the_confidence():
    for pr in (1e-4, 0.0175, 0.1, 0.3, 0.5, 0.9):
        for c in (0.5, 0.9, 0.95, 0.99, 0.999999):
            n = G.rounds_needed(pr, c)
            assert G.caught_within(pr, n) >= c * (1 - 1e-12) and (n == 1 or G.caught_within(pr, n - 1) < c)
    assert (G.rounds_needed(1.0, 0.99), G.rounds_needed(0.3, 0.0), G.rounds_needed(0.3, 1.0)) == (1, 0, math.inf)


@pytest.mark.parametrize("call", [
    lambda: G.routes("moratorium", 0.5, 0.1), lambda: G.routes("regulation", 0.5), lambda: G.routes("treaty", 0.5),
    lambda: G.routes("moratorium", 1.5), lambda: G.routes("regulation", 0.5, -0.1), lambda: G.caught_within(0.5, -1),
    lambda: G.upper_bound_zero_of(0), lambda: G.routes("moratorium", True),
    lambda: G.routes("regulation_inference_only", 0.5, 0.1)])
def test_bad_inputs_are_refused(call):
    with pytest.raises(ValueError):
        call()
