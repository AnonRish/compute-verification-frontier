/-
bf16 tables of `cos` and `sin` (Phase 4, Priority B), built like `expTable` from rational enclosures and
rounded by `rnMag`. No Mathlib here: the real-analysis statements are in `real/lean/ZkReal/Trig.lean`, the
kernel's evaluation of the checkers on all 65,536 codes in `real/lean/ZkReal/AllCodesCos.lean` and
`AllCodesSin.lean`. `evidence/phase4_trig/trig_reference.py` ports every definition here to Python.

For a finite code c with M = magU c > 0, so |x| = M · 2^-133:
* `trigK M` = round(2|x| / π), computed with π ≈ PIL · 2^-180 (any k is sound; this one makes |r| ≤ π/4 + ε);
* `trigRed M k`: the reduced argument r = |x| - k π/2, as its sign and an interval [RL, RH] · 2^-314 of |r|,
  from PIL · 2^-180 < π < PIH · 2^-180 (`ZkReal.pi_gt_cvf`, `ZkReal.pi_lt_cvf`), or `none` if the interval
  holds 0 (it never does: the kernel checks every code);
* `gtay a b n` = Σ_{m ≤ n} (i a/b)^m / m! as ((pc - nc) + i (ps - ns)) / q, q = b^n n!;
* `trigEncl RL RH`: cos |r| and sin |r| within E + δ of the real and imaginary parts of `gtay RL 2^314 15`, E the
  remainder bound of Mathlib's `Complex.exp_bound` at n = 16 at RL · 2^-314 ≤ 1, δ = (RH - RL) · 2^-314 (cos and
  sin are 1-Lipschitz); `none` unless both lower ends are positive.
cos x = cos |x| = cos (r + k π/2) and sin x = ± sin (r + k π/2) then follow from k mod 4 (`cosEnclOf`, `sinEnclOf`).

* `cosTable`: NaN, ±Inf ↦ 0x7FC0; ±0 ↦ 1 (0x3F80); a finite code ↦ the sign of cos x with the rounded lower end
  of its enclosure as magnitude.
* `sinTable`: NaN, ±Inf ↦ 0x7FC0; ±0 ↦ itself; a finite code ↦ the sign of sin x with the rounded lower end.
`checkCos rn rd c` and `checkSin rn rd c` are the Boolean entry checkers: the enclosure exists, the entry is finite
with the sign of the value, and `okAt` holds at both ends of the enclosure.
-/
import ZkResearch.Bf16Fns

namespace ZkResearch.Bf16

/-- π lies strictly between PIL · 2^-180 and PIH · 2^-180 (`ZkReal.pi_gt_cvf`, `ZkReal.pi_lt_cvf`). -/
def PIL : Nat := 4814476732843393203709993497126042209829944058884299168
def PIH : Nat := 4814476732843393203709993497126042209829944058884299425

/-- The reduced argument's scale: |x| · 2^314 and |r| · 2^314 are what `trigRed` bounds (314 = 133 + 180 + 1). -/
def RB : Nat := 314

/-- Degree of the Taylor sum of exp (i y): m ≤ 15. -/
def TDEG : Nat := 15

/-- k = round(2 |x| / π) for |x| = M · 2^-133, with PIL · 2^-180 for π. -/
def trigK (M : Nat) : Nat := (M * 2 ^ 182 + 2 ^ 133 * PIL) / (2 ^ 134 * PIL)

/-- r = |x| - k π / 2 for |x| = M · 2^-133: (r < 0 or r ≤ 0, RL, RH) with RL ≤ |r| · 2^314 ≤ RH, from
k PIL 2^133 ≤ k (π/2) 2^314 ≤ k PIH 2^133; `none` if those bounds leave the sign open. -/
def trigRed (M k : Nat) : Option (Bool × Nat × Nat) :=
  if k * PIH * 2 ^ 133 ≤ M * 2 ^ 181 then
    some (false, M * 2 ^ 181 - k * PIH * 2 ^ 133, M * 2 ^ 181 - k * PIL * 2 ^ 133)
  else if M * 2 ^ 181 ≤ k * PIL * 2 ^ 133 then
    some (true, k * PIL * 2 ^ 133 - M * 2 ^ 181, k * PIH * 2 ^ 133 - M * 2 ^ 181)
  else none

