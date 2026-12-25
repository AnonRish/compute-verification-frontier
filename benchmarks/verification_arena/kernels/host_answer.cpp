// host_answer.cpp: evasion E8, measured. A prover that keeps no label on the GPU: every label sits in this machine's
// ordinary memory, and one core follows the chained challenges itself, so nothing crosses the link.
//
//   c++ -O2 -std=c++17 -pthread host_answer.cpp -o host_answer && ./host_answer [k_log2] [rounds] [reps]
//
// One round: read the challenged label and three other labels (as many as an answer names parents), hash the label into
// the next challenge. The labels are random stand-ins, which take the same time. The Merkle paths are left out, as
// redteam/evasions.py leaves them out for the honest prover: they are not on the chain, and other cores can fetch them.
// It also reads the whole buffer with every core it may use: this memory's bandwidth. Prints JSON. Exit 1: the hash
// differs from cvf_arena_core.h, or the memory could not be had. Do not add -march=native: AVX code beside the SHA
// instructions made the same hash over 100 times slower on the machine it was written on.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#include "cvf_arena_core.h"

#if defined(__x86_64__)
#include <cpuid.h>
#include <immintrin.h>
#define CVF_SHA __attribute__((target("sha,sse4.1,ssse3")))
#endif
#if defined(__linux__)
#include <sched.h>
#include <sys/mman.h>
#endif

namespace {

using clk = std::chrono::steady_clock;
double since(clk::time_point t0) { return std::chrono::duration<double>(clk::now() - t0).count(); }

#if defined(__x86_64__)
bool have_sha() {
    unsigned a, b, c, d;
    if (!__get_cpuid(1, &a, &b, &c, &d) || !(c >> 19 & 1) || !(c >> 9 & 1)) return false;   // SSE4.1, SSSE3
    return __get_cpuid_count(7, 0, &a, &b, &c, &d) && (b >> 29 & 1);                        // SHA extensions
}

alignas(16) const uint32_t K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u};

// One SHA-256 block over message words, with the SHA extensions (Intel's round and schedule instructions).
CVF_SHA inline void sha_block(uint32_t h[8], const uint32_t w[16]) {
    __m128i t = _mm_shuffle_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i*>(h)), 0xB1);
    __m128i s1 = _mm_shuffle_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i*>(h + 4)), 0x1B);
    __m128i s0 = _mm_alignr_epi8(t, s1, 8);
    s1 = _mm_blend_epi16(s1, t, 0xF0);
    const __m128i a = s0, c = s1;
    __m128i m[4];
    for (int i = 0; i < 4; ++i) m[i] = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w + 4 * i));
    for (int r = 0; r < 16; ++r) {
        if (r >= 4) {
            const __m128i x = _mm_add_epi32(_mm_sha256msg1_epu32(m[r & 3], m[(r + 1) & 3]),
                                            _mm_alignr_epi8(m[(r + 3) & 3], m[(r + 2) & 3], 4));
            m[r & 3] = _mm_sha256msg2_epu32(x, m[(r + 3) & 3]);
        }
        const __m128i k = _mm_add_epi32(m[r & 3], _mm_load_si128(reinterpret_cast<const __m128i*>(K + 4 * r)));
        s1 = _mm_sha256rnds2_epu32(s1, s0, k);
        s0 = _mm_sha256rnds2_epu32(s0, s1, _mm_shuffle_epi32(k, 0x0E));
    }
    s0 = _mm_add_epi32(s0, a); s1 = _mm_add_epi32(s1, c);
    t = _mm_shuffle_epi32(s0, 0x1B); s1 = _mm_shuffle_epi32(s1, 0xB1);
    _mm_storeu_si128(reinterpret_cast<__m128i*>(h), _mm_blend_epi16(t, s1, 0xF0));
    _mm_storeu_si128(reinterpret_cast<__m128i*>(h + 4), _mm_alignr_epi8(s1, t, 8));
}

CVF_SHA inline uint64_t step_sha(const cvf::Chain& c, uint64_t i, const uint32_t lab[8]) {   // cvf::chain_step
    const uint32_t hi = (uint32_t)(i >> 32), lo = (uint32_t)i;
    alignas(16) uint32_t w[16];
    alignas(16) static const uint32_t last[16] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 122 * 8};
    uint32_t h[8];
    std::memcpy(h, c.h, 32); std::memcpy(w, c.tail, 16);
    w[4] = c.tail[4] | hi >> 16; w[5] = hi << 16 | lo >> 16; w[6] = lo << 16 | lab[0] >> 16;
    for (int j = 0; j < 7; ++j) w[7 + j] = lab[j] << 16 | lab[j + 1] >> 16;
    w[14] = lab[7] << 16 | 0x8000u; w[15] = 0;
    sha_block(h, w); sha_block(h, last);
    return (uint64_t)h[0] << 32 | h[1];
}
#endif

