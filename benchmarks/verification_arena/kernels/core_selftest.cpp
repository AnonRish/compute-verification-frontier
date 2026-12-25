// core_selftest.cpp: a command-line driver for cvf_arena_core.h, so the CPU tests can compare its bytes with
// cvf_arena_blue/protocol.py and exhaustive.py, and time its sequential label rate. Built by
// tests/test_arena_kernels_native.py with whatever C++17 compiler is on PATH (-O2 -Wall -Wextra -Werror).
//
//   core_selftest parents    <seed hex> <k>                  one line per node: v p0 [p1 [p2]]
//   core_selftest labels     <seed hex> <k>                  root, then every label, one hex per line
//   core_selftest fill       <master hex> <m> <k>            the Merkle root of each of m instances
//   core_selftest challenges <nonce hex> <root hex> <k> <q>  q challenge indices
//   core_selftest chain      <nonce hex> <root hex> <k> <i> <label hex>
//   core_selftest answer     <seed hex> <nonce hex> <root hex> <k> <q>  the q nodes of a chained session, in order
//   core_selftest noise      <pool hex> <window> <blocks>    one 32-byte block per line
//   core_selftest bench      <k> <reps>                      JSON: seconds per sequential label evaluation
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "cvf_arena_core.h"

namespace {

bool parse_hex32(const char* s, uint8_t out[32]) {
    if (std::strlen(s) != 64) return false;
    for (int i = 0; i < 32; ++i) {
        unsigned v = 0;
        if (std::sscanf(s + 2 * i, "%2x", &v) != 1) return false;
        out[i] = (uint8_t)v;
    }
    return true;
}

void print_hex(const uint8_t* p) {
    for (int i = 0; i < 32; ++i) std::printf("%02x", p[i]);
    std::printf("\n");
}

uint64_t arg_u64(const char* s) { return std::strtoull(s, nullptr, 10); }

int usage() {
    std::fprintf(stderr, "usage: core_selftest parents|labels|fill|challenges|chain|answer|noise|bench ...\n");
    return 2;
}

void tree_root(const std::vector<uint8_t>& labels, uint64_t m, uint64_t n, uint64_t t, uint8_t root[32],
               std::vector<uint8_t>& tree) {
    tree.assign((2 * n - 1) * m * 32, 0);
    cvf::merkle_trees(labels.data(), m, n, tree.data());
    std::memcpy(root, tree.data() + ((2 * n - 2) * m + t) * 32, 32);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return usage();
    std::string cmd = argv[1];
    uint8_t a[32], b[32], c[32];
    if (cmd == "parents" && argc == 4 && parse_hex32(argv[2], a)) {
        uint64_t k = arg_u64(argv[3]), n = 1ull << k;
        if (k < 2 || k > cvf::kMaxLog2N) return usage();
        for (uint64_t v = 0; v < n; ++v) {
            uint64_t ps[3];
            int np = cvf::parents(a, n, v, ps);
            std::printf("%llu", (unsigned long long)v);
            for (int i = 0; i < np; ++i) std::printf(" %llu", (unsigned long long)ps[i]);
            std::printf("\n");
        }
        return 0;
    }
    if (cmd == "labels" && argc == 4 && parse_hex32(argv[2], a)) {
        uint64_t k = arg_u64(argv[3]), n = 1ull << k;
        if (k < 2 || k > 24) return usage();
        std::vector<uint8_t> labels(n * 32), tree;
        cvf::label_instances(a, 1, n, labels.data());
        tree_root(labels, 1, n, 0, b, tree);
        print_hex(b);
        for (uint64_t v = 0; v < n; ++v) print_hex(labels.data() + 32 * v);
        return 0;
    }
    if (cmd == "fill" && argc == 5 && parse_hex32(argv[2], a)) {
        uint64_t m = arg_u64(argv[3]), k = arg_u64(argv[4]), n = 1ull << k;
        if (k < 2 || k > 20 || m < 1 || m > 4096) return usage();
        std::vector<uint8_t> seeds(m * 32), labels(n * m * 32), tree;
        for (uint64_t t = 0; t < m; ++t) cvf::instance_seed(a, t, seeds.data() + 32 * t);
        cvf::label_instances(seeds.data(), m, n, labels.data());
        tree.assign((2 * n - 1) * m * 32, 0);
        cvf::merkle_trees(labels.data(), m, n, tree.data());
        for (uint64_t t = 0; t < m; ++t) print_hex(tree.data() + ((2 * n - 2) * m + t) * 32);
        return 0;
    }
    if (cmd == "challenges" && argc == 6 && parse_hex32(argv[2], a) && parse_hex32(argv[3], b)) {
        uint64_t n = 1ull << arg_u64(argv[4]), q = arg_u64(argv[5]);
        for (uint64_t i = 0; i < q; ++i) std::printf("%llu\n", (unsigned long long)cvf::challenge(a, b, n, i));
        return 0;
    }
    if (cmd == "chain" && argc == 7 && parse_hex32(argv[2], a) && parse_hex32(argv[3], b) && parse_hex32(argv[6], c)) {
        uint64_t n = 1ull << arg_u64(argv[4]), i = arg_u64(argv[5]);
        std::printf("%llu\n", (unsigned long long)cvf::chain_next(a, b, n, i, c));
        return 0;
    }
    if (cmd == "answer" && argc == 7 && parse_hex32(argv[2], a) && parse_hex32(argv[3], b) && parse_hex32(argv[4], c)) {
        uint64_t k = arg_u64(argv[5]), q = arg_u64(argv[6]), n = 1ull << k;
        if (k < 2 || k > 24 || q < 1) return usage();
        std::vector<uint8_t> labels(n * 32);
        std::vector<int64_t> nodes(q + 1);
        cvf::label_instances(a, 1, n, labels.data());
        cvf::answer_chain(b, c, labels.data(), n, 1, 0, cvf::challenge(b, c, n, 0), q, true, nodes.data());
        for (uint64_t i = 0; i < q; ++i) std::printf("%lld\n", (long long)nodes[i]);
        return 0;
    }
    if (cmd == "noise" && argc == 5 && parse_hex32(argv[2], a)) {
        uint64_t w = arg_u64(argv[3]), blocks = arg_u64(argv[4]);
        for (uint64_t i = 0; i < blocks; ++i) { cvf::noise_block(a, w, i, b); print_hex(b); }
        return 0;
    }
    if (cmd == "bench" && argc == 4) {
        uint64_t k = arg_u64(argv[2]), reps = arg_u64(argv[3]), n = 1ull << k;
        if (k < 2 || k > 24 || reps < 1) return usage();
        // Two rates. "with_parents": what the honest prover and the verifier pay (the edge PRF is recomputed per
        // node). "table": a prover that kept the public parent table pays only the label hash on the critical
        // path; that is tau_seq of bound B2 for this CPU and this portable SHA-256 (no SHA extensions).
        std::memset(a, 7, 32);
        std::vector<uint8_t> labels(n * 32);
        std::vector<uint64_t> tab(n * 3);
        std::vector<int> deg(n);
        for (uint64_t v = 0; v < n; ++v) deg[v] = cvf::parents(a, n, v, &tab[3 * v]);
        double best_full = 1e300, best_tab = 1e300;
        for (uint64_t r = 0; r < reps; ++r) {
            auto t0 = std::chrono::steady_clock::now();
            cvf::label_instances(a, 1, n, labels.data());
            double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            if (s < best_full) best_full = s;
            t0 = std::chrono::steady_clock::now();
            for (uint64_t v = 0; v < n; ++v) {
                const uint8_t* pl[3];
                for (int i = 0; i < deg[v]; ++i) pl[i] = labels.data() + 32 * tab[3 * v + i];
                cvf::label(a, v, pl, deg[v], labels.data() + 32 * v);
            }
            s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            if (s < best_tab) best_tab = s;
        }
        unsigned sink = 0;
        for (uint64_t i = 0; i < n * 32; i += 4096) sink ^= labels[i];
        std::printf("{\"k\": %llu, \"reps\": %llu, \"seconds_per_label_with_parents\": %.6e, "
                    "\"seconds_per_label_table\": %.6e, \"sink\": %u}\n",
                    (unsigned long long)k, (unsigned long long)reps, best_full / (double)n, best_tab / (double)n,
                    sink);
        return 0;
    }
    return usage();
}
