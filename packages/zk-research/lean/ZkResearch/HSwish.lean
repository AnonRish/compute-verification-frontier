/-
The component: a quantized activation checked by lookup into a public table of 2^16 rows (the
shape of the inference-proofs /autoresearch mock task, "every one of N values belongs to a public
table T of 2^16 entries").

Activation: hard-SiLU (h-swish, x · relu6(x + 3) / 6, a piecewise approximation of SiLU) on Q8.8
fixed-point codes. A code `u < 2^16` stands for the value (u - 32768) / 256; the output code is
32768 + ⌊s · clamp(s + 768, 0, 1536) / 1536⌋ with s = u - 32768. All arithmetic is on `Nat`, so
the Lean verifier and any prover compute the same table bit for bit.

A pair (x, y) of codes is packed into F_p as x + 2^16 · y (< 2^32 < p, so packing is injective)
and row j of the table is pack(j, hswish j). The claim "y_i = hswish x_i for all i" is then the
lookup claim "every packed pair is a row", and `hswish_lookup_sound` bounds the verifier's error.
-/
import ZkResearch.Goldilocks

namespace ZkResearch

/-- Number of codes (table rows). -/
def CODES : Nat := 65536

/-- Most values per proof for which the 2^-128 bound is proved (three challenges). -/
def MAXN : Nat := 2 ^ 21

/-- clamp(s + 768, 0, 1536) with s = u - 32768. -/
def hsA (u : Nat) : Nat := if u + 768 ≤ 32768 then 0 else min (u + 768 - 32768) 1536

/-- Hard-SiLU on Q8.8 offset codes. -/
def hswish (u : Nat) : Nat :=
  if 32768 ≤ u then 32768 + (u - 32768) * hsA u / 1536
  else 32768 - ((32768 - u) * hsA u + 1535) / 1536

theorem hsA_le (u : Nat) : hsA u ≤ 1536 := by
  unfold hsA; split <;> omega

theorem hswish_lt (u : Nat) (hu : u < CODES) : hswish u < CODES := by
  unfold hswish CODES at *
  split
  · have hdiv : (u - 32768) * hsA u / 1536 ≤ u - 32768 := by
      apply Nat.div_le_of_le_mul
      rw [Nat.mul_comm 1536]
      exact Nat.mul_le_mul_left _ (hsA_le u)
    omega
  · omega

/-- x + 2^16 · y, as a natural number. -/
def packNat (x y : Nat) : Nat := x + CODES * y

/-- A (input, output) pair of codes as one field element. -/
def pack (x y : Nat) : Fin GP := Fin.ofNat GP (packNat x y)

/-- Row j of the public table: pack(j, hswish j). -/
def hsTable (j : Nat) : Fin GP := pack j (hswish j)

theorem pack_val (x y : Nat) (hx : x < CODES) (hy : y < CODES) : (pack x y).val = x + CODES * y := by
  simp only [pack, Fin.val_ofNat, packNat]
  apply Nat.mod_eq_of_lt
  unfold CODES at *; unfold GP; omega

/-- A pair whose output code is not the activation of its input code is not a row. -/
theorem not_in_table (x y : Nat) (hx : x < CODES) (hy : y < CODES) (hwrong : y ≠ hswish x) :
    ∀ j, j < CODES → hsTable j ≠ pack x y := by
  intro j hj heq
  have hfj := hswish_lt j hj
  have hv := congrArg Fin.val heq
  simp only [hsTable] at hv
  rw [pack_val j (hswish j) hj hfj, pack_val x y hx hy] at hv
  have hjx : j = x ∧ hswish j = y := by unfold CODES at *; omega
  obtain ⟨rfl, h2⟩ := hjx
  exact hwrong h2.symm

/-- Distinct rows of the table are distinct field elements, so a proof is determined by the
table values it names (`decision_canonical_unique`). -/
theorem hsTable_inj (i j : Nat) (hi : i < CODES) (hj : j < CODES) (h : hsTable i = hsTable j) :
    i = j := by
  have hv := congrArg Fin.val h
  simp only [hsTable] at hv
  rw [pack_val i (hswish i) hi (hswish_lt i hi), pack_val j (hswish j) hj (hswish_lt j hj)] at hv
  unfold CODES at *
  omega

/-- The checks on the claim itself: lengths agree, at most `MAXN` values, every code in range. -/
def hsGuards (xs ys : List Nat) : Bool :=
  decide (xs.length = ys.length) && decide (xs.length ≤ MAXN) &&
    xs.all (fun x => decide (x < CODES)) && ys.all (fun y => decide (y < CODES))

/-- The verifier the executable runs: the claim's guards, then the lookup verifier over F_p at
the challenges `αs` (the executable draws three, uniformly, from the OS random source). -/
def verifyHS (xs ys : List Nat) (prf : LookupProof) (αs : List (Fin GP)) : Bool :=
  hsGuards xs ys && verifyRep hsTable CODES (List.zipWith pack xs ys) prf αs

/-- **Soundness of the activation lookup.** If the claimed output code differs from hard-SiLU of
the request code at some position, then for every proof the verifier accepts at most a
2^-128 fraction of the p^3 challenge triples:
`#{(α₁, α₂, α₃) ∈ F_p^3 : verifyHS accepts} · 2^128 ≤ p^3`. -/
theorem hswish_lookup_sound (xs ys : List Nat) (prf : LookupProof) (i : Nat)
    (hi : i < xs.length) (hiy : i < ys.length) (hwrong : ys[i] ≠ hswish xs[i]) :
    ((tuples (List.finRange GP) 3).filter (verifyHS xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3 := by
  by_cases hg : hsGuards xs ys = true
  · have hfun : verifyHS xs ys prf = verifyRep hsTable CODES (List.zipWith pack xs ys) prf := by
      funext αs; simp only [verifyHS, hg, Bool.true_and]
    simp only [hsGuards, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at hg
    obtain ⟨⟨⟨hlen, hn⟩, hxs⟩, hys⟩ := hg
    have hx : xs[i] < CODES := hxs _ (List.getElem_mem hi)
    have hy : ys[i] < CODES := hys _ (List.getElem_mem hiy)
    have hbad : ∃ v ∈ List.zipWith pack xs ys, ∀ j, j < CODES → hsTable j ≠ v := by
      refine ⟨pack xs[i] ys[i], ?_, not_in_table xs[i] ys[i] hx hy hwrong⟩
      have hiz : i < (List.zipWith pack xs ys).length := by
        rw [List.length_zipWith]; omega
      have := List.getElem_mem hiz
      rw [List.getElem_zipWith] at this
      exact this
    have hcount := lookup_sound_GF hsTable CODES (List.zipWith pack xs ys) prf hbad 3
    rw [List.length_zipWith, ← hlen, Nat.min_self] at hcount
    rw [hfun]
    exact Nat.le_trans (Nat.mul_le_mul_right _ hcount) (three_challenges_bound _ hn)
  · have hnil : (tuples (List.finRange GP) 3).filter (verifyHS xs ys prf) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro αs _
      simp [verifyHS, hg]
    rw [hnil]
    exact Nat.zero_le _

/-- **Soundness for the multiset.** If a proof's expansion is not a permutation of the packed
claim, the verifier accepts it on at most a 2^-128 fraction of the p^3 challenge triples. Unlike
`hswish_lookup_sound` this needs no wrong output: for a true claim it covers every proof that does
not name exactly the claim's pairs. -/
theorem hswish_lookup_sound_perm (xs ys : List Nat) (prf : LookupProof)
    (hperm : ¬ (expand hsTable prf).Perm (List.zipWith pack xs ys)) :
    ((tuples (List.finRange GP) 3).filter (verifyHS xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3 := by
  by_cases hg : hsGuards xs ys = true
  · have hfun : verifyHS xs ys prf = verifyRep hsTable CODES (List.zipWith pack xs ys) prf := by
      funext αs; simp only [verifyHS, hg, Bool.true_and]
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
    have hcount := verifyRep_count_le_of_not_perm hsTable CODES (List.zipWith pack xs ys) prf
      hsize hperm 3
    rw [elems_GF, hvlen] at hcount
    rw [hfun]
    exact Nat.le_trans (Nat.mul_le_mul_right _ hcount) (three_challenges_bound _ hn)
  · have hnil : (tuples (List.finRange GP) 3).filter (verifyHS xs ys prf) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro αs _
      simp [verifyHS, hg]
    rw [hnil]
    exact Nat.zero_le _

/-- Completeness, for the record: the honest proof (row x_i used once per occurrence) is
accepted at every challenge when every claimed output is correct. -/
theorem keySide_honest (xs : List Nat) (α : Fin GP) :
    keySide (List.zipWith pack xs (xs.map hswish)) α =
      tableSide hsTable (xs.map (fun x => (x, 1))) α := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    simp only [List.map_cons, List.zipWith_cons_cons, keySide, tableSide, prodR_cons] at ih ⊢
    rw [ih, pwFast_eq, pw_one]
    rfl

end ZkResearch
