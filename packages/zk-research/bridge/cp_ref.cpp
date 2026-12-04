// SPDX-License-Identifier: Apache-2.0
// tieLine() transcribes check equations of FlashProve (Copyright 2026 Anthropic PBC, Apache-2.0),
// verifier/src/vf_lookup_argument.h at 9e2bdd8ff5bf9c62f18263d7dac189b0400b260c; see PROVENANCE.md.
//
// cp_ref: the reference side of the differential test between the Lean model (cvf-lookup eval-e3,
// eval-tie; lean/ZkResearch/Ext3.lean, CpTie.lean) and FlashProve's cp_verify.
//
// What is FlashProve's own code here: the field and extension-field arithmetic of cp_verify,
// verifier/src/vf_common.h (Ex, eB, eZ, eO, operator+ - *, eS, ePow, eInv, isZ; the product is
// blocks/field/field.h's blk::E). It is included, not copied.
// What is ours: the parsing, and the transcription of the lookup tie's check equations from
// verifier/src/vf_lookup_argument.h, cited line by line below, on values in the clear. cp_verify
// itself checks these equations on hidden values through sumchecks; that machinery is not run here.
//
//   cp_ref e3   < lines "mul|add|sub a0 a1 a2 b0 b1 b2", "pow a0 a1 a2 e", "inv a0 a1 a2"
//   cp_ref tie  < lines "tie J nr k np al0 al1 al2 T[nr] B[nr*J] keys[k] pads[np]"
// Output, one line per input line, as cvf-lookup prints it: "c0 c1 c2" (e3) or
// "Z(3) a(3) P0(3) res(3) acc" (tie); "ERR" for a line that is not well formed.
// Every field component must be below p (cp_verify's own contract, vf_common.h:804-806); a line
// with a component >= p is answered "ERR".
//
// Build (WSL2, g++ 15.2.0), from FlashProve's verifier/src, as its own tests build:
//   g++ -std=c++17 -O2 -fno-ipa-modref -pthread -DDIGEST_WORDS=8 -DBLK_FIELD=2 -DBLK_HASH=1
//       -I . -I ../../blocks -I ../../prover <this file> -o cp_ref
#include "vf_common.h"

#include <iostream>
#include <sstream>

static bool parseU64(const string &s, u64 &out) {
  if (s.empty() || s.size() > 20) return false;
  if (s.size() > 1 && s[0] == '0') return false;
  u128 v = 0;
  for (char ch : s) {
    if (ch < '0' || ch > '9') return false;
    v = v * 10 + (u128)(ch - '0');
  }
  if (v >> 64) return false;
  out = (u64)v;
  return true;
}

static string show(const Ex &x) {
  return std::to_string(x.c[0]) + " " + std::to_string(x.c[1]) + " " + std::to_string(x.c[2]);
}

static bool fieldOk(u64 v) { return v < FIELD_P; }

static bool e3Line(const string &op, const vector<u64> &w, string &out) {
  if ((op == "mul" || op == "add" || op == "sub") && w.size() == 6) {
    for (u64 v : w)
      if (!fieldOk(v)) return false;
    const Ex a(w[0], w[1], w[2]), b(w[3], w[4], w[5]);
    out = show(op == "mul" ? a * b : op == "add" ? a + b : a - b);
    return true;
  }
  if (op == "pow" && w.size() == 4) {
    for (int i = 0; i < 3; i++)
      if (!fieldOk(w[i])) return false;
    out = show(ePow(Ex(w[0], w[1], w[2]), w[3]));
    return true;
  }
  if (op == "inv" && w.size() == 3) {
    for (u64 v : w)
      if (!fieldOk(v)) return false;
    out = show(eInv(Ex(w[0], w[1], w[2])));
    return true;
  }
  return false;
}

