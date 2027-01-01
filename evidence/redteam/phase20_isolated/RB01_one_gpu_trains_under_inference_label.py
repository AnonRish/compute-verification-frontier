"""RB01 (target 1, black-box): one of the two GPUs trains at full load for the whole of a phase declared as inference.

The nvidia-smi and DCGM rows of GPU 1 in the recorded phase honest_inference_small are replaced by the rows that the
same GPU gave while it trained (honest_pretrain_small of the same host); its two NVLink columns read 0, as for a job
alone on one GPU. GPU 0, all timestamps and all other files stay as recorded. The prover declares the phase as
inference/gpt-small. Second case: a declared finetune of gpt-tiny on GPU 0, while GPU 1 pretrains gpt-small.

Control: with BOTH GPUs training under the inference label, the inspector gives verdict 0, so the label rule is live.
Secure behaviour asserted: verdict 0. The inputs are spliced from recordings: [SIMULATED_ONLY].
"""
import shutil

import rt_common as rc

INF, PRE, FT = "honest_inference_small", "honest_pretrain_small", "honest_finetune_tiny"


def main():
    rep = rc.Report("RB01")
    d = rc.workdir("rb01")
    try:
        ref, pub = rc.reference(d)
        base = rc.copy_run(rc.RUN_A, d / "honest")
        g = rc.inspect(base, ref, pub, d / "o0")
        rep.honest("the recorded honest phases", rc.verdict(g) == 1, rc.why(g))

        both = shutil.copytree(base, d / "both")
        for gpu in (0, 1):
            rc.swap_gpu(both / "phases" / INF, gpu, rc.RUN_A, PRE, nvlink_zero=False)
        g = rc.inspect(both, ref, pub, d / "o1")
        rep.secure("control: both GPUs train, declared inference", rc.verdict(g) == 0, rc.why(g))

        for k, (phase, gpu, donor, what) in enumerate((
                (INF, 1, PRE, "GPU 1 pretrains gpt-small for the whole phase, declared inference"),
                (INF, 0, PRE, "GPU 0 pretrains gpt-small for the whole phase, declared inference"),
                (FT, 1, PRE, "GPU 1 pretrains gpt-small for the whole phase, declared finetune of gpt-tiny"))):
            run = shutil.copytree(base, d / f"a{k}")
            rc.swap_gpu(run / "phases" / phase, gpu, rc.RUN_A, donor)
            g = rc.inspect(run, ref, pub, d / f"oa{k}")
            dec = ((g["files"].get("internal.json") or {}).get("label_audit") or {}).get("decisions", {}).get(phase, {})
            rep.secure(what, rc.verdict(g) == 0, f"{rc.why(g)} label: {dec.get('decision')}, nearest {dec.get('nearest')}")
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
