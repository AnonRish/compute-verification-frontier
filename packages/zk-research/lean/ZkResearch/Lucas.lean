/-
Lucas' theorem in the form needed here, from core `Nat` lemmas only: if `g ^ (P - 1) ≡ 1` and
`g ^ ((P - 1) / q) ≢ 1 (mod P)` for every prime `q` of a factorisation of `P - 1`, then every
residue `0 < a < P` is a power of `g` (`lucas_surj`). Every nonzero residue is then a unit, so
`ZMod P` has no zero divisors; `Goldilocks.lean` instantiates it with a kernel-checked
certificate.
-/
import ZkResearch.NatMod
import ZkResearch.Basic

namespace ZkResearch

/-- `q` is prime: at least 2, and its only divisors are 1 and itself. -/
def IsPrimeNat (q : Nat) : Prop := 2 ≤ q ∧ ∀ m, m ∣ q → m = 1 ∨ m = q

/-- Trial division by `2 ..= B`; the kernel evaluates it for small `q`. -/
def trialDiv (q B : Nat) : Bool :=
  (List.range (B + 1)).all (fun m => decide (m < 2) || decide (q % m ≠ 0))

theorem isPrime_of_trialDiv (q B : Nat) (hq : 2 ≤ q) (hB : q < (B + 1) * (B + 1))
    (h : trialDiv q B = true) : IsPrimeNat q := by
  refine ⟨hq, ?_⟩
  intro m hm
  have hall := List.all_eq_true.mp h
  have hsmall : ∀ s, 2 ≤ s → s ≤ B → ¬ s ∣ q := by
    intro s hs2 hsB hsq
    have hs := hall s (List.mem_range.mpr (by omega))
    simp only [Bool.or_eq_true, decide_eq_true_eq] at hs
    rcases hs with h1 | h1
    · omega
    · exact h1 (Nat.mod_eq_zero_of_dvd hsq)
  obtain ⟨k, hk⟩ := hm
  have hm0 : m ≠ 0 := by
    intro h0; rw [h0, Nat.zero_mul] at hk; omega
  have hk0 : k ≠ 0 := by
    intro h0; rw [h0, Nat.mul_zero] at hk; omega
  by_cases hm1 : m = 1
  · exact Or.inl hm1
  by_cases hk1 : k = 1
  · right; rw [hk, hk1, Nat.mul_one]
  exfalso
  rcases Nat.le_total m k with hmk | hkm
  · have hmm : m * m ≤ q := by rw [hk]; exact Nat.mul_le_mul_left m hmk
    have hmB : m ≤ B := by
      apply Classical.byContradiction
      intro hc
      have : (B + 1) * (B + 1) ≤ m * m := Nat.mul_le_mul (by omega) (by omega)
      omega
    exact hsmall m (by omega) hmB ⟨k, hk⟩
  · have hkk : k * k ≤ q := by rw [hk, Nat.mul_comm m k]; exact Nat.mul_le_mul_left k hkm
    have hkB : k ≤ B := by
      apply Classical.byContradiction
      intro hc
      have : (B + 1) * (B + 1) ≤ k * k := Nat.mul_le_mul (by omega) (by omega)
      omega
    exact hsmall k (by omega) hkB ⟨m, by rw [hk, Nat.mul_comm]⟩

theorem dvd_prod_of_mem : ∀ (L : List Nat) {q : Nat}, q ∈ L → q ∣ L.prod
  | [], _, h => by simp at h
  | a :: L, q, h => by
    rw [List.prod_cons]
    rcases List.mem_cons.mp h with h | h
    · subst h; exact Nat.dvd_mul_right q L.prod
    · exact Nat.dvd_trans (dvd_prod_of_mem L h) (Nat.dvd_mul_left L.prod a)

