/-
The executable's whole decision as a pure function, and the transfer of the soundness bound.

`cvf-lookup verify` (lean/Main.lean) parses the request, the claimed output and the proof, draws
three challenges from the OS random source, and accepts iff `decision` is true. The framing checks
(commitment, declared sizes, canonical order of rows) can only reject, so `decision_sound` has the
bound of `hswish_lookup_sound`. What is not proved: that the parser reads the files as intended
(the theorem holds for every parsed proof, so parsing cannot raise acceptance), and that the OS
random source is uniform.

`decision` itself also rejects any entry of multiplicity 0 (`multsPos`, computed from the proof;
red-team finding T1a-MALLEABILITY, regression R01). This too can only reject. `decision_mults_pos`:
no accepted proof has such an entry. `decision_canonical_unique`: two accepted proofs with strictly
increasing rows that name the same table values the same number of times are equal.
`decision_sound_perm`: a proof whose expansion is not a permutation of the packed claim is accepted
on at most a 2^-128 fraction of challenge triples, even for a true claim; so `decision_unique_whp`:
for a fixed claim, at most one proof with strictly increasing rows is accepted above 2^-128.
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
  fr.commitmentOK && fr.sizeOK && fr.orderOK && multsPos prf && verifyHS xs ys prf αs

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

/-- **Canonical multiplicities.** Whatever the framing, the claim and the challenges, every entry
of a proof that `decision` accepts has multiplicity at least 1. -/
theorem decision_mults_pos (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (h : decision fr xs ys prf αs = true) : ∀ e ∈ prf, 1 ≤ e.2 := by
  simp only [decision, Bool.and_eq_true] at h
  intro e he
  simpa using List.all_eq_true.mp h.1.2 e he

/-- So a proof with an entry `(j, 0)` is always rejected: the zero-multiplicity padding of red-team
finding T1a-MALLEABILITY (regression R01). -/
theorem decision_rejects_zero_mult (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (j : Nat) (hj : (j, 0) ∈ prf) : decision fr xs ys prf αs = false := by
  cases h : decision fr xs ys prf αs with
  | false => rfl
  | true => exact absurd (decision_mults_pos fr xs ys prf αs h (j, 0) hj) (by simp)

/-- With at least one challenge, every row index of an accepted proof is a row of the table. -/
theorem decision_indicesOK (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (hαs : αs ≠ []) (h : decision fr xs ys prf αs = true) :
    indicesOK CODES prf = true := by
  simp only [decision, verifyHS, verifyRep, Bool.and_eq_true, List.all_eq_true] at h
  obtain ⟨α, hα⟩ := List.exists_mem_of_ne_nil αs hαs
  have hv := h.2.2 α hα
  simp only [verifyAt, Bool.and_eq_true] at hv
  exact hv.1.1

/-- **Uniqueness of the accepted proof.** Two proofs that `decision` accepts (each at a nonempty
list of challenges; any framings and claims) whose rows are strictly increasing (the framing's
order check) and whose expansions name the same table values the same number of times are the
same list of entries. -/
theorem decision_canonical_unique (fr fr' : Framing) (xs ys xs' ys' : List Nat)
    (p q : LookupProof) (αs βs : List (Fin GP)) (hαs : αs ≠ []) (hβs : βs ≠ [])
    (hp : decision fr xs ys p αs = true) (hq : decision fr' xs' ys' q βs = true)
    (hpo : p.Pairwise (fun a b => a.1 < b.1)) (hqo : q.Pairwise (fun a b => a.1 < b.1))
    (hc : ∀ t, (expand hsTable p).count t = (expand hsTable q).count t) : p = q := by
  have hpm : multsPos p = true := by
    simp only [decision, Bool.and_eq_true] at hp
    exact hp.1.2
  have hqm : multsPos q = true := by
    simp only [decision, Bool.and_eq_true] at hq
    exact hq.1.2
  exact canonical_unique hsTable CODES hsTable_inj p q
    (decision_indicesOK fr xs ys p αs hαs hp) (decision_indicesOK fr' xs' ys' q βs hβs hq)
    hpo hqo hpm hqm hc

/-- **Soundness for the multiset.** If the proof's expansion is not a permutation of the packed
claim, then whatever the framing, at most a 2^-128 fraction of the p^3 challenge triples is
accepted. Unlike `decision_sound` this needs no wrong output: for a true claim, every proof that
does not name exactly the claim's pairs is caught. -/
theorem decision_sound_perm (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (hperm : ¬ (expand hsTable prf).Perm (List.zipWith pack xs ys)) :
    ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3 := by
  have h := hswish_lookup_sound_perm xs ys prf hperm
  have hle : ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length ≤
      ((tuples (List.finRange GP) 3).filter (verifyHS xs ys prf)).length :=
    length_filter_le_of_imp _ _ _ (fun αs hα => by
      simp only [decision, Bool.and_eq_true] at hα
      exact hα.2)
  exact Nat.le_trans (Nat.mul_le_mul_right _ hle) h

/-- A proof accepted on more than a 2^-128 fraction of the challenge triples is accepted at some
list of three challenges. -/
theorem decision_accepts_some (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (h : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length * 2 ^ 128) :
    ∃ αs : List (Fin GP), αs.length = 3 ∧ decision fr xs ys prf αs = true := by
  have hpos : 0 < ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length := by
    apply Nat.pos_of_ne_zero
    intro h0
    rw [h0, Nat.zero_mul] at h
    exact Nat.not_lt_zero _ h
  obtain ⟨αs, hαs⟩ := List.exists_mem_of_length_pos hpos
  have hmem := List.mem_filter.mp hαs
  exact ⟨αs, length_of_mem_tuples _ 3 αs hmem.1, hmem.2⟩

/-- **One proof per claim, except with probability 2^-128.** For a fixed claim `(xs, ys)`, two
proofs with strictly increasing rows that `decision` accepts (under any framings) each on more
than a 2^-128 fraction of the p^3 challenge triples are equal. -/
theorem decision_unique_whp (fr fr' : Framing) (xs ys : List Nat) (p q : LookupProof)
    (hpo : p.Pairwise (fun a b => a.1 < b.1)) (hqo : q.Pairwise (fun a b => a.1 < b.1))
    (hp : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decision fr xs ys p)).length * 2 ^ 128)
    (hq : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decision fr' xs ys q)).length * 2 ^ 128) :
    p = q := by
  have hpp : (expand hsTable p).Perm (List.zipWith pack xs ys) := Classical.byContradiction
    (fun h => absurd (decision_sound_perm fr xs ys p h) (Nat.not_le.mpr hp))
  have hqp : (expand hsTable q).Perm (List.zipWith pack xs ys) := Classical.byContradiction
    (fun h => absurd (decision_sound_perm fr' xs ys q h) (Nat.not_le.mpr hq))
  obtain ⟨αs, hαs, hpa⟩ := decision_accepts_some fr xs ys p hp
  obtain ⟨βs, hβs, hqa⟩ := decision_accepts_some fr' xs ys q hq
  exact decision_canonical_unique fr fr' xs ys xs ys p q αs βs
    (List.length_pos_iff.mp (by omega)) (List.length_pos_iff.mp (by omega)) hpa hqa hpo hqo
    (hpp.trans hqp.symm).count_eq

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