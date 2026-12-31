// cvf_arena_core.h: the labelling of cvf_arena_blue/protocol.py, as C++ that compiles for both host and device.
//
// One source for the CPU reference path and the CUDA kernels (cvf_arena_cuda.cu): under nvcc every function is
// __host__ __device__; under a plain C++ compiler the macro is empty. Byte layouts follow protocol.py exactly:
//   prf_u64(seed, dom, i, j) = first 8 bytes, big-endian, of SHA-256(dom || seed || i as 8 bytes BE || j as 4 bytes BE)
//   parents(seed, n, v)      = protocol.parents: v-1, a DRSample long edge, and in the second half the bit-reversal
//                              parent (overlay variant, indegree 3); duplicates are kept, in that order
//   label(seed, v, parents)  = SHA-256("cvf-arena label v1" || seed || v as 8 bytes BE || parent labels in order)
//   Merkle leaf / node       = SHA-256("cvf-arena merkle v1" || 0x00 || label) / (... || 0x01 || left || right)
//   challenge(nonce, root, n, i) = prf_u64(nonce || root, "cvf-arena challenge v1", i, 0) mod n
//   the bulk check's slow labels and walks          = cvf_arena_blue/bulk.py
// and two additions for the exhaustive-attestation profile (cvf_arena_blue/exhaustive.py holds their Python
// reference): instance seeds for filling memory with many graphs, and the verifier's link-noise blocks.
//
// protocol.py takes floor(log2 v) with floats; here it is the exact bit length. They agree for every v < 2^48 (a
// double represents log2(2^k - 1) below k for k <= 48); n is held to 2^40 below, and the tests check the boundaries.
#pragma once
#include <stddef.h>
#include <stdint.h>

#if defined(__CUDACC__)
#define CVF_HD __host__ __device__
#else
#define CVF_HD
#endif

