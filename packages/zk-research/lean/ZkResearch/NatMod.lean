/-
Modular exponentiation by squaring with structural recursion on a bit budget, so the Lean kernel
can evaluate it on 64-bit numbers (`decide +kernel`, GMP-backed `Nat`), and a proof that it
equals `b ^ e % m`. Primality certificates use it so that the kernel never evaluates `b ^ e`
itself.
-/
namespace ZkResearch

def powModAux (m : Nat) : Nat → Nat → Nat → Nat → Nat
  | 0, _, _, acc => acc
  | fuel + 1, b, e, acc =>
    powModAux m fuel ((b * b) % m) (e / 2) (if e % 2 = 1 then (acc * b) % m else acc)

/-- `powMod b e m = b ^ e % m` for `e < 2 ^ 70` and `m > 0` (`powMod_eq`). -/
def powMod (b e m : Nat) : Nat := powModAux m 70 (b % m) e (1 % m)

theorem powModAux_eq (m : Nat) (hm : 0 < m) :
    ∀ (fuel b e acc : Nat), e < 2 ^ fuel → acc < m →
      powModAux m fuel b e acc = (acc * b ^ e) % m
  | 0, b, e, acc, he, hacc => by
    have : e = 0 := by simp at he; omega
    subst this
    simp [powModAux, Nat.mod_eq_of_lt hacc]
  | fuel + 1, b, e, acc, he, hacc => by
    have he2 : e / 2 < 2 ^ fuel := by rw [Nat.pow_succ] at he; omega
    simp only [powModAux]
    by_cases h1 : e % 2 = 1
    · simp only [h1, ite_true]
      rw [powModAux_eq m hm fuel _ _ _ he2 (Nat.mod_lt _ hm)]
      rw [Nat.mod_mul_mod, ← Nat.mul_mod_mod, ← Nat.pow_mod, Nat.mul_mod_mod]
      congr 1
      have he' : b ^ e = b * (b * b) ^ (e / 2) := by
        conv => lhs; rw [show e = 2 * (e / 2) + 1 by omega]
        rw [Nat.pow_succ, Nat.pow_mul, Nat.pow_two, Nat.mul_comm ((b * b) ^ (e / 2)) b]
      rw [he', Nat.mul_assoc]
    · simp only [h1, ite_false]
      rw [powModAux_eq m hm fuel _ _ _ he2 hacc]
      rw [← Nat.mul_mod_mod, ← Nat.pow_mod, Nat.mul_mod_mod]
      congr 1
      have he' : b ^ e = (b * b) ^ (e / 2) := by
        conv => lhs; rw [show e = 2 * (e / 2) by omega]
        rw [Nat.pow_mul, Nat.pow_two]
      rw [he']

theorem powMod_eq (b e m : Nat) (hm : 0 < m) (he : e < 2 ^ 70) : powMod b e m = b ^ e % m := by
  unfold powMod
  rw [powModAux_eq m hm 70 _ _ _ he (Nat.mod_lt _ hm), Nat.mod_mul_mod, Nat.one_mul,
    ← Nat.pow_mod]

end ZkResearch
