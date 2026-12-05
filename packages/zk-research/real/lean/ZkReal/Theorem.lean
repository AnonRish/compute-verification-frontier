/-
**The bf16 SiLU table theorem** (Phase 4, Step 4.1): `cvf-bf16`'s table `ZkResearch.Bf16.siluTable`
against the real function silu(x) = x / (1 + exp(-x)), for all 65,536 bf16 codes.

* `siluTable_correct`: every NaN code (any sign, any payload) ↦ the canonical NaN 0x7FC0,
  +Inf ↦ +Inf, -Inf ↦ -0, and every finite code c (±0, subnormals, normals) ↦ a finite code t with
  |bf16val t - silu (bf16val c)| ≤ 2^-8 · |silu (bf16val c)| + 2^-120.
* `code_cases`: every code below 2^16 is finite, a NaN, +Inf or -Inf (so the four cases cover all
  65,536 codes).
* `siluTable_tight`: the same bound with the factor 996104/1000000 in front (the achieved
  tightness: max error / bound ≤ 0.996104 < 1), and `siluTable_attained`: at the code 0x3C00
  (x = 2^-7) the error is at least 996103/1000000 of the bound. So max error / bound over all
  finite codes lies in [0.996103, 0.996104].
* `silu_tendsto_atTop`, `silu_tendsto_atBot`: silu → +∞ at +∞ and silu → 0 from below at -∞, the
  limits that the special values +Inf ↦ +Inf and -Inf ↦ -0 follow.
* `decideBytes_true_silu`: on raw bytes, a `cvf-bf16 verify` call accepted on more than a 2^-128
  fraction of the challenge triples has a request that decodes to codes xs and a claim that
  decodes to xs.map siluTable, so every claimed output satisfies the statements above.

