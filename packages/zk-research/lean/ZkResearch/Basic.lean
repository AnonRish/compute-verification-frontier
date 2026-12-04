/-
Generic commutative-ring helpers for the lookup verifier and its soundness proof.

Everything is stated for an arbitrary `Lean.Grind.CommRing` from core Lean 4.36.0: this library
has no Mathlib dependency, so `lake build` needs no network and `#print axioms` sees only core.
Ring identities are discharged by core `grind` (its commutative-ring normaliser).
-/
namespace ZkResearch

section Ring
variable {R : Type} [Lean.Grind.CommRing R]

/-- Product of a list (right fold). -/
def prodR : List R → R
  | [] => 1
  | a :: as => a * prodR as

@[simp] theorem prodR_nil : prodR ([] : List R) = 1 := rfl
@[simp] theorem prodR_cons (a : R) (as : List R) : prodR (a :: as) = a * prodR as := rfl

theorem prodR_append (l₁ l₂ : List R) : prodR (l₁ ++ l₂) = prodR l₁ * prodR l₂ := by
  induction l₁ with
  | nil => simp only [List.nil_append, prodR_nil]; grind
  | cons a as ih => simp only [List.cons_append, prodR_cons, ih]; grind

theorem prodR_eq_zero_of_mem (l : List R) (h : (0 : R) ∈ l) : prodR l = 0 := by
  induction l with
  | nil => simp at h
  | cons a as ih =>
    simp only [prodR_cons]
    rcases List.mem_cons.mp h with h | h
    · subst h; grind
    · rw [ih h]; grind

/-- `pw a m = a ^ m` by repeated multiplication: the specification of powering. -/
def pw (a : R) : Nat → R
  | 0 => 1
  | m + 1 => a * pw a m

@[simp] theorem pw_zero (a : R) : pw a 0 = 1 := rfl
@[simp] theorem pw_succ (a : R) (m : Nat) : pw a (m + 1) = a * pw a m := rfl

theorem pw_add (a : R) (k l : Nat) : pw a (k + l) = pw a k * pw a l := by
  induction k with
  | zero => simp only [Nat.zero_add, pw_zero]; grind
  | succ k ih => rw [Nat.succ_add]; simp only [pw_succ, ih]; grind

theorem pw_one (a : R) : pw a 1 = a := by simp only [pw_succ, pw_zero]; grind

theorem pw_mul_self (a : R) (k : Nat) : pw (a * a) k = pw a (2 * k) := by
  induction k with
  | zero => simp
  | succ k ih =>
    rw [show 2 * (k + 1) = 2 * k + 1 + 1 by omega]
    simp only [pw_succ, ih]; grind

theorem pw_replicate (a : R) (m : Nat) : pw a m = prodR (List.replicate m a) := by
  induction m with
  | zero => simp
  | succ m ih => simp [List.replicate_succ, ih]

theorem pw_mul_distrib (a b : R) (m : Nat) : pw (a * b) m = pw a m * pw b m := by
  induction m with
  | zero => simp only [pw_zero]; grind
  | succ m ih => simp only [pw_succ, ih]; grind

/-- Binary exponentiation, the form the executable verifier runs; `pwFast_eq` proves it equal
to `pw`. -/
def pwFast (a : R) (m : Nat) : R :=
  if m = 0 then 1
  else if m % 2 = 1 then a * pwFast (a * a) (m / 2) else pwFast (a * a) (m / 2)
termination_by m
decreasing_by all_goals omega

theorem pwFast_eq (a : R) (m : Nat) : pwFast a m = pw a m := by
  induction m using Nat.strongRecOn generalizing a with
  | ind m ih =>
    unfold pwFast
    by_cases h0 : m = 0
    · simp [h0]
    · simp only [h0, ite_false]
      have hm : m / 2 < m := by omega
      by_cases h1 : m % 2 = 1
      · simp only [h1, ite_true]
        rw [ih (m / 2) hm (a * a), pw_mul_self]
        have : m = 2 * (m / 2) + 1 := by omega
        conv => rhs; rw [this]
        simp only [pw_succ]
      · simp only [h1, ite_false]
        rw [ih (m / 2) hm (a * a), pw_mul_self]
        have : m = 2 * (m / 2) := by omega
        conv => rhs; rw [this]

end Ring

/-- A commutative ring with decidable equality, `1 ≠ 0`, no zero divisors and a duplicate-free
list of all its elements. Probabilities over a uniform challenge are counts over `elems`. -/
class FiniteDomain (R : Type) [Lean.Grind.CommRing R] [DecidableEq R] where
  elems : List R
  elems_nodup : elems.Nodup
  mem_elems : ∀ x : R, x ∈ elems
  one_ne_zero : (1 : R) ≠ 0
  noZeroDiv : ∀ a b : R, a * b = 0 → a = 0 ∨ b = 0

section Domain
variable {R : Type} [Lean.Grind.CommRing R] [DecidableEq R] [FiniteDomain R]

theorem mul_ne_zero' {a b : R} (ha : a ≠ 0) (hb : b ≠ 0) : a * b ≠ 0 := by
  intro h
  rcases FiniteDomain.noZeroDiv a b h with h | h
  · exact ha h
  · exact hb h

theorem prodR_ne_zero (l : List R) (h : ∀ a ∈ l, a ≠ 0) : prodR l ≠ 0 := by
  induction l with
  | nil => exact FiniteDomain.one_ne_zero
  | cons a as ih =>
    simp only [prodR_cons]
    exact mul_ne_zero' (h a (List.mem_cons_self ..))
      (ih (fun b hb => h b (List.mem_cons_of_mem _ hb)))

omit [DecidableEq R] [FiniteDomain R] in
theorem sub_ne_zero_of_ne {a b : R} (h : a ≠ b) : a - b ≠ 0 := by
  intro h'
  apply h
  grind

end Domain

section Lists

/-- Filtering by a stronger predicate keeps at most as many elements. -/
theorem length_filter_le_of_imp {α : Type} (L : List α) (f g : α → Bool)
    (h : ∀ x, f x = true → g x = true) : (L.filter f).length ≤ (L.filter g).length := by
  rw [← List.countP_eq_length_filter, ← List.countP_eq_length_filter]
  exact List.countP_mono_left (fun x _ hx => h x hx)

/-- Pigeonhole: a duplicate-free list contained in `m` is no longer than `m`. -/
theorem length_le_of_nodup_subset {α : Type} [DecidableEq α] :
    ∀ (l m : List α), l.Nodup → (∀ x ∈ l, x ∈ m) → l.length ≤ m.length
  | [], _, _, _ => Nat.zero_le _
  | a :: l, m, hnd, hsub => by
    have ha : a ∈ m := hsub a (List.mem_cons_self ..)
    have hnd' := List.nodup_cons.mp hnd
    have hsub' : ∀ x ∈ l, x ∈ m.erase a := by
      intro x hx
      have hxa : x ≠ a := by
        intro hxa; subst hxa; exact hnd'.1 hx
      exact (List.mem_erase_of_ne hxa).mpr (hsub x (List.mem_cons_of_mem _ hx))
    have := length_le_of_nodup_subset l (m.erase a) hnd'.2 hsub'
    rw [List.length_erase_of_mem ha] at this
    have hpos : 0 < m.length := List.length_pos_of_mem ha
    simp only [List.length_cons]
    omega

end Lists

end ZkResearch
