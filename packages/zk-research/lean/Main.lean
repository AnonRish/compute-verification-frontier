/-
`cvf-lookup`: the executable verifier of the hard-SiLU lookup (ZkResearch.HSwish,
ZkResearch.Verifier) and two evaluators for the differential test against FlashProve's cp_verify
arithmetic (ZkResearch.Ext3, ZkResearch.CpTie).

  cvf-lookup verify COMMITMENT REQUEST_FILE CLAIMED_OUTPUT_FILE PROOF_DIR
      exit 0 + "YES" (accept), 1 + "NO: ..." (reject), 2 + "INVALID: ..." (unreadable call)
  cvf-lookup dump-table OUT_FILE      the canonical table as a safetensors file (U16, 65536)
  cvf-lookup eval-e3   < lines "mul|add|sub a0 a1 a2 b0 b1 b2", "pow a0 a1 a2 e", "inv a0 a1 a2"
  cvf-lookup eval-tie  < lines "tie J nr k np α0 α1 α2 T.. B.. keys.. pads.."

The verifier opens only REQUEST_FILE, CLAIMED_OUTPUT_FILE, PROOF_DIR/meta.txt and
PROOF_DIR/mult.bin; it rebuilds the public table rows it needs from `hswish`, and never opens a
model file.
-/
import ZkResearch

open ZkResearch

namespace CvfMain

/-- SHA-256 of the bytes `cvf-lookup dump-table` writes (the canonical table, the "model").
The harness recomputes it with hashlib and checks it against this value before any run. -/
def pinnedCommitment : String :=
  "10e8f2f3c623492e7df746dc98ab8e012d0840c10f0bb54c535a5aa6f8d4c77e"

def isDigit (c : Char) : Bool := '0' ≤ c && c ≤ '9'
def isHex (c : Char) : Bool := isDigit c || ('a' ≤ c && c ≤ 'f')

/-- Strict decimal: nonempty, digits only, no leading zero unless "0". -/
def parseDec (s : String) : Option Nat :=
  let cs := s.toList
  if cs.isEmpty || !cs.all isDigit || (cs.length > 1 && cs.head! == '0') then none
  else some (cs.foldl (fun acc c => acc * 10 + (c.toNat - '0'.toNat)) 0)

def isWs (c : Char) : Bool := c == ' ' || c == '\n' || c == '\r' || c == '\t'

def tokens (s : String) : List String :=
  let rec go : List Char → List Char → List String → List String
    | [], cur, acc => (if cur.isEmpty then acc else String.ofList cur.reverse :: acc).reverse
    | c :: cs, cur, acc =>
      if isWs c then go cs [] (if cur.isEmpty then acc else String.ofList cur.reverse :: acc)
      else go cs (c :: cur) acc
  go s.toList [] []

def readCodes (p : System.FilePath) : IO (Option (List Nat)) := do
  let s ← IO.FS.readFile p
  return (tokens s).mapM parseDec

def u32At (b : ByteArray) (o : Nat) : Nat :=
  (b.get! o).toNat + (b.get! (o + 1)).toNat * 256 + (b.get! (o + 2)).toNat * 65536 +
    (b.get! (o + 3)).toNat * 16777216

def renderMeta (c : String) (n d : Nat) : String :=
  "cvf-lookup-proof 1\ntable hswish-q8.8-v1\ncommitment " ++ c ++ "\nn " ++ toString n ++
    "\nentries " ++ toString d ++ "\n"

/-- (commitment, n, entries) of a meta.txt that is byte for byte in canonical form. -/
def parseMeta (s : String) : Option (String × Nat × Nat) := do
  match s.splitOn "\n" with
  | [_, _, l3, l4, l5, ""] =>
    let c := String.ofList (l3.toList.drop 11)
    let n ← parseDec (String.ofList (l4.toList.drop 2))
    let d ← parseDec (String.ofList (l5.toList.drop 8))
    if c.length == 64 && c.toList.all isHex && renderMeta c n d == s then some (c, n, d) else none
  | _ => none

def entries (b : ByteArray) (d : Nat) : LookupProof :=
  (List.range d).map (fun i => (u32At b (8 * i), u32At b (8 * i + 4)))

def increasing : List (Nat × Nat) → Bool
  | a :: b :: rest => decide (a.1 < b.1) && increasing (b :: rest)
  | _ => true

