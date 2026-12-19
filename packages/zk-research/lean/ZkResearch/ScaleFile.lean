/-!
# FlashProve scale files: a check that no block is switched off, and a theorem that some are

FlashProve's soundness theorem holds at the public scale file that the user is given, and "scale
files in scope can switch off any of the model's blocks, up to all of them (worked out by hand, not
proved)" (FlashProve `lean/THEOREM.md`, "Look first at four things", 3; `lean/GAPS.md` 54 (e);
`lean/Cm/Rel2Idle.lean`, `wIdle`). This file states both sides in Lean:

* `layerActive` and `allBlocksActive`: a check on one layer's scale words (a few roundings and a
  search over 13 weight values) that names an input row and weights at which each block of the
  layer adds something nonzero: `attn_witness`, `ff_witness`, `routed_witness`.
* `normed_dot_zero`: if a norm's exponent is its shift plus `δ`, the product of the normed row with
  any column of weights in -4096 .. 4096, shifted by `k ≥ 2 δ + 20`, is 0, for every row of any
  length, any eps and every such column. `idle_value_off`: FlashProve's `wIdle` is such a file.
* `ref_layer_active` and `idle_layer_inactive`: the reference words pass the check, `wIdle` fails.

The check is sufficient, not necessary: a layer can fail it and still have active blocks (its
witness is one nonzero entry per row, and identical hidden units). Words that fail the check and
are not covered by `normed_dot_zero` are counted in `harness/scale_activity.py`.

The formulas are transcribed from FlashProve `lean/IntegerModel/Model.lean` at commit `9e2bdd8`
(`roundShift`, `clamp`, `balancedLowByte`, `rmsNorm`, `projections`, `attendHead`, `hiddenUnits`,
`downSum`). This file does not import that model (it is built with another Lean and Mathlib), so the
transcription is checked by reading and by `harness/scale_activity.py`, which evaluates a Python
copy of every definition here and compares it with `#eval` of this file. The SiLU and sigmoid tables
(`Ts`, `Sig`) stay parameters: FlashProve proves nothing about them either; the values that the
theorems on the reference words assume are computed by the same script.
-/

namespace ZkResearch.Scale

/-! ## 1. The transcribed formulas -/

/-- Model.lean `roundShift`: `a / 2^k`, rounded, ties up. -/
def roundShift (a : Int) (k : Nat) : Int := (a + 2 ^ (k - 1)) / 2 ^ k

/-- Model.lean `clamp`: `a` cut to `-b .. b`. -/
def clamp (a b : Int) : Int := min (max a (-b)) b

/-- Model.lean `activationBound`. -/
def activationBound : Int := 2047

/-- Model.lean `balancedLowByte`. -/
def balancedLowByte (a : Int) : Int := (a + 128) % 256 - 128

/-- The high part `gh` of a wide gate key (Model.lean `hiddenUnits`, `highPart`). -/
def highPart (gw : Int) : Int := (gw - balancedLowByte gw) / 256

/-- The key at which the SiLU table is read (Model.lean `hiddenUnits`, `key`). -/
def gateKey (gw : Int) : Int := 256 * clamp (highPart gw) 127 + balancedLowByte gw

/-- Model.lean `rmsNorm`'s reciprocal, at the root `r` of the row's sum of squares plus eps. -/
def reciprocal (bits r : Nat) : Int := (2 ^ bits + (r : Int) / 2) / (r : Int)

/-- Model.lean `rmsNorm`'s quotient `w[k]` at the entry `x`. -/
def quotient (bits shift r : Nat) (x : Int) : Int := roundShift (x * reciprocal bits r) shift

/-- Model.lean `rmsNorm`'s output `nr[k]` at the entry `x`. -/
def normEntry (bits shift r : Nat) (x : Int) : Int :=
  clamp (quotient bits shift r x) activationBound

/-- What FlashProve proves of `integerSquareRoot` (`isqrt_spec`): `r` is the root of `n`. -/
def IsRoot (n r : Nat) : Prop := r * r ≤ n ∧ n < (r + 1) * (r + 1)

/-- A row times a column: one entry of Model.lean `product`. -/
def dot : List Int → List Int → Int
  | [], _ => 0
  | _ :: _, [] => 0
  | a :: xs, w :: ws => a * w + dot xs ws

/-- A row's sum of squares (Model.lean `rmsNorm`'s `sumSquares`, a natural number here). -/
def sumSq : List Int → Nat
  | [] => 0
  | x :: xs => x.natAbs * x.natAbs + sumSq xs

/-- A row's sum of absolute values. -/
def sumAbs : List Int → Nat
  | [] => 0
  | x :: xs => x.natAbs + sumAbs xs

/-! ## 2. Arithmetic -/

theorem two_pow_pos_int (n : Nat) : (0 : Int) < 2 ^ n := by
  have h : 0 < 2 ^ n := Nat.two_pow_pos n
  exact_mod_cast h

theorem two_pow_eq (K : Nat) (hK : 1 ≤ K) : (2 : Int) ^ K = 2 * 2 ^ (K - 1) := by
  obtain ⟨k, rfl⟩ : ∃ k, K = k + 1 := ⟨K - 1, by omega⟩
  rw [show k + 1 - 1 = k by omega, Int.pow_succ, Int.mul_comm]

