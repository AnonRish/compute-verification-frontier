// cvf_arena_cuda.cu: CUDA kernels and host launchers for the cvf_arena_blue labelling and the exhaustive-attestation
// profile. Every byte it writes is computed by the functions of cvf_arena_core.h, which the CPU tests compile with a host
// compiler and check against protocol.py; this file adds only the CUDA glue (indexing, launches, streams, events).
// First compiled and run on 2026-12-25, on a Tesla T4 with nvcc 13.2 (rehearsal_redteam_20261225T072109Z): equal to the CPU
// path. The attestation stream and the chase have not run. No H200 or H100 has run any of it [GPU_REQUIRED_UNRUN].
//
//   cvf_cuda_label_instances  fill: thread t labels graph instance t, node by node (node-major buffer)
//   cvf_cuda_merkle_trees     every Merkle level of every instance, one launch per level
//   cvf_cuda_gather           32-byte records at given entry indices (challenged labels and Merkle siblings)
//   cvf_cuda_link_saturate    pinned host pool -> device ring by cudaMemcpyAsync, at most `lead` windows in flight
//   cvf_cuda_attest_stream    a stream at the device's lowest priority, for running beside a serving engine
//   cvf_cuda_answer_chain     one thread answers a chained session: read a label, hash it into the next challenge
//   cvf_cuda_bulk_read        many threads read one buffer once: the bandwidth of the device's own memory
//   cvf_cuda_slow_fill        the bulk check's arena: slow labels, one thread each
//   cvf_cuda_bulk_walk        the bulk check's answer: one warp a walk
#include <cuda_runtime.h>

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "cvf_arena_core.h"
#include "cvf_arena_cuda.h"

namespace {

void check(cudaError_t e, const char* what) {
    if (e != cudaSuccess) throw std::runtime_error(std::string(what) + ": " + cudaGetErrorString(e));
}

unsigned blocks_for(uint64_t count, unsigned threads) { return (unsigned)((count + threads - 1) / threads); }

__global__ void label_kernel(const uint8_t* seeds, uint64_t m, uint64_t n, uint8_t* labels) {
    uint64_t t = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (t >= m) return;
    uint8_t seed[32];
    for (int i = 0; i < 32; ++i) seed[i] = seeds[32 * t + i];
    // Sequential by construction: node v reads labels this thread wrote for nodes < v (program order within one
    // thread makes its own global writes visible to its later reads).
    for (uint64_t v = 0; v < n; ++v) cvf::label_node(seed, n, m, t, v, labels);
}

__global__ void leaf_kernel(const uint8_t* labels, uint64_t count, uint8_t* tree) {
    uint64_t i = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i < count) cvf::merkle_leaf(labels + 32 * i, tree + 32 * i);
}

__global__ void level_kernel(const uint8_t* level, uint64_t half, uint64_t m, uint8_t* next) {
    uint64_t idx = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (idx >= half * m) return;
    uint64_t i = idx / m, t = idx % m;
    cvf::merkle_node(level + ((2 * i) * m + t) * 32, level + ((2 * i + 1) * m + t) * 32, next + (i * m + t) * 32);
}

__global__ void gather_kernel(const uint8_t* buf, const int64_t* idx, uint64_t count, uint8_t* out) {
    uint64_t j = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (j >= count) return;
    const uint8_t* src = buf + 32 * (uint64_t)idx[j];
    for (int b = 0; b < 32; ++b) out[32 * j + b] = src[b];
}

// One thread follows next[] for `steps` dependent reads: the latency of one read of this memory from the device.
__global__ void chase_kernel(const int64_t* next, uint64_t steps, int64_t start, int64_t* out) {
    if (blockIdx.x != 0 || threadIdx.x != 0) return;
    int64_t i = start;
    for (uint64_t s = 0; s < steps; ++s) i = next[i];
    *out = i;
}

struct Session { uint8_t nonce[32], root[32]; };

