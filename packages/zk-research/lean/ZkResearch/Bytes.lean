/-
Byte-level decoding of the `cvf-bf16` files, with its canonicity proved (Phase 4, Step 4.1).

Every file `cvf-bf16 verify` reads is a sequence of unsigned 32-bit little-endian words:

* `request.bin`, `claimed.bin`: one word per code; every code must be below 2^16
  (`decodeCodes`);
* `proof/mult.bin`: the proof entries (row, multiplicity), two words each (`decodeEntries`);
* `proof/meta.bin`: exactly 12 words: the magic words "cvfb" and "f16" + version byte 1, the
  claim length n, the entry count d and the 8 words of the table commitment (the SHA-256 of the
  table file, its 32 bytes read as 8 little-endian words) (`decodeMeta`).

The decoders the executable runs are tail recursive (`decodeWords` through `decodeWordsAux`,
`pairs` through `pairsAux`); each is proved equal to a plain structural specification. Proved:
encoding then decoding returns the value (`decodeCodes_encode`, `decodeEntries_encode`,
`decodeMeta_encode`); every accepted byte string is the encoding of what it decodes to
(`encode_of_decodeCodes`, `encode_of_decodeEntries`, `encode_of_decodeMeta`), so two distinct
byte strings never decode to the same value (`decodeCodes_inj`, `decodeEntries_inj`,
`decodeMeta_inj`); and the decoded value fixes the length (`decodeCodes_length`,
`decodeEntries_length`, `decodeMeta_length`), so truncated files, trailing bytes and lengths that
are not a multiple of the word size are rejected (`decodeWords_none_of_mod`).
-/
namespace ZkResearch.Bytes

/-- The value of four bytes, least significant first. -/
def le32 (b0 b1 b2 b3 : UInt8) : Nat :=
  b0.toNat + 256 * b1.toNat + 65536 * b2.toNat + 16777216 * b3.toNat

/-- The four little-endian bytes of v mod 2^32. -/
def enc32 (v : Nat) : List UInt8 :=
  [UInt8.ofNat v, UInt8.ofNat (v / 256), UInt8.ofNat (v / 65536), UInt8.ofNat (v / 16777216)]

/-- Words to bytes. -/
def encodeWords : List Nat → List UInt8
  | [] => []
  | v :: vs => enc32 v ++ encodeWords vs

/-- Bytes to words, the specification: `none` unless the length is a multiple of 4. -/
def decodeWordsSpec : List UInt8 → Option (List Nat)
  | [] => some []
  | b0 :: b1 :: b2 :: b3 :: rest => (decodeWordsSpec rest).map (le32 b0 b1 b2 b3 :: ·)
  | [_] => none
  | [_, _] => none
  | [_, _, _] => none

/-- Bytes to words, tail recursive (what the executable runs). -/
def decodeWordsAux : List UInt8 → List Nat → Option (List Nat)
  | [], acc => some acc.reverse
  | b0 :: b1 :: b2 :: b3 :: rest, acc => decodeWordsAux rest (le32 b0 b1 b2 b3 :: acc)
  | [_], _ => none
  | [_, _], _ => none
  | [_, _, _], _ => none

def decodeWords (bs : List UInt8) : Option (List Nat) := decodeWordsAux bs []

theorem le32_lt (b0 b1 b2 b3 : UInt8) : le32 b0 b1 b2 b3 < 2 ^ 32 := by
  have h0 := UInt8.toNat_lt b0
  have h1 := UInt8.toNat_lt b1
  have h2 := UInt8.toNat_lt b2
  have h3 := UInt8.toNat_lt b3
  unfold le32
  omega