/-- A rounded shift by `K ≥ 1` is at most twice its input, in units of `2^K`. -/
theorem roundShift_natAbs (y : Int) (K : Nat) (hK : 1 ≤ K) :
    (roundShift y K).natAbs * 2 ^ K ≤ 2 * y.natAbs := by
  have hc : (((roundShift y K).natAbs * 2 ^ K : Nat) : Int) ≤ ((2 * y.natAbs : Nat) : Int) := by
    have hh := two_pow_pos_int (K - 1)
    push_cast
    unfold roundShift
    rw [two_pow_eq K hK]
    generalize (2 : Int) ^ (K - 1) = h at hh ⊢
    have h1 := Int.ediv_mul_le (y + h) (b := 2 * h) (by omega)
    have h2 := Int.lt_ediv_add_one_mul_self (y + h) (b := 2 * h) (by omega)
    generalize (y + h) / (2 * h) = q at h1 h2 ⊢
    rw [Int.add_mul, Int.one_mul] at h2
    rcases Int.lt_trichotomy q 0 with hq | hq | hq
    · have hm : q * (2 * h) ≤ -(2 * h) := by
        have := Int.mul_le_mul_of_nonneg_right (show q ≤ -1 by omega)
          (show (0 : Int) ≤ 2 * h by omega)
        omega
      rw [Int.ofNat_natAbs_of_nonpos (a := q) (by omega),
        Int.ofNat_natAbs_of_nonpos (a := y) (by omega), Int.neg_mul]
      omega
    · have h0 : q * (2 * h) = 0 := by rw [hq, Int.zero_mul]
      rw [Int.natAbs_of_nonneg (a := q) (by omega)]
      omega
    · have hm : 2 * h ≤ q * (2 * h) := by
        have := Int.mul_le_mul_of_nonneg_right (show 1 ≤ q by omega)
          (show (0 : Int) ≤ 2 * h by omega)
        omega
      rw [Int.natAbs_of_nonneg (a := q) (by omega), Int.natAbs_of_nonneg (a := y) (by omega)]
      omega
  exact_mod_cast hc

/-- A rounded shift by `K ≥ 1` of a number below `2^(K-1)` in absolute value is 0. -/
theorem roundShift_eq_zero (p : Int) (K : Nat) (hK : 1 ≤ K) (hp : p.natAbs < 2 ^ (K - 1)) :
    roundShift p K = 0 := by
  have hc : ((p.natAbs : Nat) : Int) < ((2 ^ (K - 1) : Nat) : Int) := by exact_mod_cast hp
  push_cast at hc
  unfold roundShift
  rw [two_pow_eq K hK]
  rcases Int.le_total 0 p with h | h
  · have e := Int.natAbs_of_nonneg h
    exact Int.ediv_eq_zero_of_lt (by omega) (by omega)
  · have e := Int.ofNat_natAbs_of_nonpos h
    exact Int.ediv_eq_zero_of_lt (by omega) (by omega)

theorem roundShift_zero (k : Nat) (hk : 1 ≤ k) : roundShift 0 k = 0 :=
  roundShift_eq_zero 0 k hk (by rw [Int.natAbs_zero]; exact Nat.two_pow_pos _)

theorem clamp_natAbs_le (a b : Int) (hb : 0 ≤ b) : (clamp a b).natAbs ≤ a.natAbs := by
  unfold clamp
  rcases Int.le_total 0 a with ha | ha
  · have e1 := Int.natAbs_of_nonneg (show 0 ≤ min (max a (-b)) b by omega)
    have e2 := Int.natAbs_of_nonneg ha
    have : (((min (max a (-b)) b).natAbs : Nat) : Int) ≤ ((a.natAbs : Nat) : Int) := by omega
    exact_mod_cast this
  · have e1 := Int.ofNat_natAbs_of_nonpos (show min (max a (-b)) b ≤ 0 by omega)
    have e2 := Int.ofNat_natAbs_of_nonpos ha
    have : (((min (max a (-b)) b).natAbs : Nat) : Int) ≤ ((a.natAbs : Nat) : Int) := by omega
    exact_mod_cast this

theorem reciprocal_nonneg (bits r : Nat) : 0 ≤ reciprocal bits r := by
  unfold reciprocal
  have := two_pow_pos_int bits
  exact Int.ediv_nonneg (by omega) (by omega)

