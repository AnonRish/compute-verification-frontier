// cvf_arena_ext.cpp: PyTorch C++ extension over cvf_arena_core.h. CPU tensors run the shared core on the host (built
// and tested on CPU); CUDA tensors run cvf_arena_cuda.cu, compiled in only with -DCVF_WITH_CUDA, which needs nvcc
// [UNCOMPILED_NO_NVCC]. Byte layouts are those of cvf_arena_core.h: labels node-major [n, m, 32], trees
// [2n - 1, m, 32] with the leaves first and the roots last.
#include <pybind11/stl.h>
#include <torch/extension.h>

#include <chrono>
#include <cstring>
#include <string>
#include <vector>

#include "cvf_arena_core.h"
#include "cvf_arena_cuda.h"

#if defined(CVF_WITH_CUDA)
#include <ATen/cuda/CUDAContext.h>
#endif

namespace {

void check_seeds(const torch::Tensor& t, const char* name) {
    TORCH_CHECK(t.scalar_type() == torch::kUInt8 && t.dim() == 2 && t.size(1) == 32, name, ": uint8 [m, 32]");
    TORCH_CHECK(t.size(0) >= 1, name, ": at least one row");
}

torch::Tensor label_instances(torch::Tensor seeds, int64_t k_log2) {
    check_seeds(seeds, "seeds");
    TORCH_CHECK(k_log2 >= 2 && (uint64_t)k_log2 <= cvf::kMaxLog2N, "k_log2 in [2, 40]");
    auto s = seeds.contiguous();
    const uint64_t m = (uint64_t)s.size(0), n = 1ull << k_log2;
    auto out = torch::empty({(int64_t)n, (int64_t)m, 32}, s.options());
    if (s.is_cuda()) {
#if defined(CVF_WITH_CUDA)
        cvf_cuda_label_instances(s.data_ptr<uint8_t>(), m, n, out.data_ptr<uint8_t>(),
                                 at::cuda::getCurrentCUDAStream());
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    } else {
        cvf::label_instances(s.data_ptr<uint8_t>(), m, n, out.data_ptr<uint8_t>());
    }
    return out;
}

torch::Tensor merkle_trees(torch::Tensor labels) {
    TORCH_CHECK(labels.scalar_type() == torch::kUInt8 && labels.dim() == 3 && labels.size(2) == 32,
                "labels: uint8 [n, m, 32]");
    const uint64_t n = (uint64_t)labels.size(0), m = (uint64_t)labels.size(1);
    TORCH_CHECK(n >= 4 && (n & (n - 1)) == 0, "n must be a power of two, at least 4");
    auto l = labels.contiguous();
    auto tree = torch::empty({(int64_t)(2 * n - 1), (int64_t)m, 32}, l.options());
    if (l.is_cuda()) {
#if defined(CVF_WITH_CUDA)
        cvf_cuda_merkle_trees(l.data_ptr<uint8_t>(), m, n, tree.data_ptr<uint8_t>(), at::cuda::getCurrentCUDAStream());
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    } else {
        cvf::merkle_trees(l.data_ptr<uint8_t>(), m, n, tree.data_ptr<uint8_t>());
    }
    return tree;
}

torch::Tensor instance_seeds(torch::Tensor master, int64_t m) {
    TORCH_CHECK(master.scalar_type() == torch::kUInt8 && master.numel() == 32, "master: uint8 [32]");
    TORCH_CHECK(m >= 1, "m >= 1");
    auto ms = master.contiguous().cpu();
    auto out = torch::empty({m, 32}, ms.options());
    for (int64_t t = 0; t < m; ++t) cvf::instance_seed(ms.data_ptr<uint8_t>(), (uint64_t)t, out.data_ptr<uint8_t>() + 32 * t);
    return out;
}

torch::Tensor noise_windows(torch::Tensor pool, int64_t first_window, int64_t count, int64_t window_bytes) {
    TORCH_CHECK(pool.scalar_type() == torch::kUInt8 && pool.numel() == 32, "pool: uint8 [32]");
    TORCH_CHECK(count >= 1 && window_bytes >= 32 && window_bytes % 32 == 0 && first_window >= 0, "bad window shape");
    auto p = pool.contiguous().cpu();
    auto out = torch::empty({count, window_bytes}, p.options());
    uint8_t* o = out.data_ptr<uint8_t>();
    for (int64_t w = 0; w < count; ++w)
        for (int64_t b = 0; b < window_bytes / 32; ++b)
            cvf::noise_block(p.data_ptr<uint8_t>(), (uint64_t)(first_window + w), (uint64_t)b,
                             o + w * window_bytes + 32 * b);
    return out;
}

torch::Tensor gather(torch::Tensor buf, torch::Tensor idx) {
    TORCH_CHECK(buf.scalar_type() == torch::kUInt8 && buf.size(-1) == 32, "buf: uint8 [..., 32]");
    TORCH_CHECK(idx.scalar_type() == torch::kInt64 && idx.dim() == 1, "idx: int64 [count]");
    auto b = buf.contiguous();
    const int64_t entries = b.numel() / 32;
    auto i = idx.contiguous();
    auto out = torch::empty({i.size(0), 32}, b.options());
    if (b.is_cuda()) {
#if defined(CVF_WITH_CUDA)
        TORCH_CHECK(i.is_cuda(), "idx must be on the same device");
        // The bounds of idx are checked on the host copy before the launch.
        auto ic = i.cpu();
        TORCH_CHECK(ic.numel() == 0 || (ic.min().item<int64_t>() >= 0 && ic.max().item<int64_t>() < entries),
                    "index out of range");
        cvf_cuda_gather(b.data_ptr<uint8_t>(), i.data_ptr<int64_t>(), (uint64_t)i.size(0), out.data_ptr<uint8_t>(),
                        at::cuda::getCurrentCUDAStream());
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    } else {
        const int64_t* ip = i.data_ptr<int64_t>();
        for (int64_t j = 0; j < i.size(0); ++j) {
            TORCH_CHECK(ip[j] >= 0 && ip[j] < entries, "index out of range");
            std::memcpy(out.data_ptr<uint8_t>() + 32 * j, b.data_ptr<uint8_t>() + 32 * ip[j], 32);
        }
    }
    return out;
}

pybind11::dict link_saturate(torch::Tensor ring, torch::Tensor pool, double seconds, int64_t lead) {
#if defined(CVF_WITH_CUDA)
    TORCH_CHECK(ring.is_cuda() && ring.scalar_type() == torch::kUInt8 && ring.dim() == 2, "ring: CUDA uint8 [R, W]");
    TORCH_CHECK(!pool.is_cuda() && pool.is_pinned() && pool.scalar_type() == torch::kUInt8 && pool.dim() == 2 &&
                    pool.size(1) == ring.size(1), "pool: pinned host uint8 [P, W]");
    TORCH_CHECK(ring.is_contiguous() && pool.is_contiguous(), "contiguous buffers");
    std::vector<double> done;
    auto st = cvf_cuda_link_saturate(ring.data_ptr<uint8_t>(), (uint64_t)ring.size(0), (uint64_t)ring.size(1),
                                     pool.data_ptr<uint8_t>(), (uint64_t)pool.size(0), seconds, (int)lead,
                                     at::cuda::getCurrentCUDAStream(), &done);
    pybind11::dict d;
    d["windows"] = st.windows; d["bytes"] = st.bytes; d["seconds"] = st.seconds; d["gbps"] = st.gbps;
    d["completions_s"] = done;
    return d;
#else
    (void)ring; (void)pool; (void)seconds; (void)lead;
    TORCH_CHECK(false, "link_saturate needs CUDA: built without it [UNCOMPILED_NO_NVCC]");
    return pybind11::dict();
#endif
}

// Follows next[] for `steps` dependent reads from `start`. CUDA tensor: on the device; pinned CPU tensor with
// on_device: by one device thread over the link (CUDA build only); other CPU tensors: on the host. Returns the end
// index and the seconds taken (device events for the CUDA paths, the host steady clock otherwise).
pybind11::dict chase(torch::Tensor next, int64_t steps, int64_t start, bool on_device) {
    TORCH_CHECK(next.scalar_type() == torch::kInt64 && next.dim() == 1 && next.is_contiguous(), "next: int64 [N]");
    const int64_t N = next.size(0);
    TORCH_CHECK(steps >= 1 && start >= 0 && start < N, "steps >= 1, 0 <= start < N");
    auto cpu = next.is_cuda() ? next.cpu() : next;
    const int64_t* p = cpu.data_ptr<int64_t>();
    for (int64_t i = 0; i < N; ++i) TORCH_CHECK(p[i] >= 0 && p[i] < N, "next[] must stay inside the buffer");
    pybind11::dict d;
    if (next.is_cuda() || on_device) {
#if defined(CVF_WITH_CUDA)
        TORCH_CHECK(next.is_cuda() || next.is_pinned(), "a host buffer read by the device must be pinned");
        int64_t end = 0;
        double s = cvf_cuda_chase(next.data_ptr<int64_t>(), !next.is_cuda(), (uint64_t)steps, start, &end,
                                  at::cuda::getCurrentCUDAStream());
        d["end"] = end; d["seconds"] = s; d["where"] = next.is_cuda() ? "device" : "host-over-link";
        return d;
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    }
    auto t0 = std::chrono::steady_clock::now();
    int64_t i = start;
    for (int64_t s = 0; s < steps; ++s) i = p[i];
    d["end"] = i;
    d["seconds"] = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    d["where"] = "host";
    return d;
}

// The attested fill of exhaustive attestation (cvf_arena_blue/exhaustive.py): m instances of 2^k_log2 labels from
// one master seed, with their Merkle trees, on `device`. (3n - 1) x 32 bytes per instance; the roots are tree[-1].
std::vector<torch::Tensor> fill_hbm(torch::Tensor master, int64_t m, int64_t k_log2, const std::string& device) {
    auto seeds = instance_seeds(master, m).to(torch::Device(device));
    auto labels = label_instances(seeds, k_log2);
    auto tree = merkle_trees(labels);
    return {labels, tree};
}

bool with_cuda() {
#if defined(CVF_WITH_CUDA)
    return true;
#else
    return false;
#endif
}

}  // namespace

