// cvf_arena_ext.cpp: PyTorch C++ extension over cvf_arena_core.h. CPU tensors run the shared core on the host (built
// and tested on CPU); CUDA tensors run cvf_arena_cuda.cu, compiled in only with -DCVF_WITH_CUDA, which needs nvcc.
// Byte layouts are those of cvf_arena_core.h: labels node-major [n, m, 32], trees [2n - 1, m, 32] with the leaves first
// and the roots last.
#include <pybind11/stl.h>
#include <torch/extension.h>

#include <chrono>
#include <optional>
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

// q rounds of a chained answer (cvf::answer_chain) over labels [n, m, 32], instance t. CUDA labels: one device thread.
// Pinned CPU labels with on_device: one device thread reading over the link (CUDA build only). Other CPU labels: this
// host. Returns the q + 1 nodes and the seconds (device events for the CUDA paths, the host steady clock otherwise).
pybind11::dict answer_chain(torch::Tensor labels, torch::Tensor nonce, torch::Tensor root, int64_t q, int64_t t,
                            int64_t start, bool hashed, bool on_device) {
    TORCH_CHECK(labels.scalar_type() == torch::kUInt8 && labels.dim() == 3 && labels.size(2) == 32 &&
                    labels.is_contiguous(), "labels: contiguous uint8 [n, m, 32]");
    for (const auto& x : {nonce, root})
        TORCH_CHECK(!x.is_cuda() && x.scalar_type() == torch::kUInt8 && x.numel() == 32 && x.is_contiguous(),
                    "nonce, root: CPU uint8 [32]");
    const int64_t n = labels.size(0), m = labels.size(1);
    TORCH_CHECK(n >= 4 && (n & (n - 1)) == 0, "n must be a power of two, at least 4");
    TORCH_CHECK(q >= 1 && t >= 0 && t < m && start >= 0 && start < n, "q >= 1, 0 <= t < m, 0 <= start < n");
    const uint8_t *no = nonce.data_ptr<uint8_t>(), *ro = root.data_ptr<uint8_t>(), *lp = labels.data_ptr<uint8_t>();
    pybind11::dict d;
    if (labels.is_cuda() || on_device) {
#if defined(CVF_WITH_CUDA)
        TORCH_CHECK(labels.is_cuda() || labels.is_pinned(), "a host buffer read by the device must be pinned");
        auto dev = labels.is_cuda() ? labels.device() : torch::Device(torch::kCUDA);
        auto nodes = torch::empty({q + 1}, torch::TensorOptions().dtype(torch::kInt64).device(dev));
        d["seconds"] = cvf_cuda_answer_chain(no, ro, lp, !labels.is_cuda(), (uint64_t)n, (uint64_t)m, (uint64_t)t,
                                             (uint64_t)start, (uint64_t)q, hashed, nodes.data_ptr<int64_t>(),
                                             at::cuda::getCurrentCUDAStream());
        d["nodes"] = nodes.cpu();
        return d;
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    }
    auto nodes = torch::empty({q + 1}, torch::kInt64);
    auto t0 = std::chrono::steady_clock::now();
    cvf::answer_chain(no, ro, lp, (uint64_t)n, (uint64_t)m, (uint64_t)t, (uint64_t)start, (uint64_t)q, hashed,
                      nodes.data_ptr<int64_t>());
    d["seconds"] = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    d["nodes"] = nodes;
    return d;
}

