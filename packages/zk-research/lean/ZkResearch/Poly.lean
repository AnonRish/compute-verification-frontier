/-
Univariate polynomials as coefficient lists (lowest degree first) and the root-counting bound:
over a ring without zero divisors, a polynomial with at most `d + 1` coefficients that is not
zero everywhere has at most `d` roots. This is the univariate Schwartz-Zippel bound used by the
lookup soundness theorem.
-/
import ZkResearch.Basic

namespace ZkResearch

section Poly
variable {R : Type} [Lean.Grind.CommRing R]

/-- Horner evaluation. -/
def evalP : List R → R → R
  | [], _ => 0
  | c :: cs, x => c + x * evalP cs x

@[simp] theorem evalP_nil (x : R) : evalP [] x = 0 := rfl
@[simp] theorem evalP_cons (c : R) (cs : List R) (x : R) :
    evalP (c :: cs) x = c + x * evalP cs x := rfl

/-- Coefficientwise sum. -/
def addP : List R → List R → List R
  | [], q => q
  | a :: p, [] => a :: p
  | a :: p, b :: q => (a + b) :: addP p q

theorem evalP_addP (p q : List R) (x : R) : evalP (addP p q) x = evalP p x + evalP q x := by
  induction p generalizing q with
  | nil => simp only [addP, evalP_nil]; grind
  | cons a p ih =>
    cases q with
    | nil => simp only [addP, evalP_cons, evalP_nil]; grind
    | cons b q => simp only [addP, evalP_cons, ih]; grind

theorem length_addP (p q : List R) : (addP p q).length = max p.length q.length := by
  induction p generalizing q with
  | nil => simp [addP]
  | cons a p ih =>
    cases q with
    | nil => simp [addP]
    | cons b q => simp only [addP, List.length_cons, ih]; omega

/-- Scalar multiple `a * p`. -/
def smulP (a : R) (p : List R) : List R := p.map (fun c => a * c)

theorem evalP_smulP (a : R) (p : List R) (x : R) : evalP (smulP a p) x = a * evalP p x := by
  induction p with
  | nil => simp only [smulP, List.map_nil, evalP_nil]; grind
  | cons c p ih =>
    simp only [smulP, List.map_cons, evalP_cons] at ih ⊢
    rw [ih]; grind

theorem length_smulP (a : R) (p : List R) : (smulP a p).length = p.length := by
  simp [smulP]

/-- `p - q`. -/
def subP (p q : List R) : List R := addP p (smulP (-1) q)

theorem evalP_subP (p q : List R) (x : R) : evalP (subP p q) x = evalP p x - evalP q x := by
  simp only [subP, evalP_addP, evalP_smulP]; grind

theorem length_subP (p q : List R) : (subP p q).length = max p.length q.length := by
  simp [subP, length_addP, length_smulP]

/-- `(X - a) * p`. -/
def mulLinear (a : R) (p : List R) : List R := subP (0 :: p) (smulP a p)

theorem evalP_mulLinear (a : R) (p : List R) (x : R) :
    evalP (mulLinear a p) x = (x - a) * evalP p x := by
  simp only [mulLinear, evalP_subP, evalP_cons, evalP_smulP]; grind

theorem length_mulLinear (a : R) (p : List R) : (mulLinear a p).length = p.length + 1 := by
  simp only [mulLinear, length_subP, List.length_cons, length_smulP]; omega

/-- Coefficients of `∏ (X - a)` over a list of roots. -/
def linProd : List R → List R
  | [] => [1]
  | a :: as => mulLinear a (linProd as)

theorem evalP_linProd (as : List R) (x : R) :
    evalP (linProd as) x = prodR (as.map (fun a => x - a)) := by
  induction as with
  | nil => simp only [linProd, evalP_cons, evalP_nil, List.map_nil, prodR_nil]; grind
  | cons a as ih => simp only [linProd, evalP_mulLinear, ih, List.map_cons, prodR_cons]

theorem length_linProd (as : List R) : (linProd as).length = as.length + 1 := by
  induction as with
  | nil => simp [linProd]
  | cons a as ih => simp [linProd, length_mulLinear, ih]

