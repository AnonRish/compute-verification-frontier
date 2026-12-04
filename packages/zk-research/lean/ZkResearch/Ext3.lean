/-
cp_verify's challenge field E = F_p[x] / (x^3 - 2): FlashProve verifier/src/vf_common.h:380
("E = F_p[x] / (x^3 - FIELD_W)"), :383 (FIELD_W = 2), :460, and the product at :864-870.

`Ext R` is R[x] / (x^3 - 2) for any commutative ring R, with the product of vf_common.h:865
(w = 2) and a `Lean.Grind.CommRing` instance; `E3 := Ext F_p`. `E3.noZeroDiv` proves that E3
has no zero divisors, from the kernel-checked fact that 2 is not a cube in F_p
(2^((p-1)/3) mod p = 2^32 - 1 ≠ 1): the norm a0^3 + 2 a1^3 + 4 a2^3 - 6 a0 a1 a2 of a nonzero
element is nonzero. So E3 is a field with p^3 elements (`FiniteDomain E3`, `E3.length_all`), and
the soundness theorems of `Lookup` and `CpTie` hold for challenges drawn from E3, as cp_verify
draws them.

Polynomial identities are proved by `grind` over a generic commutative ring, each as its own
lemma with no other hypotheses in context. (A first version called `grind` on `Fin p` inside
long proofs; it used 33 GB of memory before it was stopped. That run is logged as failed.)
-/
import ZkResearch.Goldilocks

namespace ZkResearch

section Ids
variable {R : Type} [Lean.Grind.CommRing R]

theorem id_zero_cube : (0 : R) * 0 * 0 = 0 := by grind
theorem id_zero_eq_neg_zero : (0 : R) = -0 := by grind
theorem id_zero_eq_add : (0 : R) = 0 + 0 := by grind
theorem id_mul_zero (x : R) : x * 0 = 0 := by grind
theorem id_neg_cube (x u : R) : -(x * u) * -(x * u) * -(x * u) = -(x * x * x) * (u * u * u) := by
  grind
theorem id_two_cube (y u : R) :
    -(-(2 * (y * y * y))) * (u * u * u) = 2 * ((y * u) * (y * u) * (y * u)) := by grind
theorem id_two_one : (2 : R) * (1 * 1 * 1) = 2 := by grind
theorem id_neg_of_add (x y : R) (h : x + 2 * y = 0) : x = -(2 * y) := by grind
theorem id_neg_of_zero_eq_neg (x y : R) (h : 0 = -(x + 2 * y)) : x = -(2 * y) := by grind
theorem id_eq_of_sub (x y : R) (h : x - y = 0) : x = y := by grind
theorem id_neg_two_zero : -(2 * ((0 : R) * 0 * 0)) = 0 := by grind
theorem id_cube_of (s : R) (h : s * (s * s) - 2 = 0) : s * s * s = 2 := by grind
theorem id_sc0 (x b0 b1 b2 : R) : x * b0 + 2 * (0 * b2 + 0 * b1) = x * b0 := by grind
theorem id_sc1 (x b0 b1 b2 : R) : x * b1 + 0 * b0 + 2 * (0 * b2) = x * b1 := by grind
theorem id_sc2 (x b0 b1 b2 : R) : x * b2 + 0 * b1 + 0 * b0 = x * b2 := by grind

/-- From x^3 = -2 y^3 and y u = 1: (-(x u))^3 = 2. -/
theorem cube_from (x y u : R) (h : x * x * x = -(2 * (y * y * y))) (hu : y * u = 1) :
    -(x * u) * -(x * u) * -(x * u) = 2 := by
  rw [id_neg_cube, h, id_two_cube, hu, id_two_one]

end Ids

/-- F_p. -/
abbrev GF := Fin GP

theorem GF_one_val : (1 : GF).val = 1 := rfl

theorem GF_val_pos (a : GF) (ha : a ≠ 0) : 0 < a.val := by
  rcases Nat.eq_zero_or_pos a.val with h0 | h0
  · exact absurd (Fin.ext (by rw [h0]; rfl)) ha
  · exact h0