inline uint64_t step_portable(const cvf::Chain& c, uint64_t i, const uint32_t lab[8]) { return cvf::chain_step(c, i, lab); }

inline uint64_t word(const uint8_t* p) { uint64_t x; std::memcpy(&x, p, 8); return x; }

struct Times { double round, hash, read; uint64_t sink; };

// The three timed loops. `target` sets the instruction set they may use, `step` the hash.
#define CVF_LOOPS(name, target, step)                                                                                  \
    target Times name(const cvf::Chain& c, const uint8_t* L, uint64_t n, uint64_t q, uint64_t start) {                 \
        Times t{}; uint64_t v = start & (n - 1), sum = 0; uint32_t lab[8] = {};                                        \
        auto t0 = clk::now();                                                                                          \
        for (uint64_t i = 1; i <= q; ++i) {                                                                            \
            const uint8_t* p[3];                                                                                       \
            for (uint64_t j = 0; j < 3; ++j) {                                                                         \
                p[j] = L + 32 * ((v * 0x9e3779b97f4a7c15ull + j * 0xd6e8feb86659fd93ull) >> 7 & (n - 1));              \
                __builtin_prefetch(p[j]);                                                                              \
            }                                                                                                          \
            cvf::read_label(L + 32 * v, lab);                                                                          \
            v = step(c, i, lab) & (n - 1);                                                                             \
            for (int j = 0; j < 3; ++j) for (int b = 0; b < 32; b += 8) sum += word(p[j] + b);                         \
        }                                                                                                              \
        t.round = since(t0) / (double)q; t.sink = v + sum;                                                             \
        t0 = clk::now();                                                                                               \
        for (uint64_t i = 1; i <= q; ++i) { const uint64_t x = step(c, i, lab); lab[0] = (uint32_t)x; lab[7] ^= (uint32_t)(x >> 32); } \
        t.hash = since(t0) / (double)q; t.sink += lab[0];                                                              \
        t0 = clk::now();                                                                                               \
        for (uint64_t i = 1; i <= q; ++i) v = (word(L + 32 * v) ^ i * 0x9e3779b97f4a7c15ull) & (n - 1);                \
        t.read = since(t0) / (double)q; t.sink += v;                                                                   \
        return t;                                                                                                      \
    }
CVF_LOOPS(loops_portable, , step_portable)
#if defined(__x86_64__)
CVF_LOOPS(loops_sha, CVF_SHA, step_sha)
#endif

uint8_t* buffer(uint64_t bytes) {
#if defined(__linux__)
    const uint64_t two_mb = 2ull << 20;                                    // 2 MiB pages: fewer address translations
    void* p = mmap(nullptr, bytes + two_mb, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return nullptr;
    uint8_t* q = reinterpret_cast<uint8_t*>((reinterpret_cast<uintptr_t>(p) + two_mb - 1) & ~(uintptr_t)(two_mb - 1));
    (void)madvise(q, bytes, MADV_HUGEPAGE);                                // a request: huge_page_bytes() says what came
    return q;
#else
    return static_cast<uint8_t*>(std::malloc(bytes));
#endif
}

unsigned cores() {
#if defined(__linux__)
    cpu_set_t s;
    if (sched_getaffinity(0, sizeof s, &s) == 0) return (unsigned)CPU_COUNT(&s);
#endif
    return std::max(1u, std::thread::hardware_concurrency());
}

template <class F> void on_all(unsigned threads, F f) {
    std::vector<std::thread> ts;
    for (unsigned i = 0; i < threads; ++i) ts.emplace_back(f, i);
    for (auto& t : ts) t.join();
}

std::string cpu_name() {
    std::ifstream f("/proc/cpuinfo");
    for (std::string s; std::getline(f, s);)
        if (s.compare(0, 10, "model name") == 0) return s.substr(s.find(':') + 2);
    return "unknown";
}

// Bytes of this process that really sit in huge pages.
uint64_t huge_page_bytes() {
    std::ifstream f("/proc/self/smaps_rollup");
    for (std::string s; std::getline(f, s);)
        if (s.compare(0, 14, "AnonHugePages:") == 0) return 1024 * std::strtoull(s.c_str() + 14, nullptr, 10);
    return 0;
}

double median(std::vector<double> v) { std::sort(v.begin(), v.end()); return v[v.size() / 2]; }

}  // namespace