__global__ void answer_kernel(Session s, const uint8_t* labels, uint64_t n, uint64_t m, uint64_t t, uint64_t start,
                              uint64_t q, bool hashed, int64_t* nodes) {
    if (blockIdx.x != 0 || threadIdx.x != 0) return;
    cvf::answer_chain(s.nonce, s.root, labels, n, m, t, start, q, hashed, nodes);
}

__global__ void bulk_kernel(const uint64_t* buf, uint64_t words, uint64_t lanes, uint64_t key, uint64_t* out) {
    uint64_t lane = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (lane < lanes) out[lane] = cvf::bulk_lane(buf, words, lanes, lane, key);
}

struct Key { uint8_t b[32]; };

__global__ void slow_fill_kernel(Key seed, uint64_t first, uint64_t count, uint32_t cost, uint64_t* out) {
    const uint64_t i = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= count) return;
    uint32_t be[8];
    uint64_t w[4];
    cvf::slow_label(seed.b, first + i, cost, be);
    cvf::label_words(be, w);
    for (int j = 0; j < 4; ++j) out[4 * i + j] = w[j];
}

// One warp a walk: lane l folds words l, l + 32, ... of each granule, and two butterflies give every lane the XOR and
// the sum of the 32 lanes, so the next address is the same in all of them. Granules from `split` on are read from host
// (pinned host memory, over the link): a cheating prover's layout, for measuring what it costs.
__global__ void walk_kernel(Key nonce, const uint64_t* dev, uint64_t granules, uint32_t words, uint64_t split,
                            const uint64_t* host, uint64_t first, uint64_t walks, uint64_t steps, uint64_t* out) {
    const uint64_t w = ((uint64_t)blockIdx.x * blockDim.x + threadIdx.x) / cvf::kWalkLanes;
    const uint32_t lane = threadIdx.x % cvf::kWalkLanes;
    if (w >= walks) return;                                            // whole warps: blockDim is a multiple of 32
    uint64_t s = cvf::walk_start(nonce.b, first + w);
    for (uint64_t r = 0; r < steps; ++r) {
        const uint64_t g = cvf::granule_index(s, granules);
        const uint64_t* p = g < split ? dev + g * words : host + (g - split) * words;
        uint64_t x = cvf::lane_fold(s, p, words, lane), a = x;
        for (int o = 16; o > 0; o >>= 1) {
            x ^= __shfl_xor_sync(0xffffffffu, x, o);
            a += __shfl_xor_sync(0xffffffffu, a, o);
        }
        s = cvf::step_combine(s, x, a);
    }
    if (lane == 0) out[w] = s;
}

// Runs launch() between two events on `stream` and returns the seconds between them, on the device's clock.
template <class F>
double timed_launch(cudaStream_t stream, const char* what, F launch) {
    cudaEvent_t a, b;
    check(cudaEventCreate(&a), "cudaEventCreate"); check(cudaEventCreate(&b), "cudaEventCreate");
    check(cudaEventRecord(a, stream), "cudaEventRecord");
    launch();
    check(cudaGetLastError(), what);
    check(cudaEventRecord(b, stream), "cudaEventRecord");
    check(cudaEventSynchronize(b), what);
    float ms = 0.f;
    check(cudaEventElapsedTime(&ms, a, b), "cudaEventElapsedTime");
    cudaEventDestroy(a); cudaEventDestroy(b);
    return ms / 1e3;
}

}  // namespace

double cvf_cuda_answer_chain(const uint8_t nonce[32], const uint8_t root[32], const uint8_t* labels, bool host_memory,
                             uint64_t n, uint64_t m, uint64_t t, uint64_t start, uint64_t q, bool hashed,
                             int64_t* nodes_dev, cudaStream_t stream) {
    Session s;
    for (int i = 0; i < 32; ++i) { s.nonce[i] = nonce[i]; s.root[i] = root[i]; }
    const uint8_t* p = labels;
    if (host_memory) {
        void* dp = nullptr;
        check(cudaHostGetDevicePointer(&dp, const_cast<uint8_t*>(labels), 0), "cudaHostGetDevicePointer");
        p = static_cast<const uint8_t*>(dp);
    }
    return timed_launch(stream, "answer_kernel", [&] {
        answer_kernel<<<1, 1, 0, stream>>>(s, p, n, m, t, start, q, hashed, nodes_dev);
    });
}