/-- The reciprocal times the root plus one is at most `4 · 2^bits`, at every root. -/
theorem reciprocal_mul_le (bits r : Nat) :
    reciprocal bits r * ((r : Int) + 1) ≤ 4 * 2 ^ bits := by
  have hp := two_pow_pos_int bits
  have hR := reciprocal_nonneg bits r
  unfold reciprocal at hR ⊢
  rcases Nat.eq_zero_or_pos r with h0 | hr
  · subst h0
    simp only [Int.natCast_zero, Int.ediv_zero, Int.zero_mul]
    omega
  · have hd : (1 : Int) ≤ (r : Int) := by exact_mod_cast hr
    have h1 := Int.ediv_mul_le ((2 : Int) ^ bits + (r : Int) / 2) (b := (r : Int)) (by omega)
    generalize ((2 : Int) ^ bits + (r : Int) / 2) / (r : Int) = R at hR h1 ⊢
    have h2 : R ≤ R * (r : Int) := by
      have := Int.mul_le_mul_of_nonneg_left hd hR
      omega
    rw [Int.mul_add, Int.mul_one]
    by_cases hz : R = 0
    · subst hz
      rw [Int.zero_mul]
      omega
    · have h3 := Int.mul_le_mul_of_nonneg_right (show 1 ≤ R by omega)
        (show (0 : Int) ≤ (r : Int) by omega)
      omega

theorem reciprocal_natAbs_mul_le (bits r : Nat) :
    (reciprocal bits r).natAbs * (r + 1) ≤ 4 * 2 ^ bits := by
  have h := reciprocal_mul_le bits r
  have e := Int.natAbs_of_nonneg (reciprocal_nonneg bits r)
  have : (((reciprocal bits r).natAbs * (r + 1) : Nat) : Int) ≤ ((4 * 2 ^ bits : Nat) : Int) := by
    push_cast
    rw [e]
    exact h
  exact_mod_cast this

/-- One normed entry, squared and scaled by `2^K` twice, is at most `4 R^2 x^2`. -/
theorem normEntry_sq (bits K r : Nat) (hK : 1 ≤ K) (x : Int) :
    (normEntry bits K r x).natAbs * (normEntry bits K r x).natAbs * (2 ^ K * 2 ^ K) ≤
      4 * ((reciprocal bits r).natAbs * (reciprocal bits r).natAbs) * (x.natAbs * x.natAbs) := by
  have h1 := clamp_natAbs_le (quotient bits K r x) activationBound (by decide)
  have h2 := roundShift_natAbs (x * reciprocal bits r) K hK
  rw [Int.natAbs_mul] at h2
  have h3 : (normEntry bits K r x).natAbs * 2 ^ K ≤ 2 * (x.natAbs * (reciprocal bits r).natAbs) :=
    Nat.le_trans (Nat.mul_le_mul_right _ h1) h2
  have h4 := Nat.mul_le_mul h3 h3
  generalize (normEntry bits K r x).natAbs = n at h4 ⊢
  generalize x.natAbs = a at h4 ⊢
  generalize (reciprocal bits r).natAbs = R at h4 ⊢
  generalize 2 ^ K = P at h4 ⊢
  calc n * n * (P * P) = n * P * (n * P) := (Nat.mul_mul_mul_comm n P n P).symm
    _ ≤ 2 * (a * R) * (2 * (a * R)) := h4
    _ = 4 * (R * R) * (a * a) := by
      rw [Nat.mul_mul_mul_comm 2 (a * R) 2 (a * R), Nat.mul_mul_mul_comm a R a R,
        Nat.mul_comm (a * a) (R * R), Nat.mul_assoc 4]

theorem dot_natAbs_le (xs ws : List Int) (hw : ∀ w ∈ ws, w.natAbs ≤ 4096) :
    (dot xs ws).natAbs ≤ 4096 * sumAbs xs := by
  induction xs generalizing ws with
  | nil => simp [dot]
  | cons x xs ih =>
    cases ws with
    | nil => simp [dot]
    | cons w ws =>
      have hw1 := hw w (by simp)
      have ih' := ih ws (fun v hv => hw v (by simp [hv]))
      simp only [dot, sumAbs]
      have h1 := Int.natAbs_add_le (x * w) (dot xs ws)
      rw [Int.natAbs_mul] at h1
      have h2 : x.natAbs * w.natAbs ≤ x.natAbs * 4096 := Nat.mul_le_mul_left _ hw1
      omega

theorem sumAbs_le_sumSq (xs : List Int) : sumAbs xs ≤ sumSq xs := by
  induction xs with
  | nil => simp [sumAbs, sumSq]
  | cons x xs ih =>
    simp only [sumAbs, sumSq]
    have := Nat.le_mul_self x.natAbs
    omega

theorem sumSq_norm_le (bits K r : Nat) (hK : 1 ≤ K) (xs : List Int) :
    sumSq (xs.map (normEntry bits K r)) * (2 ^ K * 2 ^ K) ≤
      4 * ((reciprocal bits r).natAbs * (reciprocal bits r).natAbs) * sumSq xs := by
  induction xs with
  | nil => simp [sumSq]
  | cons x xs ih =>
    simp only [List.map_cons, sumSq, Nat.add_mul, Nat.mul_add]
    exact Nat.add_le_add (normEntry_sq bits K r hK x) ih

