/-
The executable's whole decision as a pure function, and the transfer of the soundness bound.

`cvf-lookup verify` (lean/Main.lean) parses the request, the claimed output and the proof, draws
three challenges from the OS random source, and accepts iff `decision` is true. The framing checks
(commitment, declared sizes, canonical order of rows) can only reject, so `decision_sound` has the
bound of `hswish_lookup_sound`. What is not proved: that the parser reads the files as intended
(the theorem holds for every parsed proof, so parsing cannot raise acceptance), and that the OS
random source is uniform.
-/
import ZkResearch.HSwish
import ZkResearch.CpTie
import ZkResearch.Ext3

namespace ZkResearch

/-- Framing checks the executable makes besides the lookup; not needed for soundness. -/
structure Framing where
  commitmentOK : Bool
  sizeOK : Bool
  orderOK : Bool

/-- The executable's decision at challenges `αs`. -/
def decision (fr : Framing) (xs ys : List Nat) (prf : LookupProof) (αs : List (Fin GP)) : Bool :=
  fr.commitmentOK && fr.sizeOK && fr.orderOK && verifyHS xs ys prf αs

/-- **Headline.** If any claimed output code is not hard-SiLU of its request code, then whatever
the proof and the framing, at most a 2^-128 fraction of the p^3 challenge triples is accepted. -/
theorem decision_sound (fr : Framing) (xs ys : List Nat) (prf : LookupProof) (i : Nat)
    (hi : i < xs.length) (hiy : i < ys.length) (hwrong : ys[i] ≠ hswish xs[i]) :
    ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3 := by
  have h := hswish_lookup_sound xs ys prf i hi hiy hwrong
  have hle : ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length ≤
      ((tuples (List.finRange GP) 3).filter (verifyHS xs ys prf)).length :=
    length_filter_le_of_imp _ _ _ (fun αs hα => by
      simp only [decision, Bool.and_eq_true] at hα
      exact hα.2)
  exact Nat.le_trans (Nat.mul_le_mul_right _ hle) h

/-- The challenge space really has p^3 elements (so the count above is a probability). -/
theorem challenge_space_card : (tuples (List.finRange GP) 3).length = GP ^ 3 :=
  card_tuples_GF 3

/-- The tie model (`CpTie`) over cp_verify's challenge field E = F_p[x]/(x^3 - 2): if a key is no
table row and no padding key, then with at most 2^63 places, at most a 2^-128 fraction of the
p^3 challenges in E passes bits, count and tie. A statement about the Lean model of the check
equations, not about the C++ code. -/
theorem cpTie_sound_E3 (T : Nat → E3) (nr J : Nat) (B : Nat → Nat → E3) (keys pads : List E3)
    (hbad : ∃ k ∈ keys, (∀ r, r < nr → T r ≠ k) ∧ (∀ p ∈ pads, p ≠ k))
    (hplaces : keys.length + pads.length ≤ 2 ^ 63) :
    (E3.all.filter (cpTieAccept T nr J B keys pads)).length * 2 ^ 128 ≤ GP ^ 3 := by
  have h : (E3.all.filter (cpTieAccept T nr J B keys pads)).length ≤ keys.length + pads.length :=
    cpTie_count_le T nr J B keys pads hbad
  have h2 : 2 ^ 63 * 2 ^ 128 ≤ GP ^ 3 := by decide +kernel
  exact Nat.le_trans (Nat.mul_le_mul_right _ (Nat.le_trans h hplaces)) h2

/-- |E| = p^3, the denominator of the bound above. -/
theorem E3_card : E3.all.length = GP ^ 3 := E3.length_all

end ZkResearch