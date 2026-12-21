# A monotone counter for FlashProve's spent counts (specification, not implemented)

Priority C (3) of the FlashProve 0.20.0 audit. This is a specification only; nothing here was run on a TPM.
Its model is proved in Lean (`ZkResearch.FP2.Counter`, `[LEAN_PROVED:propext, Classical.choice, Quot.sound]`) and
simulated in `a2_copy_counter.py` (`[SIMULATED_ONLY]`).

## The gap, in FlashProve's words

- "A commitment's encoding randomness is safe only while its count is true. A PRF key's file that was copied or put
  back doesn't fit its mark, but an image of both disks does, and so do copies of both files from behind a hard stop
  in the middle of a count. Only the provider's log (setup.py --log) shows that, if it lies off the machine."
  (`spec/LIMITS.md` line 57)
- "The prover shows 16 answers a row: a first table takes 8 table records, and a copy 7 attempts at its commit
  proof or link." (same line). A row's pad is r = max(16, T div 256) coefficients (`spec/MACHINE.md` line 61), and
  answers at up to r points are the pad under a Vandermonde map (`spec/SECURITY.md` line 184).
- The site's record of spent shares is `private/revealed`, opened `"a+"` (`run/seeds.py` line 54): a plain file
  with no mark. Restoring an older copy of it, or deleting it, makes spent shares look unspent.

## State

| Name | Where | Written by | Restored by a disk image? |
|---|---|---|---|
| `nv` | a TPM 2.0 NV index of type counter (`TPMA_NV_COUNTER`) | `TPM2_NV_Increment` only | no, if the TPM is a discrete or firmware TPM whose state is not in the image (a vTPM whose state travels with a VM snapshot does not qualify) |
| `disk` | the count kept beside the PRF key, and each line of `private/revealed` | the prover or site | yes |
| `revealed` | answers or shares already published | the world | never taken back |

## Rule

1. **Bind.** When a copy (or a site's share sheet) is made, define one NV counter index for it, read its value
   `n0`, and write `n0` into the copy's mark (the PRF key's mark, or the first line of `private/revealed`), signed
   or MACed with a key the TPM holds.
2. **Spend.** Before answering at a new outside point, or before revealing a share:
   1. read `nv`, and refuse unless `nv == disk` and `nv - n0 < budget` (the budget is the 16 answers a row, or one
      reveal a share);
   2. `TPM2_NV_Increment` the counter (it moves first);
   3. append the record (`disk + 1`, what was spent) and fsync;
   4. only then publish the answer or share.
3. **Restore or lost write.** If `disk != nv` on any later spend (an image put back, or a write lost after step
   2.2), refuse every further spend of that copy, and make a new copy (FlashProve's own remedy, line 57). A lost
   write burns one unit of the budget and reveals nothing.
4. **Audit.** The site publishes `(copy id, n0, nv)` with each released batch, so a client or the provider's
   off-machine log can see a count that went backwards.

## What the Lean model proves

`ZkResearch.FP2.Counter` (lean/ZkResearch/FlashProve2.lean):

- `nv_budget`: along every trace from a fresh copy (spends, restores of any count, lost writes, in any order) at most
  `B` answers are revealed.
- `nv_refuses_mismatch`: a disk whose count differs from the counter reveals nothing.
- `disk_rollback_exceeds`: without the counter, spending the budget, restoring the fresh image and spending once
  more reveals `B + 1`.
- `disk_budget_without_restore`: without restores, the disk's count alone keeps the budget (which is why the gap
  needs an image to show).

The model assumes the counter cannot be rolled back, and that it moves before the disk write. It says nothing about the TPM's
own security, its write endurance or rate limits (finite and vendor-specific, not measured here), or a TPM reset
by its owner.

## Reuse

The same rule closes any "spend once" record kept on a disk that an image can restore. It is written so that a
downstream edge hook, such as the `edgeproof-soti` named in `benchmarks/verifier_challenge/README.md` (line 22),
can take it unchanged. Nothing in this repository implements it.