double cvf_cuda_bulk_read(const uint64_t* buf_dev, uint64_t words, uint64_t lanes, uint64_t key, uint64_t* out_dev,
                          cudaStream_t stream) {
    const unsigned threads = 256;
    return timed_launch(stream, "bulk_kernel", [&] {
        bulk_kernel<<<blocks_for(lanes, threads), threads, 0, stream>>>(buf_dev, words, lanes, key, out_dev);
    });
}

double cvf_cuda_slow_fill(const uint8_t seed[32], uint64_t first, uint64_t count, uint32_t cost, uint64_t* out_dev,
                          cudaStream_t stream) {
    Key k;
    for (int i = 0; i < 32; ++i) k.b[i] = seed[i];
    const unsigned threads = 256;
    const uint64_t chunk = 1ull << 24;                                 // short launches
    return timed_launch(stream, "slow_fill_kernel", [&] {
        for (uint64_t a = 0; a < count; a += chunk) {
            const uint64_t c = count - a < chunk ? count - a : chunk;
            slow_fill_kernel<<<blocks_for(c, threads), threads, 0, stream>>>(k, first + a, c, cost, out_dev + 4 * a);
        }
    });
}

double cvf_cuda_bulk_walk(const uint8_t nonce[32], const uint64_t* buf_dev, uint64_t granules, uint32_t words,
                          uint64_t split, const uint64_t* rest_host, uint64_t first, uint64_t walks, uint64_t steps,
                          uint64_t* out_dev, cudaStream_t stream) {
    Key n;
    for (int i = 0; i < 32; ++i) n.b[i] = nonce[i];
    const uint64_t* rest = nullptr;
    if (split < granules) {
        void* dp = nullptr;
        check(cudaHostGetDevicePointer(&dp, const_cast<uint64_t*>(rest_host), 0), "cudaHostGetDevicePointer");
        rest = static_cast<const uint64_t*>(dp);
    }
    const unsigned threads = 256;
    return timed_launch(stream, "walk_kernel", [&] {
        walk_kernel<<<blocks_for(walks * cvf::kWalkLanes, threads), threads, 0, stream>>>(
            n, buf_dev, granules, words, split, rest, first, walks, steps, out_dev);
    });
}

double cvf_cuda_chase(const int64_t* next, bool host_memory, uint64_t steps, int64_t start, int64_t* end,
                      cudaStream_t stream) {
    const int64_t* p = next;
    if (host_memory) {
        void* dp = nullptr;
        check(cudaHostGetDevicePointer(&dp, const_cast<int64_t*>(next), 0), "cudaHostGetDevicePointer");
        p = static_cast<const int64_t*>(dp);
    }
    int64_t* out_dev = nullptr;
    check(cudaMalloc(&out_dev, sizeof(int64_t)), "cudaMalloc");
    cudaEvent_t a, b;
    check(cudaEventCreate(&a), "cudaEventCreate"); check(cudaEventCreate(&b), "cudaEventCreate");
    check(cudaEventRecord(a, stream), "cudaEventRecord");
    chase_kernel<<<1, 1, 0, stream>>>(p, steps, start, out_dev);
    check(cudaGetLastError(), "chase_kernel launch");
    check(cudaEventRecord(b, stream), "cudaEventRecord");
    check(cudaEventSynchronize(b), "cudaEventSynchronize");
    float ms = 0.f;
    check(cudaEventElapsedTime(&ms, a, b), "cudaEventElapsedTime");
    check(cudaMemcpy(end, out_dev, sizeof(int64_t), cudaMemcpyDeviceToHost), "cudaMemcpy");
    cudaFree(out_dev); cudaEventDestroy(a); cudaEventDestroy(b);
    return ms / 1e3;
}

