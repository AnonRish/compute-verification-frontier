/-
The real-analysis half of the bf16 SiLU table theorem (Phase 4, Step 4.1).

`silu x = x / (1 + Real.exp (-x))` is the real function (Mathlib's `Real.exp`), `bf16val c` the
real value of a finite bf16 code (`bf16val_ieee`: the IEEE 754 formula). This file proves, for
every code, that the rational enclosure `ZkResearch.Bf16.encl c` of the core package contains
|silu (bf16val c)| (`encl_sound`), and that a code passing the Boolean entry checker
`ZkResearch.Bf16.checkCode rn rd` has a table entry within rn/rd · (2^-8 |silu x| + 2^-120) of
silu x (`checkCode_sound`). The checker itself is evaluated on all 65,536 codes by the kernel in
`ZkReal.AllCodes`; `ZkReal.Theorem` puts the two together.

Ingredients from Mathlib: `Real.sum_le_exp_of_nonneg` (Taylor polynomial ≤ exp on [0, ∞)),
`Real.exp_bound'` (Taylor remainder on [0, 1]), `Real.exp_nat_mul`, `Real.add_one_le_exp`,
`Real.exp_one_gt_d9` (e > 2.7182818283).
-/
import Mathlib.Analysis.Complex.ExponentialBounds
import ZkResearch.Bf16

namespace ZkReal

open ZkResearch.Bf16

/- The enclosure of the x ≥ 128 branch mentions the literal 2^399. With the default threshold
(256) the elaborator refuses to evaluate such a power with GMP and unfolds it step by step instead
(maximum recursion depth); 512 lets it evaluate. An elaboration option only: the kernel checks
every proof term the same way whatever its value. -/
set_option exponentiation.threshold 512

/-- SiLU on the reals. -/
noncomputable def silu (x : ℝ) : ℝ := x / (1 + Real.exp (-x))

/-- The real value of a finite bf16 code: the sign bit applied to `magU c` units of 2^-133. -/
noncomputable def bf16val (c : ℕ) : ℝ :=
  if sgn c = 0 then (magU c : ℝ) / 2 ^ 133 else -((magU c : ℝ) / 2 ^ 133)

/-- `bf16val` is the IEEE 754 value of a finite code: (-1)^s · 2^-126 · M/128 (subnormal, E = 0)
or (-1)^s · 2^(E-127) · (1 + M/128) (normal). -/
theorem bf16val_ieee (c : ℕ) :
    bf16val c = (if sgn c = 0 then (1 : ℝ) else -1) *
      (if ef c = 0 then (mf c : ℝ) / 128 / 2 ^ 126
       else (1 + (mf c : ℝ) / 128) * 2 ^ ef c / 2 ^ 127) := by
  have hmag : (magU c : ℝ) / 2 ^ 133 =
      if ef c = 0 then (mf c : ℝ) / 128 / 2 ^ 126
      else (1 + (mf c : ℝ) / 128) * 2 ^ ef c / 2 ^ 127 := by
    unfold magU
    split_ifs with h
    · field_simp
      norm_num
    · obtain ⟨e, he⟩ : ∃ e, ef c = e + 1 := ⟨ef c - 1, by omega⟩
      rw [he, Nat.add_sub_cancel]
      push_cast
      field_simp
      ring
  unfold bf16val
  rw [hmag]
  split_ifs <;> ring

theorem bf16val_one : bf16val 0x3F80 = 1 := by
  norm_num [bf16val, magU, sgn, ef, mf]

theorem bf16val_neg_two : bf16val 0xC000 = -2 := by
  norm_num [bf16val, magU, sgn, ef, mf]

/-! ### SiLU -/

theorem silu_nonneg {x : ℝ} (hx : 0 ≤ x) : 0 ≤ silu x :=
  div_nonneg hx (by positivity)

theorem silu_nonpos {x : ℝ} (hx : x ≤ 0) : silu x ≤ 0 :=
  div_nonpos_iff.mpr (Or.inr ⟨hx, by positivity⟩)

theorem silu_pos {x : ℝ} (hx : 0 < x) : 0 < silu x :=
  div_pos hx (by positivity)

theorem silu_neg {x : ℝ} (hx : x < 0) : silu x < 0 :=
  div_neg_of_neg_of_pos hx (by positivity)

theorem abs_silu_of_nonneg {X : ℝ} (hX : 0 ≤ X) :
    |silu X| = X * Real.exp X / (Real.exp X + 1) := by
  rw [abs_of_nonneg (silu_nonneg hX), silu, Real.exp_neg]
  have := Real.exp_pos X
  field_simp

theorem abs_silu_neg {X : ℝ} (hX : 0 ≤ X) : |silu (-X)| = X / (1 + Real.exp X) := by
  rw [abs_of_nonpos (silu_nonpos (by linarith)), silu, neg_neg]
  ring

/-! ### Exact rational bounds on exp -/

/-- `taylor a b n = (p, q)`: q = b^n · n! and p = q · Σ_{j ≤ n} (a/b)^j / j!. -/
theorem taylor_spec (a b : ℕ) (hb : 0 < b) : ∀ n : ℕ,
    (taylor a b n).2 = b ^ n * n.factorial ∧
      ((taylor a b n).1 : ℝ) = ((taylor a b n).2 : ℝ) *
        ∑ j ∈ Finset.range (n + 1), ((a : ℝ) / b) ^ j / (j.factorial : ℝ)
  | 0 => by simp [taylor]
  | n + 1 => by
    obtain ⟨ih2, ih1⟩ := taylor_spec a b hb n
    rcases h : taylor a b n with ⟨p, q⟩
    rw [h] at ih1 ih2
    simp only at ih1 ih2
    have ht : taylor a b (n + 1) = (p * b * (n + 1) + a ^ (n + 1), q * b * (n + 1)) := by
      simp only [taylor, h]
    rw [ht]
    simp only
    subst ih2
    constructor
    · rw [pow_succ, Nat.factorial_succ]
      ring
    · have hb' : (b : ℝ) ≠ 0 := by exact_mod_cast hb.ne'
      have hf : (n.factorial : ℝ) ≠ 0 := by positivity
      rw [Finset.sum_range_succ]
      push_cast at ih1 ⊢
      rw [ih1, Nat.factorial_succ]
      push_cast
      set S := ∑ j ∈ Finset.range (n + 1), ((a : ℝ) / b) ^ j / (j.factorial : ℝ)
      rw [div_pow]
      field_simp
      ring

/-- The bounds of `expBounds` enclose exp(a/b) when 0 ≤ a/b ≤ 1. -/
theorem expBounds_spec (a b : ℕ) (hb : 0 < b) (hab : a ≤ b) :
    0 < (expBounds a b).2.1 ∧ 0 < (expBounds a b).2.2.2 ∧
      ((expBounds a b).1 : ℝ) / (expBounds a b).2.1 ≤ Real.exp ((a : ℝ) / b) ∧
      Real.exp ((a : ℝ) / b) ≤ ((expBounds a b).2.2.1 : ℝ) / (expBounds a b).2.2.2 := by
  obtain ⟨h2, h1⟩ := taylor_spec a b hb DEG
  unfold expBounds
  rcases h : taylor a b DEG with ⟨p, q⟩
  rw [h] at h1 h2
  simp only [DEG] at h1 h2 ⊢
  subst h2
  have hb' : (0 : ℝ) < b := by exact_mod_cast hb
  set S : ℝ := ∑ j ∈ Finset.range (11 + 1), ((a : ℝ) / b) ^ j / (j.factorial : ℝ) with hS
  have hy0 : (0 : ℝ) ≤ (a : ℝ) / b := by positivity
  have hy1 : (a : ℝ) / b ≤ 1 := by
    rw [div_le_one hb']
    exact_mod_cast hab
  have hq : (0 : ℝ) < ((b ^ 11 * Nat.factorial 11 : ℕ) : ℝ) := by positivity
  refine ⟨by positivity, by positivity, ?_, ?_⟩
  · rw [h1, mul_div_cancel_left₀ _ hq.ne']
    exact Real.sum_le_exp_of_nonneg hy0 12
  · have hub := Real.exp_bound' hy0 hy1 (n := 12) (by norm_num)
    refine le_trans hub (le_of_eq ?_)
    have hf11 : ((Nat.factorial 11 : ℕ) : ℝ) = 39916800 := by norm_num [Nat.factorial]
    have hf12 : ((Nat.factorial 12 : ℕ) : ℝ) = 479001600 := by norm_num [Nat.factorial]
    push_cast at h1 ⊢
    rw [h1]
    rw [hf11, hf12]
    field_simp
    ring

/-- The bounds of `expEncl a k` enclose exp(a / 2^k) for a < 256. -/
theorem expEncl_spec (a k : ℕ) (ha : a < 256) :
    0 < (expEncl a k).2.1 ∧ 0 < (expEncl a k).2.2.2 ∧
      ((expEncl a k).1 : ℝ) / (expEncl a k).2.1 ≤ Real.exp ((a : ℝ) / 2 ^ k) ∧
      Real.exp ((a : ℝ) / 2 ^ k) ≤ ((expEncl a k).2.2.1 : ℝ) / (expEncl a k).2.2.2 := by
  unfold expEncl
  set s := 9 - k with hs
  have hb : 0 < 2 ^ (k + s) := by positivity
  have hab : a ≤ 2 ^ (k + s) := by
    have : 2 ^ 9 ≤ 2 ^ (k + s) := Nat.pow_le_pow_right (by norm_num) (by omega)
    omega
  obtain ⟨hlq, hhq, hlo, hhi⟩ := expBounds_spec a (2 ^ (k + s)) hb hab
  rcases h : expBounds a (2 ^ (k + s)) with ⟨lp, lq, hp, hq⟩
  rw [h] at hlq hhq hlo hhi
  simp only at hlq hhq hlo hhi ⊢
  have hx : (a : ℝ) / 2 ^ k = ((2 ^ s : ℕ) : ℝ) * ((a : ℝ) / ((2 ^ (k + s) : ℕ) : ℝ)) := by
    push_cast
    rw [pow_add]
    field_simp
  rw [hx, Real.exp_nat_mul]
  refine ⟨by positivity, by positivity, ?_, ?_⟩
  · push_cast
    rw [← div_pow]
    exact pow_le_pow_left₀ (by positivity) (by exact_mod_cast hlo) _
  · push_cast
    rw [← div_pow]
    exact pow_le_pow_left₀ (Real.exp_pos _).le (by exact_mod_cast hhi) _

/-- |x| = a / 2^k for a code with exponent field at most 133, and a < 256. -/
theorem numK_spec (c : ℕ) (he : ef c ≤ 133) :
    (numK c).1 < 256 ∧ (magU c : ℝ) / 2 ^ 133 = ((numK c).1 : ℝ) / 2 ^ (numK c).2 := by
  have hm : mf c < 128 := Nat.mod_lt _ (by norm_num)
  unfold numK magU
  split_ifs with h0
  · exact ⟨by omega, rfl⟩
  · refine ⟨by omega, ?_⟩
    have hpow : (2 : ℝ) ^ (ef c - 1) * 2 ^ (134 - ef c) = 2 ^ 133 := by
      rw [← pow_add]
      congr 1
      omega
    push_cast
    rw [div_eq_div_iff (by positivity) (by positivity), mul_assoc, hpow]

/-! ### The enclosure of |silu x| -/

theorem pos_branch {a K lp lq hp hq E : ℝ} (ha : 0 ≤ a) (hK : 0 < K) (hlp : 0 ≤ lp)
    (hlq : 0 < lq) (hhp : 0 ≤ hp) (hhq : 0 < hq) (hE : 0 < E) (hlo : lp / lq ≤ E)
    (hhi : E ≤ hp / hq) :
    a * lp / (K * (lp + lq)) ≤ a * E / (K * (E + 1)) ∧
      a * E / (K * (E + 1)) ≤ a * hp / (K * (hp + hq)) := by
  rw [div_le_iff₀ hlq] at hlo
  rw [le_div_iff₀ hhq] at hhi
  have haK : 0 ≤ a * K := by positivity
  constructor
  · rw [div_le_div_iff₀ (by positivity) (by positivity)]
    nlinarith [mul_le_mul_of_nonneg_left hlo haK]
  · rw [div_le_div_iff₀ (by positivity) (by positivity)]
    nlinarith [mul_le_mul_of_nonneg_left hhi haK]

theorem neg_branch {a K lp lq hp hq E : ℝ} (ha : 0 ≤ a) (hK : 0 < K) (hlp : 0 ≤ lp)
    (hlq : 0 < lq) (hhp : 0 ≤ hp) (hhq : 0 < hq) (hE : 0 < E) (hlo : lp / lq ≤ E)
    (hhi : E ≤ hp / hq) :
    a * hq / (K * (hq + hp)) ≤ a / (K * (1 + E)) ∧
      a / (K * (1 + E)) ≤ a * lq / (K * (lq + lp)) := by
  rw [div_le_iff₀ hlq] at hlo
  rw [le_div_iff₀ hhq] at hhi
  have haK : 0 ≤ a * K := by positivity
  constructor
  · rw [div_le_div_iff₀ (by positivity) (by positivity)]
    nlinarith [mul_le_mul_of_nonneg_left hhi haK]
  · rw [div_le_div_iff₀ (by positivity) (by positivity)]
    nlinarith [mul_le_mul_of_nonneg_left hlo haK]

/-- For x ≥ 0: x⁴ / (x³ + 6) ≤ silu x ≤ x (from exp x ≥ x³/6). -/
theorem large_pos_branch {X : ℝ} (hX : 0 < X) :
    X ^ 4 / (X ^ 3 + 6) ≤ X * Real.exp X / (Real.exp X + 1) ∧
      X * Real.exp X / (Real.exp X + 1) ≤ X := by
  have hE := Real.exp_pos X
  have h3 : X ^ 3 / 6 ≤ Real.exp X := by
    have hs := Real.sum_le_exp_of_nonneg hX.le 4
    simp only [Finset.sum_range_succ, Finset.sum_range_zero, Nat.factorial] at hs
    norm_num at hs
    nlinarith [sq_nonneg X, pow_pos hX 3]
  constructor
  · rw [div_le_div_iff₀ (by positivity) (by positivity)]
    nlinarith [mul_le_mul_of_nonneg_left h3 (pow_pos hX 4).le, pow_pos hX 4]
  · rw [div_le_iff₀ (by positivity)]
    nlinarith

/-- For x ≥ 128: |silu (-x)| = x / (1 + exp x) ≤ 2^-130 (exp x ≥ (x/4 + 1) · e^96, e^8 ≥ 2048). -/
theorem large_neg_branch {X : ℝ} (hX : 128 ≤ X) : X / (1 + Real.exp X) ≤ 1 / 2 ^ 130 := by
  have h8 : (2048 : ℝ) ≤ Real.exp 8 := by
    have h1 := Real.exp_one_gt_d9
    have h2 : (2.7182818283 : ℝ) ^ 8 ≤ Real.exp 1 ^ 8 := pow_le_pow_left₀ (by norm_num) h1.le 8
    rw [Real.exp_one_pow] at h2
    norm_num at h2 ⊢
    linarith
  have h96 : (2 : ℝ) ^ 132 ≤ Real.exp 96 := by
    have : Real.exp 96 = Real.exp 8 ^ 12 := by
      rw [← Real.exp_nat_mul]
      norm_num
    rw [this]
    calc (2 : ℝ) ^ 132 = 2048 ^ 12 := by norm_num
      _ ≤ Real.exp 8 ^ 12 := pow_le_pow_left₀ (by norm_num) h8 12
  have hq : (2 : ℝ) ^ 132 ≤ Real.exp (3 * X / 4) :=
    le_trans h96 (Real.exp_le_exp.mpr (by linarith))
  have hl : X / 4 + 1 ≤ Real.exp (X / 4) := by
    have := Real.add_one_le_exp (X / 4)
    linarith
  have hsplit : Real.exp X = Real.exp (X / 4) * Real.exp (3 * X / 4) := by
    rw [← Real.exp_add]
    ring_nf
  have hE : (X / 4 + 1) * 2 ^ 132 ≤ Real.exp X := by
    rw [hsplit]
    exact mul_le_mul hl hq (by positivity) (by positivity)
  rw [div_le_div_iff₀ (by positivity) (by positivity)]
  nlinarith [hE]

/-- The x > 0, x ≥ 128 branch of `encl` (m = magU c, x = m · 2^-133), on the tuple's own terms. -/
theorem large_pos_encl (m : ℕ) (hm : 2 ^ 140 ≤ m) :
    ((m ^ 4 : ℕ) : ℝ) / ((2 ^ 133 * (m ^ 3 + 6 * 2 ^ 399) : ℕ) : ℝ) ≤
        (m : ℝ) / 2 ^ 133 * Real.exp ((m : ℝ) / 2 ^ 133) / (Real.exp ((m : ℝ) / 2 ^ 133) + 1) ∧
      (m : ℝ) / 2 ^ 133 * Real.exp ((m : ℝ) / 2 ^ 133) / (Real.exp ((m : ℝ) / 2 ^ 133) + 1) ≤
        ((m : ℕ) : ℝ) / ((2 ^ 133 : ℕ) : ℝ) := by
  have hm0 : (0 : ℝ) < m := by
    have h0 : 0 < m := lt_of_lt_of_le (Nat.two_pow_pos 140) hm
    exact_mod_cast h0
  obtain ⟨X, hX⟩ : ∃ X : ℝ, X = (m : ℝ) / 2 ^ 133 := ⟨_, rfl⟩
  have hXpos : 0 < X := by
    rw [hX]
    positivity
  have e1 : ((m ^ 4 : ℕ) : ℝ) / ((2 ^ 133 * (m ^ 3 + 6 * 2 ^ 399) : ℕ) : ℝ) =
      X ^ 4 / (X ^ 3 + 6) := by
    rw [hX, div_eq_div_iff (by positivity) (by positivity)]
    push_cast
    field_simp
    ring
  have e2 : ((m : ℕ) : ℝ) / ((2 ^ 133 : ℕ) : ℝ) = X := by
    rw [hX]
    norm_num
  rw [e1, e2, ← hX]
  exact large_pos_branch hXpos

/-- The x < 0, |x| ≥ 128 branch of `encl` (m = magU c, |x| = m · 2^-133). -/
theorem large_neg_encl (m : ℕ) (hm : 2 ^ 140 ≤ m) :
    ((0 : ℕ) : ℝ) / ((1 : ℕ) : ℝ) ≤ (m : ℝ) / 2 ^ 133 / (1 + Real.exp ((m : ℝ) / 2 ^ 133)) ∧
      (m : ℝ) / 2 ^ 133 / (1 + Real.exp ((m : ℝ) / 2 ^ 133)) ≤
        ((1 : ℕ) : ℝ) / ((2 ^ 130 : ℕ) : ℝ) := by
  have hX128 : (128 : ℝ) ≤ (m : ℝ) / 2 ^ 133 := by
    rw [le_div_iff₀ (by positivity)]
    have h1 : ((2 ^ 140 : ℕ) : ℝ) ≤ m := by exact_mod_cast hm
    have h2 : ((2 ^ 140 : ℕ) : ℝ) = 128 * 2 ^ 133 := by norm_num
    linarith
  constructor
  · rw [Nat.cast_zero, zero_div]
    positivity
  · have e : ((1 : ℕ) : ℝ) / ((2 ^ 130 : ℕ) : ℝ) = 1 / 2 ^ 130 := by norm_num
    rw [e]
    exact large_neg_branch hX128

/-- **The enclosure is sound**: for every code c, `encl c` = (lp, lq, hp, hq) satisfies
lp/lq ≤ |silu (bf16val c)| ≤ hp/hq. -/
theorem encl_sound (c : ℕ) :
    ((encl c).1 : ℝ) / (encl c).2.1 ≤ |silu (bf16val c)| ∧
      |silu (bf16val c)| ≤ ((encl c).2.2.1 : ℝ) / (encl c).2.2.2 := by
  set X : ℝ := (magU c : ℝ) / 2 ^ 133 with hX
  have hX0 : 0 ≤ X := by positivity
  have habs : |silu (bf16val c)| =
      if sgn c = 0 then X * Real.exp X / (Real.exp X + 1) else X / (1 + Real.exp X) := by
    unfold bf16val
    split_ifs
    · exact abs_silu_of_nonneg hX0
    · exact abs_silu_neg hX0
  rw [habs]
  by_cases hm : magU c = 0
  · have hX' : X = 0 := by rw [hX, hm]; simp
    simp only [encl, hm, ↓reduceIte, hX']
    split_ifs <;> simp
  · by_cases he : ef c ≤ 133
    · obtain ⟨ha, hXa⟩ := numK_spec c he
      have henc : encl c = match numK c with
          | (a, k) => match expEncl a k with
            | (lp, lq, hp, hq) =>
              if sgn c = 0 then (a * lp, 2 ^ k * (lp + lq), a * hp, 2 ^ k * (hp + hq))
              else (a * hq, 2 ^ k * (hq + hp), a * lq, 2 ^ k * (lq + lp)) := by
        simp only [encl, hm, he, ↓reduceIte]
      rw [henc]
      rcases hnk : numK c with ⟨a, k⟩
      rw [hnk] at ha hXa
      simp only at ha hXa ⊢
      obtain ⟨hlq, hhq, hlo, hhi⟩ := expEncl_spec a k ha
      rcases hee : expEncl a k with ⟨lp, lq, hp, hq⟩
      rw [hee] at hlq hhq hlo hhi
      simp only at hlq hhq hlo hhi ⊢
      rw [← hXa] at hlo hhi
      have hlq' : (0 : ℝ) < lq := by exact_mod_cast hlq
      have hhq' : (0 : ℝ) < hq := by exact_mod_cast hhq
      have hK : (0 : ℝ) < 2 ^ k := by positivity
      have hXK : X = (a : ℝ) / 2 ^ k := hXa
      split_ifs with hs
      · obtain ⟨b1, b2⟩ := pos_branch (a := (a : ℝ)) (K := 2 ^ k) (by positivity) hK
          (by positivity) hlq' (by positivity) hhq' (Real.exp_pos X) hlo hhi
        have e : X * Real.exp X / (Real.exp X + 1) = (a : ℝ) * Real.exp X / (2 ^ k * (Real.exp X + 1)) := by
          rw [hXK]; field_simp
        rw [e]
        push_cast
        exact ⟨b1, b2⟩
      · obtain ⟨b1, b2⟩ := neg_branch (a := (a : ℝ)) (K := 2 ^ k) (by positivity) hK
          (by positivity) hlq' (by positivity) hhq' (Real.exp_pos X) hlo hhi
        have e : X / (1 + Real.exp X) = (a : ℝ) / (2 ^ k * (1 + Real.exp X)) := by
          rw [hXK]; field_simp
        rw [e]
        push_cast
        exact ⟨b1, b2⟩
    · have hm140 : 2 ^ 140 ≤ magU c := by
        unfold magU
        rw [ite_eq_right (by omega : ¬ ef c = 0)]
        calc 2 ^ 140 = 128 * 2 ^ 133 := by norm_num
          _ ≤ (128 + mf c) * 2 ^ (ef c - 1) :=
            Nat.mul_le_mul (by omega) (Nat.pow_le_pow_right (by norm_num) (by omega))
      unfold encl
      rw [ite_eq_right hm, ite_eq_right he]
      split_ifs with hs
      · exact large_pos_encl (magU c) hm140
      · exact large_neg_encl (magU c) hm140

/-! ### From the Boolean checker to the real inequality -/

/-- `okAt` at one end p/q of the enclosure, as a pair of real inequalities (T = tm · 2^-133). -/
theorem okAt_real {rn rd tm p q : ℕ} (hq : 0 < q) (h : okAt rn rd tm p q = true) :
    (rd : ℝ) * ((tm : ℝ) / 2 ^ 133 - (p : ℝ) / q) ≤ rn * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) ∧
      (rd : ℝ) * ((p : ℝ) / q - (tm : ℝ) / 2 ^ 133) ≤
        rn * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) := by
  unfold okAt at h
  rw [decide_eq_true_eq] at h
  have hq' : (0 : ℝ) < q := by exact_mod_cast hq
  have hR : (0 : ℝ) ≤ rn * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) := by positivity
  have hrd : (0 : ℝ) ≤ rd := by positivity
  have key : (rd : ℝ) * ((tm : ℝ) * q - p * 2 ^ 133) ≤ rn * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) ∧
      (rd : ℝ) * ((p : ℝ) * 2 ^ 133 - tm * q) ≤ rn * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) := by
    split_ifs at h with hle
    · have hle' : (tm : ℝ) * q ≤ p * 2 ^ 133 := by exact_mod_cast hle
      have h' : (rd : ℝ) * ((p : ℝ) * 2 ^ 133 - tm * q) ≤ rn * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) := by
        have h1 := (Nat.cast_le (α := ℝ)).mpr h
        rw [Nat.cast_mul, Nat.cast_sub hle] at h1
        push_cast at h1
        linarith
      clear h
      have hneg : (rd : ℝ) * ((tm : ℝ) * q - p * 2 ^ 133) ≤ 0 :=
        mul_nonpos_iff.mpr (Or.inl ⟨hrd, by linarith⟩)
      exact ⟨by linarith, h'⟩
    · have hle2 : p * 2 ^ 133 ≤ tm * q := by omega
      have hle' : (p : ℝ) * 2 ^ 133 ≤ tm * q := by exact_mod_cast hle2
      have h' : (rd : ℝ) * ((tm : ℝ) * q - p * 2 ^ 133) ≤ rn * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) := by
        have h1 := (Nat.cast_le (α := ℝ)).mpr h
        rw [Nat.cast_mul, Nat.cast_sub hle2] at h1
        push_cast at h1
        linarith
      clear h
      have hneg : (rd : ℝ) * ((p : ℝ) * 2 ^ 133 - tm * q) ≤ 0 :=
        mul_nonpos_iff.mpr (Or.inl ⟨hrd, by linarith⟩)
      exact ⟨h', by linarith⟩
  have e1 : (rd : ℝ) * ((tm : ℝ) / 2 ^ 133 - (p : ℝ) / q) =
      ((rd : ℝ) * ((tm : ℝ) * q - p * 2 ^ 133)) / (q * 2 ^ 133) := by
    field_simp
  have e2 : (rd : ℝ) * ((p : ℝ) / q - (tm : ℝ) / 2 ^ 133) =
      ((rd : ℝ) * ((p : ℝ) * 2 ^ 133 - tm * q)) / (q * 2 ^ 133) := by
    field_simp
  have e3 : (rn : ℝ) * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) =
      ((rn : ℝ) * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13)) / (q * 2 ^ 133) := by
    field_simp
  rw [e1, e2, e3]
  exact ⟨div_le_div_of_nonneg_right key.1 (by positivity),
    div_le_div_of_nonneg_right key.2 (by positivity)⟩