/-- A row normed at exponent `K + δ` and shift `K` has a sum of squares of at most `64 · 4^δ`,
whatever the row, its length and eps. -/
theorem normed_sumSq_le (δ K eps r : Nat) (hK : 1 ≤ K) (xs : List Int)
    (hr : IsRoot (sumSq xs + eps) r) :
    sumSq (xs.map (normEntry (K + δ) K r)) ≤ 64 * (2 ^ δ * 2 ^ δ) := by
  have hR := reciprocal_natAbs_mul_le (K + δ) r
  have hS := sumSq_norm_le (K + δ) K r hK xs
  have hX : sumSq xs < (r + 1) * (r + 1) := by have := hr.2; omega
  have hP : 0 < 2 ^ K * 2 ^ K := Nat.mul_pos (Nat.two_pow_pos K) (Nat.two_pow_pos K)
  rw [Nat.pow_add] at hR
  generalize (reciprocal (K + δ) r).natAbs = R at hR hS
  generalize sumSq (xs.map (normEntry (K + δ) K r)) = Q at hS ⊢
  generalize sumSq xs = X at hS hX
  generalize 2 ^ K = P at hR hS hP
  generalize 2 ^ δ = E at hR ⊢
  have h1 : R * R * X ≤ (R * (r + 1)) * (R * (r + 1)) := by
    rw [Nat.mul_mul_mul_comm R (r + 1) R (r + 1)]
    exact Nat.mul_le_mul_left _ (Nat.le_of_lt hX)
  have h2 : (R * (r + 1)) * (R * (r + 1)) ≤ 4 * 4 * (P * P * (E * E)) := by
    have := Nat.mul_le_mul hR hR
    rwa [Nat.mul_mul_mul_comm 4 (P * E) 4 (P * E), Nat.mul_mul_mul_comm P E P E] at this
  have h3 : Q * (P * P) ≤ 64 * (E * E) * (P * P) := by
    calc Q * (P * P) ≤ 4 * (R * R) * X := hS
      _ = 4 * (R * R * X) := Nat.mul_assoc _ _ _
      _ ≤ 4 * (4 * 4 * (P * P * (E * E))) := Nat.mul_le_mul_left 4 (Nat.le_trans h1 h2)
      _ = 64 * (E * E) * (P * P) := by
        rw [Nat.mul_assoc 64 (E * E) (P * P), Nat.mul_comm (E * E) (P * P)]
        omega
  exact Nat.le_of_mul_le_mul_right h3 hP

/-! ## 3. Switched off: exponent near shift -/

/-- **Switched off.** If a norm's exponent is its shift `K` plus `δ`, then for every row (any
length, any entries, any eps, at the root that FlashProve's `integerSquareRoot` returns) and every
column of weights in -4096 .. 4096, the product of the normed row with the column, rounded and
shifted by `k ≥ 2 δ + 20`, is 0. -/
theorem normed_dot_zero (δ K k eps r : Nat) (hK : 1 ≤ K) (hk : 2 * δ + 20 ≤ k)
    (xs ws : List Int) (hr : IsRoot (sumSq xs + eps) r) (hw : ∀ w ∈ ws, w.natAbs ≤ 4096) :
    roundShift (dot (xs.map (normEntry (K + δ) K r)) ws) k = 0 := by
  apply roundShift_eq_zero _ k (by omega)
  have hD := dot_natAbs_le (xs.map (normEntry (K + δ) K r)) ws hw
  have hA := sumAbs_le_sumSq (xs.map (normEntry (K + δ) K r))
  have hQ := normed_sumSq_le δ K eps r hK xs hr
  have hk' : 2 ^ (2 * δ + 19) ≤ 2 ^ (k - 1) := Nat.pow_le_pow_right (by decide) (by omega)
  have e : 2 ^ (2 * δ + 19) = 2 ^ δ * 2 ^ δ * 2 ^ 19 := by
    rw [Nat.pow_add 2 (2 * δ) 19, Nat.two_mul δ, Nat.pow_add 2 δ δ]
  have e19 : (2 : Nat) ^ 19 = 524288 := by decide
  have hE : 0 < 2 ^ δ * 2 ^ δ := Nat.mul_pos (Nat.two_pow_pos δ) (Nat.two_pow_pos δ)
  rw [e19] at e
  omega

/-- At FlashProve's `wIdle` (exponent = shift = 24, eps 1, value and up shifts 24), every value and
every up projection is 0, for every row and every column of weights. -/
theorem idle_value_off (r : Nat) (xs ws : List Int) (hr : IsRoot (sumSq xs + 1) r)
    (hw : ∀ w ∈ ws, w.natAbs ≤ 4096) :
    roundShift (dot (xs.map (normEntry 24 24 r)) ws) 24 = 0 :=
  normed_dot_zero 0 24 24 1 r (by decide) (by decide) xs ws hr hw

/-- A head that attends to one position returns that position's value: Model.lean `attendHead`'s
`(2 acc + total) / (2 total)` with `acc = e v`, `total = e` and `e > 0`. -/
theorem head_one_position (e v : Int) (he : 0 < e) : (2 * (e * v) + e) / (2 * e) = v := by
  have h1 : 2 * (e * v) + e = e + v * (2 * e) := by
    rw [Int.mul_left_comm v 2 e, Int.mul_comm v e, Int.add_comm]
  rw [h1, Int.add_mul_ediv_right e v (by omega),
    Int.ediv_eq_zero_of_lt (a := e) (b := 2 * e) (by omega) (by omega), Int.zero_add]

