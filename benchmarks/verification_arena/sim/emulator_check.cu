// emulator_check.cu: runs the launchers of ../kernels/cvf_arena_cuda.cu, unchanged, and compares every byte with the CPU
// path of cvf_arena_core.h. Built by setup_sim.sh and run by run_sim.py inside GPGPU-Sim, so no GPU is involved.
//   emulator_check label  INSTANCES NODES          the sequential labels
//   emulator_check answer NODES ROUNDS HASHED      one thread answers a chained session
//   emulator_check bulk   WORDS LANES              many threads read one buffer once
//   emulator_check fill   LABELS COST [FIRST]      the bulk check's slow labels, from label FIRST on
//   emulator_check walk   GRANULES WORDS WALKS STEPS   the bulk check's walks
//   emulator_check far_walk    GRANULES WORDS WALKS STEPS   the same walks over a buffer as large as a real GPU's memory
//   emulator_check far_answer  NODES INSTANCES ROUNDS       a chained session of the last instance, over labels as large as that
//   emulator_check pace        GRANULES WORDS WALKS STEPS   the walks' memory loop alone, for the timing model
// The two far checks write only what the CPU path reads. The emulator stores just that; everywhere else it reads 0.
// With CVF_FLIP=1 one byte of the CPU path's answer is changed first, so the comparison has to fail.
#include "cvf_arena_cuda.cu"