/-- If the bound holds at both ends of [lo, hi] it holds at every V in between
(V ↦ rn (2^-8 V + 2^-120) - rd |T - V| is concave; needs rn ≤ 2^8 rd). -/
theorem between {rn rd T lo hi V : ℝ} (hrn : 0 ≤ rn) (hrd : 0 ≤ rd) (hρ : rn ≤ 2 ^ 8 * rd)
    (hlo : lo ≤ V) (hhi : V ≤ hi)
    (A : rd * (T - lo) ≤ rn * (lo / 2 ^ 8 + 1 / 2 ^ 120))
    (B : rd * (hi - T) ≤ rn * (hi / 2 ^ 8 + 1 / 2 ^ 120)) :
    rd * |T - V| ≤ rn * (V / 2 ^ 8 + 1 / 2 ^ 120) := by
  rcases le_total V T with h | h
  · rw [abs_of_nonneg (by linarith)]
    nlinarith [mul_nonneg hrd (sub_nonneg.mpr hlo), mul_nonneg hrn (sub_nonneg.mpr hlo)]
  · rw [abs_of_nonpos (by linarith)]
    nlinarith [mul_nonneg (sub_nonneg.mpr hhi) (by linarith : (0 : ℝ) ≤ rd - rn / 2 ^ 8)]

