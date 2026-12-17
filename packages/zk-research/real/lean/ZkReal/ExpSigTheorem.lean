/-
**The bf16 `exp` and `sigmoid` table theorems** (Phase 4, Priority A): `cvf-bf16`'s tables
`ZkResearch.Bf16.expTable` and `sigTable`, against Mathlib's `Real.exp` and
sigmoid x = 1 / (1 + Real.exp (-x)), on all 65,536 codes.

* `expTable_correct`: NaN ↦ 0x7FC0, +Inf ↦ +Inf, -Inf ↦ +0; every finite code x either has the
  entry +Inf and exp x ≥ 2^128 - 2^119 (the threshold at and above which rounding to nearest
  overflows), or a finite entry T with |T - exp x| ≤ 2^-8 exp x + 2^-120;
* `expTable_tight`: in the finite case the error is at most 994159/1000000 of the bound;
  `expTable_attained`: at the code 0x3B7F it is at least 994158/1000000 of it;
* `sigTable_correct`: NaN ↦ 0x7FC0, +Inf ↦ 1, -Inf ↦ +0; every finite code has a finite entry T
  with |T - sigmoid x| ≤ 2^-8 sigmoid x + 2^-120;
* `sigTable_tight` (996104/1000000) and `sigTable_attained` (996103/1000000 at 0x3C00);
* `exp_tendsto_*`, `sigmoid_tendsto_*`: the limits behind the special values;
* `decideBytesExp_true_exp`, `decideBytesSig_true_sig`: end to end on raw bytes, as
  `decideBytes_true_silu`.

