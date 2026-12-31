/-
The byte-level verifier of `cvf-bf16 verify-fn` for any bf16 table that maps codes to codes, and
its instances for `exp` and `sigmoid` (Phase 4, Priority A) and for `cos` and `sin` (Phase 18). The
same decision as `decideBytes` (`ZkResearch.Bf16Verifier`, SiLU), with the table and its pinned
commitment as parameters:
`decideBytesFn tbl hex words commitArg req claim metaB mult αs`. The SiLU verifier is left as it
was.

Theorems, for every table `tbl` with `∀ j < 2^16, tbl j < 2^16` (the same statements as for SiLU):
* `decideBytesFn_sound`: if the request and the claim decode to codes xs and ys with
  ys ≠ xs.map tbl, at most a 2^-128 fraction of the p^3 challenge triples is accepted;
* `decideBytesFn_sound'`: acceptance on more than a 2^-128 fraction implies that both decode and
  ys = xs.map tbl;
* `decideBytesFn_unique_whp`: two accepted proofs for one request and claim are byte for byte
  equal;
* `decideBytesFn_lengths`: an accepted call has a 48-byte meta.bin and request, claim and
  mult.bin lengths that match its declared sizes;
* `decideBytesFn_rejects_zero_mult`: an entry of multiplicity 0 is always rejected (R01).
`decideBytesExp`, `decideBytesSig`, `decideBytesCos` and `decideBytesSin` are the instances, with the
SHA-256 of the canonical table files that `cvf-bf16 dump-table-fn exp|sigmoid|cos|sin` writes. Each
has the same five theorems.

What the theorems do not cover: that `verifyFnCmd` reads the files into these byte lists, the OS
random source, the compiler.
-/
import ZkResearch.Bf16Verifier
import ZkResearch.Bf16Fns
import ZkResearch.Bf16Trig

namespace ZkResearch

/-- The framing checks: the commitment (the command-line argument and the proof's own) is the
pinned one, the declared sizes match the claim and the entry list, and the rows are strictly
increasing. -/
def fnFraming (hex : String) (words : List Nat) (commitArg : String) (xs : List Nat) (m : Bytes.Meta)
    (prf : LookupProof) : Framing :=
  { commitmentOK := commitArg == hex && m.commit == words
    sizeOK := m.n == xs.length && m.d == prf.length
    orderOK := rowsIncreasing prf }

/-- **The verdict of `cvf-bf16 verify-fn` on raw bytes**, for the table `tbl` pinned by `hex` and
`words`, at challenges αs. -/
def decideBytesFn (tbl : Nat → Nat) (hex : String) (words : List Nat) (commitArg : String)
    (req claim metaB mult : List UInt8) (αs : List (Fin GP)) : Bool :=
  match Bytes.decodeCodes req, Bytes.decodeCodes claim, Bytes.decodeMeta metaB,
    Bytes.decodeEntries mult with
  | some xs, some ys, some m, some prf =>
    decisionF tbl (fnFraming hex words commitArg xs m prf) xs ys prf αs
  | _, _, _, _ => false

section Generic

variable {tbl : Nat → Nat} {hex : String} {words : List Nat}

theorem decideBytesFn_true {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytesFn tbl hex words commitArg req claim metaB mult αs = true) :
    ∃ xs ys m prf, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some ys ∧
      Bytes.decodeMeta metaB = some m ∧ Bytes.decodeEntries mult = some prf ∧
      decisionF tbl (fnFraming hex words commitArg xs m prf) xs ys prf αs = true := by
  unfold decideBytesFn at h
  cases hx : Bytes.decodeCodes req with
  | none => rw [hx] at h; cases h
  | some xs =>
    cases hy : Bytes.decodeCodes claim with
    | none => rw [hx, hy] at h; cases h
    | some ys =>
      cases hm : Bytes.decodeMeta metaB with
      | none => rw [hx, hy, hm] at h; cases h
      | some m =>
        cases he : Bytes.decodeEntries mult with
        | none => rw [hx, hy, hm, he] at h; cases h
        | some prf =>
          rw [hx, hy, hm, he] at h
          exact ⟨xs, ys, m, prf, rfl, rfl, rfl, rfl, h⟩

theorem decideBytesFn_eq (commitArg : String) (req claim metaB mult : List UInt8) (xs ys : List Nat)
    (m : Bytes.Meta) (prf : LookupProof) (hx : Bytes.decodeCodes req = some xs)
    (hy : Bytes.decodeCodes claim = some ys) (hm : Bytes.decodeMeta metaB = some m)
    (he : Bytes.decodeEntries mult = some prf) :
    decideBytesFn tbl hex words commitArg req claim metaB mult =
      decisionF tbl (fnFraming hex words commitArg xs m prf) xs ys prf := by
  funext αs
  simp only [decideBytesFn, hx, hy, hm, he]

theorem decideBytesFn_count_zero (commitArg : String) (req claim metaB mult : List UInt8)
    (h : ∀ αs, decideBytesFn tbl hex words commitArg req claim metaB mult αs = false) :
    ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim metaB mult)).length = 0 := by
  rw [List.length_eq_zero_iff, List.filter_eq_nil_iff]
  intro αs _
  simp [h αs]

