/-!
# Putting checks together

Every check in this repository rests on something it cannot prove (`ASSUMPTIONS.md`). AI 2040 Plan A asks for a proof that a
*combination* of checks is sound (row GI-OP.4 of `packages/pilot/docs/PLAN_A_COVERAGE.md`). This file proves what can be said
without assuming that checks fail independently.

A check is two lists: the violations it catches and the assumptions it rests on. That a check is sound while its own
assumptions hold is a hypothesis here (`SoundIn`). It is not proved for any check of this repository. It leaves a check no
chance to miss: one that draws at random has to list "the draw is not an unlucky one" as an assumption.

* `hidden_iff`: a set of broken assumptions can hide a violation from every check exactly when it breaks an assumption of each
  check that catches the violation. "Can" means that no other tie between assumptions and violations is known.
* `hidden_iff_linked`: the same where breaking an assumption is itself a violation that other checks look for. Then the set has
  to hide those violations too. Without such ties `hidden_iff` can call a set enough that is not, and never the other way round.
* `single_iff`: by the rule of `hidden_iff`, one broken assumption, alone, is enough exactly when every check that catches the
  violation rests on it. So if the one assumption that ten checks share breaks, all ten are blind together: against that
  failure they are worth one check. Against others they can be worth more. And where the failure of one assumption brings that
  of another, count them as broken together: the one is then enough although only the two together appear in every check.
* `undetected_le_hits`, `undetected_le`: for any chances, however correlated, a violation goes undetected at most as often as an
  assumption of every check that catches it is broken, and so at most as often as some assumption of any one of them is.
* `singles`, `hides`: the same as programs, proved equal to the statements, for the table in `docs/`.

Core Lean only, no Mathlib.
-/
namespace ZkResearch.Compose

/-- A check: what it catches, and what it rests on. -/
structure Check (V A : Type) where
  catches : List V
  rests : List A

/-- One way things can be: which assumptions are broken, which violations happen, and which checks accept. -/
structure World (V A : Type) where
  broken : A → Prop
  occurs : V → Prop
  accepts : Check V A → Prop

variable {V A : Type}

/-- While all its assumptions hold, a check that accepts has none of its violations before it. -/
def SoundIn (w : World V A) (c : Check V A) : Prop :=
  (∀ a, a ∈ c.rests → ¬ w.broken a) → w.accepts c → ∀ v, v ∈ c.catches → ¬ w.occurs v

/-- The violation happens and every check accepts. -/
def Undetected (cs : List (Check V A)) (w : World V A) (v : V) : Prop :=
  w.occurs v ∧ ∀ c, c ∈ cs → w.accepts c

/-- The broken assumptions include one of each check that catches `v`. -/
def Hits (cs : List (Check V A)) (broken : A → Prop) (v : V) : Prop :=
  ∀ c, c ∈ cs → v ∈ c.catches → ∃ a, a ∈ c.rests ∧ broken a

theorem hits_of_undetected {cs : List (Check V A)} {w : World V A} {v : V}
    (sound : ∀ c, c ∈ cs → SoundIn w c) (h : Undetected cs w v) : Hits cs w.broken v := by
  intro c hc hv
  apply Classical.byContradiction
  intro none
  exact sound c hc (fun a ha hb => none ⟨a, ha, hb⟩) (h.2 c hc) v hv h.1

theorem undetected_of_hits {cs : List (Check V A)} {broken : A → Prop} {v : V} (h : Hits cs broken v) :
    ∃ w : World V A, w.broken = broken ∧ (∀ c, c ∈ cs → SoundIn w c) ∧ Undetected cs w v := by
  refine ⟨⟨broken, fun u => u = v, fun _ => True⟩, rfl, ?_, rfl, fun _ _ => trivial⟩
  intro c hc hold _ u hu he
  have he' : u = v := he
  subst he'
  obtain ⟨a, ha, hb⟩ := h c hc hu
  exact hold a ha hb

/-- **The combination is exactly as strong as the assumptions it does not share.** Any world counts here. -/
theorem hidden_iff {cs : List (Check V A)} {broken : A → Prop} {v : V} :
    (∃ w : World V A, w.broken = broken ∧ (∀ c, c ∈ cs → SoundIn w c) ∧ Undetected cs w v) ↔ Hits cs broken v := by
  constructor
  · rintro ⟨w, rfl, sound, h⟩
    exact hits_of_undetected sound h
  · exact undetected_of_hits