void cvf_cuda_label_instances(const uint8_t* seeds_dev, uint64_t m, uint64_t n, uint8_t* labels_dev,
                              cudaStream_t stream) {
    const unsigned threads = 128;
    label_kernel<<<blocks_for(m, threads), threads, 0, stream>>>(seeds_dev, m, n, labels_dev);
    check(cudaGetLastError(), "label_kernel launch");
}

void cvf_cuda_merkle_trees(const uint8_t* labels_dev, uint64_t m, uint64_t n, uint8_t* tree_dev,
                           cudaStream_t stream) {
    const unsigned threads = 256;
    leaf_kernel<<<blocks_for(n * m, threads), threads, 0, stream>>>(labels_dev, n * m, tree_dev);
    check(cudaGetLastError(), "leaf_kernel launch");
    uint64_t off = 0, width = n;
    while (width > 1) {
        uint64_t next = off + width * m;
        level_kernel<<<blocks_for((width / 2) * m, threads), threads, 0, stream>>>(
            tree_dev + 32 * off, width / 2, m, tree_dev + 32 * next);
        check(cudaGetLastError(), "level_kernel launch");
        off = next; width /= 2;
    }
}

void cvf_cuda_gather(const uint8_t* buf_dev, const int64_t* idx_dev, uint64_t count, uint8_t* out_dev,
                     cudaStream_t stream) {
    const unsigned threads = 256;
    gather_kernel<<<blocks_for(count, threads), threads, 0, stream>>>(buf_dev, idx_dev, count, out_dev);
    check(cudaGetLastError(), "gather_kernel launch");
}

cvf::LinkStats cvf_cuda_link_saturate(uint8_t* ring_dev, uint64_t ring_windows, uint64_t window_bytes,
                                      const uint8_t* pool_pinned, uint64_t pool_windows, double seconds, int lead,
                                      cudaStream_t stream, std::vector<double>* completions) {
    if (lead < 1 || ring_windows < (uint64_t)lead || pool_windows < 1) throw std::invalid_argument("bad ring/lead");
    std::vector<cudaEvent_t> ev((size_t)lead);
    for (auto& e : ev) check(cudaEventCreateWithFlags(&e, cudaEventDisableTiming), "cudaEventCreate");
    using clk = std::chrono::steady_clock;
    const auto t0 = clk::now();
    auto elapsed = [&] { return std::chrono::duration<double>(clk::now() - t0).count(); };
    uint64_t issued = 0, done = 0;
    while (true) {
        bool time_left = elapsed() < seconds;
        if (time_left && issued - done < (uint64_t)lead) {
            check(cudaMemcpyAsync(ring_dev + (issued % ring_windows) * window_bytes,
                                  pool_pinned + (issued % pool_windows) * window_bytes, window_bytes,
                                  cudaMemcpyHostToDevice, stream), "cudaMemcpyAsync");
            check(cudaEventRecord(ev[issued % (uint64_t)lead], stream), "cudaEventRecord");
            ++issued;
        } else if (done < issued) {
            check(cudaEventSynchronize(ev[done % (uint64_t)lead]), "cudaEventSynchronize");
            if (completions) completions->push_back(elapsed());
            ++done;
        } else {
            break;
        }
    }
    const double s = elapsed();
    for (auto& e : ev) cudaEventDestroy(e);
    return cvf::LinkStats{done, done * window_bytes, s, s > 0 ? (double)(done * window_bytes) / s / 1e9 : 0.0};
}

cudaStream_t cvf_cuda_attest_stream() {
    int least = 0, greatest = 0;
    check(cudaDeviceGetStreamPriorityRange(&least, &greatest), "cudaDeviceGetStreamPriorityRange");
    cudaStream_t s;
    check(cudaStreamCreateWithPriority(&s, cudaStreamNonBlocking, least), "cudaStreamCreateWithPriority");
    return s;
}
