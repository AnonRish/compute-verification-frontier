/-
The lookup argument by multiplicities (a grand-product check), its executable verifier, and
soundness with an explicit error bound.

Statement: every value `v ∈ vs` is a row `T j` of a public table with `j < tsize`.
Proof: a list of pairs `(j, m)`, read as "row `j` is used `m` times".
Verifier at a challenge `α`: indices are in range, the multiplicities sum to `vs.length`, and
  ∏_{v ∈ vs} (α - v) = ∏_{(j, m)} (α - T j)^m.
Soundness (`verifyAt_count_le`): if some value is not a row, then for EVERY proof at most
`vs.length` challenges are accepted. With `k` independent challenges (`verifyRep_count_le`) at
most `vs.length ^ k` of the `|R| ^ k` challenge tuples are accepted.
Soundness for the multiset (`verifyAt_count_le_of_not_perm`): the same bound for every proof whose
expansion is not a permutation of `vs`, whether or not the values are rows.
Canonical form (`canonical_unique`): a proof with indices in range, strictly increasing rows and
no multiplicity 0 (`multsPos`) is determined by the multiset of table values it names.
-/
import ZkResearch.Poly

namespace ZkResearch

/-- A lookup proof: pairs (table row index, multiplicity). -/
abbrev LookupProof := List (Nat × Nat)

/-- Sum of the multiplicities. -/
def multSum (prf : LookupProof) : Nat := (prf.map Prod.snd).sum

/-- Every row index is below the table size. -/
def indicesOK (tsize : Nat) (prf : LookupProof) : Bool := prf.all (fun e => decide (e.1 < tsize))

/-- Every multiplicity is at least 1. An entry `(j, 0)` changes neither side of the check, so
without this test a proof could be padded with such entries at will (red-team finding
T1a-MALLEABILITY, regression R01). `decision` (Verifier.lean) checks it. -/
def multsPos (prf : LookupProof) : Bool := prf.all (fun e => decide (1 ≤ e.2))

section Verifier
variable {R : Type} [Lean.Grind.CommRing R]

/-- Key side: ∏_{v ∈ vs} (α - v). -/
def keySide (vs : List R) (α : R) : R := prodR (vs.map (fun v => α - v))

/-- Table side: ∏_{(j, m)} (α - T j)^m, by binary exponentiation. -/
def tableSide (T : Nat → R) (prf : LookupProof) (α : R) : R :=
  prodR (prf.map (fun e => pwFast (α - T e.1) e.2))

variable [DecidableEq R]

/-- The verifier's decision at one challenge. -/
def verifyAt (T : Nat → R) (tsize : Nat) (vs : List R) (prf : LookupProof) (α : R) : Bool :=
  indicesOK tsize prf && decide (multSum prf = vs.length) &&
    decide (keySide vs α = tableSide T prf α)

/-- The verifier with several independent challenges: it accepts iff it accepts at each. -/
def verifyRep (T : Nat → R) (tsize : Nat) (vs : List R) (prf : LookupProof) (αs : List R) : Bool :=
  αs.all (fun α => verifyAt T tsize vs prf α)

end Verifier

section Soundness
variable {R : Type} [Lean.Grind.CommRing R]

/-- The table rows a proof names, each repeated by its multiplicity. -/
def expand (T : Nat → R) (prf : LookupProof) : List R :=
  prf.flatMap (fun e => List.replicate e.2 (T e.1))

omit [Lean.Grind.CommRing R] in
theorem length_expand (T : Nat → R) (prf : LookupProof) : (expand T prf).length = multSum prf := by
  induction prf with
  | nil => simp [expand, multSum]
  | cons e prf ih =>
    simp only [expand, List.flatMap_cons, List.length_append, List.length_replicate] at ih ⊢
    simp only [multSum, List.map_cons, List.sum_cons] at ih ⊢
    omega

theorem tableSide_eq_expand (T : Nat → R) (prf : LookupProof) (α : R) :
    tableSide T prf α = prodR ((expand T prf).map (fun t => α - t)) := by
  induction prf with
  | nil => simp [tableSide, expand]
  | cons e prf ih =>
    simp only [tableSide, expand, List.map_cons, prodR_cons, List.flatMap_cons, List.map_append,
      prodR_append, List.map_replicate] at ih ⊢
    rw [ih, pwFast_eq, pw_replicate]