/-- **End-to-end soundness over raw bytes**, for any table that maps codes to codes. -/
theorem decideBytesFn_sound (htbl : ∀ j, j < CODES → tbl j < CODES) (commitArg : String)
    (req claim metaB mult : List UInt8) (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs)
    (hy : Bytes.decodeCodes claim = some ys) (hwrong : ys ≠ xs.map tbl) :
    ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim metaB mult)).length * 2 ^ 128 ≤ GP ^ 3 := by
  cases hm : Bytes.decodeMeta metaB with
  | none =>
    rw [decideBytesFn_count_zero commitArg req claim metaB mult
      (fun αs => by simp [decideBytesFn, hx, hy, hm])]
    exact Nat.zero_le _
  | some m =>
    cases he : Bytes.decodeEntries mult with
    | none =>
      rw [decideBytesFn_count_zero commitArg req claim metaB mult
        (fun αs => by simp [decideBytesFn, hx, hy, hm, he])]
      exact Nat.zero_le _
    | some prf =>
      rw [decideBytesFn_eq commitArg req claim metaB mult xs ys m prf hx hy hm he]
      by_cases hlen : xs.length = ys.length
      · obtain ⟨i, hi, hiy, hne⟩ := ne_map_index tbl xs ys hlen hwrong
        exact decisionF_sound htbl _ xs ys prf i hi hiy hne
      · have hnil : (tuples (List.finRange GP) 3).filter
            (decisionF tbl (fnFraming hex words commitArg xs m prf) xs ys prf) = [] := by
          apply List.filter_eq_nil_iff.mpr
          intro αs _
          simp [decisionF_false_of_length _ xs ys prf αs hlen]
        rw [hnil]
        exact Nat.zero_le _

/-- The contrapositive: acceptance on more than a 2^-128 fraction of the challenge triples means
the request and the claim decode, and the claim is the table applied to the request. -/
theorem decideBytesFn_sound' (htbl : ∀ j, j < CODES → tbl j < CODES) (commitArg : String)
    (req claim metaB mult : List UInt8)
    (h : GP ^ 3 < ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim metaB mult)).length * 2 ^ 128) :
    ∃ xs, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some (xs.map tbl) := by
  have hpos : 0 < ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim metaB mult)).length := by
    apply Nat.pos_of_ne_zero
    intro h0
    rw [h0, Nat.zero_mul] at h
    exact Nat.not_lt_zero _ h
  obtain ⟨αs, hαs⟩ := List.exists_mem_of_length_pos hpos
  obtain ⟨xs, ys, m, prf, hx, hy, hm, he, _⟩ := decideBytesFn_true (List.mem_filter.mp hαs).2
  refine ⟨xs, hx, ?_⟩
  rw [hy]
  apply congrArg some
  apply Classical.byContradiction
  intro hne
  exact absurd (decideBytesFn_sound htbl commitArg req claim metaB mult xs ys hx hy hne)
    (Nat.not_le.mpr h)

/-- An accepted call has a 48-byte `meta.bin`, and request, claim and `mult.bin` lengths that
match the sizes it declares. -/
theorem decideBytesFn_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytesFn tbl hex words commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d := by
  obtain ⟨xs, ys, m, prf, hx, hy, hm, he, hd⟩ := decideBytesFn_true h
  have hd' := hd
  simp only [decisionF, fnFraming, Bool.and_eq_true, beq_iff_eq] at hd'
  obtain ⟨⟨⟨⟨_, ⟨hn, hdd⟩⟩, _⟩, _⟩, hv⟩ := hd'
  have hlen : xs.length = ys.length := by
    simp only [verifyF, hsGuards, Bool.and_eq_true, decide_eq_true_eq] at hv
    exact hv.1.1.1.1
  refine ⟨m, hm, Bytes.decodeMeta_length metaB m hm, ?_, ?_, ?_⟩
  · rw [Bytes.decodeCodes_length req xs hx, hn]
  · rw [Bytes.decodeCodes_length claim ys hy, hn, hlen]
  · rw [Bytes.decodeEntries_length mult prf he, hdd]

