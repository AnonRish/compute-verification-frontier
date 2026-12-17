"""Build the cvf_arena_ext PyTorch extension.

    python setup.py build_ext --inplace            # CPU path: any C++17 compiler torch supports
    CVF_WITH_CUDA=1 python setup.py build_ext --inplace   # also the CUDA path: needs nvcc (on the H200 box)

Without CVF_WITH_CUDA=1 only cvf_arena_ext.cpp is compiled and every CUDA entry point refuses at run time
("built without CUDA [UNCOMPILED_NO_NVCC]"). Nothing here downloads anything.
"""
import os
from pathlib import Path

from setuptools import setup
from torch.utils.cpp_extension import BuildExtension, CppExtension, CUDAExtension

HERE = Path(__file__).resolve().parent
cuda = os.environ.get("CVF_WITH_CUDA") == "1"
if cuda:
    ext = CUDAExtension("cvf_arena_ext", ["cvf_arena_ext.cpp", "cvf_arena_cuda.cu"], include_dirs=[str(HERE)],
                        define_macros=[("CVF_WITH_CUDA", "1")],
                        extra_compile_args={"cxx": ["-O2"], "nvcc": ["-O3", "-std=c++17"]})
else:
    ext = CppExtension("cvf_arena_ext", ["cvf_arena_ext.cpp"], include_dirs=[str(HERE)],
                       extra_compile_args=["-O2"] if os.name != "nt" else ["/O2"])
setup(name="cvf_arena_ext", ext_modules=[ext], cmdclass={"build_ext": BuildExtension.with_options(use_ninja=False)})