/-- Every nonzero element of F_p has an inverse. -/
theorem GF_inv (a : GF) (ha : a ≠ 0) : ∃ u : GF, a * u = 1 := by
  obtain ⟨u, hu⟩ := GP_unit a.val (GF_val_pos a ha) a.isLt
  refine ⟨Fin.ofNat GP u, Fin.ext ?_⟩
  rw [Fin.val_mul, Fin.val_ofNat, Nat.mul_mod_mod, hu, GF_one_val]

theorem GF_cube_ne_zero (x : GF) (hx : x ≠ 0) : x * x * x ≠ 0 := by
  intro h
  rcases GF_noZeroDiv _ _ h with h1 | h1
  · rcases GF_noZeroDiv _ _ h1 with h2 | h2 <;> exact hx h2
  · exact hx h1

theorem GF_two_ne_zero : (2 : GF) ≠ 0 := by
  intro h; exact absurd (congrArg Fin.val h) (by decide)

/-- 2 is not a cube in F_p: if t^3 = 2 then 2^((p-1)/3) = t^(p-1) = 1, but the kernel computes
2^((p-1)/3) mod p = 2^32 - 1. -/
theorem two_not_cube (t : GF) : t * t * t ≠ 2 := by
  intro h
  have ht0 : t ≠ 0 := by
    intro h0
    rw [h0, id_zero_cube] at h
    exact GF_two_ne_zero h.symm
  obtain ⟨k, _, hkt⟩ := lucas_surj GP 7 gFactors (by decide) gFactors_prod gFactors_prime
    gen_pow_full gen_pow_part t.val (GF_val_pos t ht0) t.isLt
  have h3 : t.val ^ 3 % GP = 2 := by
    have hv := congrArg Fin.val h
    rw [Fin.val_mul, Fin.val_mul, Nat.mod_mul_mod] at hv
    rw [show t.val ^ 3 = t.val * t.val * t.val by rw [Nat.pow_succ, Nat.pow_two]]
    exact hv
  have h2 : 2 ^ ((GP - 1) / 3) % GP = 1 := by
    rw [← h3, ← Nat.pow_mod, ← Nat.pow_mul,
      show 3 * ((GP - 1) / 3) = GP - 1 by decide +kernel, ← hkt, ← Nat.pow_mod, ← Nat.pow_mul,
      Nat.mul_comm, Nat.pow_mul, Nat.pow_mod, gen_pow_full, Nat.one_pow]
    decide
  have hpm : powMod 2 ((GP - 1) / 3) GP = 4294967295 := by decide +kernel
  rw [powMod_eq 2 _ GP (by decide) (by decide +kernel), h2] at hpm
  exact absurd hpm (by decide)

/-- R[x] / (x^3 - 2): c0 + c1 x + c2 x^2. -/
@[ext] structure Ext (R : Type) where
  c0 : R
  c1 : R
  c2 : R
deriving DecidableEq, Repr

namespace Ext
variable {R : Type} [Lean.Grind.CommRing R]

def add (a b : Ext R) : Ext R := ⟨a.c0 + b.c0, a.c1 + b.c1, a.c2 + b.c2⟩
def neg (a : Ext R) : Ext R := ⟨-a.c0, -a.c1, -a.c2⟩
def sub (a b : Ext R) : Ext R := ⟨a.c0 - b.c0, a.c1 - b.c1, a.c2 - b.c2⟩
/-- vf_common.h:865 with w = 2:
(a, b, c)(a', b', c') = (a a' + w (b c' + c b'), a b' + b a' + w c c', a c' + b b' + c a'). -/
def mul (a b : Ext R) : Ext R :=
  ⟨a.c0 * b.c0 + 2 * (a.c1 * b.c2 + a.c2 * b.c1), a.c0 * b.c1 + a.c1 * b.c0 + 2 * (a.c2 * b.c2),
    a.c0 * b.c2 + a.c1 * b.c1 + a.c2 * b.c0⟩