theorem byte_eq (b : UInt8) (n : Nat) (h : n % 256 = b.toNat) : UInt8.ofNat n = b := by
  apply UInt8.toNat_inj.mp
  rw [UInt8.toNat_ofNat']
  exact h

theorem enc32_le32 (b0 b1 b2 b3 : UInt8) : enc32 (le32 b0 b1 b2 b3) = [b0, b1, b2, b3] := by
  have h0 := UInt8.toNat_lt b0
  have h1 := UInt8.toNat_lt b1
  have h2 := UInt8.toNat_lt b2
  have h3 := UInt8.toNat_lt b3
  simp only [enc32, le32, List.cons.injEq, and_true]
  refine ⟨byte_eq _ _ ?_, byte_eq _ _ ?_, byte_eq _ _ ?_, byte_eq _ _ ?_⟩ <;> omega

theorem le32_enc32 (v : Nat) (hv : v < 2 ^ 32) :
    le32 (UInt8.ofNat v) (UInt8.ofNat (v / 256)) (UInt8.ofNat (v / 65536))
      (UInt8.ofNat (v / 16777216)) = v := by
  simp only [le32, UInt8.toNat_ofNat']
  omega

theorem decodeWordsAux_eq :
    ∀ (bs : List UInt8) (acc : List Nat),
      decodeWordsAux bs acc = (decodeWordsSpec bs).map (acc.reverse ++ ·)
  | [], acc => by simp [decodeWordsAux, decodeWordsSpec]
  | [_], _ => rfl
  | [_, _], _ => rfl
  | [_, _, _], _ => rfl
  | b0 :: b1 :: b2 :: b3 :: rest, acc => by
    rw [decodeWordsAux, decodeWordsAux_eq rest, decodeWordsSpec]
    cases decodeWordsSpec rest <;> simp

theorem decodeWords_eq (bs : List UInt8) : decodeWords bs = decodeWordsSpec bs := by
  rw [decodeWords, decodeWordsAux_eq]
  cases decodeWordsSpec bs <;> simp

theorem decodeWordsSpec_encode :
    ∀ vs : List Nat, (∀ v ∈ vs, v < 2 ^ 32) → decodeWordsSpec (encodeWords vs) = some vs
  | [], _ => rfl
  | v :: vs, h => by
    have ih := decodeWordsSpec_encode vs (fun w hw => h w (List.mem_cons_of_mem _ hw))
    simp only [encodeWords, enc32, List.cons_append, List.nil_append, decodeWordsSpec, ih,
      Option.map_some]
    rw [le32_enc32 v (h v List.mem_cons_self)]

/-- Encoding words below 2^32 and decoding gives them back. -/
theorem decodeWords_encode (vs : List Nat) (h : ∀ v ∈ vs, v < 2 ^ 32) :
    decodeWords (encodeWords vs) = some vs := by
  rw [decodeWords_eq]
  exact decodeWordsSpec_encode vs h

theorem encode_of_decodeWordsSpec :
    ∀ (bs : List UInt8) (vs : List Nat), decodeWordsSpec bs = some vs → encodeWords vs = bs
  | [], vs, h => by
    rw [decodeWordsSpec] at h
    cases h; rfl
  | [_], _, h => by cases h
  | [_, _], _, h => by cases h
  | [_, _, _], _, h => by cases h
  | b0 :: b1 :: b2 :: b3 :: rest, vs, h => by
    rw [decodeWordsSpec] at h
    cases hr : decodeWordsSpec rest with
    | none => rw [hr] at h; cases h
    | some ws =>
      rw [hr] at h
      cases h
      have ih := encode_of_decodeWordsSpec rest ws hr
      simp only [encodeWords, enc32_le32, List.cons_append, List.nil_append, ih]

/-- **Canonical bytes.** Whatever decodes is the encoding of its value. -/
theorem encode_of_decodeWords (bs : List UInt8) (vs : List Nat) (h : decodeWords bs = some vs) :
    encodeWords vs = bs := by
  rw [decodeWords_eq] at h
  exact encode_of_decodeWordsSpec bs vs h

theorem length_encodeWords : ∀ vs : List Nat, (encodeWords vs).length = 4 * vs.length
  | [] => rfl
  | v :: vs => by
    simp only [encodeWords, enc32, List.length_append, List.length_cons, List.length_nil,
      length_encodeWords vs]
    omega

theorem decodeWords_length (bs : List UInt8) (vs : List Nat) (h : decodeWords bs = some vs) :
    bs.length = 4 * vs.length := by
  rw [← encode_of_decodeWords bs vs h, length_encodeWords]

theorem decodeWordsSpec_lt :
    ∀ (bs : List UInt8) (vs : List Nat), decodeWordsSpec bs = some vs → ∀ v ∈ vs, v < 2 ^ 32
  | [], vs, h => by
    rw [decodeWordsSpec] at h
    cases h; simp
  | [_], _, h => by cases h
  | [_, _], _, h => by cases h
  | [_, _, _], _, h => by cases h
  | b0 :: b1 :: b2 :: b3 :: rest, vs, h => by
    rw [decodeWordsSpec] at h
    cases hr : decodeWordsSpec rest with
    | none => rw [hr] at h; cases h
    | some ws =>
      rw [hr] at h
      cases h
      have ih := decodeWordsSpec_lt rest ws hr
      intro v hv
      rcases List.mem_cons.mp hv with rfl | hv
      · exact le32_lt b0 b1 b2 b3
      · exact ih v hv

theorem decodeWords_lt (bs : List UInt8) (vs : List Nat) (h : decodeWords bs = some vs) :
    ∀ v ∈ vs, v < 2 ^ 32 := by
  rw [decodeWords_eq] at h
  exact decodeWordsSpec_lt bs vs h

/-- A length that is not a multiple of 4 is rejected. -/
theorem decodeWords_none_of_mod (bs : List UInt8) (h : bs.length % 4 ≠ 0) :
    decodeWords bs = none := by
  cases hd : decodeWords bs with
  | none => rfl
  | some vs => exact absurd (decodeWords_length bs vs hd) (by omega)

/-! ### Claim files: one word per code, every code below 2^16 -/

/-- `request.bin` / `claimed.bin`. -/
def decodeCodes (bs : List UInt8) : Option (List Nat) :=
  match decodeWords bs with
  | some vs => if vs.all (fun v => decide (v < 65536)) then some vs else none
  | none => none

theorem decodeCodes_some {bs : List UInt8} {xs : List Nat} (h : decodeCodes bs = some xs) :
    decodeWords bs = some xs ∧ ∀ x ∈ xs, x < 65536 := by
  unfold decodeCodes at h
  cases hd : decodeWords bs with
  | none => rw [hd] at h; cases h
  | some vs =>
    rw [hd] at h
    dsimp only at h
    by_cases hall : vs.all (fun v => decide (v < 65536)) = true
    · rw [ite_eq_left hall] at h
      cases h
      exact ⟨rfl, fun x hx => by simpa using List.all_eq_true.mp hall x hx⟩
    · rw [ite_eq_right hall] at h
      cases h

theorem decodeCodes_encode (xs : List Nat) (h : ∀ x ∈ xs, x < 65536) :
    decodeCodes (encodeWords xs) = some xs := by
  unfold decodeCodes
  rw [decodeWords_encode xs (fun x hx => Nat.lt_trans (h x hx) (by decide))]
  dsimp only
  rw [ite_eq_left (List.all_eq_true.mpr (fun x hx => by simpa using h x hx))]

theorem encode_of_decodeCodes (bs : List UInt8) (xs : List Nat) (h : decodeCodes bs = some xs) :
    encodeWords xs = bs :=
  encode_of_decodeWords bs xs (decodeCodes_some h).1

theorem decodeCodes_length (bs : List UInt8) (xs : List Nat) (h : decodeCodes bs = some xs) :
    bs.length = 4 * xs.length :=
  decodeWords_length bs xs (decodeCodes_some h).1

theorem decodeCodes_inj (bs bs' : List UInt8) (xs : List Nat) (h : decodeCodes bs = some xs)
    (h' : decodeCodes bs' = some xs) : bs = bs' := by
  rw [← encode_of_decodeCodes bs xs h, ← encode_of_decodeCodes bs' xs h']

/-! ### `mult.bin`: entries (row, multiplicity), two words each -/

/-- Words to pairs, the specification. -/
def pairsSpec : List Nat → Option (List (Nat × Nat))
  | [] => some []
  | r :: m :: rest => (pairsSpec rest).map ((r, m) :: ·)
  | [_] => none

/-- Words to pairs, tail recursive. -/
def pairsAux : List Nat → List (Nat × Nat) → Option (List (Nat × Nat))
  | [], acc => some acc.reverse
  | r :: m :: rest, acc => pairsAux rest ((r, m) :: acc)
  | [_], _ => none

def pairs (vs : List Nat) : Option (List (Nat × Nat)) := pairsAux vs []

/-- Pairs to words. -/
def unpairs : List (Nat × Nat) → List Nat
  | [] => []
  | e :: es => e.1 :: e.2 :: unpairs es

theorem pairsAux_eq :
    ∀ (vs : List Nat) (acc : List (Nat × Nat)),
      pairsAux vs acc = (pairsSpec vs).map (acc.reverse ++ ·)
  | [], acc => by simp [pairsAux, pairsSpec]
  | [_], _ => rfl
  | r :: m :: rest, acc => by
    rw [pairsAux, pairsAux_eq rest, pairsSpec]
    cases pairsSpec rest <;> simp

theorem pairs_eq (vs : List Nat) : pairs vs = pairsSpec vs := by
  rw [pairs, pairsAux_eq]
  cases pairsSpec vs <;> simp

theorem pairsSpec_unpairs : ∀ es : List (Nat × Nat), pairsSpec (unpairs es) = some es
  | [] => rfl
  | e :: es => by simp [unpairs, pairsSpec, pairsSpec_unpairs es]

theorem pairs_unpairs (es : List (Nat × Nat)) : pairs (unpairs es) = some es := by
  rw [pairs_eq]; exact pairsSpec_unpairs es

theorem unpairs_of_pairsSpec :
    ∀ (vs : List Nat) (es : List (Nat × Nat)), pairsSpec vs = some es → unpairs es = vs
  | [], es, h => by rw [pairsSpec] at h; cases h; rfl
  | [_], _, h => by cases h
  | r :: m :: rest, es, h => by
    rw [pairsSpec] at h
    cases hr : pairsSpec rest with
    | none => rw [hr] at h; cases h
    | some fs =>
      rw [hr] at h
      cases h
      rw [unpairs, unpairs_of_pairsSpec rest fs hr]

theorem unpairs_of_pairs (vs : List Nat) (es : List (Nat × Nat)) (h : pairs vs = some es) :
    unpairs es = vs := by
  rw [pairs_eq] at h
  exact unpairs_of_pairsSpec vs es h

theorem length_unpairs : ∀ es : List (Nat × Nat), (unpairs es).length = 2 * es.length
  | [] => rfl
  | e :: es => by simp only [unpairs, List.length_cons, length_unpairs es]; omega

theorem mem_unpairs {es : List (Nat × Nat)} {e : Nat × Nat} (he : e ∈ es) :
    e.1 ∈ unpairs es ∧ e.2 ∈ unpairs es := by
  induction es with
  | nil => cases he
  | cons f es ih =>
    rcases List.mem_cons.mp he with rfl | he
    · simp [unpairs]
    · have := ih he
      exact ⟨List.mem_cons_of_mem _ (List.mem_cons_of_mem _ this.1),
        List.mem_cons_of_mem _ (List.mem_cons_of_mem _ this.2)⟩

/-- `mult.bin`. -/
def decodeEntries (bs : List UInt8) : Option (List (Nat × Nat)) :=
  match decodeWords bs with
  | some vs => pairs vs
  | none => none

def encodeEntries (es : List (Nat × Nat)) : List UInt8 := encodeWords (unpairs es)

theorem decodeEntries_some {bs : List UInt8} {es : List (Nat × Nat)}
    (h : decodeEntries bs = some es) : decodeWords bs = some (unpairs es) := by
  unfold decodeEntries at h
  cases hd : decodeWords bs with
  | none => rw [hd] at h; cases h
  | some vs =>
    rw [hd] at h
    dsimp only at h
    rw [unpairs_of_pairs vs es h]

theorem decodeEntries_encode (es : List (Nat × Nat))
    (h : ∀ e ∈ es, e.1 < 2 ^ 32 ∧ e.2 < 2 ^ 32) : decodeEntries (encodeEntries es) = some es := by
  have hw : ∀ v ∈ unpairs es, v < 2 ^ 32 := by
    intro v hv
    induction es with
    | nil => cases hv
    | cons f es ih =>
      simp only [unpairs, List.mem_cons] at hv
      rcases hv with rfl | rfl | hv
      · exact (h f List.mem_cons_self).1
      · exact (h f List.mem_cons_self).2
      · exact ih (fun e he => h e (List.mem_cons_of_mem _ he)) hv
  unfold decodeEntries encodeEntries
  rw [decodeWords_encode _ hw]
  exact pairs_unpairs es

/-- **Canonical bytes of `mult.bin`.** -/
theorem encode_of_decodeEntries (bs : List UInt8) (es : List (Nat × Nat))
    (h : decodeEntries bs = some es) : encodeEntries es = bs :=
  encode_of_decodeWords bs _ (decodeEntries_some h)

/-- Two byte strings that decode to the same entries are equal. -/
theorem decodeEntries_inj (bs bs' : List UInt8) (es : List (Nat × Nat))
    (h : decodeEntries bs = some es) (h' : decodeEntries bs' = some es) : bs = bs' := by
  rw [← encode_of_decodeEntries bs es h, ← encode_of_decodeEntries bs' es h']

theorem decodeEntries_length (bs : List UInt8) (es : List (Nat × Nat))
    (h : decodeEntries bs = some es) : bs.length = 8 * es.length := by
  rw [decodeWords_length bs _ (decodeEntries_some h), length_unpairs]
  omega

theorem decodeEntries_lt (bs : List UInt8) (es : List (Nat × Nat))
    (h : decodeEntries bs = some es) : ∀ e ∈ es, e.1 < 2 ^ 32 ∧ e.2 < 2 ^ 32 := by
  intro e he
  have hl := decodeWords_lt bs _ (decodeEntries_some h)
  exact ⟨hl _ (mem_unpairs he).1, hl _ (mem_unpairs he).2⟩

/-! ### `meta.bin`: 12 words -/

/-- "cvfb", little endian. -/
def MAGIC0 : Nat := 0x62667663
/-- "f16" and the format version byte 1, little endian. -/
def MAGIC1 : Nat := 0x01363166

/-- The decoded `meta.bin`: claim length, entry count, the 8 commitment words. -/
structure Meta where
  n : Nat
  d : Nat
  commit : List Nat
deriving DecidableEq, Repr

def decodeMeta (bs : List UInt8) : Option Meta :=
  match decodeWords bs with
  | some (m0 :: m1 :: n :: d :: ws) =>
    if m0 = MAGIC0 ∧ m1 = MAGIC1 ∧ ws.length = 8 then some ⟨n, d, ws⟩ else none
  | _ => none

def metaWords (m : Meta) : List Nat := MAGIC0 :: MAGIC1 :: m.n :: m.d :: m.commit

def encodeMeta (m : Meta) : List UInt8 := encodeWords (metaWords m)

theorem decodeMeta_some {bs : List UInt8} {m : Meta} (h : decodeMeta bs = some m) :
    decodeWords bs = some (metaWords m) ∧ m.commit.length = 8 := by
  unfold decodeMeta at h
  cases hd : decodeWords bs with
  | none => rw [hd] at h; cases h
  | some vs =>
    rw [hd] at h
    match vs, h with
    | [], h => cases h
    | [_], h => cases h
    | [_, _], h => cases h
    | [_, _, _], h => cases h
    | m0 :: m1 :: n :: d :: ws, h =>
      dsimp only at h
      by_cases hc : m0 = MAGIC0 ∧ m1 = MAGIC1 ∧ ws.length = 8
      · rw [ite_eq_left hc] at h
        cases h
        obtain ⟨rfl, rfl, hl⟩ := hc
        exact ⟨rfl, hl⟩
      · rw [ite_eq_right hc] at h
        cases h

/-- **Canonical bytes of `meta.bin`.** -/
theorem encode_of_decodeMeta (bs : List UInt8) (m : Meta) (h : decodeMeta bs = some m) :
    encodeMeta m = bs :=
  encode_of_decodeWords bs _ (decodeMeta_some h).1

theorem decodeMeta_inj (bs bs' : List UInt8) (m : Meta) (h : decodeMeta bs = some m)
    (h' : decodeMeta bs' = some m) : bs = bs' := by
  rw [← encode_of_decodeMeta bs m h, ← encode_of_decodeMeta bs' m h']

theorem decodeMeta_length (bs : List UInt8) (m : Meta) (h : decodeMeta bs = some m) :
    bs.length = 48 := by
  have ⟨hw, hc⟩ := decodeMeta_some h
  rw [decodeWords_length bs _ hw, metaWords]
  simp [hc]

theorem decodeMeta_encode (m : Meta) (hn : m.n < 2 ^ 32) (hd : m.d < 2 ^ 32)
    (hc : m.commit.length = 8) (hcw : ∀ w ∈ m.commit, w < 2 ^ 32) :
    decodeMeta (encodeMeta m) = some m := by
  have hall : ∀ v ∈ metaWords m, v < 2 ^ 32 := by
    intro v hv
    simp only [metaWords, List.mem_cons] at hv
    rcases hv with rfl | rfl | rfl | rfl | hv
    · decide
    · decide
    · exact hn
    · exact hd
    · exact hcw v hv
  unfold decodeMeta encodeMeta
  rw [decodeWords_encode _ hall]
  obtain ⟨n, d, commit⟩ := m
  simp [metaWords, hc]

end ZkResearch.Bytes
