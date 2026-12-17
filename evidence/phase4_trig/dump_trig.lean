/-
Writes the 65,536 entries of `ZkResearch.Bf16.cosTable` and `sinTable` as little-endian u16, the
layout whose SHA-256 `trig_reference.py` reports (`table_sha256`). `[SIMULATED_ONLY]` (a cross-check
of the Python port against the Lean definitions; the proofs do not depend on it).

    cd packages/zk-research && lake env lean --run ../../evidence/phase4_trig/dump_trig.lean COS SIN
-/
import ZkResearch.Bf16Trig

open ZkResearch.Bf16

def table (f : Nat → Nat) : ByteArray := Id.run do
  let mut b := ByteArray.empty
  for c in [0:65536] do
    let t := f c
    b := (b.push (UInt8.ofNat (t % 256))).push (UInt8.ofNat (t / 256))
  return b

def main (args : List String) : IO UInt32 := do
  match args with
  | [cosOut, sinOut] =>
    IO.FS.writeBinFile cosOut (table cosTable)
    IO.FS.writeBinFile sinOut (table sinTable)
    return 0
  | _ =>
    IO.eprintln "usage: lake env lean --run dump_trig.lean COS_OUT SIN_OUT"
    return 2
