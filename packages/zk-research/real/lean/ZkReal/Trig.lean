/-
Soundness of the bf16 `cos` and `sin` enclosures and entry checkers of `ZkResearch.Bf16Trig`
(Phase 4, Priority B), against Mathlib's `Real.cos` and `Real.sin`:

* `pi_gt_PIL`, `pi_lt_PIH`: PIL · 2^-180 < π < PIH · 2^-180 (`ZkReal.PiBounds`);
* `trigRed_spec`: `trigRed` bounds |ρ| for ρ = |x| - k π/2, and gives its sign;
* `gtay_spec`: `gtay a b n` is the Taylor sum Σ_{m ≤ n} (i a/b)^m / m! of exp (i a/b), times b^n n!;
* `taylor16`: cos y and sin y are within y^16 · 17 / (16! · 16) of the real and imaginary parts of the sum to m = 15,
  for 0 ≤ y ≤ 1 (Mathlib's `Complex.exp_bound`);
* `trigEncl_spec`: `trigEncl RL RH` encloses cos u and sin u for every u in [RL, RH] · 2^-314 (with the 1-Lipschitz
  bounds `Real.abs_cos_sub_cos_le`, `Real.abs_sin_sub_sin_le`);
* `reduce_cos`, `reduce_sin`: cos and sin of ρ + k π/2 by k mod 4;
* `cosEnclOf_spec`, `sinEnclOf_spec`: the signed enclosures for any k, with k and the reduction as variables (the
  kernel never has to evaluate `trigK` or `trigRed` of a symbolic code);
* `cosEncl_spec`, `sinEncl_spec`: the signed enclosures of cos x and sin x of a finite code;
* `checkEncl_sound`: an entry that passes `checkTrigEntry` against an enclosure of V is near V;
* `checkCos_sound`, `checkSin_sound`: an entry that passes its checker is within ρ (2^-8 |f x| + 2^-120) of f x.
-/
import ZkReal.PiBounds
import ZkReal.Silu
import ZkResearch.Bf16Trig
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Bounds

namespace ZkReal

open ZkResearch.Bf16

/-! ### π -/

-- Elaborating a closed real with a power of 2, such as π's bounds over 2^180 or 2^314, can unfold Mathlib's
-- `Monoid.npow` on ℝ (`npowRec`) to a constructor one factor of 2 at a time, past the default `maxRecDepth` of 512.
-- `maxRecDepth` is an elaboration limit, not an axiom; the kernel checks the proofs as usual.
set_option maxRecDepth 10000 in
theorem pi_gt_PIL : (PIL : ℝ) / 2 ^ 180 < Real.pi := by
  have e : (PIL : ℝ) = 4814476732843393203709993497126042209829944058884299168 := by norm_num [PIL]
  linarith [pi_gt_cvf]

set_option maxRecDepth 10000 in
theorem pi_lt_PIH : Real.pi < (PIH : ℝ) / 2 ^ 180 := by
  have e : (PIH : ℝ) = 4814476732843393203709993497126042209829944058884299425 := by norm_num [PIH]
  linarith [pi_lt_cvf]

/-! ### Range reduction -/

-- 2^313 and 2^314 must be evaluated by `ring` and `linarith` like 2^133 and 2^180.
set_option exponentiation.threshold 1000 in
set_option maxRecDepth 10000 in
/-- **The reduction.** For |x| = M · 2^-133 and ρ = |x| - k π/2: RL · 2^-314 ≤ |ρ| ≤ RH · 2^-314, and ρ ≥ 0 or
ρ ≤ 0 as the flag is false or true. -/
theorem trigRed_spec {M k RL RH : ℕ} {sr : Bool} (h : trigRed M k = some (sr, RL, RH)) :
    (RL : ℝ) / 2 ^ 314 ≤ |(M : ℝ) / 2 ^ 133 - k * (Real.pi / 2)| ∧
      |(M : ℝ) / 2 ^ 133 - k * (Real.pi / 2)| ≤ (RH : ℝ) / 2 ^ 314 ∧
      (sr = false → 0 ≤ (M : ℝ) / 2 ^ 133 - k * (Real.pi / 2)) ∧
      (sr = true → (M : ℝ) / 2 ^ 133 - k * (Real.pi / 2) ≤ 0) := by
  have hk : (0 : ℝ) ≤ k := Nat.cast_nonneg k
  have hL0 : (PIL : ℝ) * 2 ^ 133 ≤ Real.pi * 2 ^ 313 := by
    have h1 := pi_gt_PIL.le
    rw [div_le_iff₀ (by positivity)] at h1
    linarith
  have hH0 : Real.pi * 2 ^ 313 ≤ (PIH : ℝ) * 2 ^ 133 := by
    have h1 := pi_lt_PIH.le
    rw [le_div_iff₀ (by positivity)] at h1
    linarith
  have hL : (k : ℝ) * PIL * 2 ^ 133 ≤ k * Real.pi * 2 ^ 313 := by
    have := mul_le_mul_of_nonneg_left hL0 hk
    linarith
  have hH : (k : ℝ) * Real.pi * 2 ^ 313 ≤ k * PIH * 2 ^ 133 := by
    have := mul_le_mul_of_nonneg_left hH0 hk
    linarith
  have hPP : PIL ≤ PIH := by unfold PIL PIH; omega
  have hρ : ((M : ℝ) / 2 ^ 133 - k * (Real.pi / 2)) * 2 ^ 314 = M * 2 ^ 181 - k * Real.pi * 2 ^ 313 := by
    ring
  have h314 : (0 : ℝ) < 2 ^ 314 := by positivity
  unfold trigRed at h
  split_ifs at h with h1 h2
  · simp only [Option.some.injEq, Prod.mk.injEq] at h
    obtain ⟨rfl, rfl, rfl⟩ := h
    have h1' : k * PIL * 2 ^ 133 ≤ M * 2 ^ 181 :=
      le_trans (Nat.mul_le_mul_right _ (Nat.mul_le_mul_left _ hPP)) h1
    have c1 : (k : ℝ) * PIH * 2 ^ 133 ≤ M * 2 ^ 181 := by exact_mod_cast h1
    have hnn : 0 ≤ (M : ℝ) / 2 ^ 133 - k * (Real.pi / 2) := by
      by_contra hneg
      have := mul_neg_of_neg_of_pos (not_le.mp hneg) h314
      rw [hρ] at this
      linarith
    refine ⟨?_, ?_, fun _ => hnn, fun h => absurd h (by simp)⟩
    · rw [abs_of_nonneg hnn]
      rw [div_le_iff₀ (by positivity)]
      rw [hρ, Nat.cast_sub h1]
      push_cast
      linarith
    · rw [abs_of_nonneg hnn]
      rw [le_div_iff₀ (by positivity)]
      rw [hρ, Nat.cast_sub h1']
      push_cast
      linarith
  · simp only [Option.some.injEq, Prod.mk.injEq] at h
    obtain ⟨rfl, rfl, rfl⟩ := h
    have h2' : M * 2 ^ 181 ≤ k * PIH * 2 ^ 133 :=
      le_trans h2 (Nat.mul_le_mul_right _ (Nat.mul_le_mul_left _ hPP))
    have c2 : (M : ℝ) * 2 ^ 181 ≤ k * PIL * 2 ^ 133 := by exact_mod_cast h2
    have hnp : (M : ℝ) / 2 ^ 133 - k * (Real.pi / 2) ≤ 0 := by
      by_contra hpos
      have := mul_pos (not_le.mp hpos) h314
      rw [hρ] at this
      linarith
    refine ⟨?_, ?_, fun h => absurd h (by simp), fun _ => hnp⟩
    · rw [abs_of_nonpos hnp]
      rw [div_le_iff₀ (by positivity)]
      rw [neg_mul, hρ, Nat.cast_sub h2]
      push_cast
      linarith
    · rw [abs_of_nonpos hnp]
      rw [le_div_iff₀ (by positivity)]
      rw [neg_mul, hρ, Nat.cast_sub h2']
      push_cast
      linarith

/-! ### The Taylor sum of exp (i y) -/

theorem I_pow_mod4 (m : ℕ) : Complex.I ^ m = Complex.I ^ (m % 4) := by
  have h4 : Complex.I ^ 4 = 1 := by
    rw [show (4 : ℕ) = 2 * 2 from rfl, pow_mul, Complex.I_sq]
    norm_num
  conv_lhs => rw [← Nat.div_add_mod m 4, pow_add, pow_mul, h4, one_pow, one_mul]

/-- **`gtay` is the Taylor sum.** `gtay a b n = (pc, nc, ps, ns, q)` with q = b^n n! and
(pc - nc) + i (ps - ns) = q · Σ_{m ≤ n} (i a/b)^m / m!. -/
theorem gtay_spec (a b : ℕ) (hb : 0 < b) : ∀ (n : ℕ) {pc nc ps ns q : ℕ},
    gtay a b n = (pc, nc, ps, ns, q) →
      q = b ^ n * n.factorial ∧
        ((pc : ℂ) - nc + ((ps : ℂ) - ns) * Complex.I) =
          (q : ℂ) * ∑ m ∈ Finset.range (n + 1), ((a : ℂ) / b * Complex.I) ^ m / (m.factorial : ℂ)
  | 0, pc, nc, ps, ns, q, h => by
    simp only [gtay, Prod.mk.injEq] at h
    obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h
    simp
  | n + 1, pc, nc, ps, ns, q, h => by
    rcases hg : gtay a b n with ⟨pc', nc', ps', ns', q'⟩
    obtain ⟨ihq, ihs⟩ := gtay_spec a b hb n hg
    have hb' : (b : ℂ) ≠ 0 := by exact_mod_cast hb.ne'
    have ihq' : (q' : ℂ) = (b : ℂ) ^ n * (n.factorial : ℂ) := by rw [ihq]; push_cast; ring
    set T : ℂ := ((a : ℂ) / b * Complex.I) ^ (n + 1) / ((n + 1).factorial : ℂ) with hT
    have key : (b : ℂ) ^ n * (n.factorial : ℂ) * ((b : ℂ) * ((n : ℂ) + 1)) * T =
        (a : ℂ) ^ (n + 1) * Complex.I ^ (n + 1) := by
      have hF : (((n + 1).factorial : ℕ) : ℂ) ≠ 0 := by exact_mod_cast (Nat.factorial_pos (n + 1)).ne'
      have hB : (b : ℂ) ^ (n + 1) ≠ 0 := pow_ne_zero _ hb'
      have hfac : (((n + 1).factorial : ℕ) : ℂ) = ((n : ℂ) + 1) * (n.factorial : ℂ) := by
        rw [Nat.factorial_succ]; push_cast; ring
      have hD : (b : ℂ) ^ n * (n.factorial : ℂ) * ((b : ℂ) * ((n : ℂ) + 1)) =
          (b : ℂ) ^ (n + 1) * (((n + 1).factorial : ℕ) : ℂ) := by
        rw [hfac]; ring
      have hT' : T = ((a : ℂ) * Complex.I) ^ (n + 1) / (b : ℂ) ^ (n + 1) / (((n + 1).factorial : ℕ) : ℂ) := by
        rw [hT, show (a : ℂ) / b * Complex.I = (a : ℂ) * Complex.I / b by ring, div_pow]
      rw [hD, hT', mul_pow]
      calc (b : ℂ) ^ (n + 1) * (((n + 1).factorial : ℕ) : ℂ) *
            ((a : ℂ) ^ (n + 1) * Complex.I ^ (n + 1) / (b : ℂ) ^ (n + 1) / (((n + 1).factorial : ℕ) : ℂ))
          = (a : ℂ) ^ (n + 1) * Complex.I ^ (n + 1) * ((b : ℂ) ^ (n + 1) / (b : ℂ) ^ (n + 1)) *
            ((((n + 1).factorial : ℕ) : ℂ) / (((n + 1).factorial : ℕ) : ℂ)) := by ring
        _ = (a : ℂ) ^ (n + 1) * Complex.I ^ (n + 1) := by rw [div_self hB, div_self hF, mul_one, mul_one]
    have hI := I_pow_mod4 (n + 1)
    have hq : q' * (b * (n + 1)) = b ^ (n + 1) * (n + 1).factorial := by
      rw [ihq, Nat.factorial_succ, pow_succ]; ring
    simp only [gtay, hg] at h
    split_ifs at h with h0 h1 h2
    · simp only [Prod.mk.injEq] at h
      obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h
      rw [h0, pow_zero] at hI
      refine ⟨hq, ?_⟩
      rw [Finset.sum_range_succ, ← hT]
      push_cast
      linear_combination ((b : ℂ) * ((n : ℂ) + 1)) * ihs - ((b : ℂ) * ((n : ℂ) + 1) * T) * ihq' - key -
        ((a : ℂ) ^ (n + 1)) * hI
    · simp only [Prod.mk.injEq] at h
      obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h
      rw [h1, pow_one] at hI
      refine ⟨hq, ?_⟩
      rw [Finset.sum_range_succ, ← hT]
      push_cast
      linear_combination ((b : ℂ) * ((n : ℂ) + 1)) * ihs - ((b : ℂ) * ((n : ℂ) + 1) * T) * ihq' - key -
        ((a : ℂ) ^ (n + 1)) * hI
    · simp only [Prod.mk.injEq] at h
      obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h
      rw [h2, Complex.I_sq] at hI
      refine ⟨hq, ?_⟩
      rw [Finset.sum_range_succ, ← hT]
      push_cast
      linear_combination ((b : ℂ) * ((n : ℂ) + 1)) * ihs - ((b : ℂ) * ((n : ℂ) + 1) * T) * ihq' - key -
        ((a : ℂ) ^ (n + 1)) * hI
    · simp only [Prod.mk.injEq] at h
      obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h
      have h3 : (n + 1) % 4 = 3 := by omega
      have hI3 : Complex.I ^ 3 = -Complex.I := by
        rw [pow_succ, Complex.I_sq]; ring
      rw [h3, hI3] at hI
      refine ⟨hq, ?_⟩
      rw [Finset.sum_range_succ, ← hT]
      push_cast
      linear_combination ((b : ℂ) * ((n : ℂ) + 1)) * ihs - ((b : ℂ) * ((n : ℂ) + 1) * T) * ihq' - key -
        ((a : ℂ) ^ (n + 1)) * hI

/-- **Taylor bound, degree 15.** For 0 ≤ y ≤ 1, cos y and sin y are within y^16 · 17 / (16! · 16) of the real and
imaginary parts of Σ_{m < 16} (i y)^m / m! (`Complex.exp_bound` at n = 16; 16! · 16 = 334764638208000). -/
theorem taylor16 {y : ℝ} (hy0 : 0 ≤ y) (hy1 : y ≤ 1) :
    |Real.cos y - (∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)).re| ≤
        y ^ 16 * 17 / 334764638208000 ∧
      |Real.sin y - (∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)).im| ≤
        y ^ 16 * 17 / 334764638208000 := by
  have hn : ‖(y : ℂ) * Complex.I‖ = y := by
    rw [norm_mul, Complex.norm_I, mul_one, Complex.norm_real, Real.norm_eq_abs, abs_of_nonneg hy0]
  have hb := Complex.exp_bound (x := (y : ℂ) * Complex.I) (by rw [hn]; exact hy1) (n := 16) (by norm_num)
  have hb' : ‖Complex.exp ((y : ℂ) * Complex.I) -
      ∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)‖ ≤
        y ^ 16 * 17 / 334764638208000 := by
    refine hb.trans (le_of_eq ?_)
    rw [hn]
    norm_num [Nat.factorial]
    ring
  constructor
  · calc |Real.cos y - (∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)).re|
        = |(Complex.exp ((y : ℂ) * Complex.I) -
            ∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)).re| := by
          rw [Complex.sub_re, Complex.exp_ofReal_mul_I_re]
      _ ≤ _ := Complex.abs_re_le_norm _
      _ ≤ _ := hb'
  · calc |Real.sin y - (∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)).im|
        = |(Complex.exp ((y : ℂ) * Complex.I) -
            ∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)).im| := by
          rw [Complex.sub_im, Complex.exp_ofReal_mul_I_im]
      _ ≤ _ := Complex.abs_im_le_norm _
      _ ≤ _ := hb'