// Reads all of buf (int64, one dimension) once, in `lanes` interleaved lanes, and returns the lane values and the seconds.
pybind11::dict bulk_read(torch::Tensor buf, int64_t lanes, int64_t key) {
    TORCH_CHECK(buf.scalar_type() == torch::kInt64 && buf.dim() == 1 && buf.is_contiguous(), "buf: int64 [words]");
    TORCH_CHECK(lanes >= 1 && lanes <= buf.size(0), "1 <= lanes <= words");
    auto out = torch::empty({lanes}, buf.options());
    const uint64_t words = (uint64_t)buf.size(0), L = (uint64_t)lanes;
    pybind11::dict d;
    if (buf.is_cuda()) {
#if defined(CVF_WITH_CUDA)
        d["seconds"] = cvf_cuda_bulk_read(reinterpret_cast<const uint64_t*>(buf.data_ptr<int64_t>()), words, L,
                                          (uint64_t)key, reinterpret_cast<uint64_t*>(out.data_ptr<int64_t>()),
                                          at::cuda::getCurrentCUDAStream());
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    } else {
        const uint64_t* p = reinterpret_cast<const uint64_t*>(buf.data_ptr<int64_t>());
        auto t0 = std::chrono::steady_clock::now();
        for (uint64_t i = 0; i < L; ++i) out.data_ptr<int64_t>()[i] = (int64_t)cvf::bulk_lane(p, words, L, i, (uint64_t)key);
        d["seconds"] = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    }
    d["lanes"] = out.cpu();
    return d;
}

const uint8_t* key32(const torch::Tensor& t, const char* name) {
    TORCH_CHECK(!t.is_cuda() && t.scalar_type() == torch::kUInt8 && t.numel() == 32 && t.is_contiguous(), name,
                ": CPU uint8 [32]");
    return t.data_ptr<uint8_t>();
}