omit [Lean.Grind.CommRing R] in
theorem mem_expand {T : Nat → R} {prf : LookupProof} {t : R} (h : t ∈ expand T prf) :
    ∃ e ∈ prf, t = T e.1 := by
  simp only [expand, List.mem_flatMap] at h
  obtain ⟨e, he, ht⟩ := h
  exact ⟨e, he, (List.eq_of_mem_replicate ht)⟩

variable [DecidableEq R] [FiniteDomain R]

/-- Soundness at one uniform challenge: if some value of `vs` is not a row of the table, then
for every proof at most `vs.length` challenges are accepted, i.e.
Pr[accept] ≤ vs.length / |R|. -/
theorem verifyAt_count_le (T : Nat → R) (tsize : Nat) (vs : List R) (prf : LookupProof)
    (hbad : ∃ v ∈ vs, ∀ j, j < tsize → T j ≠ v) :
    ((FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf)).length ≤ vs.length := by
  by_cases hidx : indicesOK tsize prf = true
  · by_cases hsum : multSum prf = vs.length
    · -- the difference polynomial D = ∏ (X - v) - ∏ (X - row)
      let D : List R := subP (linProd vs) (linProd (expand T prf))
      have hlen : D.length ≤ vs.length + 1 := by
        simp only [D, length_subP, length_linProd, length_expand, hsum]; omega
      have heval : ∀ α, evalP D α = keySide vs α - tableSide T prf α := by
        intro α
        simp only [D, evalP_subP, evalP_linProd, keySide, tableSide_eq_expand]
      obtain ⟨v, hv, hvT⟩ := hbad
      have hkey : keySide vs v = 0 := by
        apply prodR_eq_zero_of_mem
        exact List.mem_map.mpr ⟨v, hv, by grind⟩
      have htab : tableSide T prf v ≠ 0 := by
        rw [tableSide_eq_expand]
        apply prodR_ne_zero
        intro a ha
        obtain ⟨t, ht, hat⟩ := List.mem_map.mp ha
        obtain ⟨e, he, hte⟩ := mem_expand ht
        have hj : e.1 < tsize := by
          have := List.all_eq_true.mp hidx e he
          simpa using this
        subst hat
        apply sub_ne_zero_of_ne
        rw [hte]
        exact fun h => hvT e.1 hj h.symm
      have hnz : ∃ x, evalP D x ≠ 0 := by
        refine ⟨v, ?_⟩
        rw [heval, hkey]
        intro h
        apply htab
        grind
      have himp : ∀ α, verifyAt T tsize vs prf α = true → decide (evalP D α = 0) = true := by
        intro α hα
        simp only [verifyAt, Bool.and_eq_true, decide_eq_true_eq] at hα
        rw [decide_eq_true_eq, heval, hα.2]
        grind
      calc ((FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf)).length
          ≤ ((FiniteDomain.elems (R := R)).filter (fun x => decide (evalP D x = 0))).length :=
            length_filter_le_of_imp _ _ _ himp
        _ ≤ vs.length := roots_count_le D vs.length hlen hnz _ FiniteDomain.elems_nodup
    · have hnil : (FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf) = [] := by
        apply List.filter_eq_nil_iff.mpr
        intro α _
        simp [verifyAt, hsum]
      rw [hnil]; exact Nat.zero_le _
  · have hnil : (FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro α _
      simp [verifyAt, hidx]
    rw [hnil]; exact Nat.zero_le _

end Soundness

section Repetition

/-- All tuples of length `k` over `L` (the challenge space `L^k`). -/
def tuples {α : Type} (L : List α) : Nat → List (List α)
  | 0 => [[]]
  | k + 1 => L.flatMap (fun a => (tuples L k).map (fun t => a :: t))

theorem length_flatMap_map_cons {α : Type} (L : List α) (M : List (List α)) :
    (L.flatMap (fun a => M.map (fun t => a :: t))).length = L.length * M.length := by
  induction L with
  | nil => simp
  | cons b L ihL =>
    rw [List.flatMap_cons, List.length_append, List.length_map, ihL, List.length_cons,
      Nat.succ_mul]
    omega

theorem length_tuples {α : Type} (L : List α) (k : Nat) : (tuples L k).length = L.length ^ k := by
  induction k with
  | zero => simp [tuples]
  | succ k ih =>
    simp only [tuples]
    rw [length_flatMap_map_cons, ih, Nat.pow_succ, Nat.mul_comm]

theorem count_map_cons {α : Type} (f : α → Bool) (a : α) (M : List (List α)) :
    ((M.map (fun t => a :: t)).filter (fun t => t.all f)).length =
      if f a then (M.filter (fun t => t.all f)).length else 0 := by
  induction M with
  | nil => simp
  | cons t M ih =>
    rw [List.map_cons, List.filter_cons, List.filter_cons, List.all_cons]
    cases hfa : f a <;> cases hft : t.all f <;> simp [hfa] at ih ⊢ <;> omega

theorem count_flatMap_cons {α : Type} (f : α → Bool) (L : List α) (M : List (List α)) :
    ((L.flatMap (fun a => M.map (fun t => a :: t))).filter (fun t => t.all f)).length =
      (L.filter f).length * (M.filter (fun t => t.all f)).length := by
  induction L with
  | nil => simp
  | cons b L ih =>
    rw [List.flatMap_cons, List.filter_append, List.length_append, ih, count_map_cons,
      List.filter_cons]
    cases hfb : f b
    · simp
    · simp only [ite_true, List.length_cons]; rw [Nat.succ_mul]; omega

/-- Independent challenges multiply: the number of accepted `k`-tuples is the `k`-th power of
the number of accepted single challenges. -/
theorem count_tuples_all {α : Type} (L : List α) (f : α → Bool) (k : Nat) :
    ((tuples L k).filter (fun t => t.all f)).length = (L.filter f).length ^ k := by
  induction k with
  | zero => simp only [tuples, Nat.pow_zero]; rfl
  | succ k ih =>
    simp only [tuples]
    rw [count_flatMap_cons, ih, Nat.pow_succ, Nat.mul_comm]

/-- Every tuple in `tuples L k` has length `k`. -/
theorem length_of_mem_tuples {α : Type} (L : List α) :
    ∀ (k : Nat) (t : List α), t ∈ tuples L k → t.length = k
  | 0, t, h => by
    simp only [tuples, List.mem_singleton] at h
    rw [h]; rfl
  | k + 1, t, h => by
    simp only [tuples, List.mem_flatMap, List.mem_map] at h
    obtain ⟨_, _, t', ht', rfl⟩ := h
    rw [List.length_cons, length_of_mem_tuples L k t' ht']

variable {R : Type} [Lean.Grind.CommRing R] [DecidableEq R] [FiniteDomain R]

/-- Soundness with `k` independent uniform challenges: at most `vs.length ^ k` of the
`|R| ^ k` challenge tuples are accepted, i.e. Pr[accept] ≤ (vs.length / |R|) ^ k. -/
theorem verifyRep_count_le (T : Nat → R) (tsize : Nat) (vs : List R) (prf : LookupProof)
    (hbad : ∃ v ∈ vs, ∀ j, j < tsize → T j ≠ v) (k : Nat) :
    ((tuples (FiniteDomain.elems (R := R)) k).filter (verifyRep T tsize vs prf)).length ≤
      vs.length ^ k := by
  have h := count_tuples_all (FiniteDomain.elems (R := R)) (verifyAt T tsize vs prf) k
  have hrep : verifyRep T tsize vs prf = fun t => t.all (verifyAt T tsize vs prf) := rfl
  rw [hrep, h]
  exact Nat.pow_le_pow_left (verifyAt_count_le T tsize vs prf hbad) k

end Repetition

section MultisetSoundness

/-! Soundness for the multiset. Over a domain with more than `vs.length` elements, `∏ (x - v)` as a
function of `x` determines the multiset of the `v`s (`perm_of_prodR_eq`). So if a proof's expansion
is not a permutation of the values, at most `vs.length` challenges are accepted, whether or not
the values are rows of the table: a proof other than the canonical encoding of the claim's own
multiset is caught like a wrong claim. -/

variable {R : Type} [Lean.Grind.CommRing R]

theorem prodR_perm {l₁ l₂ : List R} (h : l₁.Perm l₂) : prodR l₁ = prodR l₂ := by
  induction h with
  | nil => rfl
  | cons x _ ih => simp only [prodR_cons, ih]
  | swap x y l => simp only [prodR_cons]; grind
  | trans _ _ ih₁ ih₂ => rw [ih₁, ih₂]

variable [DecidableEq R] [FiniteDomain R]

theorem zero_mem_of_prodR_eq_zero : ∀ (l : List R), prodR l = 0 → (0 : R) ∈ l
  | [], h => absurd h FiniteDomain.one_ne_zero
  | a :: l, h => by
    rw [prodR_cons] at h
    rcases FiniteDomain.noZeroDiv a (prodR l) h with ha | hl
    · rw [ha]; exact List.mem_cons_self
    · exact List.mem_cons_of_mem _ (zero_mem_of_prodR_eq_zero l hl)

/-- Over a domain with more than `vs.length` elements, two lists of equal length with
`∏ (x - v) = ∏ (x - w)` at every `x` are permutations of each other. -/
theorem perm_of_prodR_eq : ∀ (vs ws : List R), vs.length = ws.length →
    vs.length + 1 ≤ (FiniteDomain.elems (R := R)).length →
    (∀ x : R, prodR (vs.map (fun v => x - v)) = prodR (ws.map (fun w => x - w))) → vs.Perm ws
  | [], ws, hlen, _, _ => by
    have hws : ws = [] := List.eq_nil_of_length_eq_zero (by simp only [List.length_nil] at hlen; omega)
    rw [hws]
  | v :: vs, ws, hlen, hsize, heq => by
    simp only [List.length_cons] at hlen hsize
    -- `v` is a root of the left side, hence of the right side, so `v ∈ ws`
    have hv0 : prodR (ws.map (fun w => v - w)) = 0 := by
      rw [← heq v, List.map_cons, prodR_cons]
      have hvv : v - v = (0 : R) := by grind
      rw [hvv]; grind
    obtain ⟨w, hw, hvw⟩ := List.mem_map.mp (zero_mem_of_prodR_eq_zero _ hv0)
    have hwv : w = v := by grind
    have hmem : v ∈ ws := hwv ▸ hw
    have hperm := List.perm_cons_erase hmem
    have hlen' : vs.length = (ws.erase v).length := by
      rw [List.length_erase_of_mem hmem]; omega
    have hws : ∀ x : R, prodR (ws.map (fun w => x - w)) =
        (x - v) * prodR ((ws.erase v).map (fun w => x - w)) := by
      intro x
      rw [prodR_perm (hperm.map (fun w => x - w)), List.map_cons, prodR_cons]
    -- the remaining factors agree at every `x ≠ v`
    have hoff : ∀ x : R, x ≠ v →
        prodR (vs.map (fun u => x - u)) = prodR ((ws.erase v).map (fun w => x - w)) := by
      intro x hx
      have h1 := heq x
      rw [List.map_cons, prodR_cons, hws x] at h1
      have h2 : (x - v) * (prodR (vs.map (fun u => x - u)) -
          prodR ((ws.erase v).map (fun w => x - w))) = 0 := by grind
      rcases FiniteDomain.noZeroDiv _ _ h2 with h3 | h3
      · exact absurd h3 (sub_ne_zero_of_ne hx)
      · grind
    -- so they agree everywhere: their difference has at most `vs.length + 1` coefficients and
    -- vanishes on the `|R| - 1 ≥ vs.length + 1` points other than `v`
    let D : List R := subP (linProd vs) (linProd (ws.erase v))
    have hD : ∀ x, evalP D x =
        prodR (vs.map (fun u => x - u)) - prodR ((ws.erase v).map (fun w => x - w)) := by
      intro x
      simp only [D, evalP_subP, evalP_linProd]
    have hDlen : D.length ≤ vs.length + 1 := by
      simp only [D, length_subP, length_linProd, ← hlen']; omega
    have hS : ((FiniteDomain.elems (R := R)).erase v).Nodup := FiniteDomain.elems_nodup.erase v
    have hSlen : vs.length + 1 ≤ ((FiniteDomain.elems (R := R)).erase v).length := by
      rw [List.length_erase_of_mem (FiniteDomain.mem_elems v)]; omega
    have hroots : ∀ s ∈ (FiniteDomain.elems (R := R)).erase v, evalP D s = 0 := by
      intro s hs
      have hsv : s ≠ v := ((List.Nodup.mem_erase_iff FiniteDomain.elems_nodup).mp hs).1
      rw [hD, hoff s hsv]; grind
    have hall : ∀ x : R,
        prodR (vs.map (fun u => x - u)) = prodR ((ws.erase v).map (fun w => x - w)) := by
      intro x
      have hx := evalP_eq_zero_of_roots vs.length D _ hDlen hS hSlen hroots x
      rw [hD] at hx; grind
    have ih := perm_of_prodR_eq vs (ws.erase v) hlen' (by omega) hall
    exact (ih.cons v).trans hperm.symm

/-- **Soundness for the multiset**, at one uniform challenge: if the proof's expansion is not a
permutation of the values (and the domain has more than `vs.length` elements), then at most
`vs.length` challenges are accepted. -/
theorem verifyAt_count_le_of_not_perm (T : Nat → R) (tsize : Nat) (vs : List R)
    (prf : LookupProof) (hsize : vs.length + 1 ≤ (FiniteDomain.elems (R := R)).length)
    (hperm : ¬ (expand T prf).Perm vs) :
    ((FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf)).length ≤ vs.length := by
  by_cases hsum : multSum prf = vs.length
  · let D : List R := subP (linProd vs) (linProd (expand T prf))
    have hlen : D.length ≤ vs.length + 1 := by
      simp only [D, length_subP, length_linProd, length_expand, hsum]; omega
    have heval : ∀ α, evalP D α = keySide vs α - tableSide T prf α := by
      intro α
      simp only [D, evalP_subP, evalP_linProd, keySide, tableSide_eq_expand]
    have hnz : ∃ x, evalP D x ≠ 0 := by
      apply Classical.byContradiction
      intro hall
      apply hperm
      apply List.Perm.symm
      apply perm_of_prodR_eq vs (expand T prf) (by rw [length_expand, hsum]) hsize
      intro x
      have hx : evalP D x = 0 := Classical.byContradiction (fun hx => hall ⟨x, hx⟩)
      rw [heval, keySide, tableSide_eq_expand] at hx
      grind
    have himp : ∀ α, verifyAt T tsize vs prf α = true → decide (evalP D α = 0) = true := by
      intro α hα
      simp only [verifyAt, Bool.and_eq_true, decide_eq_true_eq] at hα
      rw [decide_eq_true_eq, heval, hα.2]
      grind
    calc ((FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf)).length
        ≤ ((FiniteDomain.elems (R := R)).filter (fun x => decide (evalP D x = 0))).length :=
          length_filter_le_of_imp _ _ _ himp
      _ ≤ vs.length := roots_count_le D vs.length hlen hnz _ FiniteDomain.elems_nodup
  · have hnil : (FiniteDomain.elems (R := R)).filter (verifyAt T tsize vs prf) = [] := by
      apply List.filter_eq_nil_iff.mpr
      intro α _
      simp [verifyAt, hsum]
    rw [hnil]; exact Nat.zero_le _

/-- The same with `k` independent uniform challenges: at most `vs.length ^ k` of the `|R| ^ k`
challenge tuples are accepted. -/
theorem verifyRep_count_le_of_not_perm (T : Nat → R) (tsize : Nat) (vs : List R)
    (prf : LookupProof) (hsize : vs.length + 1 ≤ (FiniteDomain.elems (R := R)).length)
    (hperm : ¬ (expand T prf).Perm vs) (k : Nat) :
    ((tuples (FiniteDomain.elems (R := R)) k).filter (verifyRep T tsize vs prf)).length ≤
      vs.length ^ k := by
  have h := count_tuples_all (FiniteDomain.elems (R := R)) (verifyAt T tsize vs prf) k
  have hrep : verifyRep T tsize vs prf = fun t => t.all (verifyAt T tsize vs prf) := rfl
  rw [hrep, h]
  exact Nat.pow_le_pow_left (verifyAt_count_le_of_not_perm T tsize vs prf hsize hperm) k

end MultisetSoundness

section Canonical

/-! A proof is canonical when its rows are strictly increasing (the executable's framing checks
this) and no multiplicity is 0 (`multsPos`). `canonical_unique`: a canonical proof with indices in
range is determined by the multiset of table values it names, for a table that is injective on
its rows. -/

/-- The total multiplicity a proof gives row `j`. -/
def rowMult (j : Nat) (prf : LookupProof) : Nat :=
  (prf.map (fun e => if e.1 = j then e.2 else 0)).sum

theorem rowMult_cons (j : Nat) (e : Nat × Nat) (prf : LookupProof) :
    rowMult j (e :: prf) = (if e.1 = j then e.2 else 0) + rowMult j prf := by
  simp only [rowMult, List.map_cons, List.sum_cons]

theorem rowMult_eq_zero (j : Nat) :
    ∀ prf : LookupProof, (∀ e ∈ prf, e.1 ≠ j) → rowMult j prf = 0
  | [], _ => rfl
  | e :: prf, h => by
    rw [rowMult_cons, ite_eq_right (h e List.mem_cons_self),
      rowMult_eq_zero j prf (fun e' he' => h e' (List.mem_cons_of_mem _ he'))]

/-- Uniqueness on row indices: two proofs with strictly increasing rows and no multiplicity 0
that give every row the same total multiplicity are the same list. -/
theorem eq_of_rowMult_eq : ∀ (p q : LookupProof),
    p.Pairwise (fun a b => a.1 < b.1) → q.Pairwise (fun a b => a.1 < b.1) →
    (∀ e ∈ p, 1 ≤ e.2) → (∀ e ∈ q, 1 ≤ e.2) → (∀ j, rowMult j p = rowMult j q) → p = q
  | [], [], _, _, _, _, _ => rfl
  | [], b :: q, _, _, _, hq1, h => by
    have h1 := h b.1
    have hb := hq1 b List.mem_cons_self
    rw [rowMult_cons, ite_eq_left rfl] at h1
    simp only [rowMult, List.map_nil, List.sum_nil] at h1
    omega
  | a :: p, [], _, _, hp1, _, h => by
    have h1 := h a.1
    have ha := hp1 a List.mem_cons_self
    rw [rowMult_cons, ite_eq_left rfl] at h1
    simp only [rowMult, List.map_nil, List.sum_nil] at h1
    omega
  | a :: p, b :: q, hpo, hqo, hp1, hq1, h => by
    rw [List.pairwise_cons] at hpo hqo
    have ha := hp1 a List.mem_cons_self
    have hb := hq1 b List.mem_cons_self
    -- every row after the head is above it, so rows up to the head get nothing from the tail
    have hpz : ∀ j, j ≤ a.1 → rowMult j p = 0 := fun j hj =>
      rowMult_eq_zero j p (fun e he => by have := hpo.1 e he; omega)
    have hqz : ∀ j, j ≤ b.1 → rowMult j q = 0 := fun j hj =>
      rowMult_eq_zero j q (fun e he => by have := hqo.1 e he; omega)
    have hrow : a.1 = b.1 := by
      rcases Nat.lt_trichotomy a.1 b.1 with hlt | heq | hgt
      · have h1 := h a.1
        rw [rowMult_cons, rowMult_cons, ite_eq_left rfl, ite_eq_right (by omega), hpz a.1 (Nat.le_refl _),
          hqz a.1 (by omega)] at h1
        omega
      · exact heq
      · have h1 := h b.1
        rw [rowMult_cons, rowMult_cons, ite_eq_left rfl, ite_eq_right (by omega), hpz b.1 (by omega),
          hqz b.1 (Nat.le_refl _)] at h1
        omega
    have hmult : a.2 = b.2 := by
      have h1 := h a.1
      rw [rowMult_cons, rowMult_cons, ite_eq_left rfl, ite_eq_left hrow.symm, hpz a.1 (Nat.le_refl _),
        hqz a.1 (by omega)] at h1
      omega
    have hab : a = b := Prod.ext hrow hmult
    subst hab
    have htail : ∀ j, rowMult j p = rowMult j q := by
      intro j
      have h1 := h j
      rw [rowMult_cons, rowMult_cons] at h1
      omega
    rw [eq_of_rowMult_eq p q hpo.2 hqo.2 (fun e he => hp1 e (List.mem_cons_of_mem _ he))
      (fun e he => hq1 e (List.mem_cons_of_mem _ he)) htail]

variable {R : Type} [BEq R] [LawfulBEq R]

/-- For a table injective on its rows, the number of times the value of row `j` occurs in the
expansion of a proof with indices in range is the total multiplicity of row `j`. -/
theorem count_expand (T : Nat → R) (tsize : Nat)
    (hinj : ∀ i j, i < tsize → j < tsize → T i = T j → i = j) (j : Nat) (hj : j < tsize) :
    ∀ prf : LookupProof, indicesOK tsize prf = true → (expand T prf).count (T j) = rowMult j prf
  | [], _ => rfl
  | e :: prf, hidx => by
    have he : e.1 < tsize := by
      have := List.all_eq_true.mp hidx e List.mem_cons_self
      simpa using this
    have hrest : indicesOK tsize prf = true :=
      List.all_eq_true.mpr (fun e' he' => List.all_eq_true.mp hidx e' (List.mem_cons_of_mem _ he'))
    have ih := count_expand T tsize hinj j hj prf hrest
    have hexp : expand T (e :: prf) = List.replicate e.2 (T e.1) ++ expand T prf := rfl
    rw [hexp, List.count_append, List.count_replicate, ih, rowMult_cons]
    by_cases hej : e.1 = j
    · subst hej; simp
    · have hT : T e.1 ≠ T j := fun hT => hej (hinj _ _ he hj hT)
      simp [hej, hT]

