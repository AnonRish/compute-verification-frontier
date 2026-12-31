/-
`cvf-bf16`: the executable verifier of the bf16 SiLU table lookup (Phase 4, Step 4.1;
ZkResearch.Bf16, ZkResearch.Bytes, ZkResearch.Bf16Verifier). `MainBf16.lean` only calls `run`.

  cvf-bf16 verify COMMITMENT REQUEST_FILE CLAIMED_OUTPUT_FILE PROOF_DIR
      exit 0 + "YES" (accept), 1 + "NO: ..." (reject), 2 + "INVALID: ..." (the request or the
      claimed output is unreadable or not u32 little-endian codes below 2^16)
  cvf-bf16 dump-table OUT_FILE      the canonical table as a safetensors file (BF16, 65536 entries)
  cvf-bf16 verify-fn FN COMMITMENT REQUEST_FILE CLAIMED_OUTPUT_FILE PROOF_DIR
  cvf-bf16 dump-table-fn FN OUT_FILE
      the same for the table of FN = exp (`Bf16.expTable`), sigmoid (`Bf16.sigTable`), cos
      (`Bf16.cosTable`) or sin (`Bf16.sinTable`); the verdict is `ZkResearch.decideBytesExp`,
      `decideBytesSig`, `decideBytesCos` or `decideBytesSin`

The verdict is `ZkResearch.decideBytes` applied to the bytes of REQUEST_FILE,
CLAIMED_OUTPUT_FILE, PROOF_DIR/meta.bin and PROOF_DIR/mult.bin and to three challenges drawn from
the OS random source: the process prints YES and exits 0 exactly when that value is `true`. The
messages printed after a rejection are diagnostics computed separately; they never change the
verdict. Not proved: that `IO.FS.readBinFile` returns the file's bytes, that `IO.getRandomBytes`
is uniform, the compiler and the OS.

The verifier opens only those four files. It recomputes each table row it needs from
`Bf16.siluTable` and never opens a model file.
-/
import ZkResearch.Bf16Verifier
import ZkResearch.Bf16FnVerifier

open ZkResearch

namespace CvfBf16

/-- A uniform element of F_p by rejection from 8 OS random bytes (fails after 64 rejections,
probability about 2^-2048; a failure is no verdict, never an accept). -/
def sampleGF : Nat → IO (Fin GP)
  | 0 => throw (IO.userError "random source: no value below p in 64 draws")
  | fuel + 1 => do
    let b ← IO.getRandomBytes 8
    let v := (List.range 8).foldl (fun acc i => acc + (b.get! i).toNat * 256 ^ i) 0
    if h : v < GP then return ⟨v, h⟩ else sampleGF fuel

def no (msg : String) : IO UInt32 := do
  IO.println ("NO: " ++ msg); return 1

def invalid (msg : String) : IO UInt32 := do
  IO.println ("INVALID: " ++ msg); return 2

/-- The bytes of a file, or `none` if it cannot be read. -/
def readBytes (p : System.FilePath) : IO (Option (List UInt8)) := do
  try
    let b ← IO.FS.readBinFile p
    return some b.data.toList
  catch _ => return none

/-- After a rejection: which check failed (diagnostics only), for the framing `frm`. -/
def explainWith (frm : String → List Nat → Bytes.Meta → LookupProof → Framing) (commitArg : String)
    (xs ys : List Nat) (metaB mult : List UInt8) : IO UInt32 :=
  match Bytes.decodeMeta metaB, Bytes.decodeEntries mult with
  | none, _ => no "meta.bin is not 48 bytes in canonical form"
  | _, none => no "mult.bin is not a whole number of 8-byte entries"
  | some m, some prf =>
    let fr := frm commitArg xs m prf
    if !fr.commitmentOK then no "commitment is not the canonical table's, or not the proof's"
    else if !fr.sizeOK then no "declared sizes do not match the claim or mult.bin"
    else if !fr.orderOK then no "rows not strictly increasing"
    else if !multsPos prf then no "zero-multiplicity entry (non-canonical proof)"
    else if !hsGuards xs ys then no "claim lengths differ or exceed 2^21"
    else no "lookup check failed"

def explain (commitArg : String) (xs ys : List Nat) (metaB mult : List UInt8) : IO UInt32 :=
  explainWith bf16Framing commitArg xs ys metaB mult

