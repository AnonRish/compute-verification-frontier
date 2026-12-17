/-
The real-analysis half of the bf16 `exp` and `sigmoid` table theorems (Phase 4, Priority A).

`Real.exp` is Mathlib's, `sigmoid x = 1 / (1 + Real.exp (-x))`, `bf16val` the real value of a finite
bf16 code (`ZkReal.bf16val`, the IEEE 754 formula by `bf16val_ieee`). This file proves that the
rational enclosures `ZkResearch.Bf16.expEnclV` and `sigEncl` of the core package contain exp x and
sigmoid x (`expEnclV_sound`, `sigEncl_sound`), and that a code passing the Boolean entry checker
`checkExp rn rd` or `checkSig rn rd` has a table entry within rn/rd · (2^-8 · v + 2^-120) of the
true value v, or, for exp, an entry +Inf where exp x is at least the overflow threshold
2^128 - 2^119 (`checkExp_sound`, `checkSig_sound`). The checkers are evaluated on all 65,536 codes
by the kernel in `ZkReal.AllCodesExp` and `ZkReal.AllCodesSig`; `ZkReal.ExpSigTheorem` puts the
pieces together.

Reused from `ZkReal.Silu`: `expEncl_spec`, `numK_spec` (the enclosure of exp on |x| < 128),
`pos_branch`, `neg_branch`, `okAt_real`, `between`.
-/
import ZkReal.Silu
import ZkResearch.Bf16Fns

namespace ZkReal

open ZkResearch.Bf16

set_option exponentiation.threshold 512

/-- The logistic sigmoid on the reals. -/
noncomputable def sigmoid (x : ℝ) : ℝ := 1 / (1 + Real.exp (-x))

theorem sigmoid_pos (x : ℝ) : 0 < sigmoid x := by
  unfold sigmoid
  positivity

theorem sigmoid_of_nonneg (X : ℝ) : sigmoid X = Real.exp X / (Real.exp X + 1) := by
  unfold sigmoid
  rw [Real.exp_neg]
  have hE := Real.exp_pos X
  field_simp

theorem sigmoid_neg (X : ℝ) : sigmoid (-X) = 1 / (1 + Real.exp X) := by
  unfold sigmoid
  rw [neg_neg]

/-- exp X ≥ 2^128 for X ≥ 128 (exp 1 ≥ 2). -/
theorem two_pow_le_exp {X : ℝ} (hX : 128 ≤ X) : (2 : ℝ) ^ 128 ≤ Real.exp X := by
  have h1 : (2 : ℝ) ≤ Real.exp 1 := by
    have := Real.add_one_le_exp (1 : ℝ)
    linarith
  have h128 : Real.exp 128 = Real.exp 1 ^ 128 := by
    rw [← Real.exp_nat_mul]
    norm_num
  calc (2 : ℝ) ^ 128 ≤ Real.exp 1 ^ 128 := pow_le_pow_left₀ (by norm_num) h1 128
    _ = Real.exp 128 := h128.symm
    _ ≤ Real.exp X := Real.exp_le_exp.mpr hX

/-- The value of a code of sign 0 is its magnitude. -/
theorem bf16val_of_sgn0 {t : ℕ} (h : sgn t = 0) : bf16val t = (magU t : ℝ) / 2 ^ 133 := by
  simp only [bf16val, h, ↓reduceIte]

/-- The value of a code is ± its magnitude X = magU c · 2^-133. -/
theorem bf16val_cases (c : ℕ) :
    bf16val c = (if sgn c = 0 then (magU c : ℝ) / 2 ^ 133 else -((magU c : ℝ) / 2 ^ 133)) := rfl

