/-
The bf16 SiLU table that `cvf-bf16` serves (Phase 4, Step 4.1): definitions only, all computable
`Nat` arithmetic in core Lean. The statement that every entry is within FlashProve-Next's `Elem_f`
bound of the real function silu(x) = x / (1 + exp(-x)) is proved in the separate package
`packages/zk-research/real` (Mathlib's `Real.exp`), which imports this module; this package keeps
no dependency.

A bf16 code c < 2^16 has sign bit c / 2^15, exponent field E = (c / 2^7) mod 2^8 and fraction field
M = c mod 2^7. E = 255 is an infinity (M = 0) or a NaN (M ≠ 0). Otherwise the magnitude is
`magU c` units of 2^-133 (the smallest subnormal): M if E = 0, (128 + M) · 2^(E - 1) if E ≥ 1,
that is 2^-126 · M/128 for subnormal and 2^(E - 127) · (1 + M/128) for normal codes.

The table (`siluTable`): every NaN (any sign, any payload) ↦ the canonical quiet NaN 0x7FC0;
+Inf ↦ +Inf; -Inf ↦ -0 (silu tends to 0 from below at -∞); a finite code ↦ the code with the
input's sign whose magnitude is the round-to-nearest-even bf16 rounding (`rnMag`) of the lower end
of a rational enclosure (`encl`) of |silu(x)|. For |x| < 128 the enclosure comes from exact
rational bounds on exp(|x|): the Taylor polynomial of degree `DEG` at y = |x| / 2^s ≤ 1/2 (a lower
bound, all terms are ≥ 0), the same plus Mathlib's `Real.exp_bound` remainder (an upper bound),
both raised to the power 2^s (`expEncl`). For |x| ≥ 128 it is [x⁴ / (x³ + 6), x] when x > 0
(from exp x ≥ x³/6) and [0, 2^-130] when x < 0.

`checkCode ρn ρd c` is the Boolean entry checker: for a finite code it checks with exact `Nat`
arithmetic that the entry's value t has the input's sign (or is ±0) and that
|t - v| ≤ ρ (2^-8 v + 2^-120), ρ = ρn / ρd, at both ends v of the enclosure. Because
v ↦ ρ (2^-8 v + 2^-120) - |t - v| is concave, this covers every v in between, in particular
|silu(x)|. The real package proves that implication once and evaluates `checkFrom` on all 65,536
codes with the kernel.
-/
namespace ZkResearch.Bf16

/-- Sign bit of a code. -/
def sgn (c : Nat) : Nat := c / 32768 % 2

/-- Exponent field of a code. -/
def ef (c : Nat) : Nat := c / 128 % 256

/-- Fraction field of a code. -/
def mf (c : Nat) : Nat := c % 128

/-- A NaN: exponent field 255 and fraction field nonzero (254 of the 65,536 codes). -/
def isNaN (c : Nat) : Bool := ef c == 255 && mf c != 0

/-- A finite code (a zero, a subnormal or a normal number): exponent field below 255. -/
def isFin (c : Nat) : Bool := ef c != 255

/-- The magnitude of a finite code, in units of 2^-133. -/
def magU (c : Nat) : Nat := if ef c = 0 then mf c else (128 + mf c) * 2 ^ (ef c - 1)

/-- +Inf. -/
def posInf : Nat := 0x7F80
/-- -Inf. -/
def negInf : Nat := 0xFF80
/-- -0. -/
def negZero : Nat := 0x8000
/-- The canonical quiet NaN to which the table maps every NaN code. -/
def canonNaN : Nat := 0x7FC0

/-- `taylor a b n = (p, q)` with p / q = Σ_{j ≤ n} (a/b)^j / j! and q = b^n · n!. -/
def taylor (a b : Nat) : Nat → Nat × Nat
  | 0 => (1, 1)
  | n + 1 =>
    match taylor a b n with
    | (p, q) => (p * b * (n + 1) + a ^ (n + 1), q * b * (n + 1))

/-- Degree of the Taylor polynomial. -/
def DEG : Nat := 11

/-- Rational bounds (lower numerator, lower denominator, upper numerator, upper denominator) on
exp(a/b) for 0 ≤ a/b ≤ 1. Lower: the Taylor polynomial of degree `DEG`. Upper: the polynomial plus
(a/b)^N · (N + 1) / (N! · N), N = DEG + 1, the remainder bound of Mathlib's `Real.exp_bound`. -/
def expBounds (a b : Nat) : Nat × Nat × Nat × Nat :=
  match taylor a b DEG with
  | (p, q) =>
    (p, q, p * b * (DEG + 1) * (DEG + 1) + a ^ (DEG + 1) * (DEG + 2), q * b * (DEG + 1) * (DEG + 1))

/-- Bounds on exp(a / 2^k) (for a < 256): the bounds at a / 2^(k + s) ≤ 1/2 with s = 9 - k
(truncated subtraction, so s = 0 when k ≥ 9), raised to the power 2^s. -/
def expEncl (a k : Nat) : Nat × Nat × Nat × Nat :=
  match expBounds a (2 ^ (k + (9 - k))) with
  | (lp, lq, hp, hq) => (lp ^ 2 ^ (9 - k), lq ^ 2 ^ (9 - k), hp ^ 2 ^ (9 - k), hq ^ 2 ^ (9 - k))

/-- |x| = a / 2^k for a finite code with exponent field at most 133 (so a < 256, |x| < 128). -/
def numK (c : Nat) : Nat × Nat := if ef c = 0 then (mf c, 133) else (128 + mf c, 134 - ef c)

/-- A rational enclosure (lo numerator, lo denominator, hi numerator, hi denominator) of
|silu(x)| for a finite code c of value x. -/
def encl (c : Nat) : Nat × Nat × Nat × Nat :=
  if magU c = 0 then (0, 1, 0, 1)
  else if ef c ≤ 133 then
    match numK c with
    | (a, k) =>
      match expEncl a k with
      | (lp, lq, hp, hq) =>
        if sgn c = 0 then (a * lp, 2 ^ k * (lp + lq), a * hp, 2 ^ k * (hp + hq))
        else (a * hq, 2 ^ k * (hq + hp), a * lq, 2 ^ k * (lq + lp))
  else if sgn c = 0 then (magU c ^ 4, 2 ^ 133 * (magU c ^ 3 + 6 * 2 ^ 399), magU c, 2 ^ 133)
  else (0, 1, 1, 2 ^ 130)

/-- p / q rounded to the nearest integer, ties to even. -/
def rne (p q : Nat) : Nat :=
  if 2 * (p % q) > q || (2 * (p % q) == q && p / q % 2 == 1) then p / q + 1 else p / q

/-- The bf16 magnitude code (sign bit excluded) nearest to the real number p / q, ties to even.
Codes are ordered like their magnitudes: below 2^-125 the spacing is 2^-133 and the code is the
magnitude in those units; from there on the spacing is 2^(L-7) units with L = ⌊log2 (p/q · 2^133)⌋. -/
def rnMag (p q : Nat) : Nat :=
  if p * 2 ^ 133 / q < 256 then rne (p * 2 ^ 133) q
  else
    (Nat.log2 (p * 2 ^ 133 / q) - 7) * 128 +
      rne (p * 2 ^ 133) (q * 2 ^ (Nat.log2 (p * 2 ^ 133 / q) - 7))

/-- **The table.** NaN ↦ 0x7FC0, +Inf ↦ +Inf, -Inf ↦ -0, a finite code ↦ the input's sign with the
rounded lower end of `encl` as magnitude, saturated at +Inf (the saturation is never reached:
`checkCode` checks that every finite entry is finite). -/
def siluTable (c : Nat) : Nat :=
  if isNaN c then canonNaN
  else if c = posInf then posInf
  else if c = negInf then negZero
  else
    match encl c with
    | (p, q, _, _) => sgn c * 32768 + min (rnMag p q) 0x7F80

theorem siluTable_lt (c : Nat) : siluTable c < 65536 := by
  have hs : sgn c < 2 := Nat.mod_lt _ (by decide)
  unfold siluTable
  split
  · decide
  split
  · decide
  split
  · decide
  generalize encl c = e
  obtain ⟨p, q, r, s⟩ := e
  have hm : min (rnMag p q) 0x7F80 ≤ 0x7F80 := Nat.min_le_right _ _
  dsimp only
  omega

/-- |tm · 2^-133 - p/q| ≤ ρ · (2^-8 · p/q + 2^-120) with ρ = rn / rd, both sides multiplied by
q · 2^133. -/
def okAt (rn rd tm p q : Nat) : Bool :=
  decide (rd * (if tm * q ≤ p * 2 ^ 133 then p * 2 ^ 133 - tm * q else tm * q - p * 2 ^ 133) ≤
    rn * (p * 2 ^ 125 + q * 2 ^ 13))

/-- **The entry checker.** A finite code passes if the enclosure's denominators are positive, the
entry is finite, has the input's sign or magnitude 0, and `okAt` holds at both ends of the
enclosure. Non-finite codes pass (their entries are fixed by `siluTable` itself). -/
def checkCode (rn rd c : Nat) : Bool :=
  !isFin c ||
    match encl c, siluTable c with
    | (lp, lq, hp, hq), t =>
      decide (0 < lq) && decide (0 < hq) && isFin t && (magU t == 0 || sgn t == sgn c) &&
        okAt rn rd (magU t) lp lq && okAt rn rd (magU t) hp hq

/-- `checkCode` at a, a + 1, ..., a + n - 1. -/
def checkFrom (rn rd a : Nat) : Nat → Bool
  | 0 => true
  | n + 1 => checkCode rn rd a && checkFrom rn rd (a + 1) n

theorem checkFrom_spec (rn rd : Nat) :
    ∀ (n a : Nat), checkFrom rn rd a n = true → ∀ c, a ≤ c → c < a + n → checkCode rn rd c = true
  | 0, _, _, c, h1, h2 => absurd (Nat.lt_of_le_of_lt h1 h2) (by omega)
  | n + 1, a, h, c, h1, h2 => by
    simp only [checkFrom, Bool.and_eq_true] at h
    by_cases hc : c = a
    · subst hc; exact h.1
    · exact checkFrom_spec rn rd n (a + 1) h.2 c (by omega) (by omega)

end ZkResearch.Bf16
