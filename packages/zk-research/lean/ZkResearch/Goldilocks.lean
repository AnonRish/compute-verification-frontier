/-
The Goldilocks field F_p, p = 2^64 - 2^32 + 1: FlashProve's base field
(`FIELD_P = 0xFFFFFFFF00000001`, FlashProve verifier/src/vf_common.h:381).

`Fin GP` with core's `Lean.Grind.CommRing (Fin n)` instance is the field. That it has no zero
divisors follows from a Lucas certificate (generator 7; p - 1 = 2^32 · 3 · 5 · 17 · 257 · 65537)
that the kernel checks with `decide +kernel` on `powMod` (kernel evaluation only, so no extra axiom).
-/
import ZkResearch.Lucas
import ZkResearch.Lookup

namespace ZkResearch

/-- The Goldilocks prime. -/
def GP : Nat := 18446744069414584321

theorem GP_eq : GP = 2 ^ 64 - 2 ^ 32 + 1 := by decide +kernel

instance : NeZero GP := ⟨by decide⟩

/-- The prime factors of `GP - 1`, with multiplicity. -/
def gFactors : List Nat := List.replicate 32 2 ++ [3, 5, 17, 257, 65537]

theorem gFactors_prod : gFactors.prod = GP - 1 := by decide +kernel

theorem gFactors_mem (q : Nat) (hq : q ∈ gFactors) :
    q = 2 ∨ q = 3 ∨ q = 5 ∨ q = 17 ∨ q = 257 ∨ q = 65537 := by
  simp only [gFactors, List.mem_append, List.mem_replicate, List.mem_cons, List.mem_nil_iff,
    or_false] at hq
  omega

theorem gFactors_prime : ∀ q ∈ gFactors, IsPrimeNat q := by
  intro q hq
  rcases gFactors_mem q hq with h | h | h | h | h | h <;> subst h
  · exact isPrime_of_trialDiv 2 1 (by decide) (by decide) (by decide +kernel)
  · exact isPrime_of_trialDiv 3 1 (by decide) (by decide) (by decide +kernel)
  · exact isPrime_of_trialDiv 5 2 (by decide) (by decide) (by decide +kernel)
  · exact isPrime_of_trialDiv 17 4 (by decide) (by decide) (by decide +kernel)
  · exact isPrime_of_trialDiv 257 16 (by decide) (by decide) (by decide +kernel)
  · exact isPrime_of_trialDiv 65537 256 (by decide) (by decide) (by decide +kernel)

theorem pow_ne_of_powMod (b e : Nat) (he : e < 2 ^ 70) (h : powMod b e GP ≠ 1) :
    b ^ e % GP ≠ 1 := by
  rw [← powMod_eq b e GP (by decide) he]; exact h

theorem gen_pow_full : 7 ^ (GP - 1) % GP = 1 := by
  rw [← powMod_eq 7 (GP - 1) GP (by decide) (by decide +kernel)]
  decide +kernel

theorem gen_pow_part : ∀ q ∈ gFactors, 7 ^ ((GP - 1) / q) % GP ≠ 1 := by
  intro q hq
  rcases gFactors_mem q hq with h | h | h | h | h | h <;> subst h <;>
    exact pow_ne_of_powMod 7 _ (by decide +kernel) (by decide +kernel)

/-- Every nonzero residue modulo `GP` is a unit. -/
theorem GP_unit (a : Nat) (ha0 : 0 < a) (haP : a < GP) : ∃ u, (a * u) % GP = 1 := by
  obtain ⟨k, hk, hka⟩ := lucas_surj GP 7 gFactors (by decide) gFactors_prod gFactors_prime
    gen_pow_full gen_pow_part a ha0 haP
  refine ⟨7 ^ (GP - 1 - k), ?_⟩
  rw [← hka, Nat.mod_mul_mod, ← Nat.pow_add, show k + (GP - 1 - k) = GP - 1 by omega]
  exact gen_pow_full

/-- `Fin GP` has no zero divisors. -/
theorem GF_noZeroDiv (a b : Fin GP) (h : a * b = 0) : a = 0 ∨ b = 0 := by
  by_cases ha : a = 0
  · exact Or.inl ha
  · right
    have ha0 : 0 < a.val := by
      rcases Nat.eq_zero_or_pos a.val with h0 | h0
      · exact absurd (Fin.ext (by rw [h0, Fin.val_zero])) ha
      · exact h0
    obtain ⟨u, hu⟩ := GP_unit a.val ha0 a.isLt
    have hab : (a.val * b.val) % GP = 0 := by
      have := congrArg Fin.val h
      rw [Fin.val_mul, Fin.val_zero] at this
      exact this
    apply Fin.ext
    rw [Fin.val_zero]
    have hb : b.val % GP = (u * (a.val * b.val)) % GP := by
      rw [← Nat.mul_assoc, Nat.mul_mod, Nat.mul_comm u, hu, Nat.one_mul, Nat.mod_mod]
    rw [Nat.mul_mod, hab, Nat.mul_zero, Nat.zero_mod, Nat.mod_eq_of_lt b.isLt] at hb
    exact hb

/-- 
oncomputable: elems lists all p elements; it is for counting in proofs only, and a
compiled constant would be built when the executable starts. -/
noncomputable instance instFiniteDomainGF : FiniteDomain (Fin GP) where
  elems := List.finRange GP
  elems_nodup := List.nodup_finRange GP
  mem_elems := List.mem_finRange
  one_ne_zero := by decide
  noZeroDiv := GF_noZeroDiv

theorem elems_GF : FiniteDomain.elems (R := Fin GP) = List.finRange GP := rfl

/-- `|F_p ^ k| = p ^ k`: the challenge space of `k` independent challenges. -/
theorem card_tuples_GF (k : Nat) : (tuples (List.finRange GP) k).length = GP ^ k := by
  rw [length_tuples, List.length_finRange]

/-- Soundness of the lookup verifier over F_p with `k` independent challenges. -/
theorem lookup_sound_GF (T : Nat → Fin GP) (tsize : Nat) (vs : List (Fin GP))
    (prf : LookupProof) (hbad : ∃ v ∈ vs, ∀ j, j < tsize → T j ≠ v) (k : Nat) :
    ((tuples (List.finRange GP) k).filter (verifyRep T tsize vs prf)).length ≤ vs.length ^ k :=
  verifyRep_count_le T tsize vs prf hbad k

/-- The numbers behind the 2^-128 target: with at most 2^21 looked-up values and three
independent challenges, n^3 · 2^128 ≤ p^3. -/
theorem three_challenges_bound (n : Nat) (hn : n ≤ 2 ^ 21) : n ^ 3 * 2 ^ 128 ≤ GP ^ 3 := by
  have h1 : n ^ 3 ≤ (2 ^ 21) ^ 3 := Nat.pow_le_pow_left hn 3
  have h2 : (2 ^ 21) ^ 3 * 2 ^ 128 ≤ GP ^ 3 := by decide +kernel
  exact Nat.le_trans (Nat.mul_le_mul_right _ h1) h2

end ZkResearch