/-- A code with exponent field above 133 has magnitude at least 2^140 units, so |x| ≥ 128. -/
theorem large_mag (c : ℕ) (he : ¬ ef c ≤ 133) : (128 : ℝ) ≤ (magU c : ℝ) / 2 ^ 133 := by
  have hm140 : 2 ^ 140 ≤ magU c := by
    unfold magU
    rw [ite_eq_right (by omega : ¬ ef c = 0)]
    calc 2 ^ 140 = 128 * 2 ^ 133 := by norm_num
      _ ≤ (128 + mf c) * 2 ^ (ef c - 1) :=
        Nat.mul_le_mul (by omega) (Nat.pow_le_pow_right (by norm_num) (by omega))
  rw [le_div_iff₀ (by positivity)]
  have h1 : ((2 ^ 140 : ℕ) : ℝ) ≤ magU c := by exact_mod_cast hm140
  have h2 : ((2 ^ 140 : ℕ) : ℝ) = 128 * 2 ^ 133 := by norm_num
  linarith

/-- For |x| < 128: exp |x| = exp (a / 2^k) lies in the bounds of `expEncl a k`. -/
theorem small_encl (c : ℕ) (he : ef c ≤ 133) :
    0 < (expEncl (numK c).1 (numK c).2).2.1 ∧ 0 < (expEncl (numK c).1 (numK c).2).2.2.2 ∧
      ((expEncl (numK c).1 (numK c).2).1 : ℝ) / (expEncl (numK c).1 (numK c).2).2.1 ≤
        Real.exp ((magU c : ℝ) / 2 ^ 133) ∧
      Real.exp ((magU c : ℝ) / 2 ^ 133) ≤
        ((expEncl (numK c).1 (numK c).2).2.2.1 : ℝ) / (expEncl (numK c).1 (numK c).2).2.2.2 := by
  obtain ⟨ha, hXa⟩ := numK_spec c he
  rw [hXa]
  exact expEncl_spec _ _ ha

/-- 2^128 as a real number, from the natural number in the tuples. -/
theorem cast_two_pow_128 : ((2 ^ 128 : ℕ) : ℝ) = (2 : ℝ) ^ 128 := by norm_num

/-- The x ≥ 128 branch of `expEnclV`, on the tuple's own terms. -/
theorem exp_big_pos {X : ℝ} (hX : 128 ≤ X) : ((2 ^ 128 : ℕ) : ℝ) / ((1 : ℕ) : ℝ) ≤ Real.exp X := by
  rw [cast_two_pow_128, Nat.cast_one, div_one]
  exact two_pow_le_exp hX

/-- The x ≤ -128 branch of `expEnclV`: 0 ≤ exp x ≤ 2^-128. -/
theorem exp_big_neg {X : ℝ} (hX : 128 ≤ X) :
    ((0 : ℕ) : ℝ) / ((1 : ℕ) : ℝ) ≤ Real.exp (-X) ∧
      Real.exp (-X) ≤ ((1 : ℕ) : ℝ) / ((2 ^ 128 : ℕ) : ℝ) := by
  have hbig := two_pow_le_exp hX
  have hE := Real.exp_pos X
  rw [cast_two_pow_128, Nat.cast_one, Nat.cast_zero, zero_div, Real.exp_neg]
  generalize hN : (2 : ℝ) ^ 128 = N at hbig ⊢
  have hN0 : 0 < N := by rw [← hN]; positivity
  refine ⟨by positivity, ?_⟩
  rw [inv_eq_one_div, div_le_div_iff₀ hE hN0]
  linarith

/-- The x ≥ 128 branch of `sigEncl`: 1 - 2^-128 ≤ sigmoid x ≤ 1. -/
theorem sig_big_pos {X : ℝ} (hX : 128 ≤ X) :
    ((2 ^ 128 - 1 : ℕ) : ℝ) / ((2 ^ 128 : ℕ) : ℝ) ≤ sigmoid X ∧
      sigmoid X ≤ ((1 : ℕ) : ℝ) / ((1 : ℕ) : ℝ) := by
  have hbig := two_pow_le_exp hX
  have hE := Real.exp_pos X
  have e : ((2 ^ 128 - 1 : ℕ) : ℝ) = (2 : ℝ) ^ 128 - 1 := by
    rw [Nat.cast_sub Nat.one_le_two_pow, cast_two_pow_128, Nat.cast_one]
  rw [e, cast_two_pow_128, Nat.cast_one, div_one, sigmoid_of_nonneg]
  generalize hN : (2 : ℝ) ^ 128 = N at hbig ⊢
  have hN0 : 0 < N := by rw [← hN]; positivity
  constructor
  · rw [div_le_div_iff₀ hN0 (by positivity)]
    nlinarith
  · rw [div_le_one (by positivity)]
    linarith

