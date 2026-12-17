/-
bf16 tables of `exp` and `sigmoid` (Phase 4, Priority A), built like `Bf16.siluTable` from the same
rational enclosure of exp (`Bf16.expEncl`, Taylor degree 11 with Mathlib's remainder bound) and
rounded by the same `Bf16.rnMag` (to nearest, ties to even). No Mathlib here: the real-analysis
statements are in `real/lean/ZkReal/ExpSig.lean`, the kernel's evaluation of the checkers on all
65,536 codes in `real/lean/ZkReal/AllCodesExp.lean` and `AllCodesSig.lean`.

* `expTable`: NaN ↦ 0x7FC0, +Inf ↦ +Inf, -Inf ↦ +0; a finite code ↦ the rounded lower end of
  `expEnclV`, saturated at +Inf. Saturation is reached: from x = 89 (0x42B2) on, exp x lies above
  the overflow threshold 2^128 - 2^119 (`OVF`) at which rounding to nearest gives +Inf.
* `sigTable`: NaN ↦ 0x7FC0, +Inf ↦ 1 (0x3F80), -Inf ↦ +0; a finite code ↦ the rounded lower end of
  `sigEncl`. Sigmoid lies in (0, 1), so no entry saturates.

`checkExp rn rd c` and `checkSig rn rd c` are the Boolean entry checkers, as `checkCode` is for
SiLU: for a finite code, an entry that is +Inf must have an enclosure whose lower end is at least
`OVF` (exp only), and a finite entry must be within rn/rd · (2^-8 · v + 2^-120) of both ends.
-/
import ZkResearch.Bf16

namespace ZkResearch.Bf16

/-- A rational enclosure (lo numerator, lo denominator, hi numerator, hi denominator) of exp x for
a finite code c of value x. For x ≥ 128 (sign 0, exponent field above 133) only the lower end is
a bound: there it is 2^128, and the upper end is not used (`checkExp` refuses a finite entry). -/
def expEnclV (c : Nat) : Nat × Nat × Nat × Nat :=
  if magU c = 0 then (1, 1, 1, 1)
  else if ef c ≤ 133 then
    match numK c with
    | (a, k) =>
      match expEncl a k with
      | (lp, lq, hp, hq) => if sgn c = 0 then (lp, lq, hp, hq) else (hq, hp, lq, lp)
  else if sgn c = 0 then (2 ^ 128, 1, 2 ^ 128, 1)
  else (0, 1, 1, 2 ^ 128)

/-- A rational enclosure of sigmoid x = 1 / (1 + exp (-x)) for a finite code c of value x. With
exp |x| in [L, H]: [L / (1 + L), H / (1 + H)] for x ≥ 0 and [1 / (1 + H), 1 / (1 + L)] for x < 0. -/
def sigEncl (c : Nat) : Nat × Nat × Nat × Nat :=
  if magU c = 0 then (1, 2, 1, 2)
  else if ef c ≤ 133 then
    match numK c with
    | (a, k) =>
      match expEncl a k with
      | (lp, lq, hp, hq) =>
        if sgn c = 0 then (lp, lp + lq, hp, hp + hq) else (hq, hq + hp, lq, lq + lp)
  else if sgn c = 0 then (2 ^ 128 - 1, 2 ^ 128, 1, 1)
  else (0, 1, 1, 2 ^ 128)

/-- **The exp table.** -/
def expTable (c : Nat) : Nat :=
  if isNaN c then canonNaN
  else if c = posInf then posInf
  else if c = negInf then 0
  else
    match expEnclV c with
    | (p, q, _, _) => min (rnMag p q) 0x7F80

/-- **The sigmoid table.** -/
def sigTable (c : Nat) : Nat :=
  if isNaN c then canonNaN
  else if c = posInf then 0x3F80
  else if c = negInf then 0
  else
    match sigEncl c with
    | (p, q, _, _) => min (rnMag p q) 0x7F80

theorem expTable_lt (c : Nat) : expTable c < 65536 := by
  unfold expTable
  split
  · decide
  split
  · decide
  split
  · decide
  generalize expEnclV c = e
  obtain ⟨p, q, r, s⟩ := e
  have hm : min (rnMag p q) 0x7F80 ≤ 0x7F80 := Nat.min_le_right _ _
  dsimp only
  omega

theorem sigTable_lt (c : Nat) : sigTable c < 65536 := by
  unfold sigTable
  split
  · decide
  split
  · decide
  split
  · decide
  generalize sigEncl c = e
  obtain ⟨p, q, r, s⟩ := e
  have hm : min (rnMag p q) 0x7F80 ≤ 0x7F80 := Nat.min_le_right _ _
  dsimp only
  omega

/-- The overflow threshold 2^128 - 2^119 = 511 · 2^119: a real number at least this large rounds
to +Inf (to nearest, ties to even: it lies at or above the midpoint between the largest finite
value 2^128 - 2^120 and 2^128). `ovfOK p q` says p / q ≥ 511 · 2^119. -/
def ovfOK (p q : Nat) : Bool := decide (511 * 2 ^ 119 * q ≤ p)

/-- **The exp entry checker.** A finite code passes if the enclosure's denominators are positive
and either the entry is +Inf and the enclosure's lower end is at least the overflow threshold, or
the entry is finite with sign 0, the code is not one of those whose enclosure has no upper end,
and `okAt` holds at both ends. Non-finite codes pass (their entries are fixed by `expTable`). -/
def checkExp (rn rd c : Nat) : Bool :=
  !isFin c ||
    match expEnclV c, expTable c with
    | (lp, lq, hp, hq), t =>
      decide (0 < lq) && decide (0 < hq) &&
        ((t == posInf && ovfOK lp lq) ||
          (isFin t && sgn t == 0 && decide (sgn c ≠ 0 ∨ ef c ≤ 133) &&
            okAt rn rd (magU t) lp lq && okAt rn rd (magU t) hp hq))

/-- **The sigmoid entry checker**, as `checkCode` for SiLU, with sign 0 (sigmoid is positive). -/
def checkSig (rn rd c : Nat) : Bool :=
  !isFin c ||
    match sigEncl c, sigTable c with
    | (lp, lq, hp, hq), t =>
      decide (0 < lq) && decide (0 < hq) && isFin t && sgn t == 0 &&
        okAt rn rd (magU t) lp lq && okAt rn rd (magU t) hp hq

/-- A checker at a, a + 1, ..., a + n - 1. -/
def checkFromF (chk : Nat → Bool) (a : Nat) : Nat → Bool
  | 0 => true
  | n + 1 => chk a && checkFromF chk (a + 1) n

theorem checkFromF_spec (chk : Nat → Bool) :
    ∀ (n a : Nat), checkFromF chk a n = true → ∀ c, a ≤ c → c < a + n → chk c = true
  | 0, _, _, c, h1, h2 => absurd (Nat.lt_of_le_of_lt h1 h2) (by omega)
  | n + 1, a, h, c, h1, h2 => by
    simp only [checkFromF, Bool.and_eq_true] at h
    by_cases hc : c = a
    · subst hc; exact h.1
    · exact checkFromF_spec chk n (a + 1) h.2 c (by omega) (by omega)

/-- Two consecutive checked ranges make one. -/
theorem checkFromF_add (chk : Nat → Bool) :
    ∀ (n a m : Nat), checkFromF chk a n = true → checkFromF chk (a + n) m = true →
      checkFromF chk a (n + m) = true
  | 0, a, m, _, h2 => by simpa using h2
  | n + 1, a, m, h1, h2 => by
    simp only [checkFromF, Bool.and_eq_true] at h1
    have h2' : checkFromF chk (a + 1 + n) m = true := by
      rw [show a + 1 + n = a + (n + 1) by omega]; exact h2
    rw [show n + 1 + m = (n + m) + 1 by omega]
    simp only [checkFromF, Bool.and_eq_true]
    exact ⟨h1.1, checkFromF_add chk n (a + 1) m h1.2 h2'⟩

end ZkResearch.Bf16
