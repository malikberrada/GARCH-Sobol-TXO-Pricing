"""Build the native pricing library and both GPU images from the three native sources."""
import ctypes as ct
from contextlib import ExitStack
from importlib.metadata import distribution
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT / "native"
CPU_NAMES = {"linux_x86_64": "libbetter_garch.so", "win_amd64": "better_garch.dll"}
GPU_NAMES = ("engine.ptx", "engine_sm86.cubin")


def host_platform():
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        raise RuntimeError("A 64-bit x86 build host is required.")
    if sys.platform == "win32":
        return "win_amd64"
    if sys.platform.startswith("linux"):
        return "linux_x86_64"
    raise RuntimeError("Use Windows x64 or Linux x86-64 for this build.")


def tool(package, relative):
    path = Path(distribution(package).locate_file(relative)).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"{relative} is missing from {package}. Check requirements-build.txt.")
    return path


def cpu_command(target, output):
    source = NATIVE / "engine.cpp"
    flags = ["-O3", "-std=c++17", "-ffp-contract=off", "-shared"]
    if target == "linux_x86_64":
        flags.append("-fPIC")
        if host_platform() == target and shutil.which("g++"):
            return ["g++", *flags, str(source), "-o", str(output)]
    zig = tool("ziglang", "ziglang/zig.exe" if os.name == "nt" else "ziglang/zig")
    triple = "x86_64-windows-gnu" if target == "win_amd64" else "x86_64-linux-gnu.2.28"
    return [str(zig), "c++", "-target", triple, *flags, "-s", str(source), "-o", str(output)]


def compile_ptx(output):
    # Load NVRTC and its matching builtins from the same pinned compiler distribution.
    if os.name == "nt":
        subdir = "nvidia/cuda_nvrtc/bin/"
        library, builtins = "nvrtc64_120_0.dll", "nvrtc-builtins64_126.dll"
    else:
        subdir = "nvidia/cuda_nvrtc/lib/"
        library, builtins = "libnvrtc.so.12", "libnvrtc-builtins.so.12.6"
    runtime = tool("nvidia-cuda-nvrtc-cu12", subdir + library)
    companion = tool("nvidia-cuda-nvrtc-cu12", subdir + builtins)
    with ExitStack() as context:
        if os.name == "nt":
            context.enter_context(os.add_dll_directory(str(runtime.parent)))
        builtins_handle = ct.CDLL(str(companion))
        nv = ct.CDLL(str(runtime))
        program = ct.c_void_p()
        nv.nvrtcGetErrorString.argtypes = [ct.c_int]
        nv.nvrtcGetErrorString.restype = ct.c_char_p

        def check(code, operation):
            if code:
                detail = nv.nvrtcGetErrorString(code).decode(errors="replace")
                raise RuntimeError(f"{operation} failed ({code}) {detail}")

        def contents(size_func, get_func):
            length = ct.c_size_t()
            check(size_func(program, ct.byref(length)), size_func.__name__)
            buffer = ct.create_string_buffer(length.value)
            check(get_func(program, buffer), get_func.__name__)
            return buffer.value

        source = (NATIVE / "engine.cu").read_text(encoding="utf-8").encode()
        header = (NATIVE / "model.hpp").read_text(encoding="utf-8").encode()
        headers = (ct.c_char_p * 1)(header)
        names = (ct.c_char_p * 1)(b"model.hpp")
        check(nv.nvrtcCreateProgram(ct.byref(program), source, b"engine.cu", 1, headers, names),
              "nvrtcCreateProgram")
        try:
            options = (ct.c_char_p * 3)(b"--gpu-architecture=compute_75",
                                       b"--std=c++17", b"--fmad=false")
            status = nv.nvrtcCompileProgram(program, len(options), options)
            if status:
                log = contents(nv.nvrtcGetProgramLogSize, nv.nvrtcGetProgramLog)
                print(log.decode(errors="replace"), file=sys.stderr, flush=True)
                check(status, "nvrtcCompileProgram")
            output.write_bytes(contents(nv.nvrtcGetPTXSize, nv.nvrtcGetPTX))
        finally:
            nv.nvrtcDestroyProgram(ct.byref(program))
            del builtins_handle


def build_native(target, destination):
    if target not in CPU_NAMES:
        raise ValueError(f"Unknown wheel platform {target}")
    destination = Path(destination).resolve()
    if destination.is_relative_to(ROOT / "src"):
        raise ValueError("Build into the wheel staging area, outside src/")
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bg-compile-") as tmp:
        stage = Path(tmp)
        cpu, ptx, cubin = [stage / name for name in (CPU_NAMES[target], *GPU_NAMES)]
        command = cpu_command(target, cpu)
        started = time.monotonic()
        print(f"[1/3] C++17 {target} | {command[0]} | native/engine.cpp", flush=True)
        with subprocess.Popen(command, cwd=stage) as job:
            while True:
                try:
                    status = job.wait(timeout=10)
                    break
                except subprocess.TimeoutExpired:
                    print(f"[1/3] C++17 {target} | {time.monotonic()-started:.0f} s", flush=True)
            if status:
                raise subprocess.CalledProcessError(status, command)
        print("[2/3] CUDA NVRTC | native/engine.cu + native/model.hpp -> PTX", flush=True)
        compile_ptx(ptx)
        assembler = tool("nvidia-cuda-nvcc-cu12",
                         "nvidia/cuda_nvcc/bin/ptxas.exe" if os.name == "nt" else "nvidia/cuda_nvcc/bin/ptxas")
        print("[3/3] CUDA ptxas | PTX -> sm_86 (RTX 3090)", flush=True)
        subprocess.run([str(assembler), "-O3", "-arch=sm_86", str(ptx), "-o", str(cubin)],
                       cwd=stage, check=True)
        for name in CPU_NAMES.values():
            if name != cpu.name:
                (destination / name).unlink(missing_ok=True)
        for path in (cpu, ptx, cubin):
            if path.stat().st_size == 0:
                raise RuntimeError(f"Empty compiler output {path.name}")
            shutil.copy2(path, destination / path.name)
        print(f"Native build complete in {time.monotonic()-started:.1f} s", flush=True)
