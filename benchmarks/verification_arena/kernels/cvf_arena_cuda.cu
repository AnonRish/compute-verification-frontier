// cvf_arena_cuda.cu: CUDA kernels and host launchers for the cvf_arena_blue labelling and the exhaustive-attestation
// profile. [UNCOMPILED_NO_NVCC]: written where no nvcc exists (Windows and WSL Ubuntu of this repository's build
// machine, 2026-12-17). It has never been compiled or run. Every byte it writes is computed by the functions of
// cvf_arena_core.h, which the CPU tests compile with a host compiler and check against protocol.py; what is untested
// here is only the CUDA glue (indexing, launches, streams, events).
//
//   cvf_cuda_label_instances  fill: thread t labels graph instance t, node by node (node-major buffer)
//   cvf_cuda_merkle_trees     every Merkle level of every instance, one launch per level
//   cvf_cuda_gather           32-byte records at given entry indices (challenged labels and Merkle siblings)
//   cvf_cuda_link_saturate    pinned host pool -> device ring by cudaMemcpyAsync, at most `lead` windows in flight
//   cvf_cuda_attest_stream    a stream at the device's lowest priority, for running beside a serving engine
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

}  // namespace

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
