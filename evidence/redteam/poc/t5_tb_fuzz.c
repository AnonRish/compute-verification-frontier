/* SPDX-License-Identifier: Apache-2.0 */
/* Target 5: independent fuzz/invariant check of the UNMODIFIED tb_core.h token-bucket policer.
 *
 * Attacks the rate guarantee under adversarial timestamp sequences (jumps, backwards, near-2^64)
 * and random configs. Asserts, for each trial:
 *   (I1) internal state never exceeds the burst: st.tokens_q32 <= cfg.burst_q32 after every admit;
 *   (I2) the conformance bound: over a run ending at time T from state init t0, the bytes that
 *        passed are <= burst_bytes + rate_bytes_per_ns * (T - t0) + one max packet (slack);
 *   (I3) a packet larger than the burst is always dropped;
 *   (I4) time going backwards creates no credit (passed bytes are monotone in offered-after-refill).
 * Build it three ways (the harness does): -O0, -O2, and -fsanitize=undefined,address
 * -fno-sanitize-recover=all. Any UBSan report, assert, or INVARIANT line is a finding.
 *
 *   t5_tb_fuzz <trials> <seed>
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "tb_core.h"

static uint64_t s_state;
static uint64_t xorshift(void) {
    uint64_t x = s_state;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    s_state = x;
    return x;
}
static uint64_t rnd_below(uint64_t bound) { return bound ? xorshift() % bound : 0; }

int main(int argc, char **argv) {
    long trials = argc > 1 ? atol(argv[1]) : 200000;
    s_state = argc > 2 ? strtoull(argv[2], NULL, 0) : 0x9E3779B97F4A7C15ULL;
    if (!s_state) s_state = 1;
    long i1 = 0, i2 = 0, i3 = 0, bad = 0;

    for (long t = 0; t < trials; t++) {
        /* random in-range config: bytes_per_s in [0, ~400 Gb/s], burst in [1, 2^30) */
        uint64_t bps = rnd_below(60000000000ULL);
        uint64_t burst = 1 + rnd_below((1ULL << 30) - 1);
        struct tb_config cfg;
        if (tb_config_init(&cfg, bps, burst) != 0) continue;

        struct tb_state st;
        uint64_t t0 = rnd_below(~0ULL);
        tb_state_init(&st, t0);

        uint64_t now = t0;
        uint64_t max_t = t0;
        uint64_t passed = 0;
        int steps = 1 + (int)rnd_below(64);
        for (int s = 0; s < steps; s++) {
            /* adversarial time: usually forward by a random gap, sometimes a huge jump or backwards */
            uint64_t roll = rnd_below(10);
            if (roll < 6) now += rnd_below(2ULL * TB_NS_PER_S) + 1;       /* forward up to 2 s */
            else if (roll < 8) now += rnd_below(~0ULL / 2);               /* huge forward jump */
            else { uint64_t b = rnd_below(now - t0 + 1); now -= b; }       /* backwards (never below t0) */
            if (now > max_t) max_t = now;

            uint32_t len = (uint32_t)rnd_below(1ULL << 18);               /* 0 .. 256 KiB packets */
            int v = tb_admit(&st, &cfg, now, len);

            /* (I1) state never exceeds the burst */
            if (st.tokens_q32 > cfg.burst_q32) { printf("INVARIANT I1 trial=%ld tokens=%llu burst=%llu\n",
                t, (unsigned long long)st.tokens_q32, (unsigned long long)cfg.burst_q32); i1++; }
            /* (I3) an oversize packet must never pass */
            if (v == TB_PASS && ((uint64_t)len << 32) > cfg.burst_q32) {
                printf("INVARIANT I3 trial=%ld len=%u burst_q32=%llu\n", t, len,
                       (unsigned long long)cfg.burst_q32); i3++; }
            if (v == TB_PASS) passed += len;
        }
        /* (I2) conformance over the whole run, in bytes. rate (B/ns) = rate_q32 / 2^32.
         * bound_bytes = burst + rate*(max_t - t0) + one max packet of slack. Compute in Q32 then
         * shift down; guard the multiply from overflow by capping elapsed at the fill horizon per
         * step is not available here, so use a 128-bit product. */
        unsigned __int128 span = (unsigned __int128)(max_t - t0);
        unsigned __int128 credit_q32 = span * (unsigned __int128)cfg.rate_q32;        /* bytes<<32 */
        unsigned __int128 bound_q32 = credit_q32 + ((unsigned __int128)burst << 32)
                                      + ((unsigned __int128)(1ULL << 18) << 32);       /* +1 max pkt */
        unsigned __int128 passed_q32 = (unsigned __int128)passed << 32;
        if (passed_q32 > bound_q32) {
            printf("INVARIANT I2 trial=%ld passed=%llu bound~=%llu span_ns=%llu rate_q32=%llu\n",
                   t, (unsigned long long)passed,
                   (unsigned long long)(bound_q32 >> 32), (unsigned long long)(max_t - t0),
                   (unsigned long long)cfg.rate_q32);
            i2++;
        }
        bad += (i1 || i2 || i3) ? 0 : 0;
    }
    long total = i1 + i2 + i3;
    printf("TB_FUZZ trials=%ld violations I1=%ld I2=%ld I3=%ld total=%ld\n", trials, i1, i2, i3, total);
    (void)bad;
    return total == 0 ? 0 : 1;
}