#include <sys/mman.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
static uint64_t A(char** v, int i) { return strtoull(v[i], 0, 0); }
template <class T> T* dev(size_t n) { T* p; check(cudaMalloc(&p, n * sizeof(T)), "malloc"); return p; }
template <class T> std::vector<T> back(const T* p, size_t n) { std::vector<T> h(n); check(cudaMemcpy(h.data(), p, n * sizeof(T), cudaMemcpyDeviceToHost), "copy"); return h; }
template <class T> int verdict(const char* what, const std::vector<T>& gpu, std::vector<T> cpu) {
    if (getenv("CVF_FLIP")) reinterpret_cast<uint8_t*>(cpu.data())[0] ^= 1;
    const bool same = gpu == cpu;
    printf("CVF %s: %s\n", what, same ? "bytes equal the CPU path" : "BYTES DIFFER");
    return same ? 0 : 1;
}
// The loop of walk_kernel, for timing. It starts from a plain number, because the simulator takes too long over a SHA-256 in every thread. Its eight reads come
// before their mixes, as in the chips' own code; the portable code, which is what the simulator runs, would wait for each read. The buffer is never written, so
// the emulator reads zeros.
__global__ void pace_kernel(const uint64_t* dev, uint64_t granules, uint32_t words, uint64_t walks, uint64_t steps, uint64_t* out) {
    const uint64_t w = ((uint64_t)blockIdx.x * blockDim.x + threadIdx.x) / cvf::kWalkLanes;
    const uint32_t lane = threadIdx.x % cvf::kWalkLanes;
    if (w >= walks) return;
    uint64_t s = (w + 1) * 0x9e3779b97f4a7c15ull;
    for (uint64_t r = 0; r < steps; ++r) {
        const uint64_t* p = dev + cvf::granule_index(s, granules) * words + lane;
        uint64_t u = s + (uint64_t)(lane + 1) * 0xd6e8feb86659fd93ull, d[8];
        for (uint32_t i = 0; i < words; i += 8 * cvf::kWalkLanes) {
#pragma unroll
            for (int j = 0; j < 8; ++j) d[j] = p[i + j * cvf::kWalkLanes];
            asm volatile("" : "+l"(d[0]), "+l"(d[1]), "+l"(d[2]), "+l"(d[3]), "+l"(d[4]), "+l"(d[5]), "+l"(d[6]), "+l"(d[7]));
#pragma unroll
            for (int j = 0; j < 8; ++j) u = cvf::walk_mix(u, d[j]);
        }
        uint64_t x = u, a = u;
        for (int o = 16; o > 0; o >>= 1) { x ^= __shfl_xor_sync(0xffffffffu, x, o); a += __shfl_xor_sync(0xffffffffu, a, o); }
        s = cvf::step_combine(s, x, a);
    }
    if (lane == 0) out[w] = s;
}
int main(int c, char** v) {
    if (c < 2) return 2;
    std::string k = v[1];
    uint8_t seed[32], nonce[32], root[32];
    for (int i = 0; i < 32; ++i) { seed[i] = 7 * i + 1; nonce[i] = 5 * i + 3; root[i] = 11 * i + 9; }
    if (k == "label") {                                   // label M N
        uint64_t m = A(v, 2), n = A(v, 3);
        std::vector<uint8_t> seeds(32 * m), cpu(32 * m * n);
        for (uint64_t i = 0; i < m; ++i) cvf::instance_seed(seed, i, &seeds[32 * i]);
        for (uint64_t i = 0; i < m; ++i) for (uint64_t x = 0; x < n; ++x) cvf::label_node(&seeds[32 * i], n, m, i, x, cpu.data());
        uint8_t* s = dev<uint8_t>(32 * m); uint8_t* l = dev<uint8_t>(32 * m * n);
        check(cudaMemcpy(s, seeds.data(), 32 * m, cudaMemcpyHostToDevice), "copy");
        cvf_cuda_label_instances(s, m, n, l, 0);
        check(cudaDeviceSynchronize(), "sync");
        return verdict("label", back(l, 32 * m * n), cpu);
    }
    if (k == "answer") {                                  // answer N Q HASHED
        uint64_t n = A(v, 2), q = A(v, 3); bool h = A(v, 4);
        std::vector<uint8_t> lab(32 * n);
        for (uint64_t i = 0; i < n; ++i) cvf::instance_seed(seed, i, &lab[32 * i]);
        std::vector<int64_t> cpu(q + 1);
        cvf::answer_chain(nonce, root, lab.data(), n, 1, 0, 1, q, h, cpu.data());
        uint8_t* l = dev<uint8_t>(32 * n); int64_t* o = dev<int64_t>(q + 1);
        check(cudaMemcpy(l, lab.data(), 32 * n, cudaMemcpyHostToDevice), "copy");
        cvf_cuda_answer_chain(nonce, root, l, false, n, 1, 0, 1, q, h, o, 0);
        return verdict("answer", back(o, q + 1), cpu);
    }
    if (k == "bulk") {                                    // bulk WORDS LANES
        uint64_t w = A(v, 2), n = A(v, 3);
        std::vector<uint64_t> h(w), cpu(n);
        for (uint64_t i = 0; i < w; ++i) h[i] = i * 0x9e3779b97f4a7c15ull;
        for (uint64_t i = 0; i < n; ++i) cpu[i] = cvf::bulk_lane(h.data(), w, n, i, 99);
        uint64_t* d = dev<uint64_t>(w); uint64_t* o = dev<uint64_t>(n);
        check(cudaMemcpy(d, h.data(), 8 * w, cudaMemcpyHostToDevice), "copy");
        cvf_cuda_bulk_read(d, w, n, 99, o, 0);
        return verdict("bulk", back(o, n), cpu);
    }
    if (k == "fill") {                                    // fill COUNT COST [FIRST]
        uint64_t n = A(v, 2), first = c > 4 ? A(v, 4) : 0; uint32_t cost = (uint32_t)A(v, 3);
        std::vector<uint64_t> cpu(4 * n);
        for (uint64_t i = 0; i < n; ++i) { uint32_t be[8]; cvf::slow_label(seed, first + i, cost, be); cvf::label_words(be, &cpu[4 * i]); }
        uint64_t* o = dev<uint64_t>(4 * n);
        cvf_cuda_slow_fill(seed, first, n, cost, o, 0);
        return verdict("fill", back(o, 4 * n), cpu);
    }
    if (k == "walk") {                                    // walk GRANULES WORDS WALKS STEPS
        uint64_t g = A(v, 2); uint32_t w = (uint32_t)A(v, 3); uint64_t n = A(v, 4), st = A(v, 5);
        std::vector<uint64_t> h(g * w), cpu(n);
        for (uint64_t i = 0; i < g * w; ++i) h[i] = i * 0x9e3779b97f4a7c15ull;
        for (uint64_t j = 0; j < n; ++j) {
            uint64_t s = cvf::walk_start(nonce, j);
            for (uint64_t r = 0; r < st; ++r) s = cvf::granule_step(s, h.data() + cvf::granule_index(s, g) * w, w);
            cpu[j] = s;
        }
        uint64_t* d = dev<uint64_t>(g * w); uint64_t* o = dev<uint64_t>(n);
        check(cudaMemcpy(d, h.data(), 8 * g * w, cudaMemcpyHostToDevice), "copy");
        cvf_cuda_bulk_walk(nonce, d, g, w, g, nullptr, 0, n, st, o, 0);
        return verdict("walk", back(o, n), cpu);
    }
    if (k == "far_walk") {                                // far_walk GRANULES WORDS WALKS STEPS
        uint64_t g = A(v, 2); uint32_t w = (uint32_t)A(v, 3); uint64_t n = A(v, 4), st = A(v, 5);
        uint64_t* o = dev<uint64_t>(n); uint64_t* d = dev<uint64_t>(w);     // d: where the buffer begins. Nothing lies behind it
        std::vector<uint64_t> h(w), cpu(n);
        for (uint64_t j = 0; j < n; ++j) {
            uint64_t s = cvf::walk_start(nonce, j);
            for (uint64_t r = 0; r < st; ++r) {
                const uint64_t at = cvf::granule_index(s, g) * w;
                for (uint32_t i = 0; i < w; ++i) h[i] = (at + i) * 0x9e3779b97f4a7c15ull;
                check(cudaMemcpy(d + at, h.data(), 8 * w, cudaMemcpyHostToDevice), "copy");
                s = cvf::granule_step(s, h.data(), w);
            }
            cpu[j] = s;
        }
        cvf_cuda_bulk_walk(nonce, d, g, w, g, nullptr, 0, n, st, o, 0);
        return verdict("far_walk", back(o, n), cpu);
    }
    if (k == "far_answer") {                              // far_answer NODES INSTANCES ROUNDS
        uint64_t n = A(v, 2), m = A(v, 3), q = A(v, 4), t = m - 1;
        void* p = mmap(nullptr, 32 * n * m, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
        if (p == MAP_FAILED) return 2;
        uint8_t* h = static_cast<uint8_t*>(p); std::vector<int64_t> cpu(q + 1);
        int64_t* o = dev<int64_t>(q + 1); uint8_t* d = dev<uint8_t>(32);
        for (uint64_t r = 0; r <= q; ++r) {               // the chain up to round r names the label that the next round reads
            cvf::answer_chain(nonce, root, h, n, m, t, 1, r, true, cpu.data());
            const uint64_t at = ((uint64_t)cpu[r] * m + t) * 32;
            cvf::instance_seed(seed, at, h + at);
            check(cudaMemcpy(d + at, h + at, 32, cudaMemcpyHostToDevice), "copy");
        }
        cvf_cuda_answer_chain(nonce, root, d, false, n, m, t, 1, q, true, o, 0);
        return verdict("far_answer", back(o, q + 1), cpu);
    }
    if (k == "pace") {                                    // pace GRANULES WORDS WALKS STEPS
        uint64_t g = A(v, 2); uint32_t w = (uint32_t)A(v, 3); uint64_t n = A(v, 4), st = A(v, 5);
        if (w % (8 * cvf::kWalkLanes)) return 2;
        std::vector<uint64_t> zero(w), cpu(n);
        for (uint64_t j = 0; j < n; ++j) {
            uint64_t s = (j + 1) * 0x9e3779b97f4a7c15ull;
            for (uint64_t r = 0; r < st; ++r) s = cvf::granule_step(s, zero.data(), w);
            cpu[j] = s;
        }
        uint64_t* o = dev<uint64_t>(n); uint64_t* d = dev<uint64_t>(w);
        pace_kernel<<<blocks_for(n * cvf::kWalkLanes, 256), 256>>>(d, g, w, n, st, o);
        check(cudaDeviceSynchronize(), "sync");
        return verdict("pace", back(o, n), cpu);
    }
    return 2;
}