def ofN (n : Nat) : Ext R := ⟨OfNat.ofNat n, 0, 0⟩
def ofI (i : Int) : Ext R := ⟨@Int.cast R Lean.Grind.Ring.intCast i, 0, 0⟩
def npow (a : Ext R) : Nat → Ext R
  | 0 => ofN 1
  | n + 1 => mul (npow a n) a

instance : Add (Ext R) := ⟨add⟩
instance : Neg (Ext R) := ⟨neg⟩
instance : Sub (Ext R) := ⟨sub⟩
instance : Mul (Ext R) := ⟨mul⟩
instance : NatCast (Ext R) := ⟨ofN⟩
instance : IntCast (Ext R) := ⟨ofI⟩
instance instOfNat (n : Nat) : OfNat (Ext R) n := ⟨ofN n⟩
instance : SMul Nat (Ext R) := ⟨fun n a => mul (ofN n) a⟩
instance : SMul Int (Ext R) := ⟨fun i a => mul (ofI i) a⟩
instance : HPow (Ext R) Nat (Ext R) := ⟨npow⟩

@[simp] theorem add_c0 (a b : Ext R) : (a + b).c0 = a.c0 + b.c0 := rfl
@[simp] theorem add_c1 (a b : Ext R) : (a + b).c1 = a.c1 + b.c1 := rfl
@[simp] theorem add_c2 (a b : Ext R) : (a + b).c2 = a.c2 + b.c2 := rfl
@[simp] theorem neg_c0 (a : Ext R) : (-a).c0 = -a.c0 := rfl
@[simp] theorem neg_c1 (a : Ext R) : (-a).c1 = -a.c1 := rfl
@[simp] theorem neg_c2 (a : Ext R) : (-a).c2 = -a.c2 := rfl
@[simp] theorem sub_c0 (a b : Ext R) : (a - b).c0 = a.c0 - b.c0 := rfl
@[simp] theorem sub_c1 (a b : Ext R) : (a - b).c1 = a.c1 - b.c1 := rfl
@[simp] theorem sub_c2 (a b : Ext R) : (a - b).c2 = a.c2 - b.c2 := rfl
@[simp] theorem mul_c0 (a b : Ext R) :
    (a * b).c0 = a.c0 * b.c0 + 2 * (a.c1 * b.c2 + a.c2 * b.c1) := rfl
@[simp] theorem mul_c1 (a b : Ext R) :
    (a * b).c1 = a.c0 * b.c1 + a.c1 * b.c0 + 2 * (a.c2 * b.c2) := rfl
@[simp] theorem mul_c2 (a b : Ext R) :
    (a * b).c2 = a.c0 * b.c2 + a.c1 * b.c1 + a.c2 * b.c0 := rfl
@[simp] theorem zero_c0 : (0 : Ext R).c0 = 0 := rfl
@[simp] theorem zero_c1 : (0 : Ext R).c1 = 0 := rfl
@[simp] theorem zero_c2 : (0 : Ext R).c2 = 0 := rfl
@[simp] theorem one_c0 : (1 : Ext R).c0 = 1 := rfl
@[simp] theorem one_c1 : (1 : Ext R).c1 = 0 := rfl
@[simp] theorem one_c2 : (1 : Ext R).c2 = 0 := rfl

theorem ofI_natCast (n : Nat) : ofI (R := R) (n : Int) = ofN n := by
  apply Ext.ext
  · exact Lean.Grind.Ring.intCast_ofNat (α := R) n
  · rfl
  · rfl

theorem ofI_neg (i : Int) : ofI (R := R) (-i) = neg (ofI i) := by
  apply Ext.ext
  · exact Lean.Grind.Ring.intCast_neg (α := R) i
  · exact id_zero_eq_neg_zero
  · exact id_zero_eq_neg_zero