PYBIND11_MODULE(TORCH_EXTENSION_NAME, m) {
    m.doc() = "cvf_arena_blue labelling, Merkle trees, link noise and gathers (CPU; CUDA with -DCVF_WITH_CUDA)";
    m.def("label_instances", &label_instances, "labels of m graph instances, node-major [n, m, 32]");
    m.def("merkle_trees", &merkle_trees, "Merkle levels [2n - 1, m, 32], leaves first, roots last");
    m.def("instance_seeds", &instance_seeds, "seeds of m instances from a 32-byte master seed");
    m.def("fill_hbm", &fill_hbm, "labels and Merkle trees of m instances on a device: the attested fill",
          pybind11::arg("master"), pybind11::arg("m"), pybind11::arg("k_log2"), pybind11::arg("device") = "cpu");
    m.def("noise_windows", &noise_windows, "link-noise windows of the reference stream");
    m.def("gather", &gather, "32-byte records at entry indices");
    m.def("link_saturate", &link_saturate, "pinned host pool -> device ring, at most `lead` windows in flight");
    m.def("chase", &chase, "dependent reads of next[]: the read latency of that memory",
          pybind11::arg("next"), pybind11::arg("steps"), pybind11::arg("start") = 0, pybind11::arg("on_device") = false);
    m.def("with_cuda", &with_cuda, "whether the CUDA path was compiled in");
}
