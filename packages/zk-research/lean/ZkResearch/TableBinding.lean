import ZkResearch.Bf16Verifier

/-!
# Committer binding at `cvf-bf16`'s table commitment

`cvf-bf16`'s "model" is a table file (65,536 bf16 entries); its commitment is the SHA-256 of the
file's bytes, and the verifier accepts only the pinned commitment (`bf16Framing`, in the command-line
argument and in `meta.bin`). The verifier never reads the table: `decideBytes` has no table argument,
and it rebuilds the rows it needs from the Lean definition `Bf16.siluTable`. So what a commitment
binds splits in two:

* at the outputs, no hash assumption is needed: whatever table a committer opens, if the outputs it
  serves are that table's values and the verifier accepts on more than a 2^-128 fraction of the
  challenges, the table agrees with the canonical one at every requested code
  (`opened_table_agrees`); a table corrupted at a requested code is rejected
  (`corrupted_hit_rejected`); another commitment is rejected at every challenge
  (`other_commitment_rejected`, `other_commitArg_rejected`);
* at the file, binding is collision resistance: a committer who opens a file other than the
  canonical one under the pinned commitment holds a collision of the hash
  (`other_opening_is_collision`). For SHA-256 that is an assumption, proved by nobody.

`harness/bf16_sparse_corruption.py` runs the executable on tables corrupted at 1, 16 and 256 entries.
-/

namespace ZkResearch.TableBinding

open ZkResearch

/-- A `meta.bin` naming another commitment is rejected at every challenge. -/
theorem other_commitment_rejected (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (m : Bytes.Meta) (hm : Bytes.decodeMeta metaB = some m)
    (hc : m.commit ≠ bf16PinnedWords) : decideBytes commitArg req claim metaB mult αs = false := by
  unfold decideBytes
  rw [hm]
  split
  · rename_i m' _ _ _ hm' _
    obtain rfl := Option.some.inj hm'
    simp [decisionF, bf16Framing, hc]
  · rfl

/-- A command-line commitment other than the pinned one is rejected at every challenge. -/
theorem other_commitArg_rejected (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (hc : commitArg ≠ bf16PinnedHex) :
    decideBytes commitArg req claim metaB mult αs = false := by
  unfold decideBytes
  split
  · simp [decisionF, bf16Framing, hc]
  · rfl

/-- **Openings agree where they are read.** Whatever table `T` the committer opens, if the claim is
`T`'s values at the requested codes and the verifier accepts on more than a 2^-128 fraction of the
challenge triples, then `T` is the canonical table at every requested code. -/
theorem opened_table_agrees (commitArg : String) (req claim metaB mult : List UInt8)
    (T : Nat → Nat) (xs : List Nat) (hx : Bytes.decodeCodes req = some xs)
    (hy : Bytes.decodeCodes claim = some (xs.map T))
    (h : GP ^ 3 < ((tuples (List.finRange GP) 3).filter
      (decideBytes commitArg req claim metaB mult)).length * 2 ^ 128) :
    ∀ x ∈ xs, T x = Bf16.siluTable x := by
  obtain ⟨xs', hx', hy'⟩ := decideBytes_sound' commitArg req claim metaB mult h
  rw [hx] at hx'
  cases hx'
  rw [hy] at hy'
  exact List.map_inj_left.mp (Option.some.inj hy')

/-- **A corrupted entry that is read is caught.** If the committer's table differs from the canonical
one at a requested code, at most a 2^-128 fraction of the challenge triples is accepted. -/
theorem corrupted_hit_rejected (commitArg : String) (req claim metaB mult : List UInt8)
    (T : Nat → Nat) (xs : List Nat) (hx : Bytes.decodeCodes req = some xs)
    (hy : Bytes.decodeCodes claim = some (xs.map T)) (x : Nat) (hxs : x ∈ xs)
    (hbad : T x ≠ Bf16.siluTable x) :
    ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3 :=
  Nat.le_of_not_lt fun h =>
    hbad (opened_table_agrees commitArg req claim metaB mult T xs hx hy h x hxs)

/-- **Binding is collision resistance of the hash.** The pinned commitment is the hash of the
canonical file; a committer who opens any other file under it holds a collision. -/
theorem other_opening_is_collision {File Digest : Type} (H : File → Digest)
    (canonical opened : File) (hpin : H opened = H canonical) (hne : opened ≠ canonical) :
    ∃ a b : File, a ≠ b ∧ H a = H b :=
  ⟨opened, canonical, hne, hpin⟩

end ZkResearch.TableBinding
