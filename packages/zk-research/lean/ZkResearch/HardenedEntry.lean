import ZkResearch.ScaleFile

/-!
# A hardened entry predicate for FlashProve's `verify`

FlashProve's theorem says less than a bare accept suggests, and its `lean/THEOREM.md` ("Look first
at four things") names what a caller must check besides `verify`:

1. *exact match*: the parameter file's three policy lines `C`, `theta`, `cap` read 256, 256, 0;
   `verify` does not test them;
2. *the public files are fixed first*: the parameter, layout and scale files are those pinned before
   the hash function is sampled; no theorem ties a commitment to one set of public files;
3. *the model*: a scale file in scope can switch off any of the model's blocks;
4. *the output*: any prefix counts as correct, the empty one too.

`hardenedAccept` is `verify`'s verdict and four checks, one for each: `exactMatch`, `pinnedSetup`,
`allBlocksActive` (`ZkResearch/ScaleFile.lean`) and `nonEmptyOutput`. Proved here: an accept implies
each check, and every scale-file layer of an accept has a live witness for each block
(`hardened_blocks_live`); each check rejects its own counterexample (`hardened_rejects_*`); none is
implied by the others (`each_check_needed`). Not proved here: FlashProve's own soundness, which this
package does not import; the verdict is a parameter. The scale words are given as decoded by the
caller (`harness/scale_activity.py` decodes `KL.bin`); no Lean function ties them to the pinned file's
bytes.
-/

namespace ZkResearch.Hardened

open ZkResearch.Scale

/-- The parameter file's three policy lines. -/
structure Policy where
  C : Nat
  theta : Nat
  cap : Nat
deriving Repr, DecidableEq

/-- Exact match: `C`, `theta`, `cap` read 256, 256, 0 (FlashProve `lean/THEOREM.md`). -/
def exactMatch (p : Policy) : Bool := p.C == 256 && p.theta == 256 && p.cap == 0

/-- The output has at least one token. -/
def nonEmptyOutput (out : List Nat) : Bool := !out.isEmpty

/-- The public files' digests are the pinned ones. -/
def pinnedSetup (digests pinned : List (List UInt8)) : Bool := digests == pinned

/-- **The hardened entry predicate.** -/
def hardenedAccept (verdict : Bool) (p : Policy) (out : List Nat) (Ts Sig : Int → Int) (d : Dims)
    (ws : List Words) (digests pinned : List (List UInt8)) : Bool :=
  verdict && exactMatch p && nonEmptyOutput out && allBlocksActive Ts Sig d ws &&
    pinnedSetup digests pinned

theorem exactMatch_iff (p : Policy) : exactMatch p = true ↔ p.C = 256 ∧ p.theta = 256 ∧ p.cap = 0 := by
  simp [exactMatch, and_assoc]

theorem hardenedAccept_iff (verdict : Bool) (p : Policy) (out : List Nat) (Ts Sig : Int → Int)
    (d : Dims) (ws : List Words) (digests pinned : List (List UInt8)) :
    hardenedAccept verdict p out Ts Sig d ws digests pinned = true ↔
      verdict = true ∧ (p.C = 256 ∧ p.theta = 256 ∧ p.cap = 0) ∧ out ≠ [] ∧
        (∀ w ∈ ws, layerActive Ts Sig d w = true) ∧ digests = pinned := by
  simp [hardenedAccept, exactMatch_iff, nonEmptyOutput, allBlocksActive, pinnedSetup,
    and_assoc]

/-- An accept has a live witness for every block of every layer of its scale file. -/
theorem hardened_blocks_live {verdict : Bool} {p : Policy} {out : List Nat} {Ts Sig : Int → Int}
    {d : Dims} {ws : List Words} {digests pinned : List (List UInt8)}
    (h : hardenedAccept verdict p out Ts Sig d ws digests pinned = true) (w : Words) (hw : w ∈ ws) :
    attnActive d w = true ∧ ffActive d w (Ts (ffKey w)) = true ∧
      (w.moe = true → rtActive d w (Sig 0) (Ts (rtKey w (Sig 0))) = true ∧
        rowOK w.M2 w.eps2 = true) :=
  layerActive_witness Ts Sig d w (((hardenedAccept_iff ..).mp h).2.2.2.1 w hw)

theorem hardened_rejects_empty (verdict : Bool) (p : Policy) (Ts Sig : Int → Int) (d : Dims)
    (ws : List Words) (digests pinned : List (List UInt8)) :
    hardenedAccept verdict p [] Ts Sig d ws digests pinned = false := by
  simp [hardenedAccept, nonEmptyOutput]