int main(int argc, char** argv) {
    const uint64_t k = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 27, q = argc > 2 ? std::strtoull(argv[2], nullptr, 10) : 400000;
    const uint64_t reps = argc > 3 ? std::strtoull(argv[3], nullptr, 10) : 7;
    if (argc > 4 || k < 10 || k > 36 || q < 1000 || reps < 1) {
        std::fprintf(stderr, "usage: host_answer [k_log2 10..36] [rounds >= 1000] [reps]\n");
        return 2;
    }
    const uint64_t n = 1ull << k;
    bool sha = false;
    uint8_t* L = buffer(n * 32);
    if (!L) { std::fprintf(stderr, "no memory for 2^%llu labels\n", (unsigned long long)k); return 1; }
    const unsigned cpus = cores();
    on_all(cpus, [&](unsigned c) {                                          // xorshift64*: stand-in labels
        const uint64_t a = n * 4 / cpus * c, b = c + 1 == cpus ? n * 4 : n * 4 / cpus * (c + 1);
        uint64_t x = 0x9e3779b97f4a7c15ull * (c + 1);
        for (uint64_t i = a; i < b; ++i) { x ^= x >> 12; x ^= x << 25; x ^= x >> 27; const uint64_t y = x * 0x2545f4914f6cdd1dull; std::memcpy(L + 8 * i, &y, 8); }
    });
    uint8_t nonce[32], root[32];
    for (int i = 0; i < 32; ++i) { nonce[i] = (uint8_t)(3 * i + 1); root[i] = (uint8_t)(7 * i + 5); }
    cvf::Chain c; cvf::chain_init(c, nonce, root);
#if defined(__x86_64__)
    sha = have_sha();
#endif
    for (uint64_t i = 1; i <= 2000; ++i) {                                  // the same challenges as the protocol's own hash
        const uint8_t* lab = L + 32 * (i * 7919 & (n - 1));
        uint32_t w[8]; cvf::read_label(lab, w);
        const uint64_t want = cvf::chain_next(nonce, root, n, i, lab);
        bool same = (step_portable(c, i, w) & (n - 1)) == want;
#if defined(__x86_64__)
        same = same && (!sha || (step_sha(c, i, w) & (n - 1)) == want);
#endif
        if (!same) { std::fprintf(stderr, "MISMATCH with cvf_arena_core.h at i = %llu\n", (unsigned long long)i); return 1; }
    }
    const uint64_t huge = std::min(huge_page_bytes(), n * 32);
    std::vector<double> round, hash, read, bulk;
    uint64_t sink = 0;
    for (uint64_t r = 0; r < reps; ++r) {
#if defined(__x86_64__)
        const Times t = sha ? loops_sha(c, L, n, q, r * 104729) : loops_portable(c, L, n, q, r * 104729);
#else
        const Times t = loops_portable(c, L, n, q, r * 104729);
#endif
        round.push_back(t.round); hash.push_back(t.hash); read.push_back(t.read); sink += t.sink;
        std::vector<uint64_t> out(cpus * 16);
        const auto t0 = clk::now();
        on_all(cpus, [&](unsigned i) {
            const uint64_t a = n * 4 / cpus * i, b = i + 1 == cpus ? n * 4 : n * 4 / cpus * (i + 1);
            const uint64_t* p = reinterpret_cast<const uint64_t*>(L);
            uint64_t s0 = 0, s1 = 0, s2 = 0, s3 = 0, j = a;
            for (; j + 4 <= b; j += 4) { s0 += p[j]; s1 ^= p[j + 1]; s2 += p[j + 2]; s3 ^= p[j + 3]; }
            for (; j < b; ++j) s0 += p[j];
            out[16 * i] = s0 + s1 + s2 + s3;
        });
        bulk.push_back((double)(n * 32) / since(t0));
        for (unsigned i = 0; i < cpus; ++i) sink += out[16 * i];
    }
    std::printf("{\"schema\": \"cvf-arena-host-answer/1\", \"cpu\": \"%s\", \"sha_extensions\": %s, \"huge_page_share\": %.3f,\n"
                " \"k_log2\": %llu, \"label_bytes\": %llu, \"rounds\": %llu, \"reps\": %llu,\n"
                " \"host_round_s\": %.4e, \"host_round_s_min\": %.4e, \"host_round_s_max\": %.4e,\n"
                " \"hash_s\": %.4e, \"read_s\": %.4e, \"bulk_bytes_per_s\": %.4e, \"bulk_cores\": %u, \"sink\": %llu}\n",
                cpu_name().c_str(), sha ? "true" : "false", (double)huge / (double)(n * 32), (unsigned long long)k,
                (unsigned long long)(n * 32), (unsigned long long)q, (unsigned long long)reps, median(round),
                *std::min_element(round.begin(), round.end()), *std::max_element(round.begin(), round.end()), median(hash),
                median(read), *std::max_element(bulk.begin(), bulk.end()), cpus, (unsigned long long)(sink & 0xffff));
    return 0;
}