namespace cvf {

static const uint64_t kMaxLog2N = 40;

// ------------------------------------------------------------------------------------------------ SHA-256 (FIPS 180-4)
struct Sha256 {
    uint32_t h[8];
    uint8_t buf[64];
    uint64_t total;   // bytes absorbed
    uint32_t fill;    // bytes in buf
};

CVF_HD inline uint32_t rotr32(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

CVF_HD inline void sha256_init(Sha256& s) {
    s.h[0] = 0x6a09e667u; s.h[1] = 0xbb67ae85u; s.h[2] = 0x3c6ef372u; s.h[3] = 0xa54ff53au;
    s.h[4] = 0x510e527fu; s.h[5] = 0x9b05688cu; s.h[6] = 0x1f83d9abu; s.h[7] = 0x5be0cd19u;
    s.total = 0; s.fill = 0;
}

CVF_HD inline void sha256_block(uint32_t h[8], const uint8_t* p) {
    // The round constants live in the function so that host and device code share them without a __constant__ copy.
    const uint32_t K[64] = {
        0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
        0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
        0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
        0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
        0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
        0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
        0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
        0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u};
    uint32_t w[64];
    for (int i = 0; i < 16; ++i)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; ++i) {
        uint32_t s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
    for (int i = 0; i < 64; ++i) {
        uint32_t S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
        uint32_t ch = (e & f) ^ (~e & g);
        uint32_t t1 = hh + S1 + ch + K[i] + w[i];
        uint32_t S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
        uint32_t mj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + mj;
        hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
}

CVF_HD inline void sha256_update(Sha256& s, const uint8_t* p, size_t n) {
    s.total += n;
    while (n > 0) {
        size_t take = 64 - s.fill;
        if (take > n) take = n;
        for (size_t i = 0; i < take; ++i) s.buf[s.fill + i] = p[i];
        s.fill += (uint32_t)take; p += take; n -= take;
        if (s.fill == 64) { sha256_block(s.h, s.buf); s.fill = 0; }
    }
}

CVF_HD inline void sha256_final(Sha256& s, uint8_t out[32]) {
    uint64_t bits = s.total * 8;
    uint8_t pad = 0x80;
    sha256_update(s, &pad, 1);
    uint8_t zero = 0;
    while (s.fill != 56) sha256_update(s, &zero, 1);
    uint8_t len[8];
    for (int i = 0; i < 8; ++i) len[i] = (uint8_t)(bits >> (56 - 8 * i));
    sha256_update(s, len, 8);
    for (int i = 0; i < 8; ++i) {
        out[4 * i] = (uint8_t)(s.h[i] >> 24); out[4 * i + 1] = (uint8_t)(s.h[i] >> 16);
        out[4 * i + 2] = (uint8_t)(s.h[i] >> 8); out[4 * i + 3] = (uint8_t)s.h[i];
    }
}

// ------------------------------------------------------------------------------------------------ helpers
CVF_HD inline void put_be64(uint8_t* p, uint64_t v) { for (int i = 0; i < 8; ++i) p[i] = (uint8_t)(v >> (56 - 8 * i)); }
CVF_HD inline void put_be32(uint8_t* p, uint32_t v) { for (int i = 0; i < 4; ++i) p[i] = (uint8_t)(v >> (24 - 8 * i)); }
CVF_HD inline uint64_t get_be64(const uint8_t* p) {
    uint64_t v = 0;
    for (int i = 0; i < 8; ++i) v = (v << 8) | p[i];
    return v;
}
CVF_HD inline int bit_length(uint64_t v) { int b = 0; while (v) { ++b; v >>= 1; } return b; }
CVF_HD inline uint64_t bitrev(uint64_t x, int bits) {
    uint64_t r = 0;
    for (int i = 0; i < bits; ++i) { r = (r << 1) | (x & 1); x >>= 1; }
    return r;
}

// Domain strings, without a terminating NUL in the hash input (protocol.py's byte literals).
#define CVF_DOM(s) reinterpret_cast<const uint8_t*>(s), sizeof(s) - 1
#define CVF_LABEL "cvf-arena label v1"
#define CVF_EDGE "cvf-arena edge v1"
#define CVF_CHAL "cvf-arena challenge v1"
#define CVF_CHAIN "cvf-arena chain v1"
#define CVF_NODE "cvf-arena merkle v1"
#define CVF_INSTANCE "cvf-arena instance v1"
#define CVF_NOISE "cvf-arena noise v1"

CVF_HD inline uint64_t prf_u64(const uint8_t* dom, size_t dom_len, const uint8_t* seed, size_t seed_len, uint64_t i,
                               uint32_t j) {
    Sha256 s; sha256_init(s);
    uint8_t ib[8], jb[4], out[32];
    put_be64(ib, i); put_be32(jb, j);
    sha256_update(s, dom, dom_len); sha256_update(s, seed, seed_len); sha256_update(s, ib, 8); sha256_update(s, jb, 4);
    sha256_final(s, out);
    return get_be64(out);
}

// ------------------------------------------------------------------------------------------------ graph and labels
// Parents of v in a graph of n = 2^k nodes; returns how many (0..3) were written to out.
CVF_HD inline int parents(const uint8_t seed[32], uint64_t n, uint64_t v, uint64_t out[3]) {
    if (v == 0) return 0;
    if (v == 1) { out[0] = 0; return 1; }
    uint64_t top = (uint64_t)bit_length(v);                       // floor(log2 v) + 1
    uint64_t gp = 1 + prf_u64(CVF_DOM(CVF_EDGE), seed, 32, v, 0) % top;
    uint64_t g = (gp >= 64 || (1ull << gp) > v) ? v : (1ull << gp);
    uint64_t lo = g / 2 > 2 ? g / 2 : 2;
    uint64_t r = g >= lo ? lo + prf_u64(CVF_DOM(CVF_EDGE), seed, 32, v, 1) % (g - lo + 1) : 1;
    out[0] = v - 1;
    out[1] = v - (r < v ? r : v);
    if (v >= n / 2 && n >= 4) { out[2] = bitrev(v - n / 2, bit_length(n) - 2); return 3; }
    return 2;
}

CVF_HD inline void label(const uint8_t seed[32], uint64_t v, const uint8_t* const* parent_labels, int np,
                         uint8_t out[32]) {
    Sha256 s; sha256_init(s);
    uint8_t vb[8]; put_be64(vb, v);
    sha256_update(s, CVF_DOM(CVF_LABEL)); sha256_update(s, seed, 32); sha256_update(s, vb, 8);
    for (int i = 0; i < np; ++i) sha256_update(s, parent_labels[i], 32);
    sha256_final(s, out);
}

CVF_HD inline void merkle_leaf(const uint8_t lab[32], uint8_t out[32]) {
    Sha256 s; sha256_init(s);
    uint8_t tag = 0x00;
    sha256_update(s, CVF_DOM(CVF_NODE)); sha256_update(s, &tag, 1); sha256_update(s, lab, 32);
    sha256_final(s, out);
}

CVF_HD inline void merkle_node(const uint8_t left[32], const uint8_t right[32], uint8_t out[32]) {
    Sha256 s; sha256_init(s);
    uint8_t tag = 0x01;
    sha256_update(s, CVF_DOM(CVF_NODE)); sha256_update(s, &tag, 1); sha256_update(s, left, 32);
    sha256_update(s, right, 32);
    sha256_final(s, out);
}

CVF_HD inline uint64_t challenge(const uint8_t nonce[32], const uint8_t root[32], uint64_t n, uint64_t i) {
    uint8_t nr[64];
    for (int b = 0; b < 32; ++b) { nr[b] = nonce[b]; nr[32 + b] = root[b]; }
    return prf_u64(CVF_DOM(CVF_CHAL), nr, 64, i, 0) % n;
}

// Chained challenges (protocol.chain_next): challenge i + 1 is a function of the label answered for challenge i, so
// the answers cannot be fetched in one batch: a prover that keeps labels off the device pays one round trip each.
CVF_HD inline uint64_t chain_next(const uint8_t nonce[32], const uint8_t root[32], uint64_t n, uint64_t i,
                                  const uint8_t prev_label[32]) {
    Sha256 s; sha256_init(s);
    uint8_t ib[8], out[32]; put_be64(ib, i);
    sha256_update(s, CVF_DOM(CVF_CHAIN)); sha256_update(s, nonce, 32); sha256_update(s, root, 32);
    sha256_update(s, ib, 8); sha256_update(s, prev_label, 32);
    sha256_final(s, out);
    return get_be64(out) % n;
}

// ------------------------------------------------------------------------------------------------ exhaustive attestation
// Seed of graph instance i when memory is filled with many graphs (exhaustive.instance_seed).
CVF_HD inline void instance_seed(const uint8_t master[32], uint64_t i, uint8_t out[32]) {
    Sha256 s; sha256_init(s);
    uint8_t ib[8]; put_be64(ib, i);
    sha256_update(s, CVF_DOM(CVF_INSTANCE)); sha256_update(s, master, 32); sha256_update(s, ib, 8);
    sha256_final(s, out);
}

// 32-byte block b of link-noise window w (exhaustive.noise_block). In a deployment the verifier's noise is fresh
// randomness; this deterministic stream is what the reference path and the tests reproduce bit for bit.
CVF_HD inline void noise_block(const uint8_t pool[32], uint64_t window, uint64_t block, uint8_t out[32]) {
    Sha256 s; sha256_init(s);
    uint8_t wb[8], bb[8]; put_be64(wb, window); put_be64(bb, block);
    sha256_update(s, CVF_DOM(CVF_NOISE)); sha256_update(s, pool, 32); sha256_update(s, wb, 8);
    sha256_update(s, bb, 8);
    sha256_final(s, out);
}

// Label one node of instance t in a node-major buffer: label (v, t) is at ((v * m) + t) * 32. Node-major keeps the
// CUDA writes of neighbouring threads (neighbouring instances) adjacent. Returns nothing; parents are read from buf.
CVF_HD inline void label_node(const uint8_t seed[32], uint64_t n, uint64_t m, uint64_t t, uint64_t v, uint8_t* buf) {
    uint64_t ps[3];
    int np = parents(seed, n, v, ps);
    const uint8_t* pl[3];
    for (int i = 0; i < np; ++i) pl[i] = buf + (ps[i] * m + t) * 32;
    label(seed, v, pl, np, buf + (v * m + t) * 32);
}

// ------------------------------------------------------------------------------------------------ what a run measures
// One SHA-256 block over sixteen message words, every index a constant, so that no compiler has to spill an array: the
// same function as sha256_block, for the one hash whose speed decides a chained answer. w is overwritten.
CVF_HD inline void sha256_words(uint32_t h[8], uint32_t w[16]) {
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], x = h[7];
#define CVF_S(a, b, c, d, e, f, g, x, k, m) \
    x += (rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25)) + ((e & f) ^ (~e & g)) + k + (m); d += x; \
    x += (rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
#define CVF_X(i) (w[(i) & 15] += (rotr32(w[((i) + 1) & 15], 7) ^ rotr32(w[((i) + 1) & 15], 18) ^ (w[((i) + 1) & 15] >> 3)) \
    + w[((i) + 9) & 15] + (rotr32(w[((i) + 14) & 15], 17) ^ rotr32(w[((i) + 14) & 15], 19) ^ (w[((i) + 14) & 15] >> 10)))
#define CVF_8(M, i, k0, k1, k2, k3, k4, k5, k6, k7) \
    CVF_S(a, b, c, d, e, f, g, x, k0, M(i)) CVF_S(x, a, b, c, d, e, f, g, k1, M(i + 1)) \
    CVF_S(g, x, a, b, c, d, e, f, k2, M(i + 2)) CVF_S(f, g, x, a, b, c, d, e, k3, M(i + 3)) \
    CVF_S(e, f, g, x, a, b, c, d, k4, M(i + 4)) CVF_S(d, e, f, g, x, a, b, c, k5, M(i + 5)) \
    CVF_S(c, d, e, f, g, x, a, b, k6, M(i + 6)) CVF_S(b, c, d, e, f, g, x, a, k7, M(i + 7))
#define CVF_W(i) w[i]
    CVF_8(CVF_W, 0, 0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u)
    CVF_8(CVF_W, 8, 0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u)
    CVF_8(CVF_X, 16, 0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau)
    CVF_8(CVF_X, 24, 0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u)
    CVF_8(CVF_X, 32, 0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u)
    CVF_8(CVF_X, 40, 0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u)
    CVF_8(CVF_X, 48, 0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u)
    CVF_8(CVF_X, 56, 0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u)
#undef CVF_W
#undef CVF_8
#undef CVF_X
#undef CVF_S
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += x;
}

CVF_HD inline uint32_t get_be32(const uint8_t* p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

// A 32-byte label as big-endian words. On the device it is eight aligned 32-bit reads: a byte loop would time itself.
CVF_HD inline void read_label(const uint8_t* p, uint32_t out[8]) {
#if defined(__CUDA_ARCH__)
    const uint32_t* w = reinterpret_cast<const uint32_t*>(p);
    for (int i = 0; i < 8; ++i) {
        const uint32_t x = w[i];
        out[i] = x << 24 | (x & 0xff00u) << 8 | (x >> 8 & 0xff00u) | x >> 24;
    }
#else
    for (int i = 0; i < 8; ++i) out[i] = get_be32(p + 4 * i);
#endif
}

// chain_next for one session. Its message is 122 bytes, and the first 64 never change (domain, nonce, 14 bytes of
// root): h holds their state, so two blocks are left for each round.
struct Chain { uint32_t h[8], tail[5]; };

CVF_HD inline void chain_init(Chain& c, const uint8_t nonce[32], const uint8_t root[32]) {
    Sha256 s; sha256_init(s);
    sha256_update(s, CVF_DOM(CVF_CHAIN)); sha256_update(s, nonce, 32); sha256_update(s, root, 14);
    for (int i = 0; i < 8; ++i) c.h[i] = s.h[i];
    for (int i = 0; i < 4; ++i) c.tail[i] = get_be32(root + 14 + 4 * i);
    c.tail[4] = (uint32_t)root[30] << 24 | (uint32_t)root[31] << 16;
}

// The first 8 bytes of chain_next's hash; a power-of-two n keeps its low bits.
CVF_HD inline uint64_t chain_step(const Chain& c, uint64_t i, const uint32_t lab[8]) {
    uint32_t h[8], w[16];
    const uint32_t hi = (uint32_t)(i >> 32), lo = (uint32_t)i;
    for (int j = 0; j < 8; ++j) h[j] = c.h[j];
    for (int j = 0; j < 4; ++j) w[j] = c.tail[j];
    w[4] = c.tail[4] | hi >> 16; w[5] = hi << 16 | lo >> 16; w[6] = lo << 16 | lab[0] >> 16;
    for (int j = 0; j < 7; ++j) w[7 + j] = lab[j] << 16 | lab[j + 1] >> 16;
    w[14] = lab[7] << 16 | 0x8000u; w[15] = 0;
    sha256_words(h, w);
    for (int j = 0; j < 15; ++j) w[j] = 0;
    w[15] = 122 * 8;
    sha256_words(h, w);
    return (uint64_t)h[0] << 32 | h[1];
}

// The critical path of a chained answer: read the challenged label, hash it into the next challenge, q times in a row.
// nodes gets q + 1 entries: the start, then chain_next for i = 1 .. q. n is a power of two. labels: node-major, instance
// t of m. hashed = false keeps the reads and drops the hash: the latency of one dependent read (the counter keeps the
// walk from closing into a short, cached cycle).
CVF_HD inline void answer_chain(const uint8_t nonce[32], const uint8_t root[32], const uint8_t* labels, uint64_t n,
                                uint64_t m, uint64_t t, uint64_t start, uint64_t q, bool hashed, int64_t* nodes) {
    Chain c; chain_init(c, nonce, root);
    uint64_t v = start;
    nodes[0] = (int64_t)v;
    for (uint64_t i = 1; i <= q; ++i) {
        uint32_t lab[8];
        read_label(labels + (v * m + t) * 32, lab);
        const uint64_t x = hashed ? chain_step(c, i, lab)
                                  : ((uint64_t)lab[0] << 32 | lab[1]) ^ (i * 0x9e3779b97f4a7c15ull);
        v = x & (n - 1);
        nodes[i] = (int64_t)v;
    }
}

// One lane of a bulk read: every 8-byte word lane, lane + lanes, ... below `words`, mixed as the arena mixes its reads.
CVF_HD inline uint64_t bulk_lane(const uint64_t* p, uint64_t words, uint64_t lanes, uint64_t lane, uint64_t key) {
    uint64_t t = key + lane;
    for (uint64_t i = lane; i < words; i += lanes) {
        const uint64_t x = t ^ p[i];
        t = ((x << 23) | (x >> 41)) * 0x9e3779b97f4a7c15ull;
    }
    return t;
}

// ------------------------------------------------------------------------------------------------ the bulk check
// Python reference, bound and assumptions: cvf_arena_blue/bulk.py and BULK.md. The arena holds slow labels: label i is
// SHA-256 applied `cost` times, first to (domain, seed, i). A challenge is many walks over all of it. A walk's step reads
// one whole granule, at an address its state gives, in 32 interleaved lanes: lane l mixes words l, l + 32, l + 64, ...
// One warp of a GPU takes one walk, and its 32 threads read each 256 bytes of the granule together.
#define CVF_SLOW "cvf slow v1"
#define CVF_WALK "cvf walk v1"
static const uint32_t kWalkLanes = 32;

// SHA-256(dom || key || i as 8 bytes BE) for an 11-byte domain: 51 bytes, one block.
CVF_HD inline void keyed_block(const char* dom, const uint8_t key[32], uint64_t i, uint32_t h[8]) {
    uint8_t b[64];
    for (int j = 0; j < 11; ++j) b[j] = (uint8_t)dom[j];
    for (int j = 0; j < 32; ++j) b[11 + j] = key[j];
    put_be64(b + 43, i);
    b[51] = 0x80;
    for (int j = 52; j < 62; ++j) b[j] = 0;
    b[62] = (uint8_t)((51 * 8) >> 8); b[63] = (uint8_t)((51 * 8) & 0xff);
    uint32_t w[16];
    for (int j = 0; j < 16; ++j) w[j] = get_be32(b + 4 * j);
    Sha256 s; sha256_init(s);
    for (int j = 0; j < 8; ++j) h[j] = s.h[j];
    sha256_words(h, w);
}

// Label i as eight big-endian words, after `cost` >= 1 compressions.
CVF_HD inline void slow_label(const uint8_t seed[32], uint64_t i, uint32_t cost, uint32_t out[8]) {
    keyed_block(CVF_SLOW, seed, i, out);
    for (uint32_t c = 1; c < cost; ++c) {
        uint32_t w[16], h[8] = {0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au, 0x510e527fu, 0x9b05688cu,
                                0x1f83d9abu, 0x5be0cd19u};
        for (int j = 0; j < 8; ++j) w[j] = out[j];
        w[8] = 0x80000000u;
        for (int j = 9; j < 15; ++j) w[j] = 0;
        w[15] = 256;
        sha256_words(h, w);
        for (int j = 0; j < 8; ++j) out[j] = h[j];
    }
}

CVF_HD inline uint32_t bswap32(uint32_t x) { return x << 24 | (x & 0xff00u) << 8 | (x >> 8 & 0xff00u) | x >> 24; }

// The label's 32 bytes as four little-endian 8-byte words: how a walk reads them from memory.
CVF_HD inline void label_words(const uint32_t be[8], uint64_t out[4]) {
    for (int j = 0; j < 4; ++j) out[j] = (uint64_t)bswap32(be[2 * j + 1]) << 32 | bswap32(be[2 * j]);
}

CVF_HD inline uint64_t mul_hi64(uint64_t a, uint64_t b) {
#if defined(__CUDA_ARCH__)
    return __umul64hi(a, b);
#else
    const uint64_t al = (uint32_t)a, ah = a >> 32, bl = (uint32_t)b, bh = b >> 32;
    const uint64_t x = al * bl, y = ah * bl + (x >> 32), z = al * bh + (uint32_t)y;
    return ah * bh + (y >> 32) + (z >> 32);
#endif
}

// The first state of walk j: the first 8 bytes, big-endian, of SHA-256("cvf walk v1" || nonce || j as 8 bytes BE).
CVF_HD inline uint64_t walk_start(const uint8_t nonce[32], uint64_t j) {
    uint32_t h[8];
    keyed_block(CVF_WALK, nonce, j, h);
    return (uint64_t)h[0] << 32 | h[1];
}

CVF_HD inline uint64_t walk_mix(uint64_t s, uint64_t w) {
    s ^= w;
    return ((s << 23) | (s >> 41)) * 0x9e3779b97f4a7c15ull;
}

CVF_HD inline uint64_t granule_index(uint64_t s, uint64_t granules) { return mul_hi64(s, granules); }

// Lane l of one step over a granule of `words` 8-byte words (a multiple of 32).
CVF_HD inline uint64_t lane_fold(uint64_t s, const uint64_t* p, uint32_t words, uint32_t l) {
    uint64_t u = s + (uint64_t)(l + 1) * 0xd6e8feb86659fd93ull;
    uint32_t r = l;
#if defined(__CUDA_ARCH__)
    // Eight reads, then their mixes. Read one by one, each read waits for the one before to come back from memory.
    for (; r + 7 * kWalkLanes < words; r += 8 * kWalkLanes) {
        uint64_t w[8];
#pragma unroll
        for (uint32_t j = 0; j < 8; ++j) w[j] = p[r + j * kWalkLanes];
#pragma unroll
        for (uint32_t j = 0; j < 8; ++j) u = walk_mix(u, w[j]);
    }
#endif
    for (; r < words; r += kWalkLanes) u = walk_mix(u, p[r]);
    return u;
}

// The next state from the XOR and the sum (mod 2^64) of the 32 lanes.
CVF_HD inline uint64_t step_combine(uint64_t s, uint64_t x, uint64_t a) { return walk_mix(walk_mix(s, x), a); }

// One whole step, one lane after another.
CVF_HD inline uint64_t granule_step(uint64_t s, const uint64_t* p, uint32_t words) {
    uint64_t x = 0, a = 0;
    for (uint32_t l = 0; l < kWalkLanes; ++l) { const uint64_t u = lane_fold(s, p, words, l); x ^= u; a += u; }
    return step_combine(s, x, a);
}

// ------------------------------------------------------------------------------------------------ host-only reference
#if !defined(__CUDA_ARCH__)
// `steps` steps of a walk from state s over `granules` granules of `words` words. Granules below `split` are in buf; the
// others are read from `rest` when it is given, and otherwise rebuilt from the seed into scratch (`words` words), as
// the verifier does. An honest prover has split = granules.
inline uint64_t bulk_walk_host(const uint64_t* buf, uint64_t granules, uint32_t words, uint64_t split,
                               const uint64_t* rest, const uint8_t* seed, uint32_t cost, uint64_t s, uint64_t steps,
                               uint64_t* scratch) {
    for (uint64_t r = 0; r < steps; ++r) {
        const uint64_t g = granule_index(s, granules);
        const uint64_t* p;
        if (g < split) {
            p = buf + g * words;
        } else if (rest) {
            p = rest + (g - split) * words;
        } else {
            for (uint32_t j = 0; j < words / 4; ++j) {
                uint32_t be[8];
                slow_label(seed, g * (words / 4) + j, cost, be);
                label_words(be, scratch + 4 * j);
            }
            p = scratch;
        }
        s = granule_step(s, p, words);
    }
    return s;
}
// Every label of m instances (seeds: m x 32 bytes) of n nodes, node-major (n x m x 32 bytes), one instance at a time.
inline void label_instances(const uint8_t* seeds, uint64_t m, uint64_t n, uint8_t* labels) {
    for (uint64_t t = 0; t < m; ++t)
        for (uint64_t v = 0; v < n; ++v) label_node(seeds + 32 * t, n, m, t, v, labels);
}

// Merkle levels of m instances, node-major per level; tree holds (2n - 1) x m x 32 bytes: leaves first, root last.
inline void merkle_trees(const uint8_t* labels, uint64_t m, uint64_t n, uint8_t* tree) {
    for (uint64_t i = 0; i < n * m; ++i) merkle_leaf(labels + 32 * i, tree + 32 * i);
    uint64_t off = 0, width = n;
    while (width > 1) {
        uint64_t next = off + width * m;
        for (uint64_t i = 0; i < width / 2; ++i)
            for (uint64_t t = 0; t < m; ++t)
                merkle_node(tree + (off + (2 * i) * m + t) * 32, tree + (off + (2 * i + 1) * m + t) * 32,
                            tree + (next + i * m + t) * 32);
        off = next; width /= 2;
    }
}
#endif

}  // namespace cvf