/-- The same when some worlds are ruled out: `link a u` says that breaking `a` is, or brings about, the violation `u`. -/
theorem hidden_iff_linked {cs : List (Check V A)} {link : A → V → Prop} {broken : A → Prop} {v : V} :
    (∃ w : World V A, w.broken = broken ∧ (∀ a u, link a u → w.broken a → w.occurs u) ∧
      (∀ c, c ∈ cs → SoundIn w c) ∧ Undetected cs w v) ↔
    Hits cs broken v ∧ ∀ a u, link a u → broken a → Hits cs broken u := by
  constructor
  · rintro ⟨w, rfl, tie, sound, h⟩
    exact ⟨hits_of_undetected sound h, fun a u hl hb => hits_of_undetected sound ⟨tie a u hl hb, h.2⟩⟩
  · rintro ⟨hv, hu⟩
    refine ⟨⟨broken, fun u => u = v ∨ ∃ a, link a u ∧ broken a, fun _ => True⟩, rfl, fun a u hl hb => Or.inr ⟨a, hl, hb⟩,
      ?_, Or.inl rfl, fun _ _ => trivial⟩
    intro c hc hold _ u hcu occurs
    have hit : Hits cs broken u := by
      rcases occurs with rfl | ⟨a, hl, hb⟩
      · exact hv
      · exact hu a u hl hb
    obtain ⟨a, ha, hb⟩ := hit c hc hcu
    exact hold a ha hb

/-- One broken assumption hits every check that catches `v` exactly when all of them rest on it. -/
theorem single_iff {cs : List (Check V A)} {a : A} {v : V} :
    Hits cs (fun b => b = a) v ↔ ∀ c, c ∈ cs → v ∈ c.catches → a ∈ c.rests := by
  constructor
  · intro h c hc hv
    obtain ⟨b, hb, rfl⟩ := h c hc hv
    exact hb
  · intro h c hc hv
    exact ⟨a, h c hc hv, rfl⟩

/-- Adding a check never helps to hide anything. -/
theorem hits_of_cons {c : Check V A} {cs : List (Check V A)} {broken : A → Prop} {v : V}
    (h : Hits (c :: cs) broken v) : Hits cs broken v :=
  fun d hd hv => h d (List.mem_cons_of_mem c hd) hv

/-! ### Chances, without independence -/

section
open Classical

/-- The weight of the scenarios in which `p` is true. A scenario is a world with a whole-number weight. -/
noncomputable def weight (ps : List (Nat × World V A)) (p : World V A → Prop) : Nat :=
  ps.foldr (fun x s => (if p x.2 then x.1 else 0) + s) 0

theorem weight_mono {ps : List (Nat × World V A)} {p q : World V A → Prop} (h : ∀ x, x ∈ ps → p x.2 → q x.2) :
    weight ps p ≤ weight ps q := by
  induction ps with
  | nil => exact Nat.le_refl _
  | cons x ps ih =>
    refine Nat.add_le_add ?_ (ih fun y hy => h y (List.mem_cons_of_mem x hy))
    by_cases hp : p x.2
    · rw [ite_eq_left hp, ite_eq_left (h x (List.mem_cons_self ..) hp)]
      exact Nat.le_refl _
    · rw [ite_eq_right hp]
      exact Nat.zero_le _

/-- **However the failures are correlated**, a violation goes undetected at most as often as the broken assumptions include one
of every check that catches it. -/
theorem undetected_le_hits {cs : List (Check V A)} {v : V} (ps : List (Nat × World V A))
    (sound : ∀ x, x ∈ ps → ∀ c, c ∈ cs → SoundIn x.2 c) :
    weight ps (fun w => Undetected cs w v) ≤ weight ps (fun w => Hits cs w.broken v) :=
  weight_mono fun x hx h => hits_of_undetected (sound x hx) h

/-- So it goes undetected at most as often as some assumption of `c` is broken, for every check `c` that catches it. -/
theorem undetected_le {cs : List (Check V A)} {v : V} (ps : List (Nat × World V A))
    (sound : ∀ x, x ∈ ps → ∀ c, c ∈ cs → SoundIn x.2 c) {c : Check V A} (hc : c ∈ cs) (hv : v ∈ c.catches) :
    weight ps (fun w => Undetected cs w v) ≤ weight ps (fun w => ∃ a, a ∈ c.rests ∧ w.broken a) :=
  weight_mono fun x hx h => hits_of_undetected (sound x hx) h c hc hv

