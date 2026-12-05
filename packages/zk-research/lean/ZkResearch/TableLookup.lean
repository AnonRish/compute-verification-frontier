/-
The lookup verifier of `HSwish.lean` / `Verifier.lean` for any code-to-code table
`f : Nat → Nat` with f j < 2^16 on every code (Phase 4, Step 4.1). The hard-SiLU instance
(`hsTable`, `verifyHS`, `decision` and their theorems) is untouched; this file restates the same
argument once with the table as a parameter, so that `cvf-bf16`'s table (`Bf16.siluTable`) gets
the same guarantees: soundness with the explicit 2^-128 bound (`decisionF_sound`), soundness for
the multiset (`decisionF_sound_perm`), canonical multiplicities (`decisionF_mults_pos`),
uniqueness of the accepted proof (`decisionF_canonical_unique`, `decisionF_unique_whp`).
-/
import ZkResearch.Verifier

namespace ZkResearch

/-- Row j of the table of f: the pair (j, f j) packed into F_p. -/
def fTable (f : Nat → Nat) (j : Nat) : Fin GP := pack j (f j)

/-- The claim's guards, then the lookup verifier at the challenges `αs`. -/
def verifyF (f : Nat → Nat) (xs ys : List Nat) (prf : LookupProof) (αs : List (Fin GP)) : Bool :=
  hsGuards xs ys && verifyRep (fTable f) CODES (List.zipWith pack xs ys) prf αs

/-- The decision: the framing checks, canonical multiplicities, then `verifyF`. -/
def decisionF (f : Nat → Nat) (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) : Bool :=
  fr.commitmentOK && fr.sizeOK && fr.orderOK && multsPos prf && verifyF f xs ys prf αs

/-- Strictly increasing row indices (the order check of `cvf-bf16`). -/
def rowsIncreasing : List (Nat × Nat) → Bool
  | a :: b :: rest => decide (a.1 < b.1) && rowsIncreasing (b :: rest)
  | _ => true

