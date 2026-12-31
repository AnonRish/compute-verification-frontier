// ops_check.cu: the instruction kinds that the arena's kernels use, one at a time, compared with the CPU. It exists because
// GPGPU-Sim (4195dd4) got seven of them wrong; accel_sim.patch fixes those. Built by setup_sim.sh.
#include <cuda_runtime.h>

#include <cstdint>
#include <cstdio>

#define HD __host__ __device__
constexpr int kOps = 16, kLanes = 128;

HD uint64_t mul_hi(uint64_t a, uint64_t b) {
#ifdef __CUDA_ARCH__
    return __umul64hi(a, b);
#else
    return (uint64_t)((unsigned __int128)a * b >> 64);
#endif
}

HD uint64_t clz64(uint64_t a) {
#ifdef __CUDA_ARCH__
    return (uint64_t)__clzll(a);
#else
    return a ? (uint64_t)__builtin_clzll(a) : 64;
#endif
}

// One 64-bit result for each kind of instruction.
HD uint64_t op(int k, uint64_t x, uint64_t y) {
    switch (k) {
        case 0: return x ^ y;
        case 1: return x + y;
        case 2: return x * y;
        case 3: return (x << 23) | (x >> 41);
        case 4: return x >> (y & 63);
        case 5: return x << (y & 63);
        case 6: return mul_hi(x, y);
        case 7: return x % (y | 1);
        case 8: return x < y ? x : y;
        case 9: return clz64(x >> 7);
        case 10: return (uint16_t)((uint16_t)x >> (y & 7));
        case 11: return (uint8_t)(x >> 8) | (uint64_t)(uint8_t)y << 32;
        case 12: return x - y;
        case 13: return (uint32_t)x % ((uint32_t)y | 1);
        case 14: return (x & y) | (~x & 0xff00ff00ff00ff00ull);
        default: return x > y ? x : y;
    }
}
const char* const kNames[kOps] = {"xor", "add", "mul.lo", "rotate", "shr", "shl", "mul.hi", "rem.u64", "min", "clz", "shr.16",
                                  "bytes", "sub", "rem.u32", "and-or with a 64-bit constant", "max"};

__global__ void op_kernel(const uint64_t* a, uint64_t* out, int k) {
    const unsigned i = threadIdx.x;
    out[i] = op(k, a[i], a[kLanes + i]);
}

// Shuffles of one warp: a single exchange at distances 16 and 1, a butterfly of XOR and of sums, and a 32-bit exchange.
__global__ void shuffle_kernel(const uint64_t* a, uint64_t* out, int k) {
    const unsigned i = threadIdx.x;
    uint64_t r = a[i];
    if (k == 0) r = __shfl_xor_sync(0xffffffffu, r, 16);
    if (k == 1) r = __shfl_xor_sync(0xffffffffu, r, 1);
    if (k == 2) for (int s = 16; s > 0; s >>= 1) r ^= __shfl_xor_sync(0xffffffffu, r, s);
    if (k == 3) for (int s = 16; s > 0; s >>= 1) r += __shfl_xor_sync(0xffffffffu, r, s);
    if (k == 4) r = (uint64_t)__shfl_xor_sync(0xffffffffu, (uint32_t)r, 4);
    out[i] = r;
}

// A load and a store at `far`, past the first 4 GB. Nothing is allocated there: only the emulator allows that.
__global__ void far_kernel(const uint64_t* a, uint64_t* far, uint64_t* out) {
    const unsigned i = threadIdx.x;
    out[i] = far[i];
    far[kLanes + i] = a[i];
}

uint64_t shuffled(const uint64_t* a, int k, unsigned i) {
    const unsigned b = i & ~31u;
    if (k == 0) return a[i ^ 16];
    if (k == 1) return a[i ^ 1];
    if (k == 4) return (uint32_t)a[i ^ 4];
    uint64_t r = 0;
    for (unsigned j = 0; j < 32; ++j) r = k == 2 ? r ^ a[b + j] : r + a[b + j];
    return r;
}

int main() {
    uint64_t a[2 * kLanes], out[kLanes], s = 1;
    for (auto& w : a) { s = s * 6364136223846793005ull + 1442695040888963407ull; w = s ^ (s >> 29); }
    uint64_t *da, *d;
    cudaMalloc(&da, sizeof a); cudaMalloc(&d, sizeof out);
    cudaMemcpy(da, a, sizeof a, cudaMemcpyHostToDevice);
    int wrong = 0;
    auto report = [&](const char* name, int bad) { printf("CVF %s: %s\n", name, bad ? "WRONG" : "ok"); wrong += bad != 0; };
    for (int k = 0; k < kOps; ++k) {
        op_kernel<<<1, kLanes>>>(da, d, k);
        cudaMemcpy(out, d, sizeof out, cudaMemcpyDeviceToHost);
        int bad = 0;
        for (int i = 0; i < kLanes; ++i) bad += out[i] != op(k, a[i], a[kLanes + i]);
        report(kNames[k], bad);
    }
    const char* const sh[5] = {"shuffle by 16", "shuffle by 1", "butterfly XOR", "butterfly sum", "32-bit shuffle"};
    for (int k = 0; k < 5; ++k) {
        shuffle_kernel<<<1, kLanes>>>(da, d, k);
        cudaMemcpy(out, d, sizeof out, cudaMemcpyDeviceToHost);
        int bad = 0;
        for (int i = 0; i < kLanes; ++i) bad += out[i] != shuffled(a, k, (unsigned)i);
        report(sh[k], bad);
    }
    uint64_t* far = d + (5ull << 30) / 8;                 // 5 GB further on
    cudaMemcpy(far, a + kLanes, sizeof out, cudaMemcpyHostToDevice);
    far_kernel<<<1, kLanes>>>(da, far, d);
    int bad = 0;
    cudaMemcpy(out, d, sizeof out, cudaMemcpyDeviceToHost);
    for (int i = 0; i < kLanes; ++i) bad += out[i] != a[kLanes + i];
    cudaMemcpy(out, far + kLanes, sizeof out, cudaMemcpyDeviceToHost);
    for (int i = 0; i < kLanes; ++i) bad += out[i] != a[i];
    report("load and store past 4 GB", bad);
    printf("CVF instructions: %d of %d kinds wrong\n", wrong, kOps + 6);
    return wrong ? 1 : 0;
}