/-! ## 4. The rows and columns of the witness -/

theorem dot_zeros (n : Nat) (ws : List Int) : dot (List.replicate n 0) ws = 0 := by
  induction n generalizing ws with
  | zero => simp [dot]
  | succ n ih =>
    cases ws with
    | nil => simp [List.replicate_succ, dot]
    | cons w ws => simp [List.replicate_succ, dot, ih]

/-- A row with one nonzero entry, times a column, is that entry times the column's first. -/
theorem dot_oneHot (c w : Int) (n : Nat) (ws : List Int) :
    dot (c :: List.replicate n 0) (w :: ws) = c * w := by
  simp [dot, dot_zeros]

theorem sumSq_oneHot (c : Int) (n : Nat) : sumSq (c :: List.replicate n 0) = c.natAbs * c.natAbs := by
  induction n with
  | zero => simp [sumSq]
  | succ n ih =>
    simp only [sumSq] at ih ⊢
    simp [List.replicate_succ, sumSq] at ih ⊢
    exact ih

/-- `n` identical hidden units add `n` times one unit's term (Model.lean `downSum`). -/
theorem dot_replicate (n : Nat) (a w : Int) :
    dot (List.replicate n a) (List.replicate n w) = (n : Int) * (a * w) := by
  induction n with
  | zero => simp [dot]
  | succ n ih =>
    simp only [List.replicate_succ, dot, ih, Int.natCast_add, Int.natCast_one, Int.add_mul,
      Int.one_mul]
    omega

theorem normEntry_zero (bits K r : Nat) (hK : 1 ≤ K) : normEntry bits K r 0 = 0 := by
  unfold normEntry quotient
  rw [Int.zero_mul, roundShift_zero K hK]
  decide

theorem isRoot_unique {n r s : Nat} (hr : IsRoot n r) (hs : IsRoot n s) : r = s := by
  obtain ⟨hr1, hr2⟩ := hr
  obtain ⟨hs1, hs2⟩ := hs
  rcases Nat.lt_trichotomy r s with h | h | h
  · have : (r + 1) * (r + 1) ≤ s * s := Nat.mul_le_mul h h
    omega
  · exact h
  · have : (s + 1) * (s + 1) ≤ r * r := Nat.mul_le_mul h h
    omega

theorem isRoot_of_le (c eps : Nat) (he : eps ≤ 2 * c) : IsRoot (c * c + eps) c := by
  constructor
  · omega
  · simp only [Nat.add_mul, Nat.mul_add, Nat.mul_one, Nat.one_mul]
    omega

/-! ## 5. The check -/

/-- One layer's scale words: the 13 words of `KL.bin` (kq kk kv ko kg ku kd M1 K1 M2 K2 sh rp), the
two norms' eps from the parameter file, whether the layer is a mixture of experts, and then its
three routed words (kr kgR kuR; unread in a dense layer). -/
structure Words where
  kq : Nat
  kk : Nat
  kv : Nat
  ko : Nat
  kg : Nat
  ku : Nat
  kd : Nat
  M1 : Nat
  K1 : Nat
  M2 : Nat
  K2 : Nat
  sh : Nat
  rp : Nat
  eps1 : Nat
  eps2 : Nat
  moe : Bool
  kr : Nat
  kgR : Nat
  kuR : Nat
deriving Repr, DecidableEq

/-- The sizes the witness uses: entries of a head (`dh`), hidden units of a dense layer (`f`) and of
an expert (`fe`). -/
structure Dims where
  dh : Nat
  f : Nat
  fe : Nat
deriving Repr, DecidableEq

/-- The weight values that the check tries. -/
def cands : List Int := [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4095]

theorem cands_range : ∀ w ∈ cands, 1 ≤ w ∧ w ≤ 4095 := by decide

/-- The witness row's one nonzero entry is `2^j` with `j = min M 38`: below 2^39 (range condition
8), and its own root. -/
def wExp (M : Nat) : Nat := min M 38
def wRoot (M : Nat) : Nat := 2 ^ wExp M
def wRow (M : Nat) : Int := (wRoot M : Int)

/-- Range conditions 2, 3, 4, 7 (-32,768 .. 32,767) and 6 (-16,384 .. 16,383) of FlashProve
`docs/model.md` section 9. -/
def inQ (a : Int) : Bool := decide (-32768 ≤ a) && decide (a ≤ 32767)
def inGH (a : Int) : Bool := decide (-16384 ≤ a) && decide (a ≤ 16383)

/-- The witness row is its own root when eps is at most twice it. -/
def rowOK (M eps : Nat) : Bool := decide (eps ≤ 2 * wRoot M)

/-- Every shift at least 1, as FlashProve's Model asks; at shift 0, `roundShift 0 0 = 1`. -/
def shiftsOK (w : Words) : Bool :=
  decide (1 ≤ w.kq ∧ 1 ≤ w.kk ∧ 1 ≤ w.kv ∧ 1 ≤ w.ko ∧ 1 ≤ w.kg ∧ 1 ≤ w.ku ∧ 1 ≤ w.kd ∧
    1 ≤ w.K1 ∧ 1 ≤ w.K2 ∧ 1 ≤ w.kr ∧ 1 ≤ w.kgR ∧ 1 ≤ w.kuR)