/-- R01 at the byte level: an entry of multiplicity 0 is always rejected. -/
theorem decideBytesFn_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytesFn tbl hex words commitArg req claim metaB mult αs = false := by
  cases h : decideBytesFn tbl hex words commitArg req claim metaB mult αs with
  | false => rfl
  | true =>
    obtain ⟨xs, ys, m, prf', _, _, _, he', hd⟩ := decideBytesFn_true h
    rw [he] at he'
    cases he'
    rw [decisionF_rejects_zero_mult _ xs ys prf αs j hj] at hd
    cases hd

/-- **Byte-level uniqueness of the proof**: for a fixed commitment, request and claim, two proofs
each accepted on more than a 2^-128 fraction of the challenge triples are byte for byte equal. -/
theorem decideBytesFn_unique_whp (htbl : ∀ j, j < CODES → tbl j < CODES) (commitArg : String)
    (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 < ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim metaB mult)).length * 2 ^ 128)
    (hq : GP ^ 3 < ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim metaB' mult')).length * 2 ^ 128) :
    metaB = metaB' ∧ mult = mult' := by
  have pos : ∀ (mb mu : List UInt8), GP ^ 3 < ((tuples (List.finRange GP) 3).filter
      (decideBytesFn tbl hex words commitArg req claim mb mu)).length * 2 ^ 128 →
      ∃ αs, decideBytesFn tbl hex words commitArg req claim mb mu αs = true := by
    intro mb mu hh
    have hpos : 0 < ((tuples (List.finRange GP) 3).filter
        (decideBytesFn tbl hex words commitArg req claim mb mu)).length := by
      apply Nat.pos_of_ne_zero
      intro h0
      rw [h0, Nat.zero_mul] at hh
      exact Nat.not_lt_zero _ hh
    obtain ⟨αs, hαs⟩ := List.exists_mem_of_length_pos hpos
    exact ⟨αs, (List.mem_filter.mp hαs).2⟩
  obtain ⟨αs, hpa⟩ := pos metaB mult hp
  obtain ⟨βs, hqa⟩ := pos metaB' mult' hq
  obtain ⟨xs, ys, m, prf, hx, hy, hm, he, hd⟩ := decideBytesFn_true hpa
  obtain ⟨xs', ys', m', prf', hx', hy', hm', he', hd'⟩ := decideBytesFn_true hqa
  rw [hx] at hx'
  rw [hy] at hy'
  cases hx'
  cases hy'
  have hfr := hd
  have hfr' := hd'
  simp only [decisionF, fnFraming, Bool.and_eq_true, beq_iff_eq] at hfr hfr'
  obtain ⟨⟨⟨⟨⟨_, hc⟩, ⟨hn, hdd⟩⟩, ho⟩, _⟩, _⟩ := hfr
  obtain ⟨⟨⟨⟨⟨_, hc'⟩, ⟨hn', hdd'⟩⟩, ho'⟩, _⟩, _⟩ := hfr'
  rw [decideBytesFn_eq commitArg req claim metaB mult xs ys m prf hx hy hm he] at hp
  rw [decideBytesFn_eq commitArg req claim metaB' mult' xs ys m' prf' hx hy hm' he'] at hq
  have hprf : prf = prf' := decisionF_unique_whp htbl _ _ xs ys prf prf'
    (rowsIncreasing_pairwise prf ho) (rowsIncreasing_pairwise prf' ho') hp hq
  subst hprf
  have hmm : m = m' := by
    obtain ⟨n, d, c⟩ := m
    obtain ⟨n', d', c'⟩ := m'
    simp only at hc hc' hn hn' hdd hdd'
    rw [hc, hc', hn, hn', hdd, hdd']
  subst hmm
  exact ⟨Bytes.decodeMeta_inj metaB metaB' m hm hm', Bytes.decodeEntries_inj mult mult' prf he he'⟩

end Generic

/-! ### The exp and sigmoid instances -/

theorem expTable_code (j : Nat) (_ : j < CODES) : Bf16.expTable j < CODES := Bf16.expTable_lt j

theorem sigTable_code (j : Nat) (_ : j < CODES) : Bf16.sigTable j < CODES := Bf16.sigTable_lt j

/-- SHA-256 of the bytes `cvf-bf16 dump-table-fn exp` writes. -/
def expPinnedHex : String := "32dba5d43cb6dd12370549d0a319cf7b8e1ec6f03a123692228ef203cd4ce0b1"

/-- The same 32 bytes as 8 little-endian words, as they appear in `meta.bin`. -/
def expPinnedWords : List Nat :=
  [3567639346, 316519996, 3494446391, 2077170083, 4039515790, 2453017146, 66227746, 2984266957]

/-- SHA-256 of the bytes `cvf-bf16 dump-table-fn sigmoid` writes. -/
def sigPinnedHex : String := "55256ef37ee868474b03a992a6c1a29e8546f3734e6e9ef6780243a0994af3c3"

/-- The same 32 bytes as 8 little-endian words. -/
def sigPinnedWords : List Nat :=
  [4084082005, 1198057598, 2460549963, 2661466534, 1945323141, 4137578062, 2688746104, 3287501465]

/-- The verdict of `cvf-bf16 verify-fn exp`. -/
def decideBytesExp : String → List UInt8 → List UInt8 → List UInt8 → List UInt8 → List (Fin GP) → Bool :=
  decideBytesFn Bf16.expTable expPinnedHex expPinnedWords

/-- The verdict of `cvf-bf16 verify-fn sigmoid`. -/
def decideBytesSig : String → List UInt8 → List UInt8 → List UInt8 → List UInt8 → List (Fin GP) → Bool :=
  decideBytesFn Bf16.sigTable sigPinnedHex sigPinnedWords

theorem decideBytesExp_sound (commitArg : String) (req claim metaB mult : List UInt8)
    (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs) (hy : Bytes.decodeCodes claim = some ys)
    (hwrong : ys ≠ xs.map Bf16.expTable) :
    ((tuples (List.finRange GP) 3).filter (decideBytesExp commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3 :=
  decideBytesFn_sound expTable_code commitArg req claim metaB mult xs ys hx hy hwrong

theorem decideBytesExp_sound' (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesExp commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some (xs.map Bf16.expTable) :=
  decideBytesFn_sound' expTable_code commitArg req claim metaB mult h

theorem decideBytesExp_unique_whp (commitArg : String) (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesExp commitArg req claim metaB mult)).length *
        2 ^ 128)
    (hq : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesExp commitArg req claim metaB' mult')).length *
        2 ^ 128) :
    metaB = metaB' ∧ mult = mult' :=
  decideBytesFn_unique_whp expTable_code commitArg req claim metaB mult metaB' mult' hp hq

