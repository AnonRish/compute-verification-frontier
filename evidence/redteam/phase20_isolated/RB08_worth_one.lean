import Compose

/-!
Two sentences about `Compose.lean`, as systems of checks for which they are false. Checked against the unchanged file, with
its own definitions and theorems.

(1) Header: "Ten checks that share one assumption are worth one check." README of zk-research: "ten checks with one shared
    root are worth one". Above the first example: "Two checks that share a trust root are worth one".
(2) Header: "by the rule of `hidden_iff`, one broken assumption is enough exactly when every check that catches the violation
    rests on it". README: "one broken assumption is enough exactly when all of those checks rest on it". The header's caveat
    is about ties between assumptions and violations. It says nothing of one assumption whose failure brings another's.
-/

open ZkResearch.Compose

/-- Ten checks that catch violation 7 and share assumption 0. Check `i` also rests on an assumption of its own, `i + 1`. -/
def ten : List (Check Nat Nat) := (List.range 10).map fun i => ⟨[7], [0, i + 1]⟩

/-- The first of them alone. -/
def one : List (Check Nat Nat) := [⟨[7], [0, 1]⟩]

/-- They fit the sentence: all ten catch 7, share assumption 0, and breaking it hides 7 from all ten. -/
theorem ten_fit : ten.length = 10 ∧ (∀ c, c ∈ ten → 7 ∈ c.catches ∧ 0 ∈ c.rests) ∧ hides ten [0] 7 = true := by
  decide

/-- (1) is false: with assumption 1 broken, 7 can happen before one check, which is sound and accepts … -/
theorem one_can_be_fooled : ∃ w : World Nat Nat,
    w.broken = (fun a => a ∈ [1]) ∧ (∀ c, c ∈ one → SoundIn w c) ∧ Undetected one w 7 :=
  hidden_iff.mpr (hides_iff.mp (by decide))

/-- … and never before the ten, in any world with that assumption broken and no other. -/
theorem ten_cannot : ¬ ∃ w : World Nat Nat,
    w.broken = (fun a => a ∈ [1]) ∧ (∀ c, c ∈ ten → SoundIn w c) ∧ Undetected ten w 7 :=
  fun h => absurd (hides_iff.mpr (hidden_iff.mp h)) (by decide)

/-- The same for every one of the ten: its own assumption is enough against it alone, never against all ten. -/
theorem none_is_worth_the_ten : ∀ i, i ∈ List.range 10 →
    hides [⟨[7], [0, i + 1]⟩] [i + 1] 7 = true ∧ hides ten [i + 1] 7 = false := by
  decide

/-- Three spot checks that share a root; draw `i` is unlucky in half of the eight equally likely cases, and the root holds.
One check misses violation 7 in 4 of 8 cases, the three together in 1 of 8. -/
def draws : List (List Nat) := [[], [1], [2], [3], [1, 2], [1, 3], [2, 3], [1, 2, 3]]

theorem spot_checks : (draws.filter fun b => hides one b 7).length = 4 ∧
    (draws.filter fun b => hides (ten.take 3) b 7).length = 1 := by
  decide

/-- (2) Two checks with separate roots 1 and 2. -/
def two : List (Check Nat Nat) := [⟨[7], [1]⟩, ⟨[7], [2]⟩]

/-- The rule says that root 1 is not enough alone … -/
theorem rule_says_no : singles two [1, 2] 7 = [] := by decide

/-- … but where the failure of root 1 brings that of root 2, breaking root 1 is enough, and the violation goes unseen. -/
theorem but_it_is : (∀ broken : Nat → Prop, (broken 1 → broken 2) → broken 1 → Hits two broken 7) ∧
    ∃ w : World Nat Nat, (w.broken 1 → w.broken 2) ∧ w.broken 1 ∧ (∀ c, c ∈ two → SoundIn w c) ∧ Undetected two w 7 := by
  have key : ∀ broken : Nat → Prop, (broken 1 → broken 2) → broken 1 → Hits two broken 7 := by
    intro broken tie h1 c hc _
    simp only [two, List.mem_cons, List.not_mem_nil, or_false] at hc
    rcases hc with rfl | rfl
    · exact ⟨1, by simp, h1⟩
    · exact ⟨2, by simp, tie h1⟩
  refine ⟨key, ?_⟩
  obtain ⟨w, hb, sound, unseen⟩ := undetected_of_hits (key (fun a => a = 1 ∨ a = 2) (fun _ => Or.inr rfl) (Or.inl rfl))
  exact ⟨w, by rw [hb]; exact fun _ => Or.inr rfl, by rw [hb]; exact Or.inl rfl, sound, unseen⟩

#print axioms one_can_be_fooled
#print axioms ten_cannot
#print axioms none_is_worth_the_ten
#print axioms spot_checks
#print axioms rule_says_no
#print axioms but_it_is
