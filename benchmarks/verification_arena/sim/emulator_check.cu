// emulator_check.cu: runs the launchers of ../kernels/cvf_arena_cuda.cu, unchanged, and compares every byte with the CPU
// path of cvf_arena_core.h. Built by setup_sim.sh and run by run_sim.py inside GPGPU-Sim, so no GPU is involved.
//   emulator_check label  INSTANCES NODES          the sequential labels
//   emulator_check answer NODES ROUNDS HASHED      one thread answers a chained session
//   emulator_check bulk   WORDS LANES              many threads read one buffer once
//   emulator_check fill   LABELS COST              the bulk check's slow labels
//   emulator_check walk   GRANULES WORDS WALKS STEPS   the bulk check's walks
// With CVF_FLIP=1 one byte of the CPU path's answer is changed first, so the comparison has to fail.
#include "cvf_arena_cuda.cu"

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
    if (k == "fill") {                                    // fill COUNT COST
        uint64_t n = A(v, 2); uint32_t cost = (uint32_t)A(v, 3);
        std::vector<uint64_t> cpu(4 * n);
        for (uint64_t i = 0; i < n; ++i) { uint32_t be[8]; cvf::slow_label(seed, i, cost, be); cvf::label_words(be, &cpu[4 * i]); }
        uint64_t* o = dev<uint64_t>(4 * n);
        cvf_cuda_slow_fill(seed, 0, n, cost, o, 0);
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
    return 2;
}