def normW (M K : Nat) : Int := normEntry M K (wRoot M) (wRow M)
def quotW (M K : Nat) : Int := quotient M K (wRoot M) (wRow M)

/-- Attention at a one-token prompt: one value column `wv` (head 0, entry 0; the other value
columns the same), the head returns the value (`head_one_position`), and the output projection
reads the head's `dh` entries through the weight `wo`. -/
def attnValue (w : Words) (wv : Int) : Int := roundShift (normW w.M1 w.K1 * wv) w.kv
def attnAdd (d : Dims) (w : Words) (wv wo : Int) : Int :=
  roundShift ((d.dh : Int) * (clamp (attnValue w wv) activationBound * wo)) w.ko

def attnActive (d : Dims) (w : Words) : Bool :=
  rowOK w.M1 w.eps1 && inQ (quotW w.M1 w.K1) &&
    cands.any fun wv => inQ (attnValue w wv) && cands.any fun wo => attnAdd d w wv wo != 0

/-- The dense block, or a mixture layer's shared expert: `n` identical hidden units with gate
weight 4095, up weight `wu` and down weight `wd`. -/
def ffGate (w : Words) : Int := roundShift (normW w.M2 w.K2 * 4095) w.kg
def ffKey (w : Words) : Int := gateKey (ffGate w)
def ffUp (w : Words) (wu : Int) : Int := roundShift (normW w.M2 w.K2 * wu) w.ku
def ffUnits (d : Dims) (w : Words) : Nat := if w.moe then d.fe else d.f
def ffAdd (d : Dims) (w : Words) (s wu wd : Int) : Int :=
  roundShift ((ffUnits d w : Int) * (s * ffUp w wu * wd)) w.kd

def ffActive (d : Dims) (w : Words) (s : Int) : Bool :=
  rowOK w.M2 w.eps2 && inQ (quotW w.M2 w.K2) && inGH (highPart (ffGate w)) &&
    cands.any fun wu => inQ (ffUp w wu) && cands.any fun wd => ffAdd d w s wu wd != 0

/-- A mixture layer's routed expert, with router weights 0: every logit is 0, expert 0 is chosen,
and its input is `roundShift (Sig 0 · m) 16`; the shared expert's weights are 0. -/
def rtIn (w : Words) (sc : Int) : Int := roundShift (sc * normW w.M2 w.K2) 16
def rtGate (w : Words) (sc : Int) : Int := roundShift (rtIn w sc * 4095) w.kgR
def rtKey (w : Words) (sc : Int) : Int := gateKey (rtGate w sc)
def rtUp (w : Words) (sc wu : Int) : Int := roundShift (rtIn w sc * wu) w.kuR
def rtAdd (d : Dims) (w : Words) (sc s wu wd : Int) : Int :=
  roundShift ((d.fe : Int) * (s * rtUp w sc wu * wd)) w.kd

def rtActive (d : Dims) (w : Words) (sc s : Int) : Bool :=
  !w.moe || (inGH (highPart (rtGate w sc)) &&
    cands.any fun wu => inQ (rtUp w sc wu) && cands.any fun wd => rtAdd d w sc s wu wd != 0)

/-- **The check of one layer.** `Ts` and `Sig` are the SiLU and sigmoid tables. -/
def layerActive (Ts Sig : Int → Int) (d : Dims) (w : Words) : Bool :=
  shiftsOK w && attnActive d w && ffActive d w (Ts (ffKey w)) &&
    rtActive d w (Sig 0) (Ts (rtKey w (Sig 0)))

/-- **`allBlocksActive`**: the check at every layer of a scale file. -/
def allBlocksActive (Ts Sig : Int → Int) (d : Dims) (ws : List Words) : Bool :=
  ws.all (layerActive Ts Sig d)

/-! ## 6. What the check gives: a witness per block -/

theorem wRow_natAbs (M : Nat) : (wRow M).natAbs = wRoot M := rfl

theorem wRoot_le (M : Nat) : wRoot M ≤ 2 ^ 38 :=
  Nat.pow_le_pow_right (by decide) (Nat.min_le_right _ _)

theorem wRow_range (M eps : Nat) (he : eps ≤ 2 * wRoot M) :
    (wRow M).natAbs < 2 ^ 39 ∧ (wRow M).natAbs * (wRow M).natAbs + eps < 2 ^ 78 := by
  rw [wRow_natAbs]
  have h1 := wRoot_le M
  have h2 := Nat.mul_le_mul h1 h1
  have h3 : (2 : Nat) ^ 38 < 2 ^ 39 := by decide
  have h4 : (2 : Nat) ^ 38 * 2 ^ 38 + 2 * 2 ^ 38 < 2 ^ 78 := by decide
  constructor <;> omega

theorem wRoot_isRoot (M eps : Nat) (he : eps ≤ 2 * wRoot M) (r : Nat)
    (hr : IsRoot ((wRow M).natAbs * (wRow M).natAbs + eps) r) : r = wRoot M := by
  rw [wRow_natAbs] at hr
  exact isRoot_unique hr (isRoot_of_le _ _ he)