/-! ### The enclosure of cos u and sin u -/

/-- `trigEncl` with 2^314 as any b > 0 (B is b as a real). -/
theorem trigEncl_gen {RL RH b cl ch sl sh W : ℕ} (hb : 0 < b) (hRL : RL ≤ b)
    (h : (match gtay RL b 15 with
      | (pc, nc, ps, ns, q) =>
        trigEnclOf (pc * (b * 256)) (nc * (b * 256)) (ps * (b * 256)) (ns * (b * 256))
          (RL ^ 16 * 17 + (RH - RL) * q * 256) (q * (b * 256))) = some (cl, ch, sl, sh, W))
    {B u : ℝ} (hB : (b : ℝ) = B) (hu1 : (RL : ℝ) / B ≤ u) (hu2 : u ≤ (RH : ℝ) / B) :
    0 < W ∧ 0 < cl ∧ 0 < sl ∧
      (cl : ℝ) / W ≤ Real.cos u ∧ Real.cos u ≤ (ch : ℝ) / W ∧
      (sl : ℝ) / W ≤ Real.sin u ∧ Real.sin u ≤ (sh : ℝ) / W := by
  subst hB
  rcases hg : gtay RL b 15 with ⟨pc, nc, ps, ns, q⟩
  rw [hg] at h
  simp only [trigEnclOf] at h
  split_ifs at h with hpos
  simp only [Option.some.injEq, Prod.mk.injEq] at h
  obtain ⟨rfl, rfl, rfl, rfl, rfl⟩ := h
  obtain ⟨hpc, hpn⟩ := hpos
  obtain ⟨hq, hS⟩ := gtay_spec RL b hb 15 hg
  have hbR : (0 : ℝ) < b := by exact_mod_cast hb
  have hRLH : (RL : ℝ) ≤ RH := by
    have := hu1.trans hu2
    rwa [div_le_div_iff_of_pos_right hbR] at this
  have hRLH' : RL ≤ RH := by exact_mod_cast hRLH
  have hqpos : 0 < q := by rw [hq]; exact Nat.mul_pos (pow_pos hb _) (Nat.factorial_pos _)
  have hW : 0 < q * (b * 256) := Nat.mul_pos hqpos (Nat.mul_pos hb (by norm_num))
  refine ⟨hW, by omega, by omega, ?_⟩
  -- the real and imaginary parts of the sum, over q
  set S := ∑ m ∈ Finset.range (15 + 1), ((RL : ℂ) / b * Complex.I) ^ m / (m.factorial : ℂ) with hSdef
  have hre : (pc : ℝ) - nc = q * S.re := by
    have := congrArg Complex.re hS
    simpa using this
  have him : (ps : ℝ) - ns = q * S.im := by
    have := congrArg Complex.im hS
    simpa using this
  -- the Taylor bound at y = RL / b, and the Lipschitz step from y to u
  set y : ℝ := (RL : ℝ) / b with hy
  have hy0 : 0 ≤ y := by positivity
  have hy1 : y ≤ 1 := by
    rw [hy, div_le_one hbR]
    exact_mod_cast hRL
  have hSy : (∑ m ∈ Finset.range 16, ((y : ℂ) * Complex.I) ^ m / (m.factorial : ℂ)) = S := by
    rw [hSdef, hy]
    push_cast
    rfl
  obtain ⟨tc, ts⟩ := taylor16 hy0 hy1
  rw [hSy] at tc ts
  have hlip_c := Real.abs_cos_sub_cos_le u y
  have hlip_s := Real.abs_sin_sub_sin_le u y
  have huy : |u - y| ≤ ((RH : ℝ) - RL) / b := by
    rw [abs_of_nonneg (by linarith), sub_div]
    linarith
  -- everything over W = q · b · 256
  have hWR : (0 : ℝ) < (q : ℝ) * (b * 256) := by positivity
  have hqR : (q : ℝ) = (b : ℝ) ^ 15 * 1307674368000 := by
    rw [hq]; push_cast; norm_num [Nat.factorial]
  have hE : y ^ 16 * 17 / 334764638208000 * ((q : ℝ) * (b * 256)) = (RL : ℝ) ^ 16 * 17 := by
    rw [hqR, hy]
    field_simp
    ring
  have hD : ((RH : ℝ) - RL) / b * ((q : ℝ) * (b * 256)) = ((RH : ℝ) - RL) * q * 256 := by
    field_simp
  have hcR : S.re * ((q : ℝ) * (b * 256)) = ((pc : ℝ) - nc) * (b * 256) := by rw [hre]; ring
  have hsR : S.im * ((q : ℝ) * (b * 256)) = ((ps : ℝ) - ns) * (b * 256) := by rw [him]; ring
  have bc := abs_le.mp (abs_sub_le (Real.cos u) (Real.cos y) S.re |>.trans
    (add_le_add (hlip_c.trans huy) tc))
  have bs := abs_le.mp (abs_sub_le (Real.sin u) (Real.sin y) S.im |>.trans
    (add_le_add (hlip_s.trans huy) ts))
  push_cast
  rw [Nat.cast_sub (by omega), Nat.cast_sub (by omega), Nat.cast_sub (by omega), Nat.cast_sub (by omega)]
  rw [Nat.cast_sub (by omega), Nat.cast_sub (by omega)]
  push_cast [Nat.cast_sub hRLH']
  refine ⟨?_, ?_, ?_, ?_⟩
  · rw [div_le_iff₀ hWR]
    have := mul_le_mul_of_nonneg_right bc.1 hWR.le
    linarith [hE, hD, hcR]
  · rw [le_div_iff₀ hWR]
    have := mul_le_mul_of_nonneg_right bc.2 hWR.le
    linarith [hE, hD, hcR]
  · rw [div_le_iff₀ hWR]
    have := mul_le_mul_of_nonneg_right bs.1 hWR.le
    linarith [hE, hD, hsR]
  · rw [le_div_iff₀ hWR]
    have := mul_le_mul_of_nonneg_right bs.2 hWR.le
    linarith [hE, hD, hsR]

-- 2^314 in ℕ is spelled with Mathlib's `Monoid.Pow` here and with `instPowNat` in `trigEncl`: unification
-- compares the two as literals, which needs the exponent under the threshold.
set_option exponentiation.threshold 1000 in
/-- **The enclosure of cos u and sin u** for RL · 2^-314 ≤ u ≤ RH · 2^-314. -/
theorem trigEncl_spec {RL RH cl ch sl sh W : ℕ} (h : trigEncl RL RH = some (cl, ch, sl, sh, W))
    {u : ℝ} (hu1 : (RL : ℝ) / 2 ^ 314 ≤ u) (hu2 : u ≤ (RH : ℝ) / 2 ^ 314) :
    0 < W ∧ 0 < cl ∧ 0 < sl ∧
      (cl : ℝ) / W ≤ Real.cos u ∧ Real.cos u ≤ (ch : ℝ) / W ∧
      (sl : ℝ) / W ≤ Real.sin u ∧ Real.sin u ≤ (sh : ℝ) / W := by
  unfold trigEncl at h
  split_ifs at h with hRL
  unfold RB at h hRL
  have hcast : ((2 ^ 314 : ℕ) : ℝ) = (2 : ℝ) ^ 314 := by rw [Nat.cast_pow, Nat.cast_ofNat]
  exact trigEncl_gen (b := 2 ^ 314) (by positivity) hRL h hcast hu1 hu2

/-! ### cos and sin of ρ + k π/2 -/

/-- The sign ±1 of a flag. -/
noncomputable def bsign (b : Bool) : ℝ := if b then -1 else 1

@[simp] theorem bsign_false : bsign false = 1 := rfl
@[simp] theorem bsign_true : bsign true = -1 := rfl

theorem bsign_not (b : Bool) : bsign (!b) = -bsign b := by cases b <;> simp

theorem bsign_bne (a b : Bool) : bsign (a != b) = bsign a * bsign b := by
  cases a <;> cases b <;> simp

theorem bsign_mul_self (b : Bool) : bsign b * bsign b = 1 := by cases b <;> simp

theorem sin_of_sign {ρ : ℝ} {sr : Bool} (hs0 : sr = false → 0 ≤ ρ) (hs1 : sr = true → ρ ≤ 0) :
    Real.sin ρ = bsign sr * Real.sin |ρ| := by
  cases sr
  · rw [abs_of_nonneg (hs0 rfl)]; simp
  · rw [abs_of_nonpos (hs1 rfl), Real.sin_neg]; simp

theorem k_split (k : ℕ) (ρ : ℝ) :
    ρ + k * (Real.pi / 2) = (ρ + ((k % 4 : ℕ) : ℝ) * (Real.pi / 2)) + ((k / 4 : ℕ) : ℝ) * (2 * Real.pi) := by
  have hc : (k : ℝ) = ((k % 4 : ℕ) : ℝ) + 4 * ((k / 4 : ℕ) : ℝ) := by
    exact_mod_cast (Nat.mod_add_div k 4).symm
  rw [hc]; ring

/-- cos (ρ + k π/2) by k mod 4, from cos |ρ|, sin |ρ| and the sign of ρ. -/
theorem reduce_cos {ρ : ℝ} (k : ℕ) {sr : Bool} (hs0 : sr = false → 0 ≤ ρ) (hs1 : sr = true → ρ ≤ 0) :
    Real.cos (ρ + k * (Real.pi / 2)) =
      if k % 4 = 0 then Real.cos |ρ|
      else if k % 4 = 1 then bsign (!sr) * Real.sin |ρ|
      else if k % 4 = 2 then -Real.cos |ρ|
      else bsign sr * Real.sin |ρ| := by
  have hsin := sin_of_sign hs0 hs1
  have hcos : Real.cos ρ = Real.cos |ρ| := (Real.cos_abs ρ).symm
  rw [k_split, Real.cos_add_nat_mul_two_pi]
  rcases (by omega : k % 4 = 0 ∨ k % 4 = 1 ∨ k % 4 = 2 ∨ k % 4 = 3) with h | h | h | h <;> rw [h]
  · simp
  · rw [ite_eq_right (by norm_num), ite_eq_left rfl, Nat.cast_one, one_mul, Real.cos_add_pi_div_two, hsin, bsign_not]
    ring
  · rw [ite_eq_right (by norm_num), ite_eq_right (by norm_num), ite_eq_left rfl,
      show ρ + ((2 : ℕ) : ℝ) * (Real.pi / 2) = ρ + Real.pi by push_cast; ring, Real.cos_add_pi, hcos]
  · rw [ite_eq_right (by norm_num), ite_eq_right (by norm_num), ite_eq_right (by norm_num),
      show ρ + ((3 : ℕ) : ℝ) * (Real.pi / 2) = (ρ + Real.pi) + Real.pi / 2 by push_cast; ring,
      Real.cos_add_pi_div_two, Real.sin_add_pi, hsin]
    ring

/-- sin (ρ + k π/2) by k mod 4. -/
theorem reduce_sin {ρ : ℝ} (k : ℕ) {sr : Bool} (hs0 : sr = false → 0 ≤ ρ) (hs1 : sr = true → ρ ≤ 0) :
    Real.sin (ρ + k * (Real.pi / 2)) =
      if k % 4 = 0 then bsign sr * Real.sin |ρ|
      else if k % 4 = 1 then Real.cos |ρ|
      else if k % 4 = 2 then bsign (!sr) * Real.sin |ρ|
      else -Real.cos |ρ| := by
  have hsin := sin_of_sign hs0 hs1
  have hcos : Real.cos ρ = Real.cos |ρ| := (Real.cos_abs ρ).symm
  rw [k_split, Real.sin_add_nat_mul_two_pi]
  rcases (by omega : k % 4 = 0 ∨ k % 4 = 1 ∨ k % 4 = 2 ∨ k % 4 = 3) with h | h | h | h <;> rw [h]
  · simp [hsin]
  · rw [ite_eq_right (by norm_num), ite_eq_left rfl, Nat.cast_one, one_mul, Real.sin_add_pi_div_two, hcos]
  · rw [ite_eq_right (by norm_num), ite_eq_right (by norm_num), ite_eq_left rfl,
      show ρ + ((2 : ℕ) : ℝ) * (Real.pi / 2) = ρ + Real.pi by push_cast; ring, Real.sin_add_pi, hsin,
      bsign_not]
    ring
  · rw [ite_eq_right (by norm_num), ite_eq_right (by norm_num), ite_eq_right (by norm_num),
      show ρ + ((3 : ℕ) : ℝ) * (Real.pi / 2) = (ρ + Real.pi) + Real.pi / 2 by push_cast; ring,
      Real.sin_add_pi_div_two, Real.cos_add_pi, hcos]

/-! ### The signed enclosures of a finite code -/

theorem cos_bf16val (c : ℕ) : Real.cos (bf16val c) = Real.cos ((magU c : ℝ) / 2 ^ 133) := by
  unfold bf16val
  split_ifs
  · rfl
  · exact Real.cos_neg _

theorem sin_bf16val (c : ℕ) :
    Real.sin (bf16val c) = bsign (sgn c == 1) * Real.sin ((magU c : ℝ) / 2 ^ 133) := by
  have hs : sgn c < 2 := Nat.mod_lt _ (by decide)
  unfold bf16val
  by_cases h0 : sgn c = 0
  · simp [h0]
  · have h1 : sgn c = 1 := by omega
    simp [h1, Real.sin_neg]

/-- **The signed enclosure of cos (M · 2^-133)** from any k. -/
theorem cosEnclOf_spec {M k : ℕ} {neg : Bool} {lo hi W : ℕ}
    (h : cosEnclOf k (trigRed M k) = some (neg, lo, hi, W)) :
    0 < W ∧ 0 < lo ∧ (lo : ℝ) / W ≤ bsign neg * Real.cos ((M : ℝ) / 2 ^ 133) ∧
      bsign neg * Real.cos ((M : ℝ) / 2 ^ 133) ≤ (hi : ℝ) / W := by
  rcases hr : trigRed M k with _ | ⟨sr, RL, RH⟩
  · rw [hr] at h; simp [cosEnclOf] at h
  rw [hr] at h
  rcases he : trigEncl RL RH with _ | ⟨cl, ch, sl, sh, W'⟩
  · simp [cosEnclOf, he] at h
  simp only [cosEnclOf, he] at h
  obtain ⟨h1, h2, hs0, hs1⟩ := trigRed_spec hr
  obtain ⟨hW, hcl0, hsl0, hcl, hch, hsl, hsh⟩ := trigEncl_spec he h1 h2
  have hx : (M : ℝ) / 2 ^ 133 = ((M : ℝ) / 2 ^ 133 - k * (Real.pi / 2)) + k * (Real.pi / 2) := by ring
  rw [hx, reduce_cos k hs0 hs1]
  split_ifs at h with q0 q1 q2 <;> simp only [Option.some.injEq, Prod.mk.injEq] at h <;>
    obtain ⟨rfl, rfl, rfl, rfl⟩ := h
  · rw [ite_eq_left q0, bsign_false, one_mul]; exact ⟨hW, hcl0, hcl, hch⟩
  · rw [ite_eq_right q0, ite_eq_left q1, ← mul_assoc, bsign_mul_self, one_mul]; exact ⟨hW, hsl0, hsl, hsh⟩
  · rw [ite_eq_right q0, ite_eq_right q1, ite_eq_left q2, bsign_true, neg_one_mul, neg_neg]; exact ⟨hW, hcl0, hcl, hch⟩
  · rw [ite_eq_right q0, ite_eq_right q1, ite_eq_right q2, ← mul_assoc, bsign_mul_self, one_mul]; exact ⟨hW, hsl0, hsl, hsh⟩

/-- **The signed enclosure of ± sin (M · 2^-133)** from any k, with the sign of s. -/
theorem sinEnclOf_spec {M k : ℕ} {s neg : Bool} {lo hi W : ℕ}
    (h : sinEnclOf k s (trigRed M k) = some (neg, lo, hi, W)) :
    0 < W ∧ 0 < lo ∧ (lo : ℝ) / W ≤ bsign neg * (bsign s * Real.sin ((M : ℝ) / 2 ^ 133)) ∧
      bsign neg * (bsign s * Real.sin ((M : ℝ) / 2 ^ 133)) ≤ (hi : ℝ) / W := by
  rcases hr : trigRed M k with _ | ⟨sr, RL, RH⟩
  · rw [hr] at h; simp [sinEnclOf] at h
  rw [hr] at h
  rcases he : trigEncl RL RH with _ | ⟨cl, ch, sl, sh, W'⟩
  · simp [sinEnclOf, he] at h
  simp only [sinEnclOf, he] at h
  obtain ⟨h1, h2, hs0, hs1⟩ := trigRed_spec hr
  obtain ⟨hW, hcl0, hsl0, hcl, hch, hsl, hsh⟩ := trigEncl_spec he h1 h2
  have hx : (M : ℝ) / 2 ^ 133 = ((M : ℝ) / 2 ^ 133 - k * (Real.pi / 2)) + k * (Real.pi / 2) := by ring
  rw [hx, reduce_sin k hs0 hs1]
  split_ifs at h with q0 q1 q2 <;> simp only [Option.some.injEq, Prod.mk.injEq] at h <;>
    obtain ⟨rfl, rfl, rfl, rfl⟩ := h
  · have e : ∀ X : ℝ, bsign (sr != s) * (bsign s * (bsign sr * X)) = X := by
      intro X; cases sr <;> cases s <;> simp
    rw [ite_eq_left q0, e]; exact ⟨hW, hsl0, hsl, hsh⟩
  · have e : ∀ X : ℝ, bsign s * (bsign s * X) = X := by
      intro X; cases s <;> simp
    rw [ite_eq_right q0, ite_eq_left q1, e]; exact ⟨hW, hcl0, hcl, hch⟩
  · have e : ∀ X : ℝ, bsign ((!sr) != s) * (bsign s * (bsign (!sr) * X)) = X := by
      intro X; cases sr <;> cases s <;> simp
    rw [ite_eq_right q0, ite_eq_right q1, ite_eq_left q2, e]; exact ⟨hW, hsl0, hsl, hsh⟩
  · have e : ∀ X : ℝ, bsign (!s) * (bsign s * -X) = X := by
      intro X; cases s <;> simp
    rw [ite_eq_right q0, ite_eq_right q1, ite_eq_right q2, e]; exact ⟨hW, hcl0, hcl, hch⟩

/-- **The signed enclosure of cos x.** -/
theorem cosEncl_spec {c : ℕ} {neg : Bool} {lo hi W : ℕ} (h : cosEncl c = some (neg, lo, hi, W)) :
    0 < W ∧ 0 < lo ∧ (lo : ℝ) / W ≤ bsign neg * Real.cos (bf16val c) ∧
      bsign neg * Real.cos (bf16val c) ≤ (hi : ℝ) / W := by
  rw [cos_bf16val]
  exact cosEnclOf_spec (M := magU c) (k := trigK (magU c)) h

/-- **The signed enclosure of sin x.** -/
theorem sinEncl_spec {c : ℕ} {neg : Bool} {lo hi W : ℕ} (h : sinEncl c = some (neg, lo, hi, W)) :
    0 < W ∧ 0 < lo ∧ (lo : ℝ) / W ≤ bsign neg * Real.sin (bf16val c) ∧
      bsign neg * Real.sin (bf16val c) ≤ (hi : ℝ) / W := by
  rw [sin_bf16val]
  exact sinEnclOf_spec (M := magU c) (k := trigK (magU c)) (s := sgn c == 1) h

/-! ### The entry checkers -/

/-- |T - V| for the entry t of a signed value: the sign of t is the flag's. -/
theorem abs_signed {neg : Bool} {t : ℕ} {V : ℝ} (hs : sgn t = if neg then 1 else 0) :
    |bf16val t - V| = |(magU t : ℝ) / 2 ^ 133 - bsign neg * V| := by
  unfold bf16val
  cases neg
  · have hs' : sgn t = 0 := by simpa using hs
    simp [hs']
  · have hs' : sgn t = 1 := by simpa using hs
    simp only [hs', one_ne_zero, ↓reduceIte, bsign_true]
    rw [show -((magU t : ℝ) / 2 ^ 133) - V = -((magU t : ℝ) / 2 ^ 133 - -1 * V) by ring, abs_neg]

theorem abs_of_signed {neg : Bool} {V : ℝ} (h : 0 < bsign neg * V) : |V| = bsign neg * V := by
  cases neg
  · simp only [bsign_false, one_mul] at h ⊢; exact abs_of_pos h
  · simp only [bsign_true, neg_one_mul] at h ⊢; exact abs_of_neg (by linarith)

/-- **An entry that passes `checkTrigEntry` is within ρ (2^-8 |V| + 2^-120) of V.** -/
theorem checkTrigEntry_sound {rn rd : ℕ} (hρ : rn ≤ 256 * rd) {neg : Bool} {lo hi W t : ℕ} {V : ℝ}
    (hlo0 : 0 < lo) (hlo : (lo : ℝ) / W ≤ bsign neg * V) (hhi : bsign neg * V ≤ (hi : ℝ) / W)
    (h : checkTrigEntry rn rd (some (neg, lo, hi, W)) t = true) :
    isFin t = true ∧ (rd : ℝ) * |bf16val t - V| ≤ rn * (|V| / 2 ^ 8 + 1 / 2 ^ 120) := by
  simp only [checkTrigEntry, Bool.and_eq_true, decide_eq_true_eq, beq_iff_eq] at h
  obtain ⟨⟨⟨⟨hW, hfin⟩, hs⟩, hok1⟩, hok2⟩ := h
  have hWR : (0 : ℝ) < W := by exact_mod_cast hW
  have hU : 0 < bsign neg * V := lt_of_lt_of_le (by positivity) hlo
  refine ⟨hfin, ?_⟩
  rw [abs_signed hs, abs_of_signed hU]
  have A := (okAt_real hW hok1).1
  have B := (okAt_real hW hok2).2
  have hρ' : (rn : ℝ) ≤ 2 ^ 8 * rd := by
    have : (rn : ℝ) ≤ 256 * rd := by exact_mod_cast hρ
    linarith
  exact between (by positivity) (by positivity) hρ' hlo hhi A B

/-- **`checkTrigEntry` against any enclosure e of V.** The enclosure is a variable: the kernel never evaluates
`cosEncl` or `sinEncl` of a symbolic code, as a case split on `cosEncl c` itself would make it do. -/
theorem checkEncl_sound {rn rd : ℕ} (hρ : rn ≤ 256 * rd) {e : Option (Bool × ℕ × ℕ × ℕ)} {t : ℕ} {V : ℝ}
    (hspec : ∀ {neg : Bool} {lo hi W : ℕ}, e = some (neg, lo, hi, W) →
      0 < W ∧ 0 < lo ∧ (lo : ℝ) / W ≤ bsign neg * V ∧ bsign neg * V ≤ (hi : ℝ) / W)
    (h : checkTrigEntry rn rd e t = true) :
    isFin t = true ∧ (rd : ℝ) * |bf16val t - V| ≤ rn * (|V| / 2 ^ 8 + 1 / 2 ^ 120) := by
  rcases e with _ | ⟨neg, lo, hi, W⟩
  · simp [checkTrigEntry] at h
  obtain ⟨_, hlo0, hlo, hhi⟩ := hspec rfl
  exact checkTrigEntry_sound hρ hlo0 hlo hhi h

theorem isFin_not_special {c : ℕ} (hfin : isFin c = true) :
    isNaN c = false ∧ c ≠ posInf ∧ c ≠ negInf := by
  refine ⟨?_, ?_, ?_⟩
  · simp only [isFin, bne_iff_ne, ne_eq] at hfin
    simp [isNaN, hfin]
  · rintro rfl; exact absurd hfin (by decide)
  · rintro rfl; exact absurd hfin (by decide)

theorem bf16val_of_magU_zero {c : ℕ} (h : magU c = 0) : bf16val c = 0 := by
  unfold bf16val; simp [h]

/-- **cos entry soundness.** -/
theorem checkCos_sound {rn rd c : ℕ} (hρ : rn ≤ 256 * rd) (hfin : isFin c = true)
    (h : checkCos rn rd c = true) :
    isFin (cosTable c) = true ∧
      (rd : ℝ) * |bf16val (cosTable c) - Real.cos (bf16val c)| ≤
        rn * (|Real.cos (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨hn, hp, hm⟩ := isFin_not_special hfin
  by_cases hM : magU c = 0
  · have ht : cosTable c = 0x3F80 := by simp [cosTable, hn, hp, hm, hM]
    rw [ht, bf16val_one, bf16val_of_magU_zero hM, Real.cos_zero, sub_self, abs_zero, mul_zero]
    exact ⟨by decide, by positivity⟩
  · have hM' : (magU c == 0) = false := by simpa using hM
    simp only [checkCos, hfin, hM', Bool.not_true, Bool.false_or] at h
    exact checkEncl_sound hρ (fun he => cosEncl_spec he) h

/-- **sin entry soundness.** -/
theorem checkSin_sound {rn rd c : ℕ} (hρ : rn ≤ 256 * rd) (hfin : isFin c = true)
    (h : checkSin rn rd c = true) :
    isFin (sinTable c) = true ∧
      (rd : ℝ) * |bf16val (sinTable c) - Real.sin (bf16val c)| ≤
        rn * (|Real.sin (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨hn, hp, hm⟩ := isFin_not_special hfin
  by_cases hM : magU c = 0
  · have ht : sinTable c = c := by simp [sinTable, hn, hp, hm, hM]
    rw [ht, bf16val_of_magU_zero hM, Real.sin_zero, sub_self, abs_zero, mul_zero]
    exact ⟨hfin, by positivity⟩
  · have hM' : (magU c == 0) = false := by simpa using hM
    simp only [checkSin, hfin, hM', Bool.not_true, Bool.false_or] at h
    exact checkEncl_sound hρ (fun he => sinEncl_spec he) h

end ZkReal
