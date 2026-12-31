/-
**The bf16 `cos` and `sin` table theorems** (Phase 4, Priority B): `ZkResearch.Bf16.cosTable` and
`sinTable` against Mathlib's `Real.cos` and `Real.sin`, on all 65,536 codes.

* `cosTable_correct`: NaN, +Inf, -Inf ↦ 0x7FC0; every finite code x has a finite entry T with
  |T - cos x| ≤ 2^-8 |cos x| + 2^-120 (at ±0 the entry is 1, exact);
* `cosTable_tight`: the error is at most 985802/1000000 of the bound; `cosTable_attained`: at the
  code 0x7EC8 it is at least 985801/1000000 of it (the entry lies below the enclosure: `lowerOK`);
* `sinTable_correct`: NaN, +Inf, -Inf ↦ 0x7FC0; every finite code has a finite entry within the same
  bound of sin x (at ±0 the entry is the code itself, exact);
* `sinTable_tight` (988299/1000000) and `sinTable_attained` (988298/1000000 at 0x7C85, where the
  entry lies above the enclosure: `upperOK`, `upper_between`);
* `decideBytesCos_true_cos`, `decideBytesSin_true_sin` (Phase 18): end to end on raw bytes, as
  `decideBytesExp_true_exp`.

Ingredients: `ZkReal.Trig` (enclosure and checker soundness), `ZkReal.AllCodesCos` and
`ZkReal.AllCodesSin` (the kernel's evaluation of the checkers on all codes, `decide +kernel`),
`lowerOK`, `lowerOK_real`, `lower_between` from `ZkReal.Theorem` and `bf16val_of_sgn0` from
`ZkReal.ExpSig`.
-/
import ZkReal.Trig
import ZkReal.AllCodesCos
import ZkReal.AllCodesSin
import ZkReal.Theorem
import ZkReal.ExpSig
import ZkResearch.Bf16FnVerifier

namespace ZkReal

open ZkResearch.Bf16

/-! ### An entry above its enclosure -/

/-- tm · 2^-133 ≥ p/q + ρ (2^-8 p/q + 2^-120) with ρ = rn / rd, both sides multiplied by q · 2^133
(`lowerOK` seen from above). -/
def upperOK (rn rd tm p q : ℕ) : Bool :=
  decide (p * 2 ^ 133 ≤ tm * q) &&
    decide (rn * (p * 2 ^ 125 + q * 2 ^ 13) ≤ rd * (tm * q - p * 2 ^ 133))

theorem upperOK_real {rn rd tm p q : ℕ} (hq : 0 < q) (h : upperOK rn rd tm p q = true) :
    (p : ℝ) / q ≤ (tm : ℝ) / 2 ^ 133 ∧
      (rn : ℝ) * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) ≤ rd * ((tm : ℝ) / 2 ^ 133 - (p : ℝ) / q) := by
  unfold upperOK at h
  simp only [Bool.and_eq_true, decide_eq_true_eq] at h
  obtain ⟨h1, h2⟩ := h
  have hq' : (0 : ℝ) < q := by exact_mod_cast hq
  have h1' : (p : ℝ) * 2 ^ 133 ≤ tm * q := by exact_mod_cast h1
  have h2' : (rn : ℝ) * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13) ≤ rd * ((tm : ℝ) * q - p * 2 ^ 133) := by
    have h3 := (Nat.cast_le (α := ℝ)).mpr h2
    rw [Nat.cast_mul (rd : ℕ), Nat.cast_sub h1] at h3
    push_cast at h3
    linarith
  clear h2
  constructor
  · rw [div_le_div_iff₀ hq' (by positivity)]
    linarith
  · have e1 : (rn : ℝ) * ((p : ℝ) / q / 2 ^ 8 + 1 / 2 ^ 120) =
        ((rn : ℝ) * ((p : ℝ) * 2 ^ 125 + q * 2 ^ 13)) / (q * 2 ^ 133) := by
      field_simp
    have e2 : (rd : ℝ) * ((tm : ℝ) / 2 ^ 133 - (p : ℝ) / q) =
        ((rd : ℝ) * ((tm : ℝ) * q - p * 2 ^ 133)) / (q * 2 ^ 133) := by
      field_simp
    rw [e1, e2]
    exact div_le_div_of_nonneg_right h2' (by positivity)

/-- An entry T at least ρ (2^-8 hi + 2^-120) above the upper end hi of an enclosure of V is at least
ρ (2^-8 V + 2^-120) away from V. -/
theorem upper_between {rn rd T hi V : ℝ} (hrn : 0 ≤ rn) (hrd : 0 ≤ rd) (hT : hi ≤ T) (hhi : V ≤ hi)
    (h : rn * (hi / 2 ^ 8 + 1 / 2 ^ 120) ≤ rd * (T - hi)) :
    rn * (V / 2 ^ 8 + 1 / 2 ^ 120) ≤ rd * |T - V| := by
  rw [abs_of_nonneg (by linarith)]
  have h1 : rn * (V / 2 ^ 8 + 1 / 2 ^ 120) ≤ rn * (hi / 2 ^ 8 + 1 / 2 ^ 120) :=
    mul_le_mul_of_nonneg_left (by linarith) hrn
  have h2 : rd * (T - hi) ≤ rd * (T - V) := mul_le_mul_of_nonneg_left (by linarith) hrd
  linarith

/-! ### cos -/

/-- **Tightness (cos).** -/
theorem cosTable_tight (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (cosTable c) = true ∧
      |bf16val (cosTable c) - Real.cos (bf16val c)| ≤
        985802 / 1000000 * (|Real.cos (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨h1, h2⟩ := checkCos_sound (rn := 985802) (rd := 1000000) (by norm_num) hfin
    (checkCos_all c hc)
  refine ⟨h1, ?_⟩
  push_cast at h2
  rw [div_mul_eq_mul_div, le_div_iff₀ (by norm_num)]
  linarith

/-- The bound of FlashProve-Next's `Elem_f` row (u = 2^-8, η = 2^-120), for cos. -/
theorem cosTable_bound (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (cosTable c) = true ∧
      |bf16val (cosTable c) - Real.cos (bf16val c)| ≤ |Real.cos (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120 := by
  obtain ⟨h1, h2⟩ := cosTable_tight c hc hfin
  refine ⟨h1, ?_⟩
  have hB : 0 ≤ |Real.cos (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120 := by positivity
  linarith

/-- **The cos table theorem, all 65,536 codes.** -/
theorem cosTable_correct (c : ℕ) (hc : c < 65536) :
    (isNaN c = true → cosTable c = canonNaN) ∧
      (c = posInf → cosTable c = canonNaN) ∧
      (c = negInf → cosTable c = canonNaN) ∧
      (isFin c = true → isFin (cosTable c) = true ∧
        |bf16val (cosTable c) - Real.cos (bf16val c)| ≤ |Real.cos (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  refine ⟨fun h => ?_, fun h => ?_, fun h => ?_, fun h => cosTable_bound c hc h⟩
  · simp only [cosTable, h, ↓reduceIte]
  · subst h
    decide
  · subst h
    decide

/-- The enclosure of cos x at the code 0x7EC8 (x = 200 · 2^119), where the error ratio is largest. -/
def cosE7EC8 : Bool × ℕ × ℕ × ℕ := (cosEncl 32456).getD (true, 0, 0, 0)

theorem cos_7EC8_facts :
    cosEncl 32456 = some (cosE7EC8.1, cosE7EC8.2.1, cosE7EC8.2.2.1, cosE7EC8.2.2.2) ∧
      cosE7EC8.1 = false ∧ 0 < cosE7EC8.2.2.2 ∧ sgn (cosTable 32456) = 0 ∧
      lowerOK 985801 1000000 (magU (cosTable 32456)) cosE7EC8.2.1 cosE7EC8.2.2.2 = true := by
  decide +kernel

/-- **The cos bound is nearly attained.** At the code 0x7EC8 (x = 200 · 2^119) the entry lies below
the enclosure of cos x > 0, and the error is at least 985801/1000000 of the bound. -/
theorem cosTable_attained :
    985801 / 1000000 * (|Real.cos (bf16val 32456)| / 2 ^ 8 + 1 / 2 ^ 120) ≤
      |bf16val (cosTable 32456) - Real.cos (bf16val 32456)| := by
  obtain ⟨he, hneg, hW, hsg, hok⟩ := cos_7EC8_facts
  obtain ⟨-, hlo0, hlo, -⟩ := cosEncl_spec he
  rw [hneg, bsign_false, one_mul] at hlo
  obtain ⟨hT, hgap⟩ := lowerOK_real hW hok
  have hV : 0 < Real.cos (bf16val 32456) := by
    refine lt_of_lt_of_le (div_pos ?_ ?_) hlo
    · exact_mod_cast hlo0
    · exact_mod_cast hW
  rw [abs_of_pos hV, bf16val_of_sgn0 hsg]
  have key := lower_between (rn := (985801 : ℕ)) (rd := (1000000 : ℕ)) (by norm_num) hT hlo hgap
  push_cast at key
  rw [div_mul_eq_mul_div, div_le_iff₀ (by norm_num)]
  linarith

/-! ### sin -/

/-- **Tightness (sin).** -/
theorem sinTable_tight (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (sinTable c) = true ∧
      |bf16val (sinTable c) - Real.sin (bf16val c)| ≤
        988299 / 1000000 * (|Real.sin (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨h1, h2⟩ := checkSin_sound (rn := 988299) (rd := 1000000) (by norm_num) hfin
    (checkSin_all c hc)
  refine ⟨h1, ?_⟩
  push_cast at h2
  rw [div_mul_eq_mul_div, le_div_iff₀ (by norm_num)]
  linarith

/-- The bound of FlashProve-Next's `Elem_f` row (u = 2^-8, η = 2^-120), for sin. -/
theorem sinTable_bound (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (sinTable c) = true ∧
      |bf16val (sinTable c) - Real.sin (bf16val c)| ≤ |Real.sin (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120 := by
  obtain ⟨h1, h2⟩ := sinTable_tight c hc hfin
  refine ⟨h1, ?_⟩
  have hB : 0 ≤ |Real.sin (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120 := by positivity
  linarith

/-- **The sin table theorem, all 65,536 codes.** -/
theorem sinTable_correct (c : ℕ) (hc : c < 65536) :
    (isNaN c = true → sinTable c = canonNaN) ∧
      (c = posInf → sinTable c = canonNaN) ∧
      (c = negInf → sinTable c = canonNaN) ∧
      (isFin c = true → isFin (sinTable c) = true ∧
        |bf16val (sinTable c) - Real.sin (bf16val c)| ≤ |Real.sin (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  refine ⟨fun h => ?_, fun h => ?_, fun h => ?_, fun h => sinTable_bound c hc h⟩
  · simp only [sinTable, h, ↓reduceIte]
  · subst h
    decide
  · subst h
    decide

/-- The enclosure of sin x at the code 0x7C85 (x = 133 · 2^115), where the error ratio is largest. -/
def sinE7C85 : Bool × ℕ × ℕ × ℕ := (sinEncl 31877).getD (true, 0, 0, 0)

theorem sin_7C85_facts :
    sinEncl 31877 = some (sinE7C85.1, sinE7C85.2.1, sinE7C85.2.2.1, sinE7C85.2.2.2) ∧
      sinE7C85.1 = false ∧ 0 < sinE7C85.2.2.2 ∧ sgn (sinTable 31877) = 0 ∧
      upperOK 988298 1000000 (magU (sinTable 31877)) sinE7C85.2.2.1 sinE7C85.2.2.2 = true := by
  decide +kernel

/-- **The sin bound is nearly attained.** At the code 0x7C85 (x = 133 · 2^115) the entry lies above
the enclosure of sin x > 0, and the error is at least 988298/1000000 of the bound. -/
theorem sinTable_attained :
    988298 / 1000000 * (|Real.sin (bf16val 31877)| / 2 ^ 8 + 1 / 2 ^ 120) ≤
      |bf16val (sinTable 31877) - Real.sin (bf16val 31877)| := by
  obtain ⟨he, hneg, hW, hsg, hok⟩ := sin_7C85_facts
  obtain ⟨-, hlo0, hlo, hhi⟩ := sinEncl_spec he
  rw [hneg, bsign_false, one_mul] at hlo hhi
  obtain ⟨hT, hgap⟩ := upperOK_real hW hok
  have hV : 0 < Real.sin (bf16val 31877) := by
    refine lt_of_lt_of_le (div_pos ?_ ?_) hlo
    · exact_mod_cast hlo0
    · exact_mod_cast hW
  rw [abs_of_pos hV, bf16val_of_sgn0 hsg]
  have key := upper_between (rn := (988298 : ℕ)) (rd := (1000000 : ℕ)) (by positivity) (by positivity)
    hT hhi hgap
  push_cast at key
  rw [div_mul_eq_mul_div, div_le_iff₀ (by norm_num)]
  linarith

/-! ### On raw bytes (Phase 18) -/

section RawBytes

open ZkResearch

/-- **End to end, on raw bytes (cos).** If `cvf-bf16 verify-fn cos` (`decideBytesCos`) accepts on
more than a 2^-128 fraction of the p^3 challenge triples, the claim decodes to xs.map cosTable,
so every claimed output satisfies `cosTable_correct`. -/
theorem decideBytesCos_true_cos (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesCos commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs : List ℕ, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map cosTable) ∧
      ∀ x ∈ xs, x < 65536 ∧
        (isNaN x = true → cosTable x = canonNaN) ∧
        (x = posInf → cosTable x = canonNaN) ∧
        (x = negInf → cosTable x = canonNaN) ∧
        (isFin x = true → isFin (cosTable x) = true ∧
          |bf16val (cosTable x) - Real.cos (bf16val x)| ≤ |Real.cos (bf16val x)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨xs, hx, hy⟩ := decideBytesCos_sound' commitArg req claim metaB mult h
  refine ⟨xs, hx, hy, fun x hxm => ?_⟩
  have hlt := (Bytes.decodeCodes_some hx).2 x hxm
  exact ⟨hlt, cosTable_correct x hlt⟩

/-- **End to end, on raw bytes (sin).** The same for sin. -/
theorem decideBytesSin_true_sin (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSin commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs : List ℕ, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map sinTable) ∧
      ∀ x ∈ xs, x < 65536 ∧
        (isNaN x = true → sinTable x = canonNaN) ∧
        (x = posInf → sinTable x = canonNaN) ∧
        (x = negInf → sinTable x = canonNaN) ∧
        (isFin x = true → isFin (sinTable x) = true ∧
          |bf16val (sinTable x) - Real.sin (bf16val x)| ≤ |Real.sin (bf16val x)| / 2 ^ 8 + 1 / 2 ^ 120) := by
  obtain ⟨xs, hx, hy⟩ := decideBytesSin_sound' commitArg req claim metaB mult h
  refine ⟨xs, hx, hy, fun x hxm => ?_⟩
  have hlt := (Bytes.decodeCodes_some hx).2 x hxm
  exact ⟨hlt, sinTable_correct x hlt⟩

end RawBytes

end ZkReal