/-- Synthetic division by `(X - a)`: see `evalP_divLinear`. -/
def divLinear (a : R) : List R → List R
  | [] => []
  | _ :: cs => addP cs (smulP a (divLinear a cs))

theorem evalP_divLinear (a : R) (p : List R) (x : R) :
    evalP p x = (x - a) * evalP (divLinear a p) x + evalP p a := by
  induction p with
  | nil => simp only [divLinear, evalP_nil]; grind
  | cons c cs ih =>
    simp only [divLinear, evalP_cons, evalP_addP, evalP_smulP]
    grind

theorem length_divLinear (a : R) (p : List R) : (divLinear a p).length = p.length - 1 := by
  induction p with
  | nil => simp [divLinear]
  | cons c cs ih => simp only [divLinear, length_addP, length_smulP, ih, List.length_cons]; omega

end Poly

section Roots
variable {R : Type} [Lean.Grind.CommRing R] [DecidableEq R] [FiniteDomain R]

/-- A polynomial with at most `d + 1` coefficients that vanishes on `d + 1` distinct points
vanishes everywhere. -/
theorem evalP_eq_zero_of_roots : ∀ (d : Nat) (p S : List R),
    p.length ≤ d + 1 → S.Nodup → d + 1 ≤ S.length → (∀ s ∈ S, evalP p s = 0) →
    ∀ x, evalP p x = 0
  | d, p, [], _, _, hS, _, _ => by simp at hS
  | 0, p, a :: S, hp, _, _, hroots, x => by
    have hq : divLinear a p = [] := by
      apply List.eq_nil_of_length_eq_zero
      rw [length_divLinear]; omega
    rw [evalP_divLinear a p x, hq, hroots a (List.mem_cons_self ..)]
    simp only [evalP_nil]; grind
  | d + 1, p, a :: S, hp, hnd, hS, hroots, x => by
    have hnd' := List.nodup_cons.mp hnd
    have hpa : evalP p a = 0 := hroots a (List.mem_cons_self ..)
    have hq : ∀ s ∈ S, evalP (divLinear a p) s = 0 := by
      intro s hs
      have hps := hroots s (List.mem_cons_of_mem _ hs)
      rw [evalP_divLinear a p s, hpa] at hps
      have hsa : s ≠ a := by
        intro h; subst h; exact hnd'.1 hs
      have hmul : (s - a) * evalP (divLinear a p) s = 0 := by grind
      rcases FiniteDomain.noZeroDiv _ _ hmul with h | h
      · exact absurd h (sub_ne_zero_of_ne hsa)
      · exact h
    have hlen : (divLinear a p).length ≤ d + 1 := by rw [length_divLinear]; omega
    have hS' : d + 1 ≤ S.length := by simp only [List.length_cons] at hS; omega
    have hzero := evalP_eq_zero_of_roots d (divLinear a p) S hlen hnd'.2 hS' hq x
    rw [evalP_divLinear a p x, hzero, hpa]
    grind

/-- Root counting: at most `d` points of a duplicate-free list are roots of a polynomial with at
most `d + 1` coefficients that is nonzero somewhere. -/
theorem roots_count_le (p : List R) (d : Nat) (hp : p.length ≤ d + 1)
    (hnz : ∃ x, evalP p x ≠ 0) (L : List R) (hL : L.Nodup) :
    (L.filter (fun x => decide (evalP p x = 0))).length ≤ d := by
  apply Classical.byContradiction
  intro hgt
  have hgt' : d + 1 ≤ (L.filter (fun x => decide (evalP p x = 0))).length := by omega
  have hnd : (L.filter (fun x => decide (evalP p x = 0))).Nodup :=
    List.Sublist.nodup List.filter_sublist hL
  have hroots : ∀ s ∈ L.filter (fun x => decide (evalP p x = 0)), evalP p s = 0 := by
    intro s hs
    have := (List.mem_filter.mp hs).2
    simpa using this
  obtain ⟨x, hx⟩ := hnz
  exact hx (evalP_eq_zero_of_roots d p _ hp hnd hgt' hroots x)

end Roots

end ZkResearch