/-- **Attention is live.** If the check passes, there is an input row (one nonzero entry, within
range conditions 1 and 8) and there are weights in 1 .. 4095 at which, at FlashProve's root of the
row, the quotient and the wide value meet their range conditions and the output projection is not
0. -/
theorem attn_witness (d : Dims) (w : Words) (h : attnActive d w = true) :
    ∃ c wv wo : Int, 1 ≤ wv ∧ wv ≤ 4095 ∧ 1 ≤ wo ∧ wo ≤ 4095 ∧ c.natAbs < 2 ^ 39 ∧
      c.natAbs * c.natAbs + w.eps1 < 2 ^ 78 ∧
      ∀ r, IsRoot (c.natAbs * c.natAbs + w.eps1) r →
        inQ (quotient w.M1 w.K1 r c) = true ∧
        inQ (roundShift (normEntry w.M1 w.K1 r c * wv) w.kv) = true ∧
        roundShift ((d.dh : Int) * (clamp (roundShift (normEntry w.M1 w.K1 r c * wv) w.kv)
          activationBound * wo)) w.ko ≠ 0 := by
  simp only [attnActive, Bool.and_eq_true, List.any_eq_true, bne_iff_ne, ne_eq] at h
  obtain ⟨⟨hrow, hq⟩, wv, hwv, hv, wo, hwo, ho⟩ := h
  have he : w.eps1 ≤ 2 * wRoot w.M1 := by simpa [rowOK] using hrow
  obtain ⟨hc1, hc2⟩ := wRow_range w.M1 w.eps1 he
  refine ⟨wRow w.M1, wv, wo, (cands_range wv hwv).1, (cands_range wv hwv).2,
    (cands_range wo hwo).1, (cands_range wo hwo).2, hc1, hc2, ?_⟩
  intro r hr
  have := wRoot_isRoot w.M1 w.eps1 he r hr
  subst this
  exact ⟨hq, hv, ho⟩

/-- **The dense block, or the shared expert, is live.** -/
theorem ff_witness (Ts : Int → Int) (d : Dims) (w : Words)
    (h : ffActive d w (Ts (ffKey w)) = true) :
    ∃ c wu wd : Int, 1 ≤ wu ∧ wu ≤ 4095 ∧ 1 ≤ wd ∧ wd ≤ 4095 ∧ c.natAbs < 2 ^ 39 ∧
      c.natAbs * c.natAbs + w.eps2 < 2 ^ 78 ∧
      ∀ r, IsRoot (c.natAbs * c.natAbs + w.eps2) r →
        inQ (quotient w.M2 w.K2 r c) = true ∧
        inGH (highPart (roundShift (normEntry w.M2 w.K2 r c * 4095) w.kg)) = true ∧
        inQ (roundShift (normEntry w.M2 w.K2 r c * wu) w.ku) = true ∧
        roundShift ((ffUnits d w : Int) *
          (Ts (gateKey (roundShift (normEntry w.M2 w.K2 r c * 4095) w.kg)) *
            roundShift (normEntry w.M2 w.K2 r c * wu) w.ku * wd)) w.kd ≠ 0 := by
  simp only [ffActive, Bool.and_eq_true, List.any_eq_true, bne_iff_ne, ne_eq] at h
  obtain ⟨⟨⟨hrow, hq⟩, hg⟩, wu, hwu, hu, wd, hwd, ho⟩ := h
  have he : w.eps2 ≤ 2 * wRoot w.M2 := by simpa [rowOK] using hrow
  obtain ⟨hc1, hc2⟩ := wRow_range w.M2 w.eps2 he
  refine ⟨wRow w.M2, wu, wd, (cands_range wu hwu).1, (cands_range wu hwu).2,
    (cands_range wd hwd).1, (cands_range wd hwd).2, hc1, hc2, ?_⟩
  intro r hr
  have := wRoot_isRoot w.M2 w.eps2 he r hr
  subst this
  exact ⟨hq, hg, hu, ho⟩

/-- **The routed expert is live** (in a mixture layer), at the same row as the shared expert. -/
theorem routed_witness (Ts Sig : Int → Int) (d : Dims) (w : Words) (hm : w.moe = true)
    (hrow : rowOK w.M2 w.eps2 = true) (h : rtActive d w (Sig 0) (Ts (rtKey w (Sig 0))) = true) :
    ∃ c wu wd : Int, 1 ≤ wu ∧ wu ≤ 4095 ∧ 1 ≤ wd ∧ wd ≤ 4095 ∧ c.natAbs < 2 ^ 39 ∧
      c.natAbs * c.natAbs + w.eps2 < 2 ^ 78 ∧
      ∀ r, IsRoot (c.natAbs * c.natAbs + w.eps2) r →
        let xr := roundShift (Sig 0 * normEntry w.M2 w.K2 r c) 16
        inGH (highPart (roundShift (xr * 4095) w.kgR)) = true ∧
        inQ (roundShift (xr * wu) w.kuR) = true ∧
        roundShift ((d.fe : Int) * (Ts (gateKey (roundShift (xr * 4095) w.kgR)) *
          roundShift (xr * wu) w.kuR * wd)) w.kd ≠ 0 := by
  simp only [rtActive, hm, Bool.not_true, Bool.false_or, Bool.and_eq_true, List.any_eq_true,
    bne_iff_ne, ne_eq] at h
  obtain ⟨hg, wu, hwu, hu, wd, hwd, ho⟩ := h
  have he : w.eps2 ≤ 2 * wRoot w.M2 := by simpa [rowOK] using hrow
  obtain ⟨hc1, hc2⟩ := wRow_range w.M2 w.eps2 he
  refine ⟨wRow w.M2, wu, wd, (cands_range wu hwu).1, (cands_range wu hwu).2,
    (cands_range wd hwd).1, (cands_range wd hwd).2, hc1, hc2, ?_⟩
  intro r hr
  have := wRoot_isRoot w.M2 w.eps2 he r hr
  subst this
  exact ⟨hg, hu, ho⟩