Ingredients: `ZkReal.ExpSig` (enclosure and checker soundness), `ZkReal.AllCodesExp` and
`ZkReal.AllCodesSig` (the kernel's evaluation of the checkers on all codes, `decide +kernel`), and
`lowerOK`, `lowerOK_real`, `lower_between` from `ZkReal.Theorem`.
-/
import ZkReal.ExpSig
import ZkReal.AllCodesExp
import ZkReal.AllCodesSig
import ZkReal.Theorem
import ZkResearch.Bf16FnVerifier

namespace ZkReal

open ZkResearch ZkResearch.Bf16 Filter Topology

/-! ### exp -/

/-- **Tightness (exp).** -/
theorem expTable_tight (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    (expTable c = posInf ∧ (511 * 2 ^ 119 : ℝ) ≤ Real.exp (bf16val c)) ∨
      (isFin (expTable c) = true ∧
        |bf16val (expTable c) - Real.exp (bf16val c)| ≤
          994159 / 1000000 * (Real.exp (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120)) := by
  rcases checkExp_sound (rn := 994159) (rd := 1000000) (by norm_num) hfin (checkExp_all c hc) with
    h | ⟨h1, h2⟩
  · exact Or.inl h
  · refine Or.inr ⟨h1, ?_⟩
    push_cast at h2
    rw [div_mul_eq_mul_div, le_div_iff₀ (by norm_num)]
    linarith

/-- The bound of FlashProve-Next's `Elem_f` row (u = 2^-8, η = 2^-120), for exp. -/
theorem expTable_bound (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    (expTable c = posInf ∧ (511 * 2 ^ 119 : ℝ) ≤ Real.exp (bf16val c)) ∨
      (isFin (expTable c) = true ∧
        |bf16val (expTable c) - Real.exp (bf16val c)| ≤
          Real.exp (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120) := by
  rcases expTable_tight c hc hfin with h | ⟨h1, h2⟩
  · exact Or.inl h
  · refine Or.inr ⟨h1, ?_⟩
    have hB : 0 ≤ Real.exp (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120 := by positivity
    linarith

/-- **The exp table theorem, all 65,536 codes.** -/
theorem expTable_correct (c : ℕ) (hc : c < 65536) :
    (isNaN c = true → expTable c = canonNaN) ∧
      (c = posInf → expTable c = posInf) ∧
      (c = negInf → expTable c = 0) ∧
      (isFin c = true →
        (expTable c = posInf ∧ (511 * 2 ^ 119 : ℝ) ≤ Real.exp (bf16val c)) ∨
          (isFin (expTable c) = true ∧
            |bf16val (expTable c) - Real.exp (bf16val c)| ≤
              Real.exp (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120)) := by
  refine ⟨fun h => ?_, fun h => ?_, fun h => ?_, fun h => expTable_bound c hc h⟩
  · simp only [expTable, h, ↓reduceIte]
  · subst h
    decide
  · subst h
    decide

theorem lowerOK_exp_3B7F :
    lowerOK 994158 1000000 (magU (expTable 15231)) (expEnclV 15231).1 (expEnclV 15231).2.1 = true := by
  decide +kernel

theorem expEnclV_3B7F_pos : 0 < (expEnclV 15231).2.1 ∧ 0 < (expEnclV 15231).2.2.2 := by decide +kernel

theorem expTable_3B7F : expTable 15231 = 16256 ∧ sgn 16256 = 0 := by decide +kernel

/-- **The exp bound is nearly attained.** At the code 0x3B7F (x = 255 · 2^-16; entry 0x3F80 = 1)
the error is at least 994158/1000000 of the bound. -/
theorem expTable_attained :
    994158 / 1000000 * (Real.exp (bf16val 15231) / 2 ^ 8 + 1 / 2 ^ 120) ≤
      |bf16val (expTable 15231) - Real.exp (bf16val 15231)| := by
  obtain ⟨hT, hgap⟩ := lowerOK_real expEnclV_3B7F_pos.1 lowerOK_exp_3B7F
  have hlo := (expEnclV_sound 15231 expEnclV_3B7F_pos.2).1
  rw [bf16val_of_sgn0 (t := expTable 15231) (by rw [expTable_3B7F.1]; exact expTable_3B7F.2)]
  have key := lower_between (rn := (994158 : ℕ)) (rd := (1000000 : ℕ)) (by norm_num) hT hlo hgap
  push_cast at key
  rw [div_mul_eq_mul_div, div_le_iff₀ (by norm_num)]
  linarith

/-! ### sigmoid -/

/-- **Tightness (sigmoid).** -/
theorem sigTable_tight (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (sigTable c) = true ∧
      |bf16val (sigTable c) - sigmoid (bf16val c)| ≤
        996104 / 1000000 * (sigmoid (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨h1, h2⟩ := checkSig_sound (rn := 996104) (rd := 1000000) (by norm_num) hfin
    (checkSig_all c hc)
  refine ⟨h1, ?_⟩
  push_cast at h2
  rw [div_mul_eq_mul_div, le_div_iff₀ (by norm_num)]
  linarith

/-- The bound of FlashProve-Next's `Elem_f` row (u = 2^-8, η = 2^-120), for sigmoid. -/
theorem sigTable_bound (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (sigTable c) = true ∧
      |bf16val (sigTable c) - sigmoid (bf16val c)| ≤ sigmoid (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120 := by
  obtain ⟨h1, h2⟩ := sigTable_tight c hc hfin
  refine ⟨h1, ?_⟩
  have hB : 0 ≤ sigmoid (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120 := by
    have := sigmoid_pos (bf16val c)
    positivity
  linarith

/-- **The sigmoid table theorem, all 65,536 codes.** -/
theorem sigTable_correct (c : ℕ) (hc : c < 65536) :
    (isNaN c = true → sigTable c = canonNaN) ∧
      (c = posInf → sigTable c = 0x3F80) ∧
      (c = negInf → sigTable c = 0) ∧
      (isFin c = true → isFin (sigTable c) = true ∧
        |bf16val (sigTable c) - sigmoid (bf16val c)| ≤ sigmoid (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120) := by
  refine ⟨fun h => ?_, fun h => ?_, fun h => ?_, fun h => sigTable_bound c hc h⟩
  · simp only [sigTable, h, ↓reduceIte]
  · subst h
    decide
  · subst h
    decide

theorem lowerOK_sig_3C00 :
    lowerOK 996103 1000000 (magU (sigTable 15360)) (sigEncl 15360).1 (sigEncl 15360).2.1 = true := by
  decide +kernel

theorem sigEncl_3C00_pos : 0 < (sigEncl 15360).2.1 := by decide +kernel

theorem sigTable_3C00 : sigTable 15360 = 16128 ∧ sgn 16128 = 0 := by decide +kernel

/-- **The sigmoid bound is nearly attained.** At the code 0x3C00 (x = 2^-7; entry 0x3F00 = 1/2)
the error is at least 996103/1000000 of the bound. -/
theorem sigTable_attained :
    996103 / 1000000 * (sigmoid (bf16val 15360) / 2 ^ 8 + 1 / 2 ^ 120) ≤
      |bf16val (sigTable 15360) - sigmoid (bf16val 15360)| := by
  obtain ⟨hT, hgap⟩ := lowerOK_real sigEncl_3C00_pos lowerOK_sig_3C00
  have hlo := (sigEncl_sound 15360).1
  rw [bf16val_of_sgn0 (t := sigTable 15360) (by rw [sigTable_3C00.1]; exact sigTable_3C00.2)]
  have key := lower_between (rn := (996103 : ℕ)) (rd := (1000000 : ℕ)) (by norm_num) hT hlo hgap
  push_cast at key
  rw [div_mul_eq_mul_div, div_le_iff₀ (by norm_num)]
  linarith

/-! ### The limits behind the special values -/

theorem exp_tendsto_atTop : Tendsto Real.exp atTop atTop := Real.tendsto_exp_atTop

theorem exp_tendsto_atBot : Tendsto Real.exp atBot (𝓝 0) := Real.tendsto_exp_atBot

theorem sigmoid_tendsto_atTop : Tendsto sigmoid atTop (𝓝 1) := by
  have h : Tendsto (fun x : ℝ => 1 + Real.exp (-x)) atTop (𝓝 (1 + 0)) :=
    tendsto_const_nhds.add Real.tendsto_exp_neg_atTop_nhds_zero
  have h2 := h.inv₀ (by norm_num)
  simp only [add_zero, inv_one] at h2
  refine h2.congr (fun x => ?_)
  simp [sigmoid]

theorem sigmoid_tendsto_atBot : Tendsto sigmoid atBot (𝓝 0) := by
  have h : Tendsto (fun x : ℝ => 1 + Real.exp (-x)) atBot atTop :=
    tendsto_atTop_add_const_left _ 1
      (Real.tendsto_exp_atTop.comp tendsto_neg_atBot_atTop)
  have h2 := h.inv_tendsto_atTop
  refine h2.congr (fun x => ?_)
  simp [sigmoid]

/-! ### On raw bytes -/

/-- **End to end, on raw bytes (exp).** If `cvf-bf16 verify-fn exp` (`decideBytesExp`) accepts on
more than a 2^-128 fraction of the p^3 challenge triples, the claim decodes to xs.map expTable,
so every claimed output satisfies `expTable_correct`. -/
theorem decideBytesExp_true_exp (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesExp commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs : List ℕ, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map expTable) ∧
      ∀ x ∈ xs, x < 65536 ∧
        (isNaN x = true → expTable x = canonNaN) ∧
        (x = posInf → expTable x = posInf) ∧
        (x = negInf → expTable x = 0) ∧
        (isFin x = true →
          (expTable x = posInf ∧ (511 * 2 ^ 119 : ℝ) ≤ Real.exp (bf16val x)) ∨
            (isFin (expTable x) = true ∧
              |bf16val (expTable x) - Real.exp (bf16val x)| ≤
                Real.exp (bf16val x) / 2 ^ 8 + 1 / 2 ^ 120)) := by
  obtain ⟨xs, hx, hy⟩ := decideBytesExp_sound' commitArg req claim metaB mult h
  refine ⟨xs, hx, hy, fun x hxm => ?_⟩
  have hlt := (Bytes.decodeCodes_some hx).2 x hxm
  exact ⟨hlt, expTable_correct x hlt⟩

/-- **End to end, on raw bytes (sigmoid).** -/
theorem decideBytesSig_true_sig (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSig commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs : List ℕ, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map sigTable) ∧
      ∀ x ∈ xs, x < 65536 ∧
        (isNaN x = true → sigTable x = canonNaN) ∧
        (x = posInf → sigTable x = 0x3F80) ∧
        (x = negInf → sigTable x = 0) ∧
        (isFin x = true → isFin (sigTable x) = true ∧
          |bf16val (sigTable x) - sigmoid (bf16val x)| ≤ sigmoid (bf16val x) / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨xs, hx, hy⟩ := decideBytesSig_sound' commitArg req claim metaB mult h
  refine ⟨xs, hx, hy, fun x hxm => ?_⟩
  have hlt := (Bytes.decodeCodes_some hx).2 x hxm
  exact ⟨hlt, sigTable_correct x hlt⟩

end ZkReal
