/-
`cvf-bf16 verify` as one pure function of the bytes it reads (Phase 4, Step 4.1).

`decideBytes commitArg req claim metaB mult αs` is the verdict `CvfBf16.verifyCmd` prints: it
decodes `request.bin`, `claimed.bin`, `proof/meta.bin` and `proof/mult.bin` with the proved
decoders of `Bytes.lean`, sets the framing (`bf16Framing`: pinned commitment, declared sizes,
strictly increasing rows) and runs `decisionF Bf16.siluTable` at the challenges αs. The
executable draws three challenges from the OS random source and accepts iff this is `true`.

Proved here, for every input byte string:
* `decideBytes_sound`: if the request and the claim decode to codes xs and ys with
  ys ≠ xs.map siluTable, at most a 2^-128 fraction of the p^3 challenge triples is accepted;
  `decideBytes_sound'`: acceptance on more than a 2^-128 fraction implies that both decode and
  ys = xs.map siluTable;
* `decideBytes_unique_whp`: for a fixed request and claim, two proof byte strings
  (meta.bin, mult.bin) each accepted on more than a 2^-128 fraction are byte for byte equal;
* `decideBytes_lengths`: an accepted call has a 48-byte meta.bin and request, claim and mult.bin
  lengths fixed by the declared n and d (truncation and trailing bytes are rejected);
* `decideBytes_rejects_zero_mult`: an entry of multiplicity 0 is always rejected (R01).
What the theorems do not cover: that `verifyCmd` reads the files into these byte lists
(`IO.FS.readBinFile`), the OS random source, the compiler.
-/
import ZkResearch.TableLookup
import ZkResearch.Bf16
import ZkResearch.Bytes

namespace ZkResearch

/-- `cvf-bf16`'s table maps codes to codes. -/
theorem siluTable_code (j : Nat) (_ : j < CODES) : Bf16.siluTable j < CODES := Bf16.siluTable_lt j

/-- SHA-256 of the bytes `cvf-bf16 dump-table` writes (the canonical table file, the "model"). -/
def bf16PinnedHex : String := "141dd7093219d834ad26b47616bf3cb7c5205f9949370d075305e2aeef6a3146"

/-- The same 32 bytes as 8 little-endian words, as they appear in `meta.bin`. -/
def bf16PinnedWords : List Nat :=
  [165092628, 886577458, 1991517869, 3074211606, 2573148357, 118306633, 2934048083, 1177643759]