/-- **Every block of a checked layer is live.** -/
theorem layerActive_witness (Ts Sig : Int → Int) (d : Dims) (w : Words)
    (h : layerActive Ts Sig d w = true) :
    attnActive d w = true ∧ ffActive d w (Ts (ffKey w)) = true ∧
      (w.moe = true → rtActive d w (Sig 0) (Ts (rtKey w (Sig 0))) = true ∧
        rowOK w.M2 w.eps2 = true) := by
  simp only [layerActive, Bool.and_eq_true] at h
  obtain ⟨⟨⟨_, ha⟩, hf⟩, hr⟩ := h
  refine ⟨ha, hf, fun _ => ⟨hr, ?_⟩⟩
  simp only [ffActive, Bool.and_eq_true] at hf
  exact hf.1.1.1

/-! ## 7. The reference words and `wIdle` -/

/-- FlashProve's reference words (`examples/full-size/config/KL.bin`, the same in all 48 layers but
for `rp`; mixture layers' routed words 17, 16, 20; eps 53,687 in `policy.txt`). -/
def refWords (moe : Bool) : Words :=
  { kq := 29, kk := 29, kv := 17, ko := 17, kg := 16, ku := 20, kd := 19, M1 := 44, K1 := 30,
    M2 := 44, K2 := 30, sh := 8, rp := 1, eps1 := 53687, eps2 := 53687, moe := moe,
    kr := 17, kgR := 16, kuR := 20 }

/-- The full-size sizes (`policy.txt`: dh 128, f 16,384, fe 8,192). -/
def refDims : Dims := { dh := 128, f := 16384, fe := 8192 }

/-- FlashProve `Cm/Rel2Idle.lean` `wIdle`: kq kk kv ko kg ku kd kr kg' ku' = 16 16 24 19 24 24 19
24 24 24, both norms (24, 24, 1), sh 8. -/
def idleWords (moe : Bool) : Words :=
  { kq := 16, kk := 16, kv := 24, ko := 19, kg := 24, ku := 24, kd := 19, M1 := 24, K1 := 24,
    M2 := 24, K2 := 24, sh := 8, rp := 1, eps1 := 1, eps2 := 1, moe := moe,
    kr := 24, kgR := 24, kuR := 24 }

/-- The reference words pass the check, given three table entries (FlashProve's SiLU table at eg 8,
smax 4,095 has `Ts 128 = 20` and `Ts 64 = 9`; its sigmoid table has `Sig 0 = 32,768`; computed by
`harness/scale_activity.py` from the table definitions). -/
theorem ref_layer_active (Ts Sig : Int → Int) (moe : Bool) (h20 : Ts 128 = 20) (h9 : Ts 64 = 9)
    (hS : Sig 0 = 32768) : layerActive Ts Sig refDims (refWords moe) = true := by
  have k1 : ffKey (refWords moe) = 128 := by cases moe <;> decide
  have k2 : rtKey (refWords moe) 32768 = 64 := by cases moe <;> decide
  unfold layerActive
  rw [hS, k2, k1, h20, h9]
  cases moe <;> decide

theorem idle_attn_off (d : Dims) (moe : Bool) : attnActive d (idleWords moe) = false := by
  have hv : ∀ wv ∈ cands, attnValue (idleWords moe) wv = 0 := by cases moe <;> decide
  rw [Bool.eq_false_iff]
  intro h
  simp only [attnActive, Bool.and_eq_true, List.any_eq_true, bne_iff_ne, ne_eq] at h
  obtain ⟨-, wv, hwv, -, wo, -, ho⟩ := h
  apply ho
  unfold attnAdd
  rw [hv wv hwv, show clamp 0 activationBound = 0 by decide, Int.zero_mul, Int.mul_zero]
  exact roundShift_zero _ (by cases moe <;> decide)

/-- `wIdle` fails the check, at any sizes and any tables. -/
theorem idle_layer_inactive (Ts Sig : Int → Int) (d : Dims) (moe : Bool) :
    layerActive Ts Sig d (idleWords moe) = false := by
  unfold layerActive
  rw [idle_attn_off]
  simp

end ZkResearch.Scale
