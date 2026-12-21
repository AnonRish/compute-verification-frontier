/-!
# FlashProve 2 (0.20.0): three gaps it names, as checkable statements (Phase 9)

Core Lean models of three gaps that FlashProve 0.20.0 (`cb71ef0`) states in its own documents.
`packages/zk-research/FLASHPROVE_V2_GAP_MAP.md` cites the file and line of each, and
`packages/zk-research/fp2_audit/` has the CPU reproducers.

* `Label`: a verifier program whose label comes from the text in Lean is tied to the file that
  `verifier/` runs by a list in the build, and the proof hashes no digest of that file
  (`spec/MACHINE.md` section 13; `spec/LIMITS.md` line 18). Under that design the verdict on a
  proof is the same for every pair of file and list that name each other. If the transcript also
  hashes the file's digest, a swap of file that keeps every challenge is a hash collision.
* `Counter`: the count of a copy's answers is kept on a disk that an image can restore
  (`spec/LIMITS.md` line 57). With a counter that only moves up and lies outside the image (a TPM
  NV counter), the answers stay within the budget along every trace, restores and lost writes
  included. Without it, one restore takes the answers past the budget.
* `Advice`: bf16's test of advice reads the 29 coefficients of S without a sign in `verifier/`
  and with a sign in klv (`lean/GAPS.md` line 41; `spec/MACHINE.md` line 328). Under the range
  test `2 c < p` both readings are equal, so both verdicts are. Without it, for every modulus q
  that does not divide p, one coefficient list separates the two verdicts. Modulo p the readings never differ, so only
  the check modulo q can tell them apart.

These are models: no theorem here ties FlashProve's Rust, Python or Lean code to them.
-/

namespace ZkResearch.FP2

/-! ## Label binding -/
namespace Label

/-- The verdict of the listed design: the build's list names the file's digest under the label,
and the proof passes under a transcript seed that hashes the label but not the file. -/
def acceptListed (list : Nat → Option Nat) (H : List UInt8 → Nat) (V : Nat → List UInt8 → Bool)
    (seed : Nat → Nat) (label : Nat) (file proof : List UInt8) : Bool :=
  (list label == some (H file)) && V (seed label) proof

/-- The verdict when the transcript seed also hashes the file's digest. -/
def acceptHashed (H : List UInt8 → Nat) (V : Nat → List UInt8 → Bool) (seed : Nat → Nat → Nat)
    (label : Nat) (file proof : List UInt8) : Bool :=
  V (seed label (H file)) proof

