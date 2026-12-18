"""Honest k=8, nc=16 sessions as in test_an_honest_answer_has_exactly_the_bytes_of_the_capacity_formula; count rejections by problem."""
import collections, sys, time
sys.path.insert(0, "benchmarks/verification_arena"); sys.path.insert(0, "benchmarks/verification_arena/tests")
import test_arena_protocol_cpu as T
N = int(sys.argv[1]); probs = collections.Counter(); worst = 0.0; t0 = time.time(); bad_examples = []
for i in range(N):
    v, p = T.committed(k=8, nc=16)
    rev = v.reveal(); r = v.check(p.answer(rev)); worst = max(worst, r["elapsed_s"] or 0.0)
    if not r["accept"]:
        for pr in r["problems"]:
            probs[pr.split(" ")[0] + " " + " ".join(pr.split(" ")[1:4])] += 1
        if len(bad_examples) < 5: bad_examples.append((i, r["problems"], r["elapsed_s"]))
print(f"sessions {N} rejected {sum(1 for _ in bad_examples) if not probs else sum(probs.values())} worst_elapsed_s {worst:.4f} wall_s {time.time()-t0:.1f}")
print("problems", dict(probs)); print("examples", bad_examples)
