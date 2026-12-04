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
-/
import ZkResearch.Poly

namespace ZkResearch

/-- A lookup proof: pairs (table row index, multiplicity). -/
abbrev LookupProof := List (Nat × Nat)

/-- Sum of the multiplicities. -/
def multSum (prf : LookupProof) : Nat := (prf.map Prod.snd).sum

/-- Every row index is below the table size. -/
def indicesOK (tsize : Nat) (prf : LookupProof) : Bool := prf.all (fun e => decide (e.1 < tsize))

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

end ZkResearch