macro "ext_comp" : tactic =>
  `(tactic| (apply Ext.ext <;> simp only [add_c0, add_c1, add_c2, neg_c0, neg_c1, neg_c2, sub_c0,
    sub_c1, sub_c2, mul_c0, mul_c1, mul_c2, zero_c0, zero_c1, zero_c2, one_c0, one_c1, one_c2] <;>
    grind))

theorem neg_zsmul' (i : Int) (a : Ext R) : mul (ofI (-i)) a = neg (mul (ofI i) a) := by
  rw [ofI_neg]
  apply Ext.ext <;> simp only [mul, neg, ofI] <;> grind

instance instCommRing : Lean.Grind.CommRing (Ext R) where
  add_zero a := by ext_comp
  add_comm a b := by ext_comp
  add_assoc a b c := by ext_comp
  mul_assoc a b c := by ext_comp
  mul_one a := by ext_comp
  one_mul a := by ext_comp
  left_distrib a b c := by ext_comp
  right_distrib a b c := by ext_comp
  zero_mul a := by ext_comp
  mul_zero a := by ext_comp
  pow_zero a := rfl
  pow_succ a n := rfl
  ofNat_succ n := by
    apply Ext.ext
    · exact Lean.Grind.Semiring.ofNat_add (α := R) n 1
    · exact id_zero_eq_add
    · exact id_zero_eq_add
  ofNat_eq_natCast n := rfl
  nsmul_eq_natCast_mul n a := rfl
  neg_add_cancel a := by ext_comp
  sub_eq_add_neg a b := by ext_comp
  neg_zsmul i a := neg_zsmul' i a
  zsmul_natCast_eq_nsmul n a := by
    show mul (ofI (n : Int)) a = mul (ofN n) a
    rw [ofI_natCast]
  intCast_ofNat n := ofI_natCast n
  intCast_neg i := ofI_neg i
  mul_comm a b := by ext_comp

/-- The norm to R. -/
def nrm (a : Ext R) : R :=
  a.c0 * a.c0 * a.c0 + 2 * (a.c1 * a.c1 * a.c1) + 4 * (a.c2 * a.c2 * a.c2) -
    6 * (a.c0 * a.c1 * a.c2)

/-- The adjugate: `a * adj a = nrm a` (vf_common.h:874-876, eInv's A, B, C). -/
def adj (a : Ext R) : Ext R :=
  ⟨a.c0 * a.c0 - 2 * (a.c1 * a.c2), 2 * (a.c2 * a.c2) - a.c0 * a.c1, a.c1 * a.c1 - a.c0 * a.c2⟩

theorem mul_adj (a : Ext R) : a * adj a = ⟨nrm a, 0, 0⟩ := by
  apply Ext.ext <;> simp only [mul_c0, mul_c1, mul_c2, adj, nrm] <;> grind

theorem id_nrm_00 (a0 : R) : nrm (⟨a0, 0, 0⟩ : Ext R) = a0 * a0 * a0 := by
  simp only [nrm]; grind
theorem id_nrm_0 (a0 a1 : R) : nrm (⟨a0, a1, 0⟩ : Ext R) = a0 * a0 * a0 + 2 * (a1 * a1 * a1) := by
  simp only [nrm]; grind
theorem id_nrm_scale (a0 a1 a2 u : R) :
    nrm (⟨a0 * u, a1 * u, a2 * u⟩ : Ext R) = u * u * u * nrm (⟨a0, a1, a2⟩ : Ext R) := by
  simp only [nrm]; grind
theorem id_nrm_key (s t : R) : (2 - s * s * s) * nrm (⟨t, s, 1⟩ : Ext R) =
    -((s * t - 2) * (s * t - 2) * (s * t - 2) + 2 * ((s * s - t) * (s * s - t) * (s * s - t))) := by
  simp only [nrm]; grind

theorem assoc_swap (x y z : Ext R) : x * y * z = y * (x * z) := by grind
theorem mul_zero' (x : Ext R) : x * 0 = 0 := by grind

end Ext

/-- cp_verify's challenge field. -/
abbrev E3 := Ext GF

namespace E3

theorem nrm_ne_zero (a : E3) (ha : a ≠ 0) : Ext.nrm a ≠ 0 := by
  obtain ⟨a0, a1, a2⟩ := a
  intro hn
  by_cases h2 : a2 = 0
  · subst h2
    by_cases h1 : a1 = 0
    · subst h1
      have h0 : a0 ≠ 0 := by
        intro h0; subst h0; exact ha (Ext.ext Ext.zero_c0.symm Ext.zero_c1.symm Ext.zero_c2.symm)
      exact GF_cube_ne_zero a0 h0 ((Ext.id_nrm_00 a0).symm.trans hn)
    · obtain ⟨u, hu⟩ := GF_inv a1 h1
      have hn' : a0 * a0 * a0 + 2 * (a1 * a1 * a1) = 0 := (Ext.id_nrm_0 a0 a1).symm.trans hn
      exact two_not_cube _ (cube_from a0 a1 u (id_neg_of_add _ _ hn') hu)
  · obtain ⟨u, hu⟩ := GF_inv a2 h2
    have hz1 : Ext.nrm (⟨a0 * u, a1 * u, 1⟩ : E3) = 0 := by
      rw [← hu, Ext.id_nrm_scale, hn, id_mul_zero]
    have hz := Ext.id_nrm_key (a1 * u) (a0 * u)
    rw [hz1, id_mul_zero] at hz
    have hz' := id_neg_of_zero_eq_neg _ _ hz
    clear hz hz1 hn hu
    generalize a1 * u = s at hz'
    generalize a0 * u = t at hz'
    by_cases hq : s * s - t = 0
    · rw [hq, id_neg_two_zero] at hz'
      have hst : s * t - 2 = 0 := by
        apply Classical.byContradiction
        intro hne
        exact GF_cube_ne_zero _ hne hz'
      have ht : s * s = t := id_eq_of_sub _ _ hq
      rw [← ht] at hst
      exact two_not_cube s (id_cube_of s hst)
    · obtain ⟨v, hv⟩ := GF_inv _ hq
      exact two_not_cube _ (cube_from _ _ v hz' hv)

/-- E3 has no zero divisors. -/
theorem noZeroDiv (a b : E3) (h : a * b = 0) : a = 0 ∨ b = 0 := by
  by_cases ha : a = 0
  · exact Or.inl ha
  · right
    have hn := nrm_ne_zero a ha
    have h' : (a * Ext.adj a) * b = 0 := by rw [Ext.assoc_swap, h, Ext.mul_zero']
    rw [Ext.mul_adj] at h'
    obtain ⟨b0, b1, b2⟩ := b
    have k0 := congrArg Ext.c0 h'
    have k1 := congrArg Ext.c1 h'
    have k2 := congrArg Ext.c2 h'
    simp only [Ext.mul_c0, Ext.mul_c1, Ext.mul_c2, Ext.zero_c0, Ext.zero_c1, Ext.zero_c2] at k0 k1 k2
    rw [id_sc0] at k0
    rw [id_sc1] at k1
    rw [id_sc2] at k2
    apply Ext.ext
    · exact ((GF_noZeroDiv _ _ k0).resolve_left hn).trans Ext.zero_c0.symm
    · exact ((GF_noZeroDiv _ _ k1).resolve_left hn).trans Ext.zero_c1.symm
    · exact ((GF_noZeroDiv _ _ k2).resolve_left hn).trans Ext.zero_c2.symm

theorem nodup_flatMap_of {α β : Type} (g : α → List β) : ∀ (L : List α), L.Nodup →
    (∀ a ∈ L, (g a).Nodup) → (∀ a ∈ L, ∀ b ∈ L, ∀ x, x ∈ g a → x ∈ g b → a = b) →
    (L.flatMap g).Nodup
  | [], _, _, _ => List.nodup_nil
  | a :: L, hL, hg, hdis => by
    rw [List.flatMap_cons, List.nodup_append]
    refine ⟨hg a (List.mem_cons_self ..),
      nodup_flatMap_of g L (List.nodup_cons.mp hL).2 (fun b hb => hg b (List.mem_cons_of_mem _ hb))
        (fun b hb c hc x hxb hxc =>
          hdis b (List.mem_cons_of_mem _ hb) c (List.mem_cons_of_mem _ hc) x hxb hxc), ?_⟩
    intro x hx y hy hxy
    subst hxy
    obtain ⟨b, hb, hxb⟩ := List.mem_flatMap.mp hy
    have := hdis a (List.mem_cons_self ..) b (List.mem_cons_of_mem _ hb) x hx hxb
    subst this
    exact (List.nodup_cons.mp hL).1 hb

theorem length_flatMap_const {α β : Type} (g : α → List β) (n : Nat) :
    ∀ (L : List α), (∀ a ∈ L, (g a).length = n) → (L.flatMap g).length = L.length * n
  | [], _ => by simp
  | a :: L, h => by
    rw [List.flatMap_cons, List.length_append, h a (List.mem_cons_self ..),
      length_flatMap_const g n L (fun b hb => h b (List.mem_cons_of_mem _ hb)), List.length_cons,
      Nat.succ_mul, Nat.add_comm]

/-- All p^3 elements of E3 (for counting in proofs; 
oncomputable so that no executable builds it). -/
noncomputable def all : List E3 :=
  (List.finRange GP).flatMap (fun x => (List.finRange GP).flatMap (fun y =>
    (List.finRange GP).map (fun z => (⟨x, y, z⟩ : E3))))

theorem mem_all (a : E3) : a ∈ all := by
  simp only [all, List.mem_flatMap, List.mem_map, List.mem_finRange, true_and]
  exact ⟨a.c0, a.c1, a.c2, rfl⟩

theorem nodup_all : all.Nodup := by
  apply nodup_flatMap_of _ _ (List.nodup_finRange GP)
  · intro x _
    apply nodup_flatMap_of _ _ (List.nodup_finRange GP)
    · intro y _
      apply nodup_map_of_inj_on _ _ (List.nodup_finRange GP)
      intro z _ z' _ h
      exact congrArg Ext.c2 h
    · intro y _ y' _ e he he'
      obtain ⟨z, _, rfl⟩ := List.mem_map.mp he
      obtain ⟨z', _, h⟩ := List.mem_map.mp he'
      exact (congrArg Ext.c1 h).symm
  · intro x _ x' _ e he he'
    obtain ⟨y, _, hy⟩ := List.mem_flatMap.mp he
    obtain ⟨y', _, hy'⟩ := List.mem_flatMap.mp he'
    obtain ⟨z, _, rfl⟩ := List.mem_map.mp hy
    obtain ⟨z', _, h⟩ := List.mem_map.mp hy'
    exact (congrArg Ext.c0 h).symm

theorem length_cube {α β : Type} (L : List α) (mk : α → α → α → β) :
    (L.flatMap (fun x => L.flatMap (fun y => L.map (fun z => mk x y z)))).length = L.length ^ 3 := by
  rw [length_flatMap_const _ (L.length * L.length)]
  · rw [Nat.pow_succ, Nat.pow_two]
    exact (Nat.mul_assoc _ _ _).symm
  · intro x _
    rw [length_flatMap_const _ L.length]
    intro y _
    rw [List.length_map]

/-- |E3| = p^3. -/
theorem length_all : all.length = GP ^ 3 := by
  have h := length_cube (List.finRange GP) (fun x y z => (⟨x, y, z⟩ : E3))
  rw [List.length_finRange] at h
  exact h

end E3

noncomputable instance instFiniteDomainE3 : FiniteDomain E3 where
  elems := E3.all
  elems_nodup := E3.nodup_all
  mem_elems := E3.mem_all
  one_ne_zero := by
    intro h
    have := congrArg Ext.c0 h
    simp only [Ext.one_c0, Ext.zero_c0] at this
    exact absurd (congrArg Fin.val this) (by decide)
  noZeroDiv := E3.noZeroDiv

end ZkResearch