/-- With the entry's sign equal to the input's (or the entry ±0), the error is the distance
between the magnitudes. -/
theorem abs_diff_eq (c t : ℕ) (hs : magU t = 0 ∨ sgn t = sgn c) :
    |bf16val t - silu (bf16val c)| = abs ((magU t : ℝ) / 2 ^ 133 - |silu (bf16val c)|) := by
  have hX0 : (0 : ℝ) ≤ (magU c : ℝ) / 2 ^ 133 := by positivity
  rcases hs with h0 | hst
  · have ht : bf16val t = 0 := by
      unfold bf16val
      simp [h0]
    rw [ht, h0]
    simp
  · have hc : bf16val c = if sgn c = 0 then (magU c : ℝ) / 2 ^ 133
        else -((magU c : ℝ) / 2 ^ 133) := rfl
    have ht : bf16val t = if sgn c = 0 then (magU t : ℝ) / 2 ^ 133
        else -((magU t : ℝ) / 2 ^ 133) := by
      unfold bf16val
      rw [hst]
    rw [hc, ht]
    split_ifs with h
    · rw [abs_of_nonneg (silu_nonneg hX0)]
    · rw [abs_of_nonpos (silu_nonpos (by linarith))]
      rw [show -((magU t : ℝ) / 2 ^ 133) - silu (-((magU c : ℝ) / 2 ^ 133)) =
          -((magU t : ℝ) / 2 ^ 133 - -silu (-((magU c : ℝ) / 2 ^ 133))) by ring, abs_neg]