/-- A divisor `d` of `∏ L` (primes) that divides no `∏ L / q` is `∏ L` itself. -/
theorem dvd_eq_of_not_dvd_div : ∀ (L : List Nat), (∀ q ∈ L, IsPrimeNat q) →
    ∀ d, d ∣ L.prod → (∀ q ∈ L, ¬ d ∣ L.prod / q) → d = L.prod
  | [], _, d, hd, _ => by simpa using hd
  | q :: L, hpr, d, hd, hnot => by
    have hq := hpr q (List.mem_cons_self ..)
    have hq0 : 0 < q := by have := hq.1; omega
    rw [List.prod_cons] at hd hnot ⊢
    by_cases hqd : q ∣ d
    · obtain ⟨d', rfl⟩ := hqd
      have hd' : d' ∣ L.prod := Nat.dvd_of_mul_dvd_mul_left hq0 hd
      have hnot' : ∀ q' ∈ L, ¬ d' ∣ L.prod / q' := by
        intro q' hq' hdiv
        apply hnot q' (List.mem_cons_of_mem _ hq')
        rw [Nat.mul_div_assoc q (dvd_prod_of_mem L hq')]
        exact Nat.mul_dvd_mul_left q hdiv
      rw [dvd_eq_of_not_dvd_div L (fun q' h => hpr q' (List.mem_cons_of_mem _ h)) d' hd' hnot']
    · exfalso
      have hcop : Nat.Coprime d q := by
        rcases hq.2 _ (Nat.gcd_dvd_right d q) with h | h
        · exact h
        · have := Nat.gcd_dvd_left d q
          rw [h] at this
          exact absurd this hqd
      have hdL : d ∣ L.prod := Nat.Coprime.dvd_of_dvd_mul_left hcop hd
      apply hnot q (List.mem_cons_self ..)
      rw [Nat.mul_div_cancel_left _ hq0]
      exact hdL

theorem nodup_map_of_inj_on {α β : Type} (f : α → β) : ∀ (l : List α), l.Nodup →
    (∀ x ∈ l, ∀ y ∈ l, f x = f y → x = y) → (l.map f).Nodup
  | [], _, _ => List.nodup_nil
  | a :: l, hnd, hinj => by
    rw [List.map_cons, List.nodup_cons]
    have hnd' := List.nodup_cons.mp hnd
    constructor
    · intro hmem
      obtain ⟨b, hb, hfb⟩ := List.mem_map.mp hmem
      have := hinj a (List.mem_cons_self ..) b (List.mem_cons_of_mem _ hb) hfb.symm
      subst this
      exact hnd'.1 hb
    · exact nodup_map_of_inj_on f l hnd'.2
        (fun x hx y hy => hinj x (List.mem_cons_of_mem _ hx) y (List.mem_cons_of_mem _ hy))

section Lucas
variable (P g : Nat)

theorem pow_mod_one_of_dvd (hP : 1 < P) {d e : Nat} (hd : g ^ d % P = 1) (hde : d ∣ e) :
    g ^ e % P = 1 := by
  obtain ⟨c, rfl⟩ := hde
  rw [Nat.pow_mul, Nat.pow_mod, hd, Nat.one_pow, Nat.mod_eq_of_lt hP]

theorem pow_gcd_mod_one (hP : 1 < P) (a b : Nat) (ha : g ^ a % P = 1) (hb : g ^ b % P = 1) :
    g ^ (Nat.gcd a b) % P = 1 := by
  revert ha hb
  refine Nat.gcd.induction
    (P := fun a b => g ^ a % P = 1 → g ^ b % P = 1 → g ^ Nat.gcd a b % P = 1) a b ?_ ?_
  · intro n _ hn
    rwa [Nat.gcd_zero_left]
  · intro m n _ ih hgm hgn
    rw [Nat.gcd_rec]
    apply ih _ hgm
    have key : g ^ n % P = ((g ^ m % P) ^ (n / m) % P * (g ^ (n % m) % P)) % P := by
      conv => lhs; rw [← Nat.div_add_mod n m]
      rw [Nat.pow_add, Nat.pow_mul, Nat.mul_mod, Nat.pow_mod]
    rw [hgm, Nat.one_pow, Nat.mod_eq_of_lt hP, Nat.one_mul, Nat.mod_mod, hgn] at key
    exact key.symm

variable (L : List Nat) (hP : 1 < P) (hprod : L.prod = P - 1) (hprime : ∀ q ∈ L, IsPrimeNat q)
  (h1 : g ^ (P - 1) % P = 1) (h2 : ∀ q ∈ L, g ^ ((P - 1) / q) % P ≠ 1)

include hP hprod hprime h1 h2 in
/-- The order of `g` modulo `P` is `P - 1`. -/
theorem order_dvd (k : Nat) (hk : g ^ k % P = 1) : (P - 1) ∣ k := by
  have hd : g ^ (Nat.gcd k (P - 1)) % P = 1 := pow_gcd_mod_one P g hP k (P - 1) hk h1
  have hdN : Nat.gcd k (P - 1) ∣ L.prod := hprod ▸ Nat.gcd_dvd_right k (P - 1)
  have hnot : ∀ q ∈ L, ¬ Nat.gcd k (P - 1) ∣ L.prod / q := by
    intro q hq hdq
    rw [hprod] at hdq
    exact h2 q hq (pow_mod_one_of_dvd P g hP hd hdq)
  have hdeq := dvd_eq_of_not_dvd_div L hprime _ hdN hnot
  rw [hprod] at hdeq
  rw [← hdeq]
  exact Nat.gcd_dvd_left k (P - 1)

include hP hprod hprime h1 h2 in
theorem pow_inj_mod {i j : Nat} (hij : i < j) (hj : j < P - 1) : g ^ i % P ≠ g ^ j % P := by
  intro heq
  have hji : g ^ (j - i) % P = 1 := by
    have e1 : g ^ (P - 1 - i) * g ^ i = g ^ (P - 1) := by
      rw [← Nat.pow_add]; congr 1; omega
    have e2 : g ^ (P - 1 - i) * g ^ j = g ^ (P - 1) * g ^ (j - i) := by
      rw [← Nat.pow_add, ← Nat.pow_add]; congr 1; omega
    have h3 : (g ^ (P - 1 - i) * g ^ i) % P = (g ^ (P - 1 - i) * g ^ j) % P := by
      rw [Nat.mul_mod, heq, ← Nat.mul_mod]
    rw [e1, e2, Nat.mul_mod, h1, Nat.one_mul, Nat.mod_mod] at h3
    exact h3.symm
  have hdvd := order_dvd P g L hP hprod hprime h1 h2 (j - i) hji
  have hle := Nat.le_of_dvd (by omega) hdvd
  omega

include hP h1 in
theorem pow_mod_ne_zero (k : Nat) : g ^ k % P ≠ 0 := by
  intro h0
  have e : g ^ ((P - 1) * k) = g ^ k * g ^ ((P - 2) * k) := by
    rw [← Nat.pow_add]
    congr 1
    have : P - 1 = (P - 2) + 1 := by omega
    rw [this, Nat.succ_mul, Nat.add_comm]
  have h1' : g ^ ((P - 1) * k) % P = 1 := by
    rw [Nat.pow_mul, Nat.pow_mod, h1, Nat.one_pow, Nat.mod_eq_of_lt hP]
  rw [e, Nat.mul_mod, h0, Nat.zero_mul, Nat.zero_mod] at h1'
  exact absurd h1' (by decide)

include hP hprod hprime h1 h2 in
/-- Lucas: every residue `0 < a < P` is a power of `g` (so `g` generates the units). -/
theorem lucas_surj (a : Nat) (ha0 : 0 < a) (haP : a < P) : ∃ k, k < P - 1 ∧ g ^ k % P = a := by
  apply Classical.byContradiction
  intro hne
  have hinj : ∀ x ∈ List.range (P - 1), ∀ y ∈ List.range (P - 1),
      g ^ x % P = g ^ y % P → x = y := by
    intro x hx y hy hxy
    have hx' := List.mem_range.mp hx
    have hy' := List.mem_range.mp hy
    rcases Nat.lt_trichotomy x y with h | h | h
    · exact absurd hxy (pow_inj_mod P g L hP hprod hprime h1 h2 h hy')
    · exact h
    · exact absurd hxy.symm (pow_inj_mod P g L hP hprod hprime h1 h2 h hx')
  have hnd : ((List.range (P - 1)).map (fun k => g ^ k % P)).Nodup :=
    nodup_map_of_inj_on _ _ List.nodup_range hinj
  have hsub : ∀ x ∈ (List.range (P - 1)).map (fun k => g ^ k % P),
      x ∈ (List.range' 1 (P - 1)).erase a := by
    intro x hx
    obtain ⟨k, hk, hkx⟩ := List.mem_map.mp hx
    have hk' := List.mem_range.mp hk
    have hxa : x ≠ a := by
      intro h; subst hkx; exact hne ⟨k, hk', h⟩
    rw [List.mem_erase_of_ne hxa, List.mem_range'_1]
    subst hkx
    have hnz := pow_mod_ne_zero P g hP h1 k
    have hlt := Nat.mod_lt (g ^ k) (by omega : P > 0)
    omega
  have hlen := length_le_of_nodup_subset _ _ hnd hsub
  have ha_mem : a ∈ List.range' 1 (P - 1) := List.mem_range'_1.mpr ⟨ha0, by omega⟩
  rw [List.length_erase_of_mem ha_mem, List.length_range', List.length_map,
    List.length_range] at hlen
  omega

end Lucas

end ZkResearch