/-- The order check is strict increase of the row indices. -/
theorem increasing_pairwise :
    ∀ l : List (Nat × Nat), increasing l = true → l.Pairwise (fun a b => a.1 < b.1)
  | [], _ => List.Pairwise.nil
  | [_], _ => List.pairwise_singleton _ _
  | a :: b :: rest, h => by
    simp only [increasing, Bool.and_eq_true, decide_eq_true_eq] at h
    have ih := increasing_pairwise (b :: rest) h.2
    refine List.pairwise_cons.mpr ⟨fun e he => ?_, ih⟩
    rcases List.mem_cons.mp he with rfl | he'
    · exact h.1
    · exact Nat.lt_trans h.1 ((List.pairwise_cons.mp ih).1 e he')

/-- **Accepted proofs are canonical and unique.** `verifyCmd` accepts iff
`decision fr xs ys prf [a1, a2, a3]` holds with `fr.orderOK = increasing prf`. Two proofs accepted
that way (any claims, framings and challenges) whose expansions name the same table values the
same number of times are the same list of entries; neither has an entry of multiplicity 0
(`decision_mults_pos`). -/
theorem accepted_unique (fr fr' : Framing) (xs ys xs' ys' : List Nat) (p q : LookupProof)
    (a1 a2 a3 b1 b2 b3 : Fin GP) (hfo : fr.orderOK = increasing p)
    (hfo' : fr'.orderOK = increasing q)
    (hp : decision fr xs ys p [a1, a2, a3] = true) (hq : decision fr' xs' ys' q [b1, b2, b3] = true)
    (hc : ∀ t, (expand hsTable p).count t = (expand hsTable q).count t) : p = q := by
  have hop : increasing p = true := by
    rw [← hfo]
    simp only [decision, Bool.and_eq_true] at hp
    exact hp.1.1.2
  have hoq : increasing q = true := by
    rw [← hfo']
    simp only [decision, Bool.and_eq_true] at hq
    exact hq.1.1.2
  exact decision_canonical_unique fr fr' xs ys xs' ys' p q _ _ (List.cons_ne_nil _ _)
    (List.cons_ne_nil _ _) hp hq (increasing_pairwise p hop) (increasing_pairwise q hoq) hc

/-- **One accepted proof per claim, except with probability 2^-128.** For a fixed claim, two
proofs that `verifyCmd` accepts (with `fr.orderOK = increasing prf`), each on more than a 2^-128
fraction of the p^3 challenge triples, are equal. -/
theorem accepted_unique_whp (fr fr' : Framing) (xs ys : List Nat) (p q : LookupProof)
    (hfo : fr.orderOK = increasing p) (hfo' : fr'.orderOK = increasing q)
    (hp : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decision fr xs ys p)).length * 2 ^ 128)
    (hq : GP ^ 3 < ((tuples (List.finRange GP) 3).filter (decision fr' xs ys q)).length * 2 ^ 128) :
    p = q := by
  obtain ⟨αs, _, hpa⟩ := decision_accepts_some fr xs ys p hp
  obtain ⟨βs, _, hqa⟩ := decision_accepts_some fr' xs ys q hq
  have hop : increasing p = true := by
    rw [← hfo]
    simp only [decision, Bool.and_eq_true] at hpa
    exact hpa.1.1.2
  have hoq : increasing q = true := by
    rw [← hfo']
    simp only [decision, Bool.and_eq_true] at hqa
    exact hqa.1.1.2
  exact decision_unique_whp fr fr' xs ys p q (increasing_pairwise p hop)
    (increasing_pairwise q hoq) hp hq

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

def verifyCmd (commit reqPath claimPath proofDir : String) : IO UInt32 := do
  let xsO ← try readCodes reqPath catch _ => pure none
  let ysO ← try readCodes claimPath catch _ => pure none
  let some xs := xsO | do IO.println "INVALID: request file unreadable or not decimal codes"; return 2
  let some ys := ysO | do IO.println "INVALID: claimed output unreadable or not decimal codes"; return 2
  let metaPath := System.FilePath.mk proofDir / "meta.txt"
  let multPath := System.FilePath.mk proofDir / "mult.bin"
  if !(← metaPath.pathExists) then return (← no "proof part meta.txt missing")
  if !(← multPath.pathExists) then return (← no "proof part mult.bin missing")
  let metaO ← try (some <$> IO.FS.readFile metaPath) catch _ => pure none
  let some metaS := metaO | no "meta.txt is not text"
  let some (mc, n, d) := parseMeta metaS | no "meta.txt is not in canonical form"
  let mult ← IO.FS.readBinFile multPath
  let prf := entries mult d
  let fr : Framing :=
    { commitmentOK := commit == pinnedCommitment && mc == commit
      sizeOK := n == xs.length && mult.size == 8 * d
      orderOK := increasing prf }
  let a1 ← sampleGF 64
  let a2 ← sampleGF 64
  let a3 ← sampleGF 64
  if decision fr xs ys prf [a1, a2, a3] then
    IO.println "YES"; return 0
  else if !fr.commitmentOK then no "commitment is not the canonical table's, or not the proof's"
  else if !fr.sizeOK then no "declared sizes do not match the claim or mult.bin"
  else if !fr.orderOK then no "rows not strictly increasing"
  else if !multsPos prf then no "zero-multiplicity entry (non-canonical proof)"
  else if !hsGuards xs ys then no "claim out of range or lengths differ"
  else no "lookup check failed"

/-- The canonical table as a safetensors file: one tensor "table", U16, 65536 entries. -/
def tableBytes (_ : Unit) : ByteArray := Id.run do
  let header := "{\"table\":{\"dtype\":\"U16\",\"shape\":[65536],\"data_offsets\":[0,131072]}}"
  let padded := header.pushn ' ' ((8 - header.length % 8) % 8)
  let hb := padded.toUTF8
  let mut out := ByteArray.empty
  for i in [0:8] do
    out := out.push ((hb.size / 256 ^ i) % 256).toUInt8
  out := out ++ hb
  for u in [0:CODES] do
    let v := hswish u
    out := (out.push (v % 256).toUInt8).push (v / 256).toUInt8
  return out

def embed (v : Nat) : E3 := ⟨Fin.ofNat GP v, 0, 0⟩
def ofComps (a b c : Nat) : E3 := ⟨Fin.ofNat GP a, Fin.ofNat GP b, Fin.ofNat GP c⟩
def showE3 (x : E3) : String := s!"{x.c0.val} {x.c1.val} {x.c2.val}"

def invGF (x : GF) : GF := Fin.ofNat GP (powMod x.val (GP - 2) GP)
/-- vf_common.h:873-878 (eInv), via the adjugate; 0 for 0. -/
def invE3 (a : E3) : E3 := Ext.adj a * embed (invGF (Ext.nrm a)).val

def evalE3Line (ws : List Nat) (op : String) : Option String :=
  match op, ws with
  | "mul", [a0, a1, a2, b0, b1, b2] => some (showE3 (ofComps a0 a1 a2 * ofComps b0 b1 b2))
  | "add", [a0, a1, a2, b0, b1, b2] => some (showE3 (ofComps a0 a1 a2 + ofComps b0 b1 b2))
  | "sub", [a0, a1, a2, b0, b1, b2] => some (showE3 (ofComps a0 a1 a2 - ofComps b0 b1 b2))
  | "pow", [a0, a1, a2, e] => some (showE3 (pwFast (ofComps a0 a1 a2) e))
  | "inv", [a0, a1, a2] => some (showE3 (invE3 (ofComps a0 a1 a2)))
  | _, _ => none

def evalTieLine (ws : List Nat) : Option String := do
  match ws with
  | J :: nr :: k :: np :: x0 :: x1 :: x2 :: rest =>
    if rest.length != nr + nr * J + k + np then none else
    let Ts := (rest.take nr).toArray
    let Bs := ((rest.drop nr).take (nr * J)).toArray
    let keys := ((rest.drop (nr + nr * J)).take k).map embed
    let pads := (rest.drop (nr + nr * J + k)).map embed
    let T : Nat → E3 := fun r => embed (Ts.getD r 0)
    let B : Nat → Nat → E3 := fun r j => embed (Bs.getD (r * J + j) 0)
    let α := ofComps x0 x1 x2
    let Z := keySide (keys ++ pads) α
    let a := keySide pads α
    let P0 := cpChainFast (fun j => cpPlane T B nr j α) 0 J
    let res := Z - a * P0
    let acc := cpTieAcceptFast T nr J B keys pads α
    some s!"{showE3 Z} {showE3 a} {showE3 P0} {showE3 res} {if acc then 1 else 0}"
  | _ => none

partial def evalLoop (stdin : IO.FS.Stream) (tie : Bool) : IO UInt32 := do
  let line ← stdin.getLine
  if line.isEmpty then return 0
  match tokens line with
  | [] => evalLoop stdin tie
  | op :: rest =>
    let some ws := rest.mapM parseDec | do IO.println "ERR"; evalLoop stdin tie
    let out := if tie then (if op == "tie" then evalTieLine ws else none) else evalE3Line ws op
    IO.println (out.getD "ERR")
    evalLoop stdin tie

end CvfMain

open CvfMain in
def main (args : List String) : IO UInt32 := do
  match args with
  | ["verify", c, req, claim, dir] => verifyCmd c req claim dir
  | ["dump-table", out] => IO.FS.writeBinFile out (tableBytes ()); return 0
  | ["eval-e3"] => evalLoop (← IO.getStdin) false
  | ["eval-tie"] => evalLoop (← IO.getStdin) true
  | _ =>
    IO.eprintln "usage: cvf-lookup verify COMMITMENT REQUEST CLAIMED_OUTPUT PROOF_DIR | dump-table OUT | eval-e3 | eval-tie"
    return 2