/-- `gtay a b n = (pc, nc, ps, ns, q)`: Σ_{m ≤ n} (i · a/b)^m / m! = ((pc - nc) + i (ps - ns)) / q, q = b^n · n!.
The term of index m goes to pc, ps, nc or ns as i^m is 1, i, -1 or -i. -/
def gtay (a b : Nat) : Nat → Nat × Nat × Nat × Nat × Nat
  | 0 => (1, 0, 0, 0, 1)
  | n + 1 =>
    match gtay a b n with
    | (pc, nc, ps, ns, q) =>
      if (n + 1) % 4 = 0 then
        (pc * (b * (n + 1)) + a ^ (n + 1), nc * (b * (n + 1)), ps * (b * (n + 1)), ns * (b * (n + 1)),
          q * (b * (n + 1)))
      else if (n + 1) % 4 = 1 then
        (pc * (b * (n + 1)), nc * (b * (n + 1)), ps * (b * (n + 1)) + a ^ (n + 1), ns * (b * (n + 1)),
          q * (b * (n + 1)))
      else if (n + 1) % 4 = 2 then
        (pc * (b * (n + 1)), nc * (b * (n + 1)) + a ^ (n + 1), ps * (b * (n + 1)), ns * (b * (n + 1)),
          q * (b * (n + 1)))
      else
        (pc * (b * (n + 1)), nc * (b * (n + 1)), ps * (b * (n + 1)), ns * (b * (n + 1)) + a ^ (n + 1),
          q * (b * (n + 1)))

/-- The enclosure from the Taylor parts: cos |r| ∈ [P - N - R, P + R - N] / W and sin |r| ∈ [P' - N' - R, P' + R - N'] / W,
when both lower ends are positive. -/
def trigEnclOf (P N P' N' R W : Nat) : Option (Nat × Nat × Nat × Nat × Nat) :=
  if N + R < P ∧ N' + R < P' then some (P - N - R, P + R - N, P' - N' - R, P' + R - N', W) else none

/-- Enclosures (cos lo, cos hi, sin lo, sin hi, denominator) of cos |r| and sin |r| for RL ≤ |r| · 2^314 ≤ RH.
With y = RL · 2^-314 ≤ 1 and the parts of `gtay RL 2^314 15` over q = 2^(314·15) 15!: the common denominator is
W = q · 2^314 · 16 · 16 = 2^(314·16) 16! 16, the remainder y^16 · 17 / (16! 16) is RL^16 · 17 / W, and
δ = (RH - RL) · 2^-314 is (RH - RL) · q · 256 / W. -/
def trigEncl (RL RH : Nat) : Option (Nat × Nat × Nat × Nat × Nat) :=
  if RL ≤ 2 ^ RB then
    match gtay RL (2 ^ RB) TDEG with
    | (pc, nc, ps, ns, q) =>
      trigEnclOf (pc * (2 ^ RB * 256)) (nc * (2 ^ RB * 256)) (ps * (2 ^ RB * 256)) (ns * (2 ^ RB * 256))
        (RL ^ 16 * 17 + (RH - RL) * q * 256) (q * (2 ^ RB * 256))
  else none

