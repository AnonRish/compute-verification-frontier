/-
Entry point of `cvf-bf16` (see `CvfBf16.lean`; the verdict is `ZkResearch.decideBytes`).
-/
import CvfBf16

def main (args : List String) : IO UInt32 := CvfBf16.run args