theorem decideBytesExp_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytesExp commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d :=
  decideBytesFn_lengths h

theorem decideBytesExp_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytesExp commitArg req claim metaB mult αs = false :=
  decideBytesFn_rejects_zero_mult commitArg req claim metaB mult αs prf he j hj

theorem decideBytesSig_sound (commitArg : String) (req claim metaB mult : List UInt8)
    (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs) (hy : Bytes.decodeCodes claim = some ys)
    (hwrong : ys ≠ xs.map Bf16.sigTable) :
    ((tuples (List.finRange GP) 3).filter (decideBytesSig commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3 :=
  decideBytesFn_sound sigTable_code commitArg req claim metaB mult xs ys hx hy hwrong

theorem decideBytesSig_sound' (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSig commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some (xs.map Bf16.sigTable) :=
  decideBytesFn_sound' sigTable_code commitArg req claim metaB mult h

theorem decideBytesSig_unique_whp (commitArg : String) (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSig commitArg req claim metaB mult)).length *
        2 ^ 128)
    (hq : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSig commitArg req claim metaB' mult')).length *
        2 ^ 128) :
    metaB = metaB' ∧ mult = mult' :=
  decideBytesFn_unique_whp sigTable_code commitArg req claim metaB mult metaB' mult' hp hq

theorem decideBytesSig_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytesSig commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d :=
  decideBytesFn_lengths h

theorem decideBytesSig_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytesSig commitArg req claim metaB mult αs = false :=
  decideBytesFn_rejects_zero_mult commitArg req claim metaB mult αs prf he j hj


/-! ### The cos and sin instances (Phase 18)

The tables are `Bf16.cosTable` and `Bf16.sinTable`, whose distance from the real functions is
`ZkReal.cosTable_correct` and `ZkReal.sinTable_correct`. -/

theorem trigEntry_lt (e : Option (Bool × Nat × Nat × Nat)) : Bf16.trigEntry e < CODES := by
  unfold Bf16.trigEntry
  split
  · rename_i neg lo hi W
    have hm : min (Bf16.rnMag lo W) 0x7F80 ≤ 0x7F80 := Nat.min_le_right _ _
    have hs : (if neg = true then 32768 else 0) ≤ 32768 := by split <;> decide
    simp only [CODES]
    omega
  · decide

