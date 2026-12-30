// cvf_arena_cuda.h: declarations of the launchers in cvf_arena_cuda.cu.
#pragma once
#include <stdint.h>

#include <vector>

namespace cvf {
struct LinkStats {
    uint64_t windows;   // windows whose copy completed
    uint64_t bytes;     // bytes those windows carried
    double seconds;     // host wall time from the first issue to the last completion
    double gbps;        // bytes / seconds / 1e9, on the host's own clock
};
}  // namespace cvf

#if defined(CVF_WITH_CUDA) || defined(__CUDACC__)
#include <cuda_runtime.h>

void cvf_cuda_label_instances(const uint8_t* seeds_dev, uint64_t m, uint64_t n, uint8_t* labels_dev,
                              cudaStream_t stream);
void cvf_cuda_merkle_trees(const uint8_t* labels_dev, uint64_t m, uint64_t n, uint8_t* tree_dev, cudaStream_t stream);
void cvf_cuda_gather(const uint8_t* buf_dev, const int64_t* idx_dev, uint64_t count, uint8_t* out_dev,
                     cudaStream_t stream);
cvf::LinkStats cvf_cuda_link_saturate(uint8_t* ring_dev, uint64_t ring_windows, uint64_t window_bytes,
                                      const uint8_t* pool_pinned, uint64_t pool_windows, double seconds, int lead,
                                      cudaStream_t stream, std::vector<double>* completions);
cudaStream_t cvf_cuda_attest_stream();
// Seconds for `steps` dependent reads of next[] by one device thread; next is device memory, or pinned host memory
// when host_memory is true (read over the link). *end receives the last index reached.
double cvf_cuda_chase(const int64_t* next, bool host_memory, uint64_t steps, int64_t start, int64_t* end,
                      cudaStream_t stream);
// Seconds for q rounds of cvf::answer_chain by one device thread, the best an honest prover's critical path can do.
// labels: device memory, or pinned host memory when host_memory is true. nodes_dev: q + 1 entries on the device.
double cvf_cuda_answer_chain(const uint8_t nonce[32], const uint8_t root[32], const uint8_t* labels, bool host_memory,
                             uint64_t n, uint64_t m, uint64_t t, uint64_t start, uint64_t q, bool hashed,
                             int64_t* nodes_dev, cudaStream_t stream);
// Seconds for `lanes` threads to read `words` 8-byte words between them (cvf::bulk_lane); out_dev: one value per lane.
double cvf_cuda_bulk_read(const uint64_t* buf_dev, uint64_t words, uint64_t lanes, uint64_t key, uint64_t* out_dev,
                          cudaStream_t stream);
// The bulk check (cvf_arena_blue/bulk.py). Seconds to write `count` slow labels from index `first`, four words each.
double cvf_cuda_slow_fill(const uint8_t seed[32], uint64_t first, uint64_t count, uint32_t cost, uint64_t* out_dev,
                          cudaStream_t stream);
// Seconds for walks first .. first + walks - 1, one warp each. Granules from `split` on are read from rest_host,
// pinned host memory; an honest prover has split = granules and no rest_host.
double cvf_cuda_bulk_walk(const uint8_t nonce[32], const uint64_t* buf_dev, uint64_t granules, uint32_t words,
                          uint64_t split, const uint64_t* rest_host, uint64_t first, uint64_t walks, uint64_t steps,
                          uint64_t* out_dev, cudaStream_t stream);
#endif
