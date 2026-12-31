// The two launch calls that CUDA 13 programs make and GPGPU-Sim does not have yet (setup_sim.sh builds and preloads this).
#include <stddef.h>
struct Dim3 { unsigned x, y, z; };
extern "C" int cudaLaunchKernel(const void*, Dim3, Dim3, void**, size_t, void*);
extern "C" int __cudaGetKernel(void** kernel, const void* host_function) {
    *kernel = const_cast<void*>(host_function);
    return 0;
}
extern "C" int __cudaLaunchKernel(void* kernel, Dim3 grid, Dim3 block, const void** args, size_t shared, void* stream) {
    return cudaLaunchKernel(kernel, grid, block, const_cast<void**>(args), shared, stream);
}
