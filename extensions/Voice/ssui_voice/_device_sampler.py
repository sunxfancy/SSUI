"""Single-dispatch Drama 3 nucleus sampling on Windows AMD OpenCL."""
import ctypes as c
from contextlib import ExitStack

import numpy as np


_SOURCE = b"""
#pragma OPENCL EXTENSION cl_khr_fp64 : enable
int draw(global double *cdf, local ushort *ids, double p, int k, double u) {
    int lo = 0, hi = k-1;
    while (lo < hi) {
        int m = (lo+hi)/2;
        if (cdf[m] <= p*cdf[4095]) lo = m+1;
        else hi = m;
    }
    double target = u*cdf[lo];
    hi = lo;
    lo = 0;
    while (lo < hi) {
        int m = (lo+hi)/2;
        if (cdf[m] < target) lo = m+1;
        else hi = m;
    }
    return ids[lo];
}

kernel void nucleus(global const float *scores, global int *out, global double *cdf) {
    local float keys[4096];
    local ushort ids[4096];
    local double sums[256];
    int t = get_local_id(0);
    for (int i=t; i<4096; i+=256) {
        keys[i] = scores[i];
        ids[i] = i;
    }
    barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE);
    // Bitonic network. Original index breaks ties like stable argsort.
    for (int width=2; width<=4096; width*=2) {
        for (int s=width/2; s; s/=2) {
            for (int j=t; j<2048; j+=256) {
                int a=2*j-(j&(s-1)), b=a+s;
                float x=keys[a], y=keys[b];
                int u=ids[a], v=ids[b];
                if ((x<y || (x==y && u>v)) != ((a&width)!=0)) {
                    keys[a]=y; keys[b]=x;
                    ids[a]=v; ids[b]=u;
                }
            }
            barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE);
        }
    }
    double acc=0;
    for (int i=t*16; i<t*16+16; ++i) {
        acc += exp((double)(scores[ids[i]]-scores[ids[0]]));
        cdf[i]=acc;
    }
    sums[t]=acc;
    barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE);
    if (!t) {
        for (int i=1; i<256; ++i) sums[i]+=sums[i-1];
    }
    barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE);
    if (t) {
        for (int i=t*16; i<t*16+16; ++i) cdf[i]+=sums[t-1];
    }
    barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE);
    if (!t) {
        global const int *recent=(global const int *)(scores+4096);
        global const double *randoms=(global const double *)(recent+16);
        int code=draw(cdf, ids, 0.9, 4096, randoms[0]);
        int repeat=0;
        for (int i=0; i<16; ++i) repeat |= recent[i]==code;
        out[0]=repeat ? draw(cdf, ids, 0.95, 30, randoms[1]) : code;
        out[1]=repeat;
    }
}
"""


def check(status):
    if status:
        raise RuntimeError(f"OpenCL error {status}")


P, U, Z, Q = c.c_void_p, c.c_uint, c.c_size_t, c.c_uint64


class DeviceSampler:
    def __init__(self):
        dll = c.WinDLL("OpenCL.dll")

        def bind(name, result, *args):
            f = getattr(dll, "cl"+name)
            f.restype, f.argtypes = result, args
            return f

        platforms = bind("GetPlatformIDs", c.c_int, U, P, P)
        devices = bind("GetDeviceIDs", c.c_int, P, Q, U, P, P)
        info = bind("GetDeviceInfo", c.c_int, P, U, Z, P, P)
        count = U()
        check(platforms(0, None, c.byref(count)))
        ids = (P*count.value)()
        check(platforms(len(ids), ids, None))
        device, vendor = P(), U()
        for platform in ids:
            if devices(platform, 4, 1, c.byref(device), None) == 0:
                check(info(device, 0x1001, 4, c.byref(vendor), None))
                if vendor.value == 0x1002:
                    break
        else:
            raise RuntimeError("AMD OpenCL GPU unavailable")

        self.input = np.empty(4096+16+4, np.float32)
        self.history = self.input[4096:4112].view(np.int32)
        self.randoms = self.input[4112:].view(np.float64)
        self.output = np.empty(2, np.int32)
        self.size = Z(256)
        with ExitStack() as stack:
            def create(kind, types, *args):
                err = c.c_int()
                obj = bind("Create"+kind, P, *types, P)(*args, c.byref(err))
                check(err.value)
                release = "MemObject" if kind == "Buffer" else kind.split("With")[0]
                stack.callback(bind("Release"+release, c.c_int, P), obj)
                return obj

            ctx = create("Context", (P,U,P,P,P), None, 1, c.byref(device), None, None)
            self.queue = create("CommandQueue", (P,P,Q), ctx, device, 0)
            src = c.c_char_p(_SOURCE)
            program = create("ProgramWithSource", (P,U,P,P), ctx, 1, c.byref(src), None)
            build = bind("BuildProgram", c.c_int, P,U,P,P,P,P)
            if build(program, 0, None, None, None, None):
                log = c.create_string_buffer(8192)
                bind("GetProgramBuildInfo", c.c_int, P,P,U,Z,P,P)(
                    program, device, 0x1183, len(log), log, None)
                raise RuntimeError(f"OpenCL sampler build failed {log.value!r}")
            self.kernel = create("Kernel", (P,P), program, b"nucleus")
            self.src = create("Buffer", (P,Q,Z,P), ctx, 4, self.input.nbytes, None)
            self.dst = create("Buffer", (P,Q,Z,P), ctx, 2, self.output.nbytes, None)
            cdf = create("Buffer", (P,Q,Z,P), ctx, 1, 4096*8, None)
            arg = bind("SetKernelArg", c.c_int, P,U,Z,P)
            for i, buf in enumerate((self.src, self.dst, cdf)):
                check(arg(self.kernel, i, c.sizeof(P), c.byref(P(buf))))
            self.write = bind("EnqueueWriteBuffer", c.c_int, P,P,U,Z,Z,P,U,P,P)
            self.run = bind("EnqueueNDRangeKernel", c.c_int, P,P,U,P,P,P,U,P,P)
            self.read = bind("EnqueueReadBuffer", c.c_int, P,P,U,Z,Z,P,U,P,P)
            self.resources = stack.pop_all()

    def close(self):
        self.resources.close()

    def __call__(self, logits, history, rng):
        self.input[0] = logits[0]
        self.input[1:4096] = logits[2:]
        self.history.fill(-1)
        self.history[:len(history)] = history
        self.randoms[:] = rng.peek()
        check(self.write(self.queue, self.src, 0, 0, self.input.nbytes,
                         self.input.ctypes.data, 0, None, None))
        size = c.byref(self.size)
        check(self.run(self.queue, self.kernel, 1, None, size, size, 0, None, None))
        check(self.read(self.queue, self.dst, 1, 0, self.output.nbytes,
                        self.output.ctypes.data, 0, None, None))
        code, repeat = self.output.tolist()
        rng.index += 1 + repeat
        return code