/-- **Soundness of the entry checker.** A finite code that passes `checkCode rn rd` (with
rn ≤ 2^8 rd) has a finite entry t with rd · |bf16val t - silu x| ≤ rn · (2^-8 |silu x| + 2^-120),
x = bf16val c. -/
theorem checkCode_sound {rn rd c : ℕ} (hρ : rn ≤ 256 * rd) (hfin : isFin c = true)
    (h : checkCode rn rd c = true) :
    isFin (siluTable c) = true ∧
      (rd : ℝ) * |bf16val (siluTable c) - silu (bf16val c)| ≤
        rn * (|silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  unfold checkCode at h
  rw [hfin] at h
  obtain ⟨hlo, hhi⟩ := encl_sound c
  rcases he : encl c with ⟨lp, lq, hp, hq⟩
  rw [he] at hlo hhi h
  simp only [Bool.not_true, Bool.false_or, Bool.and_eq_true, decide_eq_true_eq, Bool.or_eq_true,
    beq_iff_eq] at h hlo hhi
  obtain ⟨⟨⟨⟨⟨hlq, hhq⟩, hft⟩, hsg⟩, hok1⟩, hok2⟩ := h
  refine ⟨hft, ?_⟩
  rw [abs_diff_eq c (siluTable c) hsg]
  have A := (okAt_real hlq hok1).1
  have B := (okAt_real hhq hok2).2
  have hρ' : (rn : ℝ) ≤ 2 ^ 8 * rd := by
    have : ((rn : ℕ) : ℝ) ≤ ((256 * rd : ℕ) : ℝ) := by exact_mod_cast hρ
    push_cast at this
    linarith
  exact between (by positivity) (by positivity) hρ' hlo hhi A B

end ZkReal