/-- The summed weights of the assumptions in a list being broken. -/
noncomputable def brokenWeight (ps : List (Nat × World V A)) (as : List A) : Nat :=
  as.foldr (fun a s => weight ps (fun w => w.broken a) + s) 0

theorem brokenWeight_cons (x : Nat × World V A) (ps : List (Nat × World V A)) (as : List A) :
    brokenWeight (x :: ps) as = brokenWeight [x] as + brokenWeight ps as := by
  induction as with
  | nil => rfl
  | cons a as ih =>
    simp only [brokenWeight, List.foldr_cons] at ih ⊢
    rw [ih]
    simp only [weight, List.foldr_cons, List.foldr_nil]
    omega

theorem le_brokenWeight_one {x : Nat × World V A} {as : List A} {a : A} (ha : a ∈ as) (hb : x.2.broken a) :
    x.1 ≤ brokenWeight [x] as := by
  induction as with
  | nil => cases ha
  | cons b as ih =>
    simp only [brokenWeight, List.foldr_cons] at ih ⊢
    rcases List.mem_cons.mp ha with rfl | h
    · simp only [weight, List.foldr_cons, List.foldr_nil, ite_eq_left hb]
      omega
    · exact Nat.le_trans (ih h) (Nat.le_add_left _ _)

/-- That some assumption of a list is broken weighs at most the sum over the list. The sum needs only the chance of each one
alone. It can be far too large when the same cause breaks several. -/
theorem some_le_brokenWeight (ps : List (Nat × World V A)) (as : List A) :
    weight ps (fun w => ∃ a, a ∈ as ∧ w.broken a) ≤ brokenWeight ps as := by
  induction ps with
  | nil => exact Nat.zero_le _
  | cons x ps ih =>
    rw [brokenWeight_cons]
    refine Nat.add_le_add ?_ ih
    by_cases h : ∃ a, a ∈ as ∧ x.2.broken a
    · rw [ite_eq_left h]
      obtain ⟨a, ha, hb⟩ := h
      exact le_brokenWeight_one ha hb
    · rw [ite_eq_right h]
      exact Nat.zero_le _

end

/-! ### The same as programs -/

variable [DecidableEq V] [DecidableEq A]

/-- Does breaking the assumptions in `broken` hide `v` from every check? -/
def hides (cs : List (Check V A)) (broken : List A) (v : V) : Bool :=
  cs.all fun c => !decide (v ∈ c.catches) || c.rests.any fun a => decide (a ∈ broken)

theorem hides_iff {cs : List (Check V A)} {broken : List A} {v : V} :
    hides cs broken v = true ↔ Hits cs (fun a => a ∈ broken) v := by
  simp only [hides, List.all_eq_true, Bool.or_eq_true, Bool.not_eq_true', decide_eq_false_iff_not, List.any_eq_true,
    decide_eq_true_eq]
  constructor
  · intro h c hc hv
    exact (h c hc).resolve_left (fun hn => hn hv)
  · intro h c hc
    by_cases hv : v ∈ c.catches
    · exact Or.inr (h c hc hv)
    · exact Or.inl hv

/-- The assumptions among `as` whose failure alone hides `v`. -/
def singles (cs : List (Check V A)) (as : List A) (v : V) : List A := as.filter fun a => hides cs [a] v

theorem mem_singles {cs : List (Check V A)} {as : List A} {a : A} {v : V} :
    a ∈ singles cs as v ↔ a ∈ as ∧ ∀ c, c ∈ cs → v ∈ c.catches → a ∈ c.rests := by
  rw [singles, List.mem_filter, hides_iff]
  have : (fun b => b ∈ [a]) = (fun b : A => b = a) := by
    funext b
    exact propext List.mem_singleton
  rw [this, single_iff]

/-! ### Two examples -/

/-- Two checks that share a trust root fall with it together: breaking assumption 0 hides violation 7 from both. -/
example : singles [⟨[7], [0, 1]⟩, ⟨[7], [0, 2]⟩] [0, 1, 2] 7 = [0] := by decide

/-- With separate roots no single failure hides it, but two do. -/
example : singles [⟨[7], [1]⟩, ⟨[7], [2]⟩] [1, 2] 7 = [] ∧ hides [⟨[7], [1]⟩, ⟨[7], [2]⟩] [1, 2] 7 = true := by decide

end ZkResearch.Compose