/-- **The listed design.** Whoever writes the list decides which file a proof stands for: for every
proof, the verdict on one file under a list that names it equals the verdict on any other file
under a list that names that one. Nothing in the proof tells the two files apart. -/
theorem listed_verdict_ignores_file (list list' : Nat → Option Nat) (H : List UInt8 → Nat)
    (V : Nat → List UInt8 → Bool) (seed : Nat → Nat) (label : Nat) (f f' proof : List UInt8)
    (h : list label = some (H f)) (h' : list' label = some (H f')) :
    acceptListed list H V seed label f proof = acceptListed list' H V seed label f' proof := by
  simp [acceptListed, h, h']

/-- Under the listed design, an accepted proof is accepted for another file too, once the list
names that file. -/
theorem listed_swap_accepted (list : Nat → Option Nat) (H : List UInt8 → Nat)
    (V : Nat → List UInt8 → Bool) (seed : Nat → Nat) (label : Nat) (f f' proof : List UInt8)
    (h : list label = some (H f)) (hacc : acceptListed list H V seed label f proof = true) :
    acceptListed (fun l => if l = label then some (H f') else list l) H V seed label f' proof = true := by
  simp [acceptListed, h] at hacc
  simp [acceptListed, hacc]

/-- **The hashed design.** If the seed is injective in the digest, two files that give one seed
have one digest: a swap of file that keeps every challenge is a collision of `H`. -/
theorem hashed_swap_is_collision (H : List UInt8 → Nat) (seed : Nat → Nat → Nat)
    (hinj : ∀ l d d', seed l d = seed l d' → d = d') (label : Nat) (f f' : List UInt8)
    (hne : f ≠ f') (hseed : seed label (H f) = seed label (H f')) : f ≠ f' ∧ H f = H f' :=
  ⟨hne, hinj label _ _ hseed⟩

end Label

/-! ## A copy's count of answers, with and without a counter outside the disk image -/
namespace Counter

/-- `disk`: the count on the disk, which an image restores. `nv`: a counter outside the image,
which only moves up. `revealed`: the answers published, which nobody can take back. -/
structure St where
  disk : Nat
  nv : Nat
  revealed : Nat
deriving DecidableEq, Repr

inductive Step where
  /-- reveal one answer (a commit proof's or link's try, a table record) -/
  | spend
  /-- an image of the disk puts back any count -/
  | restore (k : Nat)
  /-- the counter moved and the disk's write was lost -/
  | crash
deriving DecidableEq, Repr

/-- Without a counter outside the image: spend while the disk's count is under the budget. -/
def stepDisk (B : Nat) : St → Step → St
  | s, .spend => if s.disk < B then { s with disk := s.disk + 1, revealed := s.revealed + 1 } else s
  | s, .restore k => { s with disk := k }
  | s, .crash => s

/-- With a monotone counter outside the image: spend only while the disk's count equals the
counter and the counter is under the budget. The counter moves first. -/
def stepNV (B : Nat) : St → Step → St
  | s, .spend =>
    if s.disk = s.nv ∧ s.nv < B then { disk := s.disk + 1, nv := s.nv + 1, revealed := s.revealed + 1 }
    else s
  | s, .restore k => { s with disk := k }
  | s, .crash => if s.nv < B then { s with nv := s.nv + 1 } else s

def run (f : St → Step → St) : St → List Step → St
  | s, [] => s
  | s, x :: xs => run f (f s x) xs

def start : St := ⟨0, 0, 0⟩

theorem stepNV_inv (B : Nat) (s : St) (x : Step) (h1 : s.revealed ≤ s.nv) (h2 : s.nv ≤ B) :
    (stepNV B s x).revealed ≤ (stepNV B s x).nv ∧ (stepNV B s x).nv ≤ B ∧ s.nv ≤ (stepNV B s x).nv := by
  cases x with
  | spend =>
    simp only [stepNV]
    split
    · rename_i h; simp only; omega
    · omega
  | restore k => simp only [stepNV]; omega
  | crash =>
    simp only [stepNV]
    split
    · rename_i h; simp only; omega
    · omega

theorem runNV_inv (B : Nat) : ∀ (xs : List Step) (s : St), s.revealed ≤ s.nv → s.nv ≤ B →
    (run (stepNV B) s xs).revealed ≤ (run (stepNV B) s xs).nv ∧ (run (stepNV B) s xs).nv ≤ B ∧
    s.nv ≤ (run (stepNV B) s xs).nv
  | [], s, h1, h2 => ⟨h1, h2, Nat.le_refl _⟩
  | x :: xs, s, h1, h2 => by
    have ⟨a, b, c⟩ := stepNV_inv B s x h1 h2
    have ⟨a', b', c'⟩ := runNV_inv B xs (stepNV B s x) a b
    exact ⟨a', b', Nat.le_trans c c'⟩

/-- **With the counter:** along every trace from a fresh copy (spends, restores of any count, lost
writes, in any order) at most `B` answers are revealed. -/
theorem nv_budget (B : Nat) (xs : List Step) : (run (stepNV B) start xs).revealed ≤ B := by
  have ⟨a, b, _⟩ := runNV_inv B xs start (Nat.le_refl 0) (Nat.zero_le B)
  exact Nat.le_trans a b

/-- With the counter, a disk whose count differs from the counter (a restored image, or a lost
write) reveals nothing. -/
theorem nv_refuses_mismatch (B : Nat) (s : St) (h : s.disk ≠ s.nv) : stepNV B s .spend = s := by
  simp [stepNV, h]

/-- Without restores the disk's count alone also keeps the budget. -/
theorem disk_budget_without_restore (B : Nat) : ∀ (xs : List Step) (s : St),
    (∀ x ∈ xs, x = .spend) → s.revealed ≤ s.disk → s.disk ≤ B →
    (run (stepDisk B) s xs).revealed ≤ (run (stepDisk B) s xs).disk ∧ (run (stepDisk B) s xs).disk ≤ B
  | [], _, _, h1, h2 => ⟨h1, h2⟩
  | x :: xs, s, hx, h1, h2 => by
    have hs : x = .spend := hx x (List.mem_cons_self ..)
    subst hs
    have hxs : ∀ y ∈ xs, y = .spend := fun y hy => hx y (List.mem_cons_of_mem _ hy)
    simp only [run, stepDisk]
    split
    · exact disk_budget_without_restore B xs _ hxs (by simp only; omega) (by simp only; omega)
    · exact disk_budget_without_restore B xs s hxs h1 h2

theorem disk_spends (B : Nat) : ∀ (n : Nat) (s : St), s.disk + n ≤ B →
    (run (stepDisk B) s (List.replicate n .spend)).revealed = s.revealed + n ∧
    (run (stepDisk B) s (List.replicate n .spend)).disk = s.disk + n
  | 0, s, _ => by simp [run]
  | n + 1, s, h => by
    have hlt : s.disk < B := by omega
    rw [List.replicate_succ]
    have ih := disk_spends B n { s with disk := s.disk + 1, revealed := s.revealed + 1 } (by simp only; omega)
    simp only [run, stepDisk, hlt, ite_true] at ih ⊢
    omega

/-- **Without the counter:** spend the budget, restore the disk's image of the fresh copy, and
spend once more. `B + 1` answers are revealed. -/
theorem disk_rollback_exceeds (B : Nat) (hB : 0 < B) :
    (run (stepDisk B) start (List.replicate B .spend ++ [.restore 0, .spend])).revealed = B + 1 := by
  have hrun : ∀ (s : St) (xs ys : List Step), run (stepDisk B) s (xs ++ ys) = run (stepDisk B) (run (stepDisk B) s xs) ys := by
    intro s xs ys
    induction xs generalizing s with
    | nil => rfl
    | cons x xs ih => exact ih _
  rw [hrun]
  have ⟨hr, hd⟩ := disk_spends B B start (by simp [start])
  generalize run (stepDisk B) start (List.replicate B .spend) = s at hr hd
  simp only [run, stepDisk, start] at hr hd ⊢
  simp only [hB, ite_true]
  omega

/-- The same trace under the counter reveals `B` answers and no more. -/
theorem nv_same_trace (B : Nat) :
    (run (stepNV B) start (List.replicate B .spend ++ [.restore 0, .spend])).revealed ≤ B :=
  nv_budget B _

/-- FlashProve's numbers (`spec/LIMITS.md` line 57): a copy takes 7 tries of a commit proof or
link. A restore past them reveals an eighth. -/
example : (run (stepDisk 7) start (List.replicate 7 .spend ++ [.restore 0, .spend])).revealed = 8 := by
  decide

example : (run (stepNV 7) start (List.replicate 7 .spend ++ [.restore 0, .spend])).revealed = 7 := by
  decide

end Counter

/-! ## bf16's test of advice: a signed against an unsigned reading -/
namespace Advice

/-- klv's reading of a number in `[0, p)`: signed, in `(-p/2, p/2)`. -/
def signed (p c : Nat) : Int := if 2 * c < p then (c : Int) else (c : Int) - p

/-- `verifier/`'s reading: the number as it is. -/
def unsigned (c : Nat) : Int := c

/-- S's value at `b` (FlashProve: `2^16`) for coefficients read by `r`, the lowest first. -/
def evalAt (r : Nat → Int) (b : Int) : List Nat → Int
  | [] => 0
  | c :: cs => r c + b * evalAt r b cs

/-- The test modulo q: `S(2^16)` equals the claimed sum. -/
def checkQ (r : Nat → Int) (b q target : Int) (cs : List Nat) : Bool := evalAt r b cs % q == target % q

theorem signed_eq_of_small (p c : Nat) (h : 2 * c < p) : signed p c = unsigned c := by
  simp [signed, unsigned, h]

theorem evalAt_agree (p : Nat) (b : Int) : ∀ cs : List Nat, (∀ c ∈ cs, 2 * c < p) →
    evalAt (signed p) b cs = evalAt unsigned b cs
  | [], _ => rfl
  | c :: cs, h => by
    simp only [evalAt]
    rw [signed_eq_of_small p c (h c (List.mem_cons_self ..)),
      evalAt_agree p b cs (fun x hx => h x (List.mem_cons_of_mem _ hx))]

/-- **The range test closes the difference.** If every coefficient passes `2 c < p`, both
readings give the same verdict modulo q, for every b, q and claim. -/
theorem checkQ_agree (p : Nat) (b q target : Int) (cs : List Nat) (h : ∀ c ∈ cs, 2 * c < p) :
    checkQ (signed p) b q target cs = checkQ unsigned b q target cs := by
  simp only [checkQ, evalAt_agree p b cs h]

theorem signed_emod (p c : Nat) : signed p c % (p : Int) = unsigned c % (p : Int) := by
  unfold signed unsigned
  split
  · rfl
  · rw [Int.sub_emod, Int.emod_self, Int.sub_zero, Int.emod_emod]

/-- Modulo p the two readings never differ: the check of `S(Y)` modulo p cannot tell them apart. -/
theorem evalAt_emod (p : Nat) (b : Int) : ∀ cs : List Nat,
    evalAt (signed p) b cs % (p : Int) = evalAt unsigned b cs % (p : Int)
  | [] => rfl
  | c :: cs => by
    simp only [evalAt]
    rw [Int.add_emod, signed_emod, Int.mul_emod, evalAt_emod p b cs, ← Int.mul_emod, ← Int.add_emod]

/-- FlashProve's field prime (`spec/MACHINE.md` line 6). -/
def pFP : Nat := 2 ^ 128 - 9 * 2 ^ 32 + 1

/-- **Without the range test the verdicts part.** For every modulus `q` that does not divide `p`
(FlashProve's q is a prime it draws above 2^125, `spec/MACHINE.md` line 293, so below p and not
p), the coefficient list `[p - 1]` with the claim `p - 1` passes the unsigned test modulo q and
fails the signed one. -/
theorem verdicts_differ (p : Nat) (q : Int) (hp : 2 ≤ p) (hpq : (p : Int) % q ≠ 0) (b : Int) :
    checkQ unsigned b q ((p - 1 : Nat) : Int) [p - 1] = true ∧
    checkQ (signed p) b q ((p - 1 : Nat) : Int) [p - 1] = false := by
  have hs : signed p (p - 1) = ((p - 1 : Nat) : Int) - p := by
    have hn : ¬ 2 * (p - 1) < p := by omega
    simp only [signed, hn, ite_false]
  refine ⟨by simp [checkQ, evalAt, unsigned], ?_⟩
  simp only [checkQ, evalAt, hs, Int.mul_zero, Int.add_zero]
  rw [beq_eq_false_iff_ne]
  intro h
  apply hpq
  rw [Int.emod_eq_emod_iff_emod_sub_eq_zero] at h
  have he : (((p - 1 : Nat) : Int) - p) - ((p - 1 : Nat) : Int) = -(p : Int) := by omega
  rw [he] at h
  exact Int.emod_eq_zero_of_dvd (Int.dvd_neg.mp (Int.dvd_of_emod_eq_zero h))

/-- At FlashProve's p, one instance with a modulus in its range of q. -/
example : checkQ unsigned (2 ^ 16) (2 ^ 125 + 27) ((pFP - 1 : Nat) : Int) [pFP - 1] = true ∧
    checkQ (signed pFP) (2 ^ 16) (2 ^ 125 + 27) ((pFP - 1 : Nat) : Int) [pFP - 1] = false := by
  decide

end Advice

end ZkResearch.FP2