def verifyCmd (commitArg reqPath claimPath proofDir : String) : IO UInt32 := do
  let some req ← readBytes reqPath | invalid "request file unreadable"
  let some claim ← readBytes claimPath | invalid "claimed output file unreadable"
  let some xs := Bytes.decodeCodes req
    | invalid "request is not u32 little-endian codes below 2^16"
  let some ys := Bytes.decodeCodes claim
    | invalid "claimed output is not u32 little-endian codes below 2^16"
  let some metaB ← readBytes (System.FilePath.mk proofDir / "meta.bin")
    | no "proof part meta.bin missing or unreadable"
  let some mult ← readBytes (System.FilePath.mk proofDir / "mult.bin")
    | no "proof part mult.bin missing or unreadable"
  let a1 ← sampleGF 64
  let a2 ← sampleGF 64
  let a3 ← sampleGF 64
  if decideBytes commitArg req claim metaB mult [a1, a2, a3] then
    IO.println "YES"
    return 0
  else
    explain commitArg xs ys metaB mult

/-- A table of `verify-fn`: its function, its verdict and its framing (for the diagnostics). -/
structure FnSpec where
  table : Nat → Nat
  decide : String → List UInt8 → List UInt8 → List UInt8 → List UInt8 → List (Fin GP) → Bool
  framing : String → List Nat → Bytes.Meta → LookupProof → Framing

def fnSpec : String → Option FnSpec
  | "exp" => some ⟨Bf16.expTable, decideBytesExp, fnFraming expPinnedHex expPinnedWords⟩
  | "sigmoid" => some ⟨Bf16.sigTable, decideBytesSig, fnFraming sigPinnedHex sigPinnedWords⟩
  | "cos" => some ⟨Bf16.cosTable, decideBytesCos, fnFraming cosPinnedHex cosPinnedWords⟩
  | "sin" => some ⟨Bf16.sinTable, decideBytesSin, fnFraming sinPinnedHex sinPinnedWords⟩
  | _ => none

/-- `verify-fn`: as `verifyCmd`, with the verdict `s.decide` (`decideBytesExp` and its siblings). -/
def verifyFnCmd (s : FnSpec) (commitArg reqPath claimPath proofDir : String) : IO UInt32 := do
  let some req ← readBytes reqPath | invalid "request file unreadable"
  let some claim ← readBytes claimPath | invalid "claimed output file unreadable"
  let some xs := Bytes.decodeCodes req
    | invalid "request is not u32 little-endian codes below 2^16"
  let some ys := Bytes.decodeCodes claim
    | invalid "claimed output is not u32 little-endian codes below 2^16"
  let some metaB ← readBytes (System.FilePath.mk proofDir / "meta.bin")
    | no "proof part meta.bin missing or unreadable"
  let some mult ← readBytes (System.FilePath.mk proofDir / "mult.bin")
    | no "proof part mult.bin missing or unreadable"
  let a1 ← sampleGF 64
  let a2 ← sampleGF 64
  let a3 ← sampleGF 64
  if s.decide commitArg req claim metaB mult [a1, a2, a3] then
    IO.println "YES"
    return 0
  else
    explainWith s.framing commitArg xs ys metaB mult

/-- The canonical table of `f` as a safetensors file: one tensor "table", BF16, 65536 entries,
entry c being `f c` (little-endian u16). -/
def tableBytesOf (f : Nat → Nat) : ByteArray := Id.run do
  let header := "{\"table\":{\"dtype\":\"BF16\",\"shape\":[65536],\"data_offsets\":[0,131072]}}"
  let padded := header.pushn ' ' ((8 - header.length % 8) % 8)
  let hb := padded.toUTF8
  let mut out := ByteArray.empty
  for i in [0:8] do
    out := out.push ((hb.size / 256 ^ i) % 256).toUInt8
  out := out ++ hb
  for u in [0:CODES] do
    let v := f u
    out := (out.push (v % 256).toUInt8).push (v / 256).toUInt8
  return out

/-- The canonical SiLU table file. -/
def tableBytes (_ : Unit) : ByteArray := tableBytesOf Bf16.siluTable

def run (args : List String) : IO UInt32 := do
  match args with
  | ["verify", c, req, claim, dir] => verifyCmd c req claim dir
  | ["dump-table", out] => IO.FS.writeBinFile out (tableBytes ()); return 0
  | ["verify-fn", fn, c, req, claim, dir] =>
    match fnSpec fn with
    | some s => verifyFnCmd s c req claim dir
    | none => invalid "FN must be exp, sigmoid, cos or sin"
  | ["dump-table-fn", fn, out] =>
    match fnSpec fn with
    | some s => IO.FS.writeBinFile out (tableBytesOf s.table); return 0
    | none => invalid "FN must be exp, sigmoid, cos or sin"
  | _ =>
    IO.eprintln ("usage: cvf-bf16 verify COMMITMENT REQUEST CLAIMED_OUTPUT PROOF_DIR | dump-table OUT" ++
      " | verify-fn FN COMMITMENT REQUEST CLAIMED_OUTPUT PROOF_DIR | dump-table-fn FN OUT" ++
      " (FN: exp, sigmoid, cos, sin)")
    return 2

end CvfBf16