/-- The framing checks of `cvf-bf16 verify`: the commitment (the command-line argument and the
proof's own) is the pinned one, the declared sizes match the claim and the entry list, and the
rows are strictly increasing. -/
def bf16Framing (commitArg : String) (xs : List Nat) (m : Bytes.Meta) (prf : LookupProof) :
    Framing :=
  { commitmentOK := commitArg == bf16PinnedHex && m.commit == bf16PinnedWords
    sizeOK := m.n == xs.length && m.d == prf.length
    orderOK := rowsIncreasing prf }

/-- **The verdict of `cvf-bf16 verify` on raw bytes**, at challenges αs. -/
def decideBytes (commitArg : String) (req claim metaB mult : List UInt8) (αs : List (Fin GP)) :
    Bool :=
  match Bytes.decodeCodes req, Bytes.decodeCodes claim, Bytes.decodeMeta metaB,
    Bytes.decodeEntries mult with
  | some xs, some ys, some m, some prf =>
    decisionF Bf16.siluTable (bf16Framing commitArg xs m prf) xs ys prf αs
  | _, _, _, _ => false

/-- An accepted call decodes, and its decision is `decisionF` on what it decodes to. -/
theorem decideBytes_true {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytes commitArg req claim metaB mult αs = true) :
    ∃ xs ys m prf, Bytes.decodeCodes req = some xs ∧ Bytes.decodeCodes claim = some ys ∧
      Bytes.decodeMeta metaB = some m ∧ Bytes.decodeEntries mult = some prf ∧
      decisionF Bf16.siluTable (bf16Framing commitArg xs m prf) xs ys prf αs = true := by
  unfold decideBytes at h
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

/-- When the proof files decode, the bytes-level decision is `decisionF` as a function of the
challenges. -/
theorem decideBytes_eq (commitArg : String) (req claim metaB mult : List UInt8) (xs ys : List Nat)
    (m : Bytes.Meta) (prf : LookupProof) (hx : Bytes.decodeCodes req = some xs)
    (hy : Bytes.decodeCodes claim = some ys) (hm : Bytes.decodeMeta metaB = some m)
    (he : Bytes.decodeEntries mult = some prf) :
    decideBytes commitArg req claim metaB mult =
      decisionF Bf16.siluTable (bf16Framing commitArg xs m prf) xs ys prf := by
  funext αs
  simp only [decideBytes, hx, hy, hm, he]

/-- If any of the four files does not decode, nothing is accepted. -/
theorem decideBytes_count_zero (commitArg : String) (req claim metaB mult : List UInt8)
    (h : ∀ αs, decideBytes commitArg req claim metaB mult αs = false) :
    ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length = 0 := by
  rw [List.length_eq_zero_iff, List.filter_eq_nil_iff]
  intro αs _
  simp [h αs]

theorem ne_map_index (f : Nat → Nat) (xs ys : List Nat) (hlen : xs.length = ys.length)
    (hne : ys ≠ xs.map f) : ∃ i, ∃ (hi : i < xs.length) (hiy : i < ys.length), ys[i] ≠ f xs[i] := by
  apply Classical.byContradiction
  intro hall
  apply hne
  apply List.ext_getElem (by rw [List.length_map, hlen])
  intro i h1 h2
  rw [List.getElem_map]
  apply Classical.byContradiction
  intro hi
  exact hall ⟨i, by rw [hlen]; exact h1, h1, hi⟩

/-- **End-to-end soundness over raw bytes.** For any bytes, if the request and the claim decode to
codes xs and ys and the claim is not the table applied to the request (`ys ≠ xs.map siluTable`:
a wrong output at some position, or a length mismatch), then whatever the proof bytes and the
command-line commitment, at most a 2^-128 fraction of the p^3 challenge triples is accepted:
`#{(α₁, α₂, α₃) ∈ F_p^3 : decideBytes accepts} · 2^128 ≤ p^3`. -/
theorem decideBytes_sound (commitArg : String) (req claim metaB mult : List UInt8)
    (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs) (hy : Bytes.decodeCodes claim = some ys)
    (hwrong : ys ≠ xs.map Bf16.siluTable) :
    ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3 := by
  cases hm : Bytes.decodeMeta metaB with
  | none =>
    rw [decideBytes_count_zero commitArg req claim metaB mult
      (fun αs => by simp [decideBytes, hx, hy, hm])]
    exact Nat.zero_le _
  | some m =>
    cases he : Bytes.decodeEntries mult with
    | none =>
      rw [decideBytes_count_zero commitArg req claim metaB mult
        (fun αs => by simp [decideBytes, hx, hy, hm, he])]
      exact Nat.zero_le _
    | some prf =>
      rw [decideBytes_eq commitArg req claim metaB mult xs ys m prf hx hy hm he]
      by_cases hlen : xs.length = ys.length
      · obtain ⟨i, hi, hiy, hne⟩ := ne_map_index Bf16.siluTable xs ys hlen hwrong
        exact decisionF_sound siluTable_code _ xs ys prf i hi hiy hne
      · have hnil : (tuples (List.finRange GP) 3).filter
            (decisionF Bf16.siluTable (bf16Framing commitArg xs m prf) xs ys prf) = [] := by
          apply List.filter_eq_nil_iff.mpr
          intro αs _
          simp [decisionF_false_of_length _ xs ys prf αs hlen]
        rw [hnil]
        exact Nat.zero_le _

/-- The contrapositive: a call accepted on more than a 2^-128 fraction of the challenge triples
has a request and a claim that decode, and the claim is the table applied to the request. -/
theorem decideBytes_sound' (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map Bf16.siluTable) := by
  have hpos : 0 < ((tuples (List.finRange GP) 3).filter
      (decideBytes commitArg req claim metaB mult)).length := by
    apply Nat.pos_of_ne_zero
    intro h0
    rw [h0, Nat.zero_mul] at h
    exact Nat.not_lt_zero _ h
  obtain ⟨αs, hαs⟩ := List.exists_mem_of_length_pos hpos
  obtain ⟨xs, ys, m, prf, hx, hy, hm, he, _⟩ := decideBytes_true (List.mem_filter.mp hαs).2
  refine ⟨xs, hx, ?_⟩
  rw [hy]
  apply congrArg some
  apply Classical.byContradiction
  intro hne
  exact absurd (decideBytes_sound commitArg req claim metaB mult xs ys hx hy hne)
    (Nat.not_le.mpr h)

/-- An accepted call has a 48-byte `meta.bin`; the request and the claim are 4 · n bytes and
`mult.bin` is 8 · d bytes for the n and d that `meta.bin` declares. So truncated files and
trailing bytes are rejected. -/
theorem decideBytes_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytes commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d := by
  obtain ⟨xs, ys, m, prf, hx, hy, hm, he, hd⟩ := decideBytes_true h
  have hd' := hd
  simp only [decisionF, bf16Framing, Bool.and_eq_true, beq_iff_eq] at hd'
  obtain ⟨⟨⟨⟨_, ⟨hn, hdd⟩⟩, _⟩, _⟩, hv⟩ := hd'
  have hlen : xs.length = ys.length := by
    simp only [verifyF, hsGuards, Bool.and_eq_true, decide_eq_true_eq] at hv
    exact hv.1.1.1.1
  refine ⟨m, hm, Bytes.decodeMeta_length metaB m hm, ?_, ?_, ?_⟩
  · rw [Bytes.decodeCodes_length req xs hx, hn]
  · rw [Bytes.decodeCodes_length claim ys hy, hn, hlen]
  · rw [Bytes.decodeEntries_length mult prf he, hdd]

/-- R01 at the byte level: a `mult.bin` with an entry of multiplicity 0 is always rejected. -/
theorem decideBytes_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytes commitArg req claim metaB mult αs = false := by
  cases h : decideBytes commitArg req claim metaB mult αs with
  | false => rfl
  | true =>
    obtain ⟨xs, ys, m, prf', _, _, _, he', hd⟩ := decideBytes_true h
    rw [he] at he'
    cases he'
    rw [decisionF_rejects_zero_mult _ xs ys prf αs j hj] at hd
    cases hd

/-- **Byte-level uniqueness of the proof.** For a fixed command-line commitment, request and
claim, two proofs (meta.bin, mult.bin) that are each accepted on more than a 2^-128 fraction of
the challenge triples are byte for byte equal. -/
theorem decideBytes_unique_whp (commitArg : String) (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
        2 ^ 128)
    (hq : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB' mult')).length *
        2 ^ 128) :
    metaB = metaB' ∧ mult = mult' := by
  have pos : ∀ (mb mu : List UInt8), GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim mb mu)).length *
        2 ^ 128 → ∃ αs, decideBytes commitArg req claim mb mu αs = true := by
    intro mb mu hh
    have hpos : 0 < ((tuples (List.finRange GP) 3).filter
        (decideBytes commitArg req claim mb mu)).length := by
      apply Nat.pos_of_ne_zero
      intro h0
      rw [h0, Nat.zero_mul] at hh
      exact Nat.not_lt_zero _ hh
    obtain ⟨αs, hαs⟩ := List.exists_mem_of_length_pos hpos
    exact ⟨αs, (List.mem_filter.mp hαs).2⟩
  obtain ⟨αs, hpa⟩ := pos metaB mult hp
  obtain ⟨βs, hqa⟩ := pos metaB' mult' hq
  obtain ⟨xs, ys, m, prf, hx, hy, hm, he, hd⟩ := decideBytes_true hpa
  obtain ⟨xs', ys', m', prf', hx', hy', hm', he', hd'⟩ := decideBytes_true hqa
  rw [hx] at hx'
  rw [hy] at hy'
  cases hx'
  cases hy'
  have hfr := hd
  have hfr' := hd'
  simp only [decisionF, bf16Framing, Bool.and_eq_true, beq_iff_eq] at hfr hfr'
  obtain ⟨⟨⟨⟨⟨_, hc⟩, ⟨hn, hdd⟩⟩, ho⟩, _⟩, _⟩ := hfr
  obtain ⟨⟨⟨⟨⟨_, hc'⟩, ⟨hn', hdd'⟩⟩, ho'⟩, _⟩, _⟩ := hfr'
  rw [decideBytes_eq commitArg req claim metaB mult xs ys m prf hx hy hm he] at hp
  rw [decideBytes_eq commitArg req claim metaB' mult' xs ys m' prf' hx hy hm' he'] at hq
  have hprf : prf = prf' := decisionF_unique_whp siluTable_code _ _ xs ys prf prf'
    (rowsIncreasing_pairwise prf ho) (rowsIncreasing_pairwise prf' ho') hp hq
  subst hprf
  have hmm : m = m' := by
    obtain ⟨n, d, c⟩ := m
    obtain ⟨n', d', c'⟩ := m'
    simp only at hc hc' hn hn' hdd hdd'
    rw [hc, hc', hn, hn', hdd, hdd']
  subst hmm
  exact ⟨Bytes.decodeMeta_inj metaB metaB' m hm hm', Bytes.decodeEntries_inj mult mult' prf he he'⟩

end ZkResearch