Ingredients: `ZkReal.Silu` (Mathlib real analysis: enclosure soundness, checker soundness) and
`ZkReal.AllCodes` (the kernel's evaluation of the checker on all 65,536 codes, `decide +kernel`).
-/
import ZkReal.Silu
import ZkReal.AllCodes
import ZkResearch.Bf16Verifier

namespace ZkReal

open ZkResearch ZkResearch.Bf16 Filter Topology

/-- Every code below 2^16 is finite, a NaN, +Inf or -Inf. -/
theorem code_cases (c : ℕ) (hc : c < 65536) :
    isFin c = true ∨ isNaN c = true ∨ c = posInf ∨ c = negInf := by
  simp only [isFin, isNaN, ef, mf, posInf, negInf, Bool.and_eq_true, beq_iff_eq, bne_iff_ne,
    ne_eq]
  omega

/-- The four cases are exclusive. -/
theorem code_cases_exclusive (c : ℕ) :
    (isFin c = true → isNaN c ≠ true ∧ c ≠ posInf ∧ c ≠ negInf) ∧
      (isNaN c = true → c ≠ posInf ∧ c ≠ negInf) ∧ posInf ≠ negInf := by
  simp only [isFin, isNaN, ef, mf, posInf, negInf, Bool.and_eq_true, beq_iff_eq, bne_iff_ne,
    ne_eq]
  omega

theorem canonNaN_isNaN : isNaN canonNaN = true := by decide

theorem posInf_not_fin : isFin posInf = false ∧ isNaN posInf = false := by decide

theorem negZero_fin : isFin negZero = true ∧ bf16val negZero = 0 := by
  refine ⟨by decide, ?_⟩
  simp [bf16val, negZero, magU, ef, mf, sgn]

/-- **Tightness.** For every finite code, the error is at most 996104/1000000 of the bound. -/
theorem siluTable_tight (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (siluTable c) = true ∧
      |bf16val (siluTable c) - silu (bf16val c)| ≤
        996104 / 1000000 * (|silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨h1, h2⟩ := checkCode_sound (rn := 996104) (rd := 1000000) (by norm_num) hfin
    (checkCode_all c hc)
  refine ⟨h1, ?_⟩
  push_cast at h2
  rw [div_mul_eq_mul_div, le_div_iff₀ (by norm_num)]
  linarith

/-- The bound of FlashProve-Next's `Elem_f` row for silu (u = 2^-8, η = 2^-120). -/
theorem siluTable_bound (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (siluTable c) = true ∧
      |bf16val (siluTable c) - silu (bf16val c)| ≤ |silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120 := by
  obtain ⟨h1, h2⟩ := siluTable_tight c hc hfin
  refine ⟨h1, ?_⟩
  have hB : 0 ≤ |silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120 := by positivity
  linarith

/-- **The table theorem, all 65,536 codes.** -/
theorem siluTable_correct (c : ℕ) (hc : c < 65536) :
    (isNaN c = true → siluTable c = canonNaN) ∧
      (c = posInf → siluTable c = posInf) ∧
      (c = negInf → siluTable c = negZero) ∧
      (isFin c = true → isFin (siluTable c) = true ∧
        |bf16val (siluTable c) - silu (bf16val c)| ≤ |silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  refine ⟨fun h => ?_, fun h => ?_, fun h => ?_, fun h => siluTable_bound c hc h⟩
  · simp only [siluTable, h, ↓reduceIte]
  · subst h
    decide
  · subst h
    decide

/-! ### The attained lower bracket -/

/-- t ≤ lo and rd · (lo - t) ≥ rn · (2^-8 lo + 2^-120), multiplied by q · 2^133 (lo = p/q). -/
def lowerOK (rn rd tm p q : ℕ) : Bool :=
  decide (tm * q ≤ p * 2 ^ 133) &&
    decide (rn * (p * 2 ^ 125 + q * 2 ^ 13) ≤ rd * (p * 2 ^ 133 - tm * q))

theorem lowerOK_real {rn rd tm p q : ℕ} (hq : 0 < q) (h : lowerOK rn rd tm p q = true) :
    (tm : ℝ) / 2 ^ 133 ≤ (p : ℝ) / q ∧
      (rn : ℝ) * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) ≤ rd * ((p : ℝ) / q - (tm : ℝ) / 2 ^ 133) := by
  unfold lowerOK at h
  simp only [Bool.and_eq_true, decide_eq_true_eq] at h
  obtain ⟨h1, h2⟩ := h
  have hq' : (0 : ℝ) < q := by exact_mod_cast hq
  have h1' : (tm : ℝ) * q ≤ p * 2 ^ 133 := by exact_mod_cast h1
  have h2' : (rn : ℝ) * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) ≤ rd * ((p : ℝ) * 2 ^ 133 - tm * q) := by
    have h3 := (Nat.cast_le (α := ℝ)).mpr h2
    rw [Nat.cast_mul (rd : ℕ), Nat.cast_sub h1] at h3
    push_cast at h3
    linarith
  clear h2
  constructor
  · rw [div_le_div_iff₀ (by positivity) hq']
    linarith
  · have e1 : (rn : ℝ) * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) =
        ((rn : ℝ) * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13)) / (q * 2 ^ 133) := by
      field_simp
    have e2 : (rd : ℝ) * ((p : ℝ) / q - (tm : ℝ) / 2 ^ 133) =
        ((rd : ℝ) * ((p : ℝ) * 2 ^ 133 - tm * q)) / (q * 2 ^ 133) := by
      field_simp
    rw [e1, e2]
    exact div_le_div_of_nonneg_right h2' (by positivity)

theorem lower_between {rn rd T lo V : ℝ} (hρ : rn ≤ 2 ^ 8 * rd) (hT : T ≤ lo)
    (hlo : lo ≤ V) (h : rn * (lo / 2 ^ 8 + 1 / 2 ^ 120) ≤ rd * (lo - T)) :
    rn * (V / 2 ^ 8 + 1 / 2 ^ 120) ≤ rd * |T - V| := by
  rw [abs_of_nonpos (by linarith)]
  nlinarith [mul_nonneg (by linarith : (0 : ℝ) ≤ rd - rn / 2 ^ 8) (sub_nonneg.mpr hlo)]

theorem lowerOK_3C00 :
    lowerOK 996103 1000000 (magU (siluTable 15360)) (encl 15360).1 (encl 15360).2.1 = true := by
  decide +kernel

theorem encl_3C00_pos : 0 < (encl 15360).2.1 := by decide +kernel

theorem siluTable_3C00 : siluTable 15360 = 15232 ∧ sgn 15232 = sgn 15360 := by decide +kernel

/-- **The bound is nearly attained.** At the code 0x3C00 (x = 2^-7; entry 0x3B80 = 2^-8) the
error is at least 996103/1000000 of the bound. -/
theorem siluTable_attained :
    996103 / 1000000 * (|silu (bf16val 15360)| / 2 ^ 8 + 1 / 2 ^ 120) ≤
      |bf16val (siluTable 15360) - silu (bf16val 15360)| := by
  obtain ⟨hT, hgap⟩ := lowerOK_real encl_3C00_pos lowerOK_3C00
  have hlo := (encl_sound 15360).1
  rw [abs_diff_eq 15360 (siluTable 15360) (Or.inr (by rw [siluTable_3C00.1]; exact siluTable_3C00.2))]
  have key := lower_between (rn := (996103 : ℕ)) (rd := (1000000 : ℕ)) (by norm_num) hT hlo hgap
  push_cast at key
  rw [div_mul_eq_mul_div, div_le_iff₀ (by norm_num)]
  linarith

/-! ### The limits behind the special values -/

theorem silu_tendsto_atTop : Tendsto silu atTop atTop := by
  have h : ∀ x : ℝ, 0 ≤ x → x / 2 ≤ silu x := by
    intro x hx
    unfold silu
    have h1 : Real.exp (-x) ≤ 1 := Real.exp_le_one_iff.mpr (by linarith)
    rw [div_le_div_iff₀ (by norm_num) (by positivity)]
    nlinarith
  refine tendsto_atTop_mono' atTop ?_ (tendsto_id.atTop_div_const (by norm_num : (0 : ℝ) < 2))
  filter_upwards [eventually_ge_atTop 0] with x hx
  exact h x hx

theorem silu_tendsto_atBot : Tendsto silu atBot (𝓝[<] 0) := by
  have hg : Tendsto (fun x : ℝ => (-x) ^ 1 * Real.exp (-(-x))) atBot (𝓝 0) :=
    (Real.tendsto_pow_mul_exp_neg_atTop_nhds_zero 1).comp tendsto_neg_atBot_atTop
  have hbound : ∀ x : ℝ, x ≤ 0 → -((-x) ^ 1 * Real.exp (-(-x))) ≤ silu x ∧ silu x ≤ 0 := by
    intro x hx
    refine ⟨?_, silu_nonpos hx⟩
    unfold silu
    simp only [pow_one, neg_neg]
    have hE := Real.exp_pos x
    have hE' := Real.exp_pos (-x)
    have hprod : Real.exp x * Real.exp (-x) = 1 := by rw [← Real.exp_add]; simp
    rw [le_div_iff₀ (by positivity)]
    nlinarith [mul_nonneg (neg_nonneg.mpr hx) hE.le]
  have hlim : Tendsto silu atBot (𝓝 0) := by
    have hneg : Tendsto (fun x : ℝ => -((-x) ^ 1 * Real.exp (-(-x)))) atBot (𝓝 0) := by
      simpa using hg.neg
    refine tendsto_of_tendsto_of_tendsto_of_le_of_le' hneg tendsto_const_nhds ?_ ?_
    · filter_upwards [eventually_le_atBot 0] with x hx
      exact (hbound x hx).1
    · filter_upwards [eventually_le_atBot 0] with x hx
      exact (hbound x hx).2
  refine tendsto_nhdsWithin_iff.mpr ⟨hlim, ?_⟩
  filter_upwards [eventually_lt_atBot 0] with x hx
  exact silu_neg hx

/-! ### On raw bytes -/

/-- **End to end, on raw bytes.** If `cvf-bf16 verify` (`decideBytes`) accepts the bytes on more
than a 2^-128 fraction of the p^3 challenge triples, the request decodes to codes xs, the claim
decodes to xs.map siluTable, and so every claimed output is the specified special value or within
2^-8 |silu x| + 2^-120 of silu x. Equivalently (contrapositive), a claim that deviates from this
is accepted on at most a 2^-128 fraction (`ZkResearch.decideBytes_sound`). -/
theorem decideBytes_true_silu (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs : List ℕ, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map siluTable) ∧
      ∀ x ∈ xs, x < 65536 ∧
        (isNaN x = true → siluTable x = canonNaN) ∧
        (x = posInf → siluTable x = posInf) ∧
        (x = negInf → siluTable x = negZero) ∧
        (isFin x = true → isFin (siluTable x) = true ∧
          |bf16val (siluTable x) - silu (bf16val x)| ≤ |silu (bf16val x)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨xs, hx, hy⟩ := decideBytes_sound' commitArg req claim metaB mult h
  refine ⟨xs, hx, hy, fun x hxm => ?_⟩
  have hlt := (Bytes.decodeCodes_some hx).2 x hxm
  exact ⟨hlt, siluTable_correct x hlt⟩

end ZkReal