theorem hardened_rejects_policy (verdict : Bool) (p : Policy) (hp : exactMatch p = false)
    (out : List Nat) (Ts Sig : Int → Int) (d : Dims) (ws : List Words)
    (digests pinned : List (List UInt8)) :
    hardenedAccept verdict p out Ts Sig d ws digests pinned = false := by
  simp [hardenedAccept, hp]

theorem hardened_rejects_unpinned (verdict : Bool) (p : Policy) (out : List Nat)
    (Ts Sig : Int → Int) (d : Dims) (ws : List Words) (digests pinned : List (List UInt8))
    (hd : digests ≠ pinned) : hardenedAccept verdict p out Ts Sig d ws digests pinned = false := by
  simp [hardenedAccept, pinnedSetup, hd]

/-- A scale file with one `wIdle` layer is rejected, at any sizes and tables. -/
theorem hardened_rejects_idle (verdict : Bool) (p : Policy) (out : List Nat) (Ts Sig : Int → Int)
    (d : Dims) (ws : List Words) (digests pinned : List (List UInt8)) (moe : Bool)
    (hw : idleWords moe ∈ ws) : hardenedAccept verdict p out Ts Sig d ws digests pinned = false := by
  rw [Bool.eq_false_iff]
  intro h
  have := ((hardenedAccept_iff ..).mp h).2.2.2.1 _ hw
  rw [idle_layer_inactive] at this
  exact Bool.false_ne_true this

/-- The reference instance: exact match, one token, the reference words (one dense and one mixture
layer) and pinned files are accepted when `verify` accepts. -/
theorem hardened_accepts_ref (Ts Sig : Int → Int) (h20 : Ts 128 = 20) (h9 : Ts 64 = 9)
    (hS : Sig 0 = 32768) (digests : List (List UInt8)) :
    hardenedAccept true ⟨256, 256, 0⟩ [0] Ts Sig refDims [refWords false, refWords true]
      digests digests = true := by
  rw [hardenedAccept_iff]
  refine ⟨rfl, ⟨rfl, rfl, rfl⟩, by simp, ?_, rfl⟩
  intro w hw
  simp only [List.mem_cons, List.not_mem_nil, or_false] at hw
  rcases hw with rfl | rfl <;> exact ref_layer_active Ts Sig _ h20 h9 hS

/-- **No check is implied by the others.** For each of the four checks there is an input at which
`verify` accepts and the other three hold, and the hardened predicate rejects. -/
theorem each_check_needed (Ts Sig : Int → Int) (h20 : Ts 128 = 20) (h9 : Ts 64 = 9)
    (hS : Sig 0 = 32768) (digests other : List (List UInt8)) (hne : other ≠ digests) :
    let ref := [refWords false, refWords true]
    -- the output is empty
    (exactMatch ⟨256, 256, 0⟩ = true ∧ allBlocksActive Ts Sig refDims ref = true ∧
      hardenedAccept true ⟨256, 256, 0⟩ [] Ts Sig refDims ref digests digests = false) ∧
    -- the policy is FlashProve's stored tolerant one (examples/full-size-clipped-gap: C 25,856,
    -- theta 512, cap 1), not exact match
    (nonEmptyOutput [0] = true ∧ allBlocksActive Ts Sig refDims ref = true ∧
      hardenedAccept true ⟨25856, 512, 1⟩ [0] Ts Sig refDims ref digests digests = false) ∧
    -- a layer is `wIdle`
    (exactMatch ⟨256, 256, 0⟩ = true ∧ nonEmptyOutput [0] = true ∧
      hardenedAccept true ⟨256, 256, 0⟩ [0] Ts Sig refDims (idleWords false :: ref) digests
        digests = false) ∧
    -- the public files are not the pinned ones
    (exactMatch ⟨256, 256, 0⟩ = true ∧ nonEmptyOutput [0] = true ∧
      allBlocksActive Ts Sig refDims ref = true ∧
      hardenedAccept true ⟨256, 256, 0⟩ [0] Ts Sig refDims ref other digests = false) := by
  intro ref
  have hall : allBlocksActive Ts Sig refDims ref = true := by
    have h := hardened_accepts_ref Ts Sig h20 h9 hS digests
    exact (by simp only [hardenedAccept, Bool.and_eq_true] at h; exact h.1.2)
  refine ⟨⟨rfl, hall, hardened_rejects_empty ..⟩, ⟨rfl, hall, hardened_rejects_policy _ _ rfl ..⟩,
    ⟨rfl, rfl, hardened_rejects_idle _ _ _ _ _ _ _ _ _ false (by simp)⟩,
    ⟨rfl, rfl, hall, hardened_rejects_unpinned _ _ _ _ _ _ _ _ _ hne⟩⟩

end ZkResearch.Hardened
