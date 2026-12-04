/-
A Lean model of the check equations of cp_verify's lookup tie (FlashProve
verifier/src/vf_lookup_argument.h, FlashProve 9e2bdd8), and its soundness.

Modeled, at one challenge α (the values cp_verify's sumchecks reduce the trees and planes to):
* a table leaf (:258): 1 + b (α - 1 - row), b = bit j of the row's multiplicity     `cpLeaf`
* G_j, plane j's root: the product of its leaves over the table rows                `cpPlane`
* the chain (:207-219): P_(J-1) = G_(J-1), P_j = P_(j+1)^2 G_j  (J = 32 in cp_verify) `cpChain`
* the tie (:217): Z - a P_0 = 0, Z the key side's root (the product of α - key over all places,
  padding places included) and a (:54) the product of α - (padding key) over padding places
* bits (:263-271): b^2 - b = 0 for every entry of every plane
* the number of keys (:374): Σ_rows Σ_j 2^j b = the number of non-padding keys.
The last check is modeled over `Nat`; cp_verify checks it in E, where (:129) "the multiplicities'
sum cannot wrap in the field". That no-wrap claim is not proved here.

Not modeled at all: the transcript and Fiat-Shamir, the commitments and their openings, the
sumchecks that reduce the product trees and the planes to the values above, the shift θ that
separates several calls, the masks. No theorem here is about the C++ code. The differential
test (harness/diff_cp.py against bridge/cp_ref.cpp, which runs cp_verify's own E arithmetic)
checks, but does not prove, that the two agree on the inputs it draws.

Results: `cpTie_iff_lookup` (with bits that are bits, the tie at α is the multiplicity lookup of
`Lookup.lean` with m_r = Σ_j 2^j b_(r,j), times the padding factor) and `cpTie_count_le` (if a
key is no table row and no padding key, at most #places of the |R| challenges pass the tie).
-/
import ZkResearch.Lookup

namespace ZkResearch

section Algebra
variable {R : Type} [Lean.Grind.CommRing R]

theorem pw_pw (a : R) (m : Nat) : ∀ n, pw (pw a m) n = pw a (m * n)
  | 0 => by simp
  | n + 1 => by
    rw [pw_succ, pw_pw a m n, ← pw_add, Nat.mul_succ, Nat.add_comm]

theorem pw_prodR (n : Nat) : ∀ (L : List R), pw (prodR L) n = prodR (L.map (fun x => pw x n))
  | [] => by
    simp only [prodR_nil, List.map_nil]
    induction n with
    | zero => rfl
    | succ n ih => rw [pw_succ, ih]; grind
  | x :: L => by
    rw [prodR_cons, pw_mul_distrib, pw_prodR n L, List.map_cons, prodR_cons]

theorem prodR_map_mul {α : Type} (f g : α → R) :
    ∀ (L : List α), prodR (L.map (fun x => f x * g x)) = prodR (L.map f) * prodR (L.map g)
  | [] => by simp only [List.map_nil, prodR_nil]; grind
  | x :: L => by
    simp only [List.map_cons, prodR_cons]
    rw [prodR_map_mul f g L]
    grind

theorem prodR_swap {α β : Type} (f : α → β → R) (M : List β) :
    ∀ (L : List α), prodR (L.map (fun a => prodR (M.map (fun b => f a b)))) =
      prodR (M.map (fun b => prodR (L.map (fun a => f a b))))
  | [] => by
    simp only [List.map_nil, prodR_nil]
    induction M with
    | nil => rfl
    | cons b M ih => simp only [List.map_cons, prodR_cons, ← ih]; grind
  | a :: L => by
    simp only [List.map_cons, prodR_cons]
    rw [prodR_swap f M L, ← prodR_map_mul]

theorem prodR_pw_sum {α : Type} (x : R) (e : α → Nat) :
    ∀ (L : List α), prodR (L.map (fun a => pw x (e a))) = pw x ((L.map e).sum)
  | [] => rfl
  | a :: L => by
    simp only [List.map_cons, prodR_cons, List.sum_cons]
    rw [prodR_pw_sum x e L, pw_add]

end Algebra

section Model
variable {R : Type} [Lean.Grind.CommRing R]

/-- vf_lookup_argument.h:258: a table leaf, 1 + b (α - 1 - row). -/
def cpLeaf (b α row : R) : R := 1 + b * (α - 1 - row)

/-- Plane `j`'s root: the product of its leaves over rows `0 .. nr - 1`. `B r j` is the entry
of plane `j` at row `r` as committed (a field element; the bits check makes it 0 or 1). -/
def cpPlane (T : Nat → R) (B : Nat → Nat → R) (nr j : Nat) (α : R) : R :=
  prodR ((List.range nr).map (fun r => cpLeaf (B r j) α (T r)))

/-- vf_lookup_argument.h:207-219: `cpChain G j n` is P_j when `n` planes j .. j + n - 1 remain:
P_(J-1) = G_(J-1) (= 1 * 1 * G_(J-1)), P_j = P_(j+1) P_(j+1) G_j. P_0 = `cpChain G 0 J`. -/
def cpChain (G : Nat → R) : Nat → Nat → R
  | _, 0 => 1
  | j, n + 1 => cpChain G (j + 1) n * cpChain G (j + 1) n * G j

variable [DecidableEq R]

/-- A plane entry as a bit (0 if the entry is 0, else 1). -/
def bitN (b : R) : Nat := if b = 0 then 0 else 1

/-- Row `r`'s multiplicity, Σ_j 2^j b_(r,j). -/
def cpMult (B : Nat → Nat → R) (J r : Nat) : Nat :=
  ((List.range J).map (fun j => bitN (B r j) * 2 ^ j)).sum

/-- The multiplicities as a `LookupProof` of `Lookup.lean`: row `r` used `cpMult r` times. -/
def cpProof (B : Nat → Nat → R) (nr J : Nat) : LookupProof :=
  (List.range nr).map (fun r => (r, cpMult B J r))

/-- The bits check (:263-271). -/
def cpBits (B : Nat → Nat → R) (nr J : Nat) : Bool :=
  (List.range nr).all (fun r => (List.range J).all (fun j => decide (B r j * B r j - B r j = 0)))

/-- The model's decision at α: bits, number of keys, tie. `keys`: the non-padding keys; `pads`:
the padding keys, one per padding place. -/
def cpTieAccept (T : Nat → R) (nr J : Nat) (B : Nat → Nat → R) (keys pads : List R) (α : R) :
    Bool :=
  cpBits B nr J && decide (multSum (cpProof B nr J) = keys.length) &&
    decide (keySide (keys ++ pads) α -
      keySide pads α * cpChain (fun j => cpPlane T B nr j α) 0 J = 0)

/-- The chain computed once per level (the definition above recomputes P_(j+1)). -/
def cpChainFast (G : Nat → R) : Nat → Nat → R
  | _, 0 => 1
  | j, n + 1 => let p := cpChainFast G (j + 1) n; p * p * G j

omit [DecidableEq R] in
theorem cpChainFast_eq (G : Nat → R) : ∀ n j, cpChainFast G j n = cpChain G j n
  | 0, _ => rfl
  | n + 1, j => by
    show cpChainFast G (j + 1) n * cpChainFast G (j + 1) n * G j = _
    rw [cpChainFast_eq G n (j + 1)]
    rfl

/-- What the executable evaluates: `cpTieAccept` with the fast chain (equal by
`cpTieAcceptFast_eq`). -/
def cpTieAcceptFast (T : Nat → R) (nr J : Nat) (B : Nat → Nat → R) (keys pads : List R) (α : R) :
    Bool :=
  cpBits B nr J && decide (multSum (cpProof B nr J) = keys.length) &&
    decide (keySide (keys ++ pads) α -
      keySide pads α * cpChainFast (fun j => cpPlane T B nr j α) 0 J = 0)

theorem cpTieAcceptFast_eq (T : Nat → R) (nr J : Nat) (B : Nat → Nat → R) (keys pads : List R) :
    cpTieAcceptFast T nr J B keys pads = cpTieAccept T nr J B keys pads := by
  funext α
  simp only [cpTieAcceptFast, cpTieAccept, cpChainFast_eq]

omit [DecidableEq R] in
theorem cpChain_eq (G : Nat → R) :
    ∀ n j, cpChain G j n = prodR ((List.range n).map (fun i => pw (G (j + i)) (2 ^ i)))
  | 0, _ => rfl
  | n + 1, j => by
    rw [cpChain, cpChain_eq G n (j + 1), ← prodR_map_mul, List.range_succ_eq_map, List.map_cons,
      prodR_cons, List.map_map]
    have hfun : (fun i => pw (G (j + 1 + i)) (2 ^ i) * pw (G (j + 1 + i)) (2 ^ i)) =
        ((fun i => pw (G (j + i)) (2 ^ i)) ∘ Nat.succ) := by
      funext i
      simp only [Function.comp]
      rw [← pw_add, show 2 ^ i + 2 ^ i = 2 ^ (i + 1) by rw [Nat.pow_succ]; omega,
        show j + 1 + i = j + (i + 1) by omega]
    rw [hfun, Nat.add_zero, Nat.pow_zero, pw_one]
    grind

omit [DecidableEq R] in
theorem cpLeaf_zero (α t : R) : cpLeaf 0 α t = 1 := by unfold cpLeaf; grind

omit [DecidableEq R] in
theorem cpLeaf_one (α t : R) : cpLeaf 1 α t = α - t := by unfold cpLeaf; grind

variable [FiniteDomain R]

theorem bit_of_sq (b : R) (h : b * b - b = 0) : b = 0 ∨ b = 1 := by
  have h' : b * (b - 1) = 0 := by grind
  rcases FiniteDomain.noZeroDiv _ _ h' with h0 | h1
  · exact Or.inl h0
  · right; grind

theorem cpLeaf_bit (b α t : R) (h : b * b - b = 0) : cpLeaf b α t = pw (α - t) (bitN b) := by
  rcases bit_of_sq b h with h0 | h1
  · subst h0; simp only [bitN, ite_true, pw_zero]; exact cpLeaf_zero α t
  · subst h1
    have : (1 : R) ≠ 0 := FiniteDomain.one_ne_zero
    simp only [bitN, this, ite_false, pw_one]
    exact cpLeaf_one α t

/-- With bits that are bits, the chain of plane roots is the table side of the multiplicity
lookup with m_r = Σ_j 2^j b_(r,j). -/
theorem cpChain_planes (T : Nat → R) (B : Nat → Nat → R) (nr J : Nat) (α : R)
    (hb : cpBits B nr J = true) :
    cpChain (fun j => cpPlane T B nr j α) 0 J = tableSide T (cpProof B nr J) α := by
  have hbits : ∀ r ∈ List.range nr, ∀ j ∈ List.range J, B r j * B r j - B r j = 0 := by
    intro r hr j hj
    have := List.all_eq_true.mp (List.all_eq_true.mp hb r hr) j hj
    simpa using this
  rw [cpChain_eq]
  simp only [Nat.zero_add]
  have hplane : ∀ j ∈ List.range J, pw (cpPlane T B nr j α) (2 ^ j) =
      prodR ((List.range nr).map (fun r => pw (α - T r) (bitN (B r j) * 2 ^ j))) := by
    intro j hj
    unfold cpPlane
    rw [pw_prodR, List.map_map]
    congr 1
    apply List.map_congr_left
    intro r hr
    simp only [Function.comp]
    rw [cpLeaf_bit _ _ _ (hbits r hr j hj), pw_pw]
  rw [List.map_congr_left hplane, prodR_swap]
  unfold tableSide cpProof
  rw [List.map_map]
  congr 1
  apply List.map_congr_left
  intro r _
  simp only [Function.comp, pwFast_eq, cpMult]
  rw [prodR_pw_sum]

/-- With bits that are bits, the model's tie at α is the multiplicity lookup's identity at α
times the padding factor: Z = a · ∏_r (α - T r)^(m_r). -/
theorem cpTie_iff_lookup (T : Nat → R) (nr J : Nat) (B : Nat → Nat → R) (keys pads : List R)
    (α : R) (hb : cpBits B nr J = true) :
    (keySide (keys ++ pads) α - keySide pads α * cpChain (fun j => cpPlane T B nr j α) 0 J = 0) ↔
      keySide (keys ++ pads) α = keySide pads α * tableSide T (cpProof B nr J) α := by
  rw [cpChain_planes T B nr J α hb]
  constructor
  · intro h; grind
  · intro h; rw [h]; grind

/-- Two products of linear factors of the same length agree at no more than `us.length` points
unless every value of `us` is among `ws`. -/
theorem linprod_agree_count_le (us ws : List R) (hlen : ws.length = us.length)
    (hbad : ∃ v ∈ us, v ∉ ws) (f : R → Bool)
    (hf : ∀ α, f α = true → keySide us α = keySide ws α) :
    ((FiniteDomain.elems (R := R)).filter f).length ≤ us.length := by
  let D : List R := subP (linProd us) (linProd ws)
  have hlenD : D.length ≤ us.length + 1 := by
    simp only [D, length_subP, length_linProd, hlen]; omega
  have heval : ∀ α, evalP D α = keySide us α - keySide ws α := by
    intro α; simp only [D, evalP_subP, evalP_linProd, keySide]
  obtain ⟨v, hv, hvw⟩ := hbad
  have hk : keySide us v = 0 := by
    apply prodR_eq_zero_of_mem
    exact List.mem_map.mpr ⟨v, hv, by grind⟩
  have hw : keySide ws v ≠ 0 := by
    apply prodR_ne_zero
    intro a ha
    obtain ⟨w, hw, rfl⟩ := List.mem_map.mp ha
    apply sub_ne_zero_of_ne
    intro h; subst h; exact hvw hw
  have hnz : ∃ x, evalP D x ≠ 0 := by
    refine ⟨v, ?_⟩
    rw [heval, hk]
    intro h; apply hw; grind
  have himp : ∀ α, f α = true → decide (evalP D α = 0) = true := by
    intro α hα
    rw [decide_eq_true_eq, heval, hf α hα]
    grind
  calc ((FiniteDomain.elems (R := R)).filter f).length
      ≤ ((FiniteDomain.elems (R := R)).filter (fun x => decide (evalP D x = 0))).length :=
        length_filter_le_of_imp _ _ _ himp
    _ ≤ us.length := roots_count_le D us.length hlenD hnz _ FiniteDomain.elems_nodup

/-- **Soundness of the tie model.** If some non-padding key is neither a table row (`r < nr`) nor
a padding key, then for every choice of plane entries at most `keys.length + pads.length` (the
number of places, 2^v in cp_verify) of the `|R|` challenges pass bits, count and tie. -/
theorem cpTie_count_le (T : Nat → R) (nr J : Nat) (B : Nat → Nat → R) (keys pads : List R)
    (hbad : ∃ k ∈ keys, (∀ r, r < nr → T r ≠ k) ∧ (∀ p ∈ pads, p ≠ k)) :
    ((FiniteDomain.elems (R := R)).filter (cpTieAccept T nr J B keys pads)).length ≤
      keys.length + pads.length := by
  by_cases hb : cpBits B nr J = true
  · by_cases hc : multSum (cpProof B nr J) = keys.length
    · have h := linprod_agree_count_le (keys ++ pads) (pads ++ expand T (cpProof B nr J))
        (by simp only [List.length_append, length_expand, hc]; omega)
        (by
          obtain ⟨k, hk, hkT, hkp⟩ := hbad
          refine ⟨k, List.mem_append_left _ hk, ?_⟩
          intro hmem
          rcases List.mem_append.mp hmem with hp | he
          · exact hkp k hp rfl
          · obtain ⟨e, he, hte⟩ := mem_expand he
            unfold cpProof at he
            obtain ⟨r, hr, rfl⟩ := List.mem_map.mp he
            exact hkT r (List.mem_range.mp hr) hte.symm)
        (cpTieAccept T nr J B keys pads)
        (by
          intro α hα
          simp only [cpTieAccept, hb, hc, decide_true, Bool.true_and, decide_eq_true_eq] at hα
          rw [(cpTie_iff_lookup T nr J B keys pads α hb).mp hα]
          simp only [keySide, List.map_append, prodR_append, tableSide_eq_expand])
      simpa only [List.length_append] using h
    · have hnil : (FiniteDomain.elems (R := R)).filter (cpTieAccept T nr J B keys pads) = [] := by
        apply List.filter_eq_nil_iff.mpr
        intro α _
        simp [cpTieAccept, hc]
      rw [hnil]; exact Nat.zero_le _
  · have hnil : (FiniteDomain.elems (R := R)).filter (cpTieAccept T nr J B keys pads) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro α _
      simp [cpTieAccept, hb]
    rw [hnil]; exact Nat.zero_le _

end Model

end ZkResearch
