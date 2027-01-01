"""R&D workload approval (Plan A 'Total Research Transparency'): white/black/gold lists, compute caps and the
suggested titration progression. Policy engine only: it checks a manifest, it does not judge safety cases."""
from __future__ import annotations

import hashlib
import re
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

STAGES = ("caps", "ad_hoc", "human_interpretable", "safety_case")


@dataclass
class Manifest:
    workload_id: str
    code_sha256: str
    data_sha256: tuple = ()
    techniques: frozenset = frozenset()
    flops: float = 0.0
    domain: str = "software"
    reviewers: int = 0
    safety_case_sha256: str = None


@dataclass
class Policy:
    stage: str = "caps"
    flops_cap: float = 1e22
    code_whitelist: frozenset = frozenset()
    data_whitelist: frozenset = frozenset()
    technique_blacklist: frozenset = frozenset()
    gold: dict = field(default_factory=dict)          # domain -> techniques required on every workload
    min_reviewers: int = 2
    accepted_safety_cases: frozenset = frozenset()


@dataclass
class Decision:
    approved: bool
    reasons: list


def approve(m: Manifest, p: Policy) -> Decision:
    s, why = STAGES.index(p.stage), []
    if m.flops > p.flops_cap:
        why.append(f"compute {m.flops:.3g} FLOP exceeds cap {p.flops_cap:.3g}")
    bad = sorted(set(m.techniques) & set(p.technique_blacklist))
    if bad:
        why.append(f"blacklisted techniques: {bad}")
    miss = sorted(set(p.gold.get(m.domain, ())) - set(m.techniques))
    if miss:
        why.append(f"required (gold) techniques missing: {miss}")
    if s >= 1:
        if m.code_sha256 not in p.code_whitelist:
            why.append("code hash not on the whitelist")
        off = [d for d in m.data_sha256 if d not in p.data_whitelist]
        if off:
            why.append(f"{len(off)} data hash(es) not on the whitelist")
    if s >= 2 and m.reviewers < p.min_reviewers:
        why.append(f"needs {p.min_reviewers} human reviewers, has {m.reviewers}")
    if s >= 3 and m.safety_case_sha256 not in p.accepted_safety_cases:
        why.append("no accepted safety case")
    return Decision(not why, why)


def stage_for_year(year: int) -> str:
    """Suggested progression read off the plan's figure (approximate years): caps ~2030, safety-case ~2035."""
    return "caps" if year <= 2030 else "ad_hoc" if year <= 2033 else "human_interpretable" if year <= 2034 else "safety_case"


def record(chain, m: Manifest, d: Decision) -> str:
    return chain.append({"phase": "approval", "workload_id": m.workload_id, "code_sha256": m.code_sha256,
                         "approved": d.approved, "reasons": d.reasons})


# ---- an approved list of operations as GPU machine code -------------------------------------------------------------------
GPU_ARCH = "sm_90"                                        # H100, H200. sm_100: B200, sm_103: B300, sm_107: Rubin (needs a newer nvcc than 13.2; 13.5 has it)
GPU_WIDTH = 16                                            # numbers in the row that one thread works on
# Each operation changes the row v of W numbers. The two with weights read them from w and move on. A small set to show the mechanism.
GPU_OPS = {
    "matmul": "for (int i = 0; i < W; ++i) { t[i] = 0; for (int j = 0; j < W; ++j) t[i] += w[i * W + j] * v[j]; }\n"
              "    for (int i = 0; i < W; ++i) v[i] = t[i];\n    w += W * W;",
    "add_bias": "for (int i = 0; i < W; ++i) v[i] += w[i];\n    w += W;",
    "relu": "for (int i = 0; i < W; ++i) v[i] = fmaxf(v[i], 0.0f);",
    "silu": "for (int i = 0; i < W; ++i) v[i] = v[i] / (1.0f + expf(-v[i]));",
    "gelu": "for (int i = 0; i < W; ++i) v[i] = 0.5f * v[i] * (1.0f + erff(v[i] * 0.70710678f));",
    "softmax": "{ float m = v[0], s = 0; for (int i = 1; i < W; ++i) m = fmaxf(m, v[i]);\n"
               "      for (int i = 0; i < W; ++i) s += v[i] = expf(v[i] - m); for (int i = 0; i < W; ++i) v[i] /= s; }",
    "rms_norm": "{ float s = 0; for (int i = 0; i < W; ++i) s += v[i] * v[i];\n"
                "      s = rsqrtf(s / W + 1e-6f); for (int i = 0; i < W; ++i) v[i] *= s; }",
}