/-- The signed enclosure of cos x from k and the reduction (`cosEncl` applies it to a code; k and the reduction are
arguments so that the soundness proof treats them as variables). By k mod 4, cos x = cos (r + k π/2) is cos r, -sin r,
-cos r or sin r, with cos r = cos |r| and sin r = ± sin |r| as r ≥ 0 or r ≤ 0. -/
def cosEnclOf (k : Nat) : Option (Bool × Nat × Nat) → Option (Bool × Nat × Nat × Nat)
  | none => none
  | some (sr, RL, RH) =>
    match trigEncl RL RH with
    | none => none
    | some (cl, ch, sl, sh, W) =>
      if k % 4 = 0 then some (false, cl, ch, W)
      else if k % 4 = 1 then some (!sr, sl, sh, W)
      else if k % 4 = 2 then some (true, cl, ch, W)
      else some (sr, sl, sh, W)

/-- (neg, lo, hi, W) for cos x of a finite code c with magU c > 0: cos x = (neg ? -1 : 1) · V, V ∈ [lo, hi] / W. -/
def cosEncl (c : Nat) : Option (Bool × Nat × Nat × Nat) :=
  cosEnclOf (trigK (magU c)) (trigRed (magU c) (trigK (magU c)))

/-- The signed enclosure of sin x from k, the sign flag s of x and the reduction. sin |x| = sin (r + k π/2): by k mod 4,
sin r, cos r, -sin r, -cos r; sin x = sin |x| for s false and -sin |x| for s true. -/
def sinEnclOf (k : Nat) (s : Bool) : Option (Bool × Nat × Nat) → Option (Bool × Nat × Nat × Nat)
  | none => none
  | some (sr, RL, RH) =>
    match trigEncl RL RH with
    | none => none
    | some (cl, ch, sl, sh, W) =>
      if k % 4 = 0 then some (sr != s, sl, sh, W)
      else if k % 4 = 1 then some (s, cl, ch, W)
      else if k % 4 = 2 then some ((!sr) != s, sl, sh, W)
      else some (!s, cl, ch, W)

/-- (neg, lo, hi, W) for sin x of a finite code c with magU c > 0. -/
def sinEncl (c : Nat) : Option (Bool × Nat × Nat × Nat) :=
  sinEnclOf (trigK (magU c)) (sgn c == 1) (trigRed (magU c) (trigK (magU c)))

/-- A signed table entry from an enclosure: the sign, and the rounded lower end as magnitude. -/
def trigEntry (e : Option (Bool × Nat × Nat × Nat)) : Nat :=
  match e with
  | some (neg, lo, _, W) => (if neg then 32768 else 0) + min (rnMag lo W) 0x7F80
  | none => canonNaN

/-- **The cos table.** -/
def cosTable (c : Nat) : Nat :=
  if isNaN c then canonNaN
  else if c = posInf then canonNaN
  else if c = negInf then canonNaN
  else if magU c = 0 then 0x3F80
  else trigEntry (cosEncl c)

/-- **The sin table.** -/
def sinTable (c : Nat) : Nat :=
  if isNaN c then canonNaN
  else if c = posInf then canonNaN
  else if c = negInf then canonNaN
  else if magU c = 0 then c
  else trigEntry (sinEncl c)

/-- The entry checker of a signed enclosure `e` against the entry `t`. -/
def checkTrigEntry (rn rd : Nat) (e : Option (Bool × Nat × Nat × Nat)) (t : Nat) : Bool :=
  match e with
  | some (neg, lo, hi, W) =>
    decide (0 < W) && isFin t && (sgn t == if neg then 1 else 0) &&
      okAt rn rd (magU t) lo W && okAt rn rd (magU t) hi W
  | none => false

/-- **The cos entry checker.** Non-finite codes and ±0 pass (their entries are fixed by `cosTable`). -/
def checkCos (rn rd c : Nat) : Bool :=
  !isFin c || magU c == 0 || checkTrigEntry rn rd (cosEncl c) (cosTable c)

/-- **The sin entry checker.** -/
def checkSin (rn rd c : Nat) : Bool :=
  !isFin c || magU c == 0 || checkTrigEntry rn rd (sinEncl c) (sinTable c)

end ZkResearch.Bf16