static bool tieLine(const vector<u64> &w, string &out) {
  if (w.size() < 7) return false;
  const u64 J = w[0], nr = w[1], k = w[2], np = w[3];
  if (J > 64 || nr > (1u << 20) || k > (1u << 24) || np > (1u << 24)) return false;
  if (w.size() != 7 + nr + nr * J + k + np) return false;
  for (size_t i = 4; i < w.size(); i++)
    if (!fieldOk(w[i])) return false;
  const Ex alpha(w[4], w[5], w[6]);
  const u64 *T = w.data() + 7, *B = T + nr, *keys = B + nr * J, *pads = keys + k;
  // Z, the key side's root: the product of its leaves alpha - key over every place, keys then
  // padding (vf_lookup_argument.h:344-346: a leaf is alpha - (shifted key); one call, no shift).
  Ex Z = eO();
  for (u64 i = 0; i < k; i++) Z = Z * (alpha - eB(keys[i]));
  for (u64 i = 0; i < np; i++) Z = Z * (alpha - eB(pads[i]));
  // a, the product of alpha - (padding key) over the padding places, as forestDraws() makes it
  // (:201-202): ePow of each padding key's factor to its number of places (here: per run of equal
  // padding keys in the list).
  Ex a = eO();
  for (u64 i = 0; i < np;) {
    u64 j = i;
    while (j < np && pads[j] == pads[i]) j++;
    a = a * ePow(alpha - eB(pads[i]), j - i);
    i = j;
  }
  // G_j, plane j's root: the product over rows of the table leaves 1 + b (alpha - 1 - row)
  // (:258, leavesA at :306; one call, so `row` is the table's value).
  vector<Ex> G(J, eO());
  for (u64 j = 0; j < J; j++)
    for (u64 r = 0; r < nr; r++) G[j] = G[j] * (eO() + eB(B[r * J + j]) * (alpha - eO() - eB(T[r])));
  // The chain (:207-217): P_(J-1) = G_(J-1), P_j = P_(j+1) P_(j+1) G_j; the tie's last row is
  // Z - a P_0 (:217).
  Ex P = eO();
  if (J > 0) {
    P = G[J - 1];
    for (u64 j = J - 1; j-- > 0;) P = P * P * G[j];
  }
  const Ex res = Z - a * P;
  // The bits are bits (:263-271): b^2 - b = 0 for every entry.
  bool bits = true;
  for (u64 i = 0; i < nr * J; i++) {
    const Ex b = eB(B[i]);
    if (!isZ(b * b - b)) bits = false;
  }
  // The number of keys (:374): sum over planes and rows of 2^j b equals the keys that are not
  // padding (2^v - padding there; here k), in the field.
  bool count = true;
  if (J <= 63) {
    Ex f = eZ() - eB(k % FIELD_P);
    for (u64 r = 0; r < nr; r++)
      for (u64 j = 0; j < J; j++) f = f + eS(eB(B[r * J + j]), 1ull << j);
    count = isZ(f);
  } else {
    return false;
  }
  const bool acc = bits && count && isZ(res);
  out = show(Z) + " " + show(a) + " " + show(P) + " " + show(res) + (acc ? " 1" : " 0");
  return true;
}

int main(int argc, char **argv) {
  if (argc != 2 || (string(argv[1]) != "e3" && string(argv[1]) != "tie")) {
    fprintf(stderr, "usage: cp_ref e3|tie < lines\n");
    return 2;
  }
  const bool tie = string(argv[1]) == "tie";
  std::ios::sync_with_stdio(false);
  string line;
  while (std::getline(std::cin, line)) {
    std::istringstream is(line);
    string op, tok;
    if (!(is >> op)) continue;
    vector<u64> w;
    bool ok = true;
    while (is >> tok) {
      u64 v;
      if (!parseU64(tok, v)) {
        ok = false;
        break;
      }
      w.push_back(v);
    }
    string out;
    if (ok) ok = tie ? (op == "tie" && tieLine(w, out)) : e3Line(op, w, out);
    std::cout << (ok ? out : string("ERR")) << '\n';
  }
  std::cout.flush();
  return 0;
}