theorem rowsIncreasing_pairwise :
    ∀ l : List (Nat × Nat), rowsIncreasing l = true → l.Pairwise (fun a b => a.1 < b.1)
  | [], _ => List.Pairwise.nil
  | [_], _ => List.pairwise_singleton _ _
  | a :: b :: rest, h => by
    simp only [rowsIncreasing, Bool.and_eq_true, decide_eq_true_eq] at h
    have ih := rowsIncreasing_pairwise (b :: rest) h.2
    refine List.pairwise_cons.mpr ⟨fun e he => ?_, ih⟩
    rcases List.mem_cons.mp he with rfl | he'
    · exact h.1
    · exact Nat.lt_trans h.1 ((List.pairwise_cons.mp ih).1 e he')

section
variable {f : Nat → Nat}

/-- A pair whose output code is not the table's value at its input code is not a row. -/
theorem fTable_not_in (hf : ∀ j, j < CODES → f j < CODES) (x y : Nat) (hx : x < CODES)
    (hy : y < CODES) (hwrong : y ≠ f x) : ∀ j, j < CODES → fTable f j ≠ pack x y := by
  intro j hj heq
  have hfj := hf j hj
  have hv := congrArg Fin.val heq
  simp only [fTable] at hv
  rw [pack_val j (f j) hj hfj, pack_val x y hx hy] at hv
  have hjx : j = x ∧ f j = y := by unfold CODES at *; omega
  obtain ⟨rfl, h2⟩ := hjx
  exact hwrong h2.symm

/-- Distinct rows of the table are distinct field elements. -/
theorem fTable_inj (hf : ∀ j, j < CODES → f j < CODES) (i j : Nat) (hi : i < CODES)
    (hj : j < CODES) (h : fTable f i = fTable f j) : i = j := by
  have hv := congrArg Fin.val h
  simp only [fTable] at hv
  rw [pack_val i (f i) hi (hf i hi), pack_val j (f j) hj (hf j hj)] at hv
  unfold CODES at *
  omega

/-- **Soundness of the table lookup.** If some claimed output code differs from the table's
value at its request code, then for every proof at most a 2^-128 fraction of the p^3 challenge
triples is accepted. -/
theorem verifyF_sound (hf : ∀ j, j < CODES → f j < CODES) (xs ys : List Nat) (prf : LookupProof)
    (i : Nat) (hi : i < xs.length) (hiy : i < ys.length) (hwrong : ys[i] ≠ f xs[i]) :
    ((tuples (List.finRange GP) 3).filter (verifyF f xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3 := by
  by_cases hg : hsGuards xs ys = true
  · have hfun : verifyF f xs ys prf = verifyRep (fTable f) CODES (List.zipWith pack xs ys) prf := by
      funext αs; simp only [verifyF, hg, Bool.true_and]
    simp only [hsGuards, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at hg
    obtain ⟨⟨⟨hlen, hn⟩, hxs⟩, hys⟩ := hg
    have hx : xs[i] < CODES := hxs _ (List.getElem_mem hi)
    have hy : ys[i] < CODES := hys _ (List.getElem_mem hiy)
    have hbad : ∃ v ∈ List.zipWith pack xs ys, ∀ j, j < CODES → fTable f j ≠ v := by
      refine ⟨pack xs[i] ys[i], ?_, fTable_not_in hf xs[i] ys[i] hx hy hwrong⟩
      have hiz : i < (List.zipWith pack xs ys).length := by
        rw [List.length_zipWith]; omega
      have := List.getElem_mem hiz
      rw [List.getElem_zipWith] at this
      exact this
    have hcount := lookup_sound_GF (fTable f) CODES (List.zipWith pack xs ys) prf hbad 3
    rw [List.length_zipWith, ← hlen, Nat.min_self] at hcount
    rw [hfun]
    exact Nat.le_trans (Nat.mul_le_mul_right _ hcount) (three_challenges_bound _ hn)
  · have hnil : (tuples (List.finRange GP) 3).filter (verifyF f xs ys prf) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro αs _
      simp [verifyF, hg]
    rw [hnil]
    exact Nat.zero_le _

/-- **Soundness for the multiset.** A proof whose expansion is not a permutation of the packed
claim is accepted on at most a 2^-128 fraction of the challenge triples. -/
theorem verifyF_sound_perm (xs ys : List Nat) (prf : LookupProof)
    (hperm : ¬ (expand (fTable f) prf).Perm (List.zipWith pack xs ys)) :
    ((tuples (List.finRange GP) 3).filter (verifyF f xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3 := by
  by_cases hg : hsGuards xs ys = true
  · have hfun : verifyF f xs ys prf = verifyRep (fTable f) CODES (List.zipWith pack xs ys) prf := by
      funext αs; simp only [verifyF, hg, Bool.true_and]
    simp only [hsGuards, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at hg
    obtain ⟨⟨⟨hlen, hn⟩, _⟩, _⟩ := hg
    have hvlen : (List.zipWith pack xs ys).length = xs.length := by
      rw [List.length_zipWith, ← hlen, Nat.min_self]
    have hsize : (List.zipWith pack xs ys).length + 1 ≤
        (FiniteDomain.elems (R := Fin GP)).length := by
      rw [hvlen, elems_GF, List.length_finRange]
      have hmax : MAXN = 2097152 := by decide
      unfold GP
      omega
    have hcount := verifyRep_count_le_of_not_perm (fTable f) CODES (List.zipWith pack xs ys) prf
      hsize hperm 3
    rw [elems_GF, hvlen] at hcount
    rw [hfun]
    exact Nat.le_trans (Nat.mul_le_mul_right _ hcount) (three_challenges_bound _ hn)
  · have hnil : (tuples (List.finRange GP) 3).filter (verifyF f xs ys prf) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro αs _
      simp [verifyF, hg]
    rw [hnil]
    exact Nat.zero_le _

/-- The decision accepts no more than `verifyF` does. -/
theorem decisionF_count_le (fr : Framing) (xs ys : List Nat) (prf : LookupProof) :
    ((tuples (List.finRange GP) 3).filter (decisionF f fr xs ys prf)).length ≤
      ((tuples (List.finRange GP) 3).filter (verifyF f xs ys prf)).length :=
  length_filter_le_of_imp _ _ _ (fun αs hα => by
    simp only [decisionF, Bool.and_eq_true] at hα
    exact hα.2)

/-- **Headline (any table).** If any claimed output code is not the table's value at its request
code, then whatever the proof and the framing, at most a 2^-128 fraction of the p^3 challenge
triples is accepted. -/
theorem decisionF_sound (hf : ∀ j, j < CODES → f j < CODES) (fr : Framing) (xs ys : List Nat)
    (prf : LookupProof) (i : Nat) (hi : i < xs.length) (hiy : i < ys.length)
    (hwrong : ys[i] ≠ f xs[i]) :
    ((tuples (List.finRange GP) 3).filter (decisionF f fr xs ys prf)).length * 2 ^ 128 ≤
      GP ^ 3 :=
  Nat.le_trans (Nat.mul_le_mul_right _ (decisionF_count_le fr xs ys prf))
    (verifyF_sound hf xs ys prf i hi hiy hwrong)

theorem decisionF_sound_perm (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (hperm : ¬ (expand (fTable f) prf).Perm (List.zipWith pack xs ys)) :
    ((tuples (List.finRange GP) 3).filter (decisionF f fr xs ys prf)).length * 2 ^ 128 ≤
      GP ^ 3 :=
  Nat.le_trans (Nat.mul_le_mul_right _ (decisionF_count_le fr xs ys prf))
    (verifyF_sound_perm xs ys prf hperm)

/-- If the claim's lengths differ, nothing is accepted. -/
theorem decisionF_false_of_length (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (h : xs.length ≠ ys.length) : decisionF f fr xs ys prf αs = false := by
  simp [decisionF, verifyF, hsGuards, h]

/-- **Canonical multiplicities.** -/
theorem decisionF_mults_pos (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (h : decisionF f fr xs ys prf αs = true) : ∀ e ∈ prf, 1 ≤ e.2 := by
  simp only [decisionF, Bool.and_eq_true] at h
  intro e he
  simpa using List.all_eq_true.mp h.1.2 e he

theorem decisionF_rejects_zero_mult (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (j : Nat) (hj : (j, 0) ∈ prf) : decisionF f fr xs ys prf αs = false := by
  cases h : decisionF f fr xs ys prf αs with
  | false => rfl
  | true => exact absurd (decisionF_mults_pos fr xs ys prf αs h (j, 0) hj) (by simp)

theorem decisionF_indicesOK (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (αs : List (Fin GP)) (hαs : αs ≠ []) (h : decisionF f fr xs ys prf αs = true) :
    indicesOK CODES prf = true := by
  simp only [decisionF, verifyF, verifyRep, Bool.and_eq_true, List.all_eq_true] at h
  obtain ⟨α, hα⟩ := List.exists_mem_of_ne_nil αs hαs
  have hv := h.2.2 α hα
  simp only [verifyAt, Bool.and_eq_true] at hv
  exact hv.1.1

/-- **Uniqueness of the accepted proof.** Two accepted proofs (nonempty challenge lists; any
framings and claims) with strictly increasing rows whose expansions name the same table values
the same number of times are the same list of entries. -/
theorem decisionF_canonical_unique (hf : ∀ j, j < CODES → f j < CODES) (fr fr' : Framing)
    (xs ys xs' ys' : List Nat) (p q : LookupProof) (αs βs : List (Fin GP)) (hαs : αs ≠ [])
    (hβs : βs ≠ []) (hp : decisionF f fr xs ys p αs = true)
    (hq : decisionF f fr' xs' ys' q βs = true)
    (hpo : p.Pairwise (fun a b => a.1 < b.1)) (hqo : q.Pairwise (fun a b => a.1 < b.1))
    (hc : ∀ t, (expand (fTable f) p).count t = (expand (fTable f) q).count t) : p = q := by
  have hpm : multsPos p = true := by
    simp only [decisionF, Bool.and_eq_true] at hp
    exact hp.1.2
  have hqm : multsPos q = true := by
    simp only [decisionF, Bool.and_eq_true] at hq
    exact hq.1.2
  exact canonical_unique (fTable f) CODES (fTable_inj hf) p q
    (decisionF_indicesOK fr xs ys p αs hαs hp) (decisionF_indicesOK fr' xs' ys' q βs hβs hq)
    hpo hqo hpm hqm hc

theorem decisionF_accepts_some (fr : Framing) (xs ys : List Nat) (prf : LookupProof)
    (h : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decisionF f fr xs ys prf)).length * 2 ^ 128) :
    ∃ αs : List (Fin GP), αs.length = 3 ∧ decisionF f fr xs ys prf αs = true := by
  have hpos : 0 < ((tuples (List.finRange GP) 3).filter (decisionF f fr xs ys prf)).length := by
    apply Nat.pos_of_ne_zero
    intro h0
    rw [h0, Nat.zero_mul] at h
    exact Nat.not_lt_zero _ h
  obtain ⟨αs, hαs⟩ := List.exists_mem_of_length_pos hpos
  have hmem := List.mem_filter.mp hαs
  exact ⟨αs, length_of_mem_tuples _ 3 αs hmem.1, hmem.2⟩

/-- **One proof per claim, except with probability 2^-128.** -/
theorem decisionF_unique_whp (hf : ∀ j, j < CODES → f j < CODES) (fr fr' : Framing)
    (xs ys : List Nat) (p q : LookupProof)
    (hpo : p.Pairwise (fun a b => a.1 < b.1)) (hqo : q.Pairwise (fun a b => a.1 < b.1))
    (hp : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decisionF f fr xs ys p)).length * 2 ^ 128)
    (hq : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decisionF f fr' xs ys q)).length * 2 ^ 128) :
    p = q := by
  have hpp : (expand (fTable f) p).Perm (List.zipWith pack xs ys) := Classical.byContradiction
    (fun h => absurd (decisionF_sound_perm fr xs ys p h) (Nat.not_le.mpr hp))
  have hqp : (expand (fTable f) q).Perm (List.zipWith pack xs ys) := Classical.byContradiction
    (fun h => absurd (decisionF_sound_perm fr' xs ys q h) (Nat.not_le.mpr hq))
  obtain ⟨αs, hαs, hpa⟩ := decisionF_accepts_some fr xs ys p hp
  obtain ⟨βs, hβs, hqa⟩ := decisionF_accepts_some fr' xs ys q hq
  exact decisionF_canonical_unique hf fr fr' xs ys xs ys p q αs βs
    (List.length_pos_iff.mp (by omega)) (List.length_pos_iff.mp (by omega)) hpa hqa hpo hqo
    (hpp.trans hqp.symm).count_eq

end

end ZkResearch