// Writes the slow labels first, first + 1, ... into buf (int64, four words each); returns the seconds.
double slow_fill(torch::Tensor buf, torch::Tensor seed, int64_t cost, int64_t first) {
    TORCH_CHECK(buf.scalar_type() == torch::kInt64 && buf.dim() == 1 && buf.is_contiguous() && buf.size(0) > 0 &&
                    buf.size(0) % 4 == 0, "buf: contiguous int64 [4 x labels]");
    TORCH_CHECK(cost >= 1 && cost < (1ll << 31) && first >= 0, "1 <= cost < 2^31, first >= 0");
    const uint8_t* s = key32(seed, "seed");
    uint64_t* out = reinterpret_cast<uint64_t*>(buf.data_ptr<int64_t>());
    const uint64_t n = (uint64_t)buf.size(0) / 4;
    if (buf.is_cuda()) {
#if defined(CVF_WITH_CUDA)
        return cvf_cuda_slow_fill(s, (uint64_t)first, n, (uint32_t)cost, out, at::cuda::getCurrentCUDAStream());
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    }
    auto t0 = std::chrono::steady_clock::now();
    for (uint64_t i = 0; i < n; ++i) {
        uint32_t be[8];
        cvf::slow_label(s, (uint64_t)first + i, (uint32_t)cost, be);
        cvf::label_words(be, out + 4 * i);
    }
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

// Walks first .. first + walks - 1 of one bulk challenge: their last states, and the seconds. buf (int64) holds the
// first granules of the arena; an honest prover's holds all `granules`. The others come from `rest` (CPU; pinned when
// buf is on the device) or, on the CPU only, are rebuilt from `seed`, as the verifier does.
pybind11::dict bulk_walk(torch::Tensor buf, int64_t granules, int64_t words, torch::Tensor nonce, int64_t walks,
                         int64_t steps, std::optional<torch::Tensor> rest, std::optional<torch::Tensor> seed,
                         int64_t cost, int64_t first) {
    TORCH_CHECK(buf.scalar_type() == torch::kInt64 && buf.dim() == 1 && buf.is_contiguous(), "buf: contiguous int64");
    TORCH_CHECK(words >= 32 && words % 32 == 0 && words <= (1 << 20) && buf.size(0) % words == 0,
                "words: a multiple of 32, at most 2^20, that divides buf");
    TORCH_CHECK(granules >= 1 && walks >= 1 && steps >= 1 && first >= 0, "granules, walks, steps >= 1; first >= 0");
    const int64_t split = buf.size(0) / words;
    TORCH_CHECK(split <= granules, "buf holds more granules than the arena");
    const uint64_t* r = nullptr;
    const uint8_t* s = nullptr;
    if (split < granules) {
        TORCH_CHECK(rest.has_value() != seed.has_value(), "the granules buf does not hold: give rest or seed, not both");
        if (rest.has_value()) {
            TORCH_CHECK(!rest->is_cuda() && rest->scalar_type() == torch::kInt64 && rest->is_contiguous() &&
                            rest->numel() == (granules - split) * words, "rest: CPU int64, the granules buf does not hold");
            TORCH_CHECK(!buf.is_cuda() || rest->is_pinned(), "a host buffer read by the device must be pinned");
            r = reinterpret_cast<const uint64_t*>(rest->data_ptr<int64_t>());
        } else {
            TORCH_CHECK(!buf.is_cuda(), "the device path rebuilds nothing: give rest");
            TORCH_CHECK(cost >= 1 && cost < (1ll << 31), "1 <= cost < 2^31");
            s = key32(*seed, "seed");
        }
    }
    const uint8_t* no = key32(nonce, "nonce");
    const uint64_t* p = reinterpret_cast<const uint64_t*>(buf.data_ptr<int64_t>());
    auto out = torch::empty({walks}, buf.options());
    uint64_t* o = reinterpret_cast<uint64_t*>(out.data_ptr<int64_t>());
    pybind11::dict d;
    if (buf.is_cuda()) {
#if defined(CVF_WITH_CUDA)
        d["seconds"] = cvf_cuda_bulk_walk(no, p, (uint64_t)granules, (uint32_t)words, (uint64_t)split, r,
                                          (uint64_t)first, (uint64_t)walks, (uint64_t)steps, o,
                                          at::cuda::getCurrentCUDAStream());
#else
        TORCH_CHECK(false, "built without CUDA [UNCOMPILED_NO_NVCC]");
#endif
    } else {
        std::vector<uint64_t> scratch(s ? (size_t)words : 0);
        auto t0 = std::chrono::steady_clock::now();
        for (int64_t i = 0; i < walks; ++i)
            o[i] = cvf::bulk_walk_host(p, (uint64_t)granules, (uint32_t)words, (uint64_t)split, r, s, (uint32_t)cost,
                                       cvf::walk_start(no, (uint64_t)(first + i)), (uint64_t)steps, scratch.data());
        d["seconds"] = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    }
    d["states"] = out.cpu();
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
    m.doc() = "cvf_arena_blue labelling, Merkle trees, link noise, gathers, bulk check (CPU; CUDA with -DCVF_WITH_CUDA)";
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
    m.def("answer_chain", &answer_chain, "q chained rounds: read a label, hash it into the next challenge",
          pybind11::arg("labels"), pybind11::arg("nonce"), pybind11::arg("root"), pybind11::arg("q"),
          pybind11::arg("t") = 0, pybind11::arg("start") = 0, pybind11::arg("hashed") = true,
          pybind11::arg("on_device") = false);
    m.def("bulk_read", &bulk_read, "read a whole buffer once: the bandwidth of that memory",
          pybind11::arg("buf"), pybind11::arg("lanes"), pybind11::arg("key") = 1);
    m.def("slow_fill", &slow_fill, "the bulk check's arena: slow labels from index `first`, four words each",
          pybind11::arg("buf"), pybind11::arg("seed"), pybind11::arg("cost"), pybind11::arg("first") = 0);
    m.def("bulk_walk", &bulk_walk, "walks of one bulk challenge: their last states",
          pybind11::arg("buf"), pybind11::arg("granules"), pybind11::arg("words"), pybind11::arg("nonce"),
          pybind11::arg("walks"), pybind11::arg("steps"), pybind11::arg("rest") = pybind11::none(),
          pybind11::arg("seed") = pybind11::none(), pybind11::arg("cost") = 1, pybind11::arg("first") = 0);
    m.def("with_cuda", &with_cuda, "whether the CUDA path was compiled in");
}