def cuda_source(ops) -> str:
    """One CUDA file with one kernel that applies these operations, in this order, to every row."""
    ops = list(ops)
    unknown = sorted({str(o) for o in ops if o not in GPU_OPS})
    if unknown or not ops:
        raise ValueError(f"REFUSE: not on the approved list: {unknown}" if unknown else "REFUSE: an empty list")
    steps = "\n".join(f"    // {i}: {o}\n    {GPU_OPS[o]}" for i, o in enumerate(ops))
    return (f"#define W {GPU_WIDTH}\n"
            'extern "C" __global__ void approved(const float* in, const float* w, float* out, int rows) {\n'
            "    int r = blockIdx.x * blockDim.x + threadIdx.x;\n    if (r >= rows) return;\n    float v[W], t[W];\n"
            "    for (int i = 0; i < W; ++i) v[i] = in[(size_t)r * W + i];\n"
            f"{steps}\n"
            "    for (int i = 0; i < W; ++i) out[(size_t)r * W + i] = v[i];\n    (void)t; (void)w;\n}\n")


CODE = (".text", ".rel.text", ".rela.text", ".nv.constant", ".nv.capmerc.text", ".nv.merc.rel.text", ".nv.merc.rela.text")


def machine_code(cubin: bytes) -> list:
    """(section name, bytes) of the code, its relocations and the constants it reads, in name order, from the 64-bit ELF file that nvcc writes. The other
    sections (notes, symbols, debug data) are left out, so two files with the same code can still differ: a loader has to compare the whole file.

    For Blackwell and Rubin nvcc writes the code a second time, in another form (.nv.capmerc.text and its relocations). The help of NVIDIA's tools
    doesn't mention it; an outside analysis (grigoryevko.github.io/nvopen-tools) says that the driver makes the final machine code from it."""
    if cubin[:6] != b"\x7fELF\x02\x01":
        raise ValueError("not a 64-bit little-endian ELF file")
    start, = struct.unpack_from("<Q", cubin, 0x28)
    size, count, names = struct.unpack_from("<HHH", cubin, 0x3A)
    head = [struct.unpack_from("<IIQQQQ", cubin, start + i * size) for i in range(count)]
    base = head[names][4]
    out = []
    for name, kind, _, _, at, length in head:
        text = cubin[base + name:cubin.index(b"\0", base + name)].decode()
        if text.startswith(CODE) and kind != 8:           # 8: a section without bytes in the file
            out.append((text, cubin[at:at + length]))
    if not any(n.startswith(".text") and code for n, code in out):
        raise ValueError("no machine code in this file")
    return sorted(out)


def approved_machine_code(ops, nvcc=None, workdir=None, arch=GPU_ARCH) -> dict:
    """The SHA-256 of the file that an approved list of operations compiles to, for an auditor to publish and a loader to compare with. It covers the whole
    file: the code in all its forms, and also the symbols, which say where a kernel starts. `code_sha256` is of the code alone, to compare compilers. Until
    Phase 21 only that was given, under the name `sha256`, and without the second form of the code that files for Blackwell hold.

    It says that this list, with this compiler, gives this code, and that anyone can repeat that. It does not say which code a GPU really
    runs: for that something the operator doesn't control has to read the code that was loaded. Another version of nvcc gives another file, so the
    version is returned too. Its code can still be the same: for the list in the tests, 13.2 and 13.5 agree for the H100 and differ for the B200 and
    B300. Two lists that the compiler turns into the same code share a digest, rightly: nvcc 13.2 does that with relu once or twice."""
    source = cuda_source(ops)
    exe = shutil.which(str(nvcc or "nvcc"))
    if exe is None:
        raise RuntimeError("REFUSE: no nvcc here, so nothing was compiled [UNCOMPILED_NO_NVCC]")
    with tempfile.TemporaryDirectory(dir=workdir) as d:
        src, out = Path(d) / "approved.cu", Path(d) / "approved.cubin"
        src.write_text(source, encoding="utf-8", newline="\n")
        subprocess.run([exe, "-cubin", f"-arch={arch}", "-O3", str(src), "-o", str(out)], check=True, capture_output=True, text=True)
        cubin = out.read_bytes()
    sections = machine_code(cubin)
    said = subprocess.run([exe, "--version"], check=True, capture_output=True, text=True).stdout
    h = hashlib.sha256()
    for name, code in sections:
        h.update(len(name).to_bytes(8, "big") + name.encode() + len(code).to_bytes(8, "big") + code)
    return {"sha256": hashlib.sha256(cubin).hexdigest(), "code_sha256": h.hexdigest(), "arch": arch, "nvcc": re.search(r"V[\d.]+", said)[0],
            "bytes": sum(len(c) for _, c in sections), "ops": list(ops)}
