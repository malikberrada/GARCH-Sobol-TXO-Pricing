"""CUDA Driver API binding. The installed driver JIT-compiles bundled PTX."""
import ctypes as ct
import sys
import threading

import numpy as np

P = ct.c_void_p
U = ct.c_uint
I = ct.c_int
D = ct.c_uint64
SZ = ct.c_size_t


class GPU:
    def __init__(self, ptx):
        self.lib = (ct.WinDLL("nvcuda.dll") if sys.platform == "win32" else ct.CDLL("libcuda.so.1"))
        self.prototypes = {}
        self.buffers = {}
        self.grids = {}
        self.lock = threading.RLock()
        self.ctx, self.module, self.device = P(), P(), I()
        self.call("cuInit", [U], 0)
        self.call("cuDeviceGet", [ct.POINTER(I), I], ct.byref(self.device), 0)
        name = ct.create_string_buffer(256)
        self.call("cuDeviceGetName", [P, I, I], name, 256, self.device)
        self.name = name.value.decode()
        self.call("cuDevicePrimaryCtxRetain", [ct.POINTER(P), I], ct.byref(self.ctx), self.device)
        try:
            self.call("cuCtxPushCurrent_v2", [P], self.ctx)
            try:
                major, minor = I(), I()
                attr = [ct.POINTER(I), I, I]
                self.call("cuDeviceGetAttribute", attr, ct.byref(major), 75, self.device)
                self.call("cuDeviceGetAttribute", attr, ct.byref(minor), 76, self.device)
                cubin = ptx.with_name(f"engine_sm{major.value}{minor.value}.cubin")
                binary = cubin if cubin.exists() else ptx
                self.call("cuModuleLoadData", [ct.POINTER(P), P], ct.byref(self.module),
                          ct.c_char_p(binary.read_bytes()))
                self.prepare, self.component_prepare, self.values = P(), P(), P()
                for fn, name in ((self.prepare, b"bg_prepare"), (self.component_prepare, b"bg_component_prepare"), (self.values, b"bg_values")):
                    self.call("cuModuleGetFunction", [ct.POINTER(P), P, ct.c_char_p],
                              ct.byref(fn), self.module, name)
            finally:
                self.pop()
        except BaseException:
            self.call("cuDevicePrimaryCtxRelease_v2", [I], self.device)
            self.ctx = P()
            raise

    def call(self, name, sig, *args):
        if name not in self.prototypes:
            func = getattr(self.lib, name)
            func.argtypes, func.restype = sig, I
            self.prototypes[name] = func
        error = self.prototypes[name](*args)
        if error:
            detail = ct.c_char_p()
            self.lib.cuGetErrorString(error, ct.byref(detail))
            raise RuntimeError(f"{name}: CUDA {error} {(detail.value or b'').decode()}")

    def pop(self):
        previous = P()
        self.call("cuCtxPopCurrent_v2", [ct.POINTER(P)], ct.byref(previous))

    def buffer(self, key, size):
        ptr, old_size = self.buffers.get(key, (D(), 0))
        if old_size < size:
            if ptr.value:
                self.call("cuMemFree_v2", [D], ptr)
            self.call("cuMemAlloc_v2", [ct.POINTER(D), SZ], ct.byref(ptr), size)
            self.buffers[key] = ptr, size
        return ptr

    def copy(self, ptr, arr):
        self.call("cuMemcpyHtoD_v2", [D, P, SZ], ptr, arr.ctypes.data, arr.nbytes)

    def kernel(self, fn, blocks, args):
        pointers = (P*len(args))(*(ct.addressof(x) for x in args))
        self.call("cuLaunchKernel", [P,U,U,U,U,U,U,U,P,ct.POINTER(P),P],
                  fn, blocks,1,1,128,1,1,0,None,pointers,None)

    def price(self, a, steps, draws, strikes, gridkey):
        with self.lock:
            self.call("cuCtxPushCurrent_v2", [P], self.ctx)
            try:
                n, m = len(draws), len(strikes)
                if gridkey not in self.grids:
                    self.grids[gridkey] = self.buffer(("grid",gridkey), draws.nbytes)
                    self.copy(self.grids[gridkey], draws)
                params = self.buffer("params", a.nbytes)
                ks = self.buffer("strikes", strikes.nbytes)
                states = self.buffer("states", n*40)
                vals = self.buffer("values", strikes.nbytes)
                self.copy(params, a)
                self.copy(ks, strikes)
                prepare = self.component_prepare if len(a)==21 else self.prepare
                self.kernel(prepare, (n+127)//128, [params,I(steps),I(n),self.grids[gridkey],states])
                self.kernel(self.values, m, [params,I(n),states,ks,vals])
                output = np.empty_like(strikes)
                self.call("cuMemcpyDtoH_v2", [P,D,SZ], output.ctypes.data, vals, output.nbytes)
                return output
            finally:
                self.pop()

    def close(self):
        if not self.ctx.value:
            return
        with self.lock:
            self.call("cuCtxPushCurrent_v2", [P], self.ctx)
            try:
                for ptr, _ in self.buffers.values():
                    self.call("cuMemFree_v2", [D], ptr)
                if self.module.value:
                    self.call("cuModuleUnload", [P], self.module)
            finally:
                self.pop()
                self.call("cuDevicePrimaryCtxRelease_v2", [I], self.device)
                self.ctx = P()