/-- The x ≤ -128 branch of `sigEncl`: 0 ≤ sigmoid x ≤ 2^-128. -/
theorem sig_big_neg {X : ℝ} (hX : 128 ≤ X) :
    ((0 : ℕ) : ℝ) / ((1 : ℕ) : ℝ) ≤ sigmoid (-X) ∧
      sigmoid (-X) ≤ ((1 : ℕ) : ℝ) / ((2 ^ 128 : ℕ) : ℝ) := by
  have hbig := two_pow_le_exp hX
  have hE := Real.exp_pos X
  rw [cast_two_pow_128, Nat.cast_one, Nat.cast_zero, zero_div, sigmoid_neg]
  generalize hN : (2 : ℝ) ^ 128 = N at hbig ⊢
  have hN0 : 0 < N := by rw [← hN]; positivity
  refine ⟨by positivity, ?_⟩
  rw [div_le_div_iff₀ (by positivity) hN0]
  linarith

/-! ### The enclosure of exp x -/

/-- **The exp enclosure is sound**: lo ≤ exp x for every finite code, and exp x ≤ hi unless x ≥ 128
(where `expEnclV` has no upper end), given a positive upper denominator. -/
theorem expEnclV_sound (c : ℕ) (hpos : 0 < (expEnclV c).2.2.2) :
    ((expEnclV c).1 : ℝ) / (expEnclV c).2.1 ≤ Real.exp (bf16val c) ∧
      (¬ (sgn c = 0 ∧ 133 < ef c) →
        Real.exp (bf16val c) ≤ ((expEnclV c).2.2.1 : ℝ) / (expEnclV c).2.2.2) := by
  set X : ℝ := (magU c : ℝ) / 2 ^ 133 with hX
  have hX0 : 0 ≤ X := by positivity
  rw [bf16val_cases, ← hX]
  by_cases hm : magU c = 0
  · have hX' : X = 0 := by rw [hX, hm]; simp
    simp only [expEnclV, hm, ↓reduceIte] at hpos ⊢
    rw [hX']
    split_ifs <;> simp
  · by_cases he : ef c ≤ 133
    · obtain ⟨hlq, hhq, hlo, hhi⟩ := small_encl c he
      have henc : expEnclV c = match expEncl (numK c).1 (numK c).2 with
          | (lp, lq, hp, hq) => if sgn c = 0 then (lp, lq, hp, hq) else (hq, hp, lq, lp) := by
        simp only [expEnclV, hm, he, ↓reduceIte]
      rw [henc] at hpos ⊢
      rcases hee : expEncl (numK c).1 (numK c).2 with ⟨lp, lq, hp, hq⟩
      rw [hee] at hlq hhq hlo hhi hpos
      simp only at hlq hhq hlo hhi hpos ⊢
      rw [← hX] at hlo hhi
      have hlq' : (0 : ℝ) < lq := by exact_mod_cast hlq
      have hhq' : (0 : ℝ) < hq := by exact_mod_cast hhq
      have hE := Real.exp_pos X
      split_ifs with hs
      · exact ⟨hlo, fun _ => hhi⟩
      · simp only [hs, ↓reduceIte] at hpos
        have hlp' : (0 : ℝ) < lp := by exact_mod_cast hpos
        have hhp' : (0 : ℝ) < hp := by
          have h1 : (0 : ℝ) < hp / hq := lt_of_lt_of_le hE hhi
          exact (div_pos_iff_of_pos_right hhq').mp h1
        rw [le_div_iff₀ hhq'] at hhi
        rw [div_le_iff₀ hlq'] at hlo
        rw [Real.exp_neg, inv_eq_one_div]
        constructor
        · rw [div_le_div_iff₀ hhp' hE]
          linarith
        · intro _
          rw [div_le_div_iff₀ hE hlp']
          linarith
    · have h128 := large_mag c he
      rw [← hX] at h128
      simp only [expEnclV, hm, he, ↓reduceIte] at hpos ⊢
      split_ifs with hs
      · exact ⟨exp_big_pos h128, fun h => absurd ⟨hs, by omega⟩ h⟩
      · exact ⟨(exp_big_neg h128).1, fun _ => (exp_big_neg h128).2⟩

/-! ### The enclosure of sigmoid x -/

/-- **The sigmoid enclosure is sound**: lo ≤ sigmoid x ≤ hi for every finite code. -/
theorem sigEncl_sound (c : ℕ) :
    ((sigEncl c).1 : ℝ) / (sigEncl c).2.1 ≤ sigmoid (bf16val c) ∧
      sigmoid (bf16val c) ≤ ((sigEncl c).2.2.1 : ℝ) / (sigEncl c).2.2.2 := by
  set X : ℝ := (magU c : ℝ) / 2 ^ 133 with hX
  have hX0 : 0 ≤ X := by positivity
  rw [bf16val_cases, ← hX]
  by_cases hm : magU c = 0
  · have hX' : X = 0 := by rw [hX, hm]; simp
    simp only [sigEncl, hm, ↓reduceIte]
    rw [hX']
    split_ifs <;> norm_num [sigmoid]
  · by_cases he : ef c ≤ 133
    · obtain ⟨hlq, hhq, hlo, hhi⟩ := small_encl c he
      have henc : sigEncl c = match expEncl (numK c).1 (numK c).2 with
          | (lp, lq, hp, hq) =>
            if sgn c = 0 then (lp, lp + lq, hp, hp + hq) else (hq, hq + hp, lq, lq + lp) := by
        simp only [sigEncl, hm, he, ↓reduceIte]
      rw [henc]
      rcases hee : expEncl (numK c).1 (numK c).2 with ⟨lp, lq, hp, hq⟩
      rw [hee] at hlq hhq hlo hhi
      simp only at hlq hhq hlo hhi ⊢
      rw [← hX] at hlo hhi
      have hlq' : (0 : ℝ) < lq := by exact_mod_cast hlq
      have hhq' : (0 : ℝ) < hq := by exact_mod_cast hhq
      have hE := Real.exp_pos X
      split_ifs with hs
      · obtain ⟨b1, b2⟩ := pos_branch (a := 1) (K := 1) (by norm_num) (by norm_num)
          (by positivity) hlq' (by positivity) hhq' hE hlo hhi
        rw [sigmoid_of_nonneg]
        push_cast
        simpa using And.intro b1 b2
      · obtain ⟨b1, b2⟩ := neg_branch (a := 1) (K := 1) (by norm_num) (by norm_num)
          (by positivity) hlq' (by positivity) hhq' hE hlo hhi
        rw [sigmoid_neg]
        push_cast
        simpa using And.intro b1 b2
    · have h128 := large_mag c he
      rw [← hX] at h128
      simp only [sigEncl, hm, he, ↓reduceIte]
      split_ifs with hs
      · exact sig_big_pos h128
      · exact sig_big_neg h128

/-! ### From the Boolean checkers to the real inequalities -/

/-- `ovfOK p q`: p / q is at least the overflow threshold 511 · 2^119 = 2^128 - 2^119. -/
theorem ovfOK_real {p q : ℕ} (hq : 0 < q) (h : ovfOK p q = true) :
    (511 * 2 ^ 119 : ℝ) ≤ (p : ℝ) / q := by
  unfold ovfOK at h
  rw [decide_eq_true_eq] at h
  have hq' : (0 : ℝ) < q := by exact_mod_cast hq
  rw [le_div_iff₀ hq']
  exact_mod_cast h

theorem rho_real {rn rd : ℕ} (hρ : rn ≤ 256 * rd) : (rn : ℝ) ≤ 2 ^ 8 * rd := by
  have : ((rn : ℕ) : ℝ) ≤ ((256 * rd : ℕ) : ℝ) := by exact_mod_cast hρ
  push_cast at this
  linarith

/-- **Soundness of the exp entry checker.** A finite code that passes `checkExp rn rd` (with
rn ≤ 2^8 rd) has the entry +Inf and exp x at least the overflow threshold, or a finite entry t with
rd · |bf16val t - exp x| ≤ rn · (2^-8 exp x + 2^-120), x = bf16val c. -/
theorem checkExp_sound {rn rd c : ℕ} (hρ : rn ≤ 256 * rd) (hfin : isFin c = true)
    (h : checkExp rn rd c = true) :
    (expTable c = posInf ∧ (511 * 2 ^ 119 : ℝ) ≤ Real.exp (bf16val c)) ∨
      (isFin (expTable c) = true ∧
        (rd : ℝ) * |bf16val (expTable c) - Real.exp (bf16val c)| ≤
          rn * (Real.exp (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120)) := by
  unfold checkExp at h
  rw [hfin] at h
  have hs := expEnclV_sound c
  rcases he : expEnclV c with ⟨lp, lq, hp, hq⟩
  rw [he] at hs h
  simp only [Bool.not_true, Bool.false_or, Bool.and_eq_true, decide_eq_true_eq, Bool.or_eq_true,
    beq_iff_eq] at h hs
  obtain ⟨⟨hlq, hhq⟩, hcase⟩ := h
  obtain ⟨hlo, hhi⟩ := hs hhq
  rcases hcase with ⟨hinf, hovf⟩ | ⟨⟨⟨⟨hft, hsg⟩, hD⟩, hok1⟩, hok2⟩
  · exact Or.inl ⟨hinf, le_trans (ovfOK_real hlq hovf) hlo⟩
  · refine Or.inr ⟨hft, ?_⟩
    have hhi' := hhi (by omega)
    rw [bf16val_of_sgn0 hsg]
    have A := (okAt_real hlq hok1).1
    have B := (okAt_real hhq hok2).2
    exact between (by positivity) (by positivity) (rho_real hρ) hlo hhi' A B

/-- **Soundness of the sigmoid entry checker.** A finite code that passes `checkSig rn rd` has a
finite entry t with rd · |bf16val t - sigmoid x| ≤ rn · (2^-8 sigmoid x + 2^-120). -/
theorem checkSig_sound {rn rd c : ℕ} (hρ : rn ≤ 256 * rd) (hfin : isFin c = true)
    (h : checkSig rn rd c = true) :
    isFin (sigTable c) = true ∧
      (rd : ℝ) * |bf16val (sigTable c) - sigmoid (bf16val c)| ≤
        rn * (sigmoid (bf16val c) / 2 ^ 8 + 1 / 2 ^ 120) := by
  unfold checkSig at h
  rw [hfin] at h
  obtain ⟨hlo, hhi⟩ := sigEncl_sound c
  rcases he : sigEncl c with ⟨lp, lq, hp, hq⟩
  rw [he] at hlo hhi h
  simp only [Bool.not_true, Bool.false_or, Bool.and_eq_true, decide_eq_true_eq, beq_iff_eq] at h hlo hhi
  obtain ⟨⟨⟨⟨⟨hlq, hhq⟩, hft⟩, hsg⟩, hok1⟩, hok2⟩ := h
  refine ⟨hft, ?_⟩
  rw [bf16val_of_sgn0 hsg]
  have A := (okAt_real hlq hok1).1
  have B := (okAt_real hhq hok2).2
  exact between (by positivity) (by positivity) (rho_real hρ) hlo hhi A B

end ZkReal
