"""RB14 -- target 4, awic_weight_auth.sv: the fail-closed branch for an illegal state encoding ("e.g. fault injection: fail
closed") is dead code to the proof, so sending it to READY instead of WIPE still passes `sby -f formal/awic_weight_auth.sby prove`.

Black-box: the change was chosen from the design and its comment, and passed before the properties were read. White-box reason:
`assert (state_q <= WA_LOCKED)` is proved from reset, so encoding 3'd7 never occurs in the model and nothing about it is checked.
On silicon one flipped state bit turns COMPARE (3'd3) after a mismatch into 3'd7, and the changed design then reports
weights_ok with an image whose digest did not match.
Security property checked independently, from a glitched start (state_q = 3'd7, digest_match_q = 0, reset held off), depth 4:
READY is entered only from COMPARE with a matching digest (the target's own sentence, without the reset-only model).
Secure behaviour asserted: the target proof must fail for this design.
Run INSIDE WSL: python3 /mnt/c/.../RB14_t4_illegal_state_branch_to_ready_passes.py   (seconds)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t4_lib import mutation_case  # noqa: E402

CHECK = """  initial assume (state_q == 3'd7);
  initial assume (!digest_match_q);
  always_comb assume (rst_n);
  logic rt_pv = 1'b0;
  always_ff @(posedge clk) rt_pv <= 1'b1;
  always_ff @(posedge clk)
    if (rt_pv && (state_q == WA_READY) && ($past(state_q) != WA_READY))
      assert (($past(state_q) == WA_COMPARE) && $past(digest_match_q));"""

code = mutation_case("rb14", [("state_q    <= WA_WIPE;  // illegal encoding", "state_q    <= WA_READY;  // illegal encoding")],
                     CHECK, "", 4)
if code == 1:
    print("FAIL: sby prove passes on a design whose fail-closed branch leads to READY")
sys.exit(code)