theorem cosTable_code (j : Nat) (_ : j < CODES) : Bf16.cosTable j < CODES := by
  unfold Bf16.cosTable
  split
  · decide
  split
  · decide
  split
  · decide
  split
  · decide
  exact trigEntry_lt _

theorem sinTable_code (j : Nat) (hj : j < CODES) : Bf16.sinTable j < CODES := by
  unfold Bf16.sinTable
  split
  · decide
  split
  · decide
  split
  · decide
  split
  · exact hj
  exact trigEntry_lt _

/-- SHA-256 of the bytes `cvf-bf16 dump-table-fn cos` writes. -/
def cosPinnedHex : String := "ee823fe3de668243ab12d50cada6744af2a90d6cddcc80682bd69a37952c2916"

/-- The same 32 bytes as 8 little-endian words. -/
def cosPinnedWords : List Nat :=
  [3812590318, 1132619486, 215290539, 1249158829, 1812834802, 1753271517, 932894251, 371797141]

/-- SHA-256 of the bytes `cvf-bf16 dump-table-fn sin` writes. -/
def sinPinnedHex : String := "68796bb5bbcbff222f135386dbba3f75cbc0820e610379a03de6c7d6558992bb"

/-- The same 32 bytes as 8 little-endian words. -/
def sinPinnedWords : List Nat :=
  [3043719528, 587189179, 2253591343, 1967110875, 243450059, 2692285281, 3603424829, 3146942805]

/-- The verdict of `cvf-bf16 verify-fn cos`. -/
def decideBytesCos : String → List UInt8 → List UInt8 → List UInt8 → List UInt8 → List (Fin GP) → Bool :=
  decideBytesFn Bf16.cosTable cosPinnedHex cosPinnedWords

/-- The verdict of `cvf-bf16 verify-fn sin`. -/
def decideBytesSin : String → List UInt8 → List UInt8 → List UInt8 → List UInt8 → List (Fin GP) → Bool :=
  decideBytesFn Bf16.sinTable sinPinnedHex sinPinnedWords

theorem decideBytesCos_sound (commitArg : String) (req claim metaB mult : List UInt8)
    (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs) (hy : Bytes.decodeCodes claim = some ys)
    (hwrong : ys ≠ xs.map Bf16.cosTable) :
    ((tuples (List.finRange GP) 3).filter (decideBytesCos commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3 :=
  decideBytesFn_sound cosTable_code commitArg req claim metaB mult xs ys hx hy hwrong

theorem decideBytesCos_sound' (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesCos commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some (xs.map Bf16.cosTable) :=
  decideBytesFn_sound' cosTable_code commitArg req claim metaB mult h

theorem decideBytesCos_unique_whp (commitArg : String) (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesCos commitArg req claim metaB mult)).length *
        2 ^ 128)
    (hq : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesCos commitArg req claim metaB' mult')).length *
        2 ^ 128) :
    metaB = metaB' ∧ mult = mult' :=
  decideBytesFn_unique_whp cosTable_code commitArg req claim metaB mult metaB' mult' hp hq

theorem decideBytesCos_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytesCos commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d :=
  decideBytesFn_lengths h

theorem decideBytesCos_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytesCos commitArg req claim metaB mult αs = false :=
  decideBytesFn_rejects_zero_mult commitArg req claim metaB mult αs prf he j hj

theorem decideBytesSin_sound (commitArg : String) (req claim metaB mult : List UInt8)
    (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs) (hy : Bytes.decodeCodes claim = some ys)
    (hwrong : ys ≠ xs.map Bf16.sinTable) :
    ((tuples (List.finRange GP) 3).filter (decideBytesSin commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3 :=
  decideBytesFn_sound sinTable_code commitArg req claim metaB mult xs ys hx hy hwrong

theorem decideBytesSin_sound' (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSin commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some (xs.map Bf16.sinTable) :=
  decideBytesFn_sound' sinTable_code commitArg req claim metaB mult h

theorem decideBytesSin_unique_whp (commitArg : String) (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSin commitArg req claim metaB mult)).length *
        2 ^ 128)
    (hq : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytesSin commitArg req claim metaB' mult')).length *
        2 ^ 128) :
    metaB = metaB' ∧ mult = mult' :=
  decideBytesFn_unique_whp sinTable_code commitArg req claim metaB mult metaB' mult' hp hq

theorem decideBytesSin_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytesSin commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d :=
  decideBytesFn_lengths h

theorem decideBytesSin_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytesSin commitArg req claim metaB mult αs = false :=
  decideBytesFn_rejects_zero_mult commitArg req claim metaB mult αs prf he j hj

end ZkResearch