/-- **Uniqueness of the canonical proof.** For a table injective on its rows, two proofs with
indices in range, strictly increasing rows and no multiplicity 0 whose expansions agree as
multisets (the same count of every value) are equal. -/
theorem canonical_unique (T : Nat → R) (tsize : Nat)
    (hinj : ∀ i j, i < tsize → j < tsize → T i = T j → i = j) (p q : LookupProof)
    (hpi : indicesOK tsize p = true) (hqi : indicesOK tsize q = true)
    (hpo : p.Pairwise (fun a b => a.1 < b.1)) (hqo : q.Pairwise (fun a b => a.1 < b.1))
    (hpm : multsPos p = true) (hqm : multsPos q = true)
    (hc : ∀ t, (expand T p).count t = (expand T q).count t) : p = q := by
  have hp1 : ∀ e ∈ p, 1 ≤ e.2 := fun e he => by simpa using List.all_eq_true.mp hpm e he
  have hq1 : ∀ e ∈ q, 1 ≤ e.2 := fun e he => by simpa using List.all_eq_true.mp hqm e he
  apply eq_of_rowMult_eq p q hpo hqo hp1 hq1
  intro j
  by_cases hj : j < tsize
  · rw [← count_expand T tsize hinj j hj p hpi, ← count_expand T tsize hinj j hj q hqi]
    exact hc (T j)
  · have hpz : rowMult j p = 0 := rowMult_eq_zero j p (fun e he => by
      have := List.all_eq_true.mp hpi e he
      simp only [decide_eq_true_eq] at this
      omega)
    have hqz : rowMult j q = 0 := rowMult_eq_zero j q (fun e he => by
      have := List.all_eq_true.mp hqi e he
      simp only [decide_eq_true_eq] at this
      omega)
    rw [hpz, hqz]

/-- The same, with the expansions given as permutations of each other. -/
theorem canonical_unique_perm (T : Nat → R) (tsize : Nat)
    (hinj : ∀ i j, i < tsize → j < tsize → T i = T j → i = j) (p q : LookupProof)
    (hpi : indicesOK tsize p = true) (hqi : indicesOK tsize q = true)
    (hpo : p.Pairwise (fun a b => a.1 < b.1)) (hqo : q.Pairwise (fun a b => a.1 < b.1))
    (hpm : multsPos p = true) (hqm : multsPos q = true)
    (hperm : (expand T p).Perm (expand T q)) : p = q :=
  canonical_unique T tsize hinj p q hpi hqi hpo hqo hpm hqm hperm.count_eq

end Canonical

end ZkResearch
