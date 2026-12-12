"""Build Windows/Linux wheels from a clean copy of the sources and data."""
import argparse
from collections import deque
import hashlib
from importlib import metadata
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from native_build import CPU_NAMES, GPU_NAMES, host_platform

ROOT = Path(__file__).resolve().parent
FILES = ("setup.py", "pyproject.toml", "native_build.py", "build_wheels.py", "MANIFEST.in",
         "README.md", "PROTOCOL.md", "DATA_NOTICE.md", "requirements-build.txt",
         "requirements-reproduction.txt", "native/engine.cpp", "native/engine.cu", "native/model.hpp")
SOURCE_GROUPS = ("*.py", "data/*.json", "data/*.gz", "data/*.md", "licenses/*.txt")


def stage_sources(stage):
    """Whitelist source inputs. A bin/ or build/ directory cannot become an input."""
    package = ROOT / "src" / "better_garch"
    paths = [ROOT / name for name in FILES]
    for pattern in SOURCE_GROUPS:
        paths.extend(package.glob(pattern))
    for path in paths:
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Expected regular source file {path}")
        dest = stage / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)


def check_tools():
    missing = []
    for requirement in (ROOT / "requirements-build.txt").read_text(encoding="utf-8").splitlines():
        package, version = requirement.split("==")
        try:
            if metadata.version(package) != version:
                missing.append(requirement)
        except metadata.PackageNotFoundError:
            missing.append(requirement)
    if missing:
        raise SystemExit("Missing build tools: " + ", ".join(missing) +
                         "\nRun python -m pip install -r requirements-build.txt")


def verify_wheel(wheel, target):
    prefix = "better_garch/bin/"
    with ZipFile(wheel) as archive:
        expected = {prefix + name for name in (CPU_NAMES[target], *GPU_NAMES)}
        actual = {path for path in archive.namelist() if path.startswith(prefix)}
        if actual != expected or archive.testzip() is not None:
            raise RuntimeError(f"Unexpected or corrupt wheel contents {actual}")
        cpu = archive.read(prefix + CPU_NAMES[target])
        if target == "win_amd64":
            header = struct.unpack_from("<I", cpu, 60)[0]
            correct = cpu[:2] == b"MZ" and cpu[header:header+6] == b"PE\0\0\x64\x86"
        else:
            correct = cpu[:5] == b"\x7fELF\x02" and cpu[18:20] == b"\x3e\x00"
        if not correct or b"bg_component_price" not in cpu or b"bg_component_filter" not in cpu:
            raise RuntimeError(f"Invalid CPU library for {target}")
        ptx = archive.read(prefix + GPU_NAMES[0])
        cubin = archive.read(prefix + GPU_NAMES[1])
        if cubin[:4] != b"\x7fELF" or cubin[18:20] != b"\xbe\x00" or cubin[48] != 86:
            raise RuntimeError("Expected a CUDA ELF for sm_86")
        for kernel in (b"bg_prepare", b"bg_component_prepare", b"bg_values"):
            if kernel not in ptx or kernel not in cubin:
                raise RuntimeError(f"Missing GPU kernel {kernel!r}")


def build(target, out, verbose):
    # A fresh directory keeps setuptools output from a prior platform out of this build.
    with tempfile.TemporaryDirectory(prefix="bg-wheel-") as folder:
        stage = Path(folder)
        stage_sources(stage)
        env = os.environ.copy()
        env["BETTER_GARCH_WHEEL_PLATFORM"] = target
        env.setdefault("SOURCE_DATE_EPOCH", "1796947200")
        cmd = [sys.executable, "-m", "pip", "wheel", ".", "--wheel-dir", "dist",
               "--no-deps", "--no-build-isolation", "--no-cache-dir", "--disable-pip-version-check", "-v"]
        tail = deque(maxlen=60)
        with subprocess.Popen(cmd, cwd=stage, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace") as proc:
            for line in proc.stdout:
                tail.append(line)
                if verbose or line.strip().startswith(("[1/3]", "[2/3]", "[3/3]", "Native build")):
                    print(line.strip(), flush=True)
            if proc.wait():
                if not verbose:
                    print("".join(tail), file=sys.stderr)
                raise SystemExit(f"Build failed for {target} (exit {proc.returncode})")
        wheels = list((stage / "dist").glob(f"better_garch-*-py3-none-{target}.whl"))
        if len(wheels) != 1:
            raise RuntimeError(f"Expected a single wheel for {target}, got {wheels}")
        wheel = wheels[0]
        verify_wheel(wheel, target)
        destination = out / wheel.name
        with tempfile.TemporaryDirectory(dir=out) as staging:
            fresh = Path(staging) / wheel.name
            shutil.copyfile(wheel, fresh)
            os.replace(fresh, destination)
        print(f"Verified {destination}\nSHA-256 {hashlib.sha256(destination.read_bytes()).hexdigest()}",
              flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("native", "windows", "linux", "both"), default="native")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    targets = {"native": (host_platform(),), "windows": ("win_amd64",),
               "linux": ("linux_x86_64",), "both": ("win_amd64", "linux_x86_64")}
    check_tools()
    args.out.mkdir(parents=True, exist_ok=True)
    chosen = targets[args.target]
    for i, tag in enumerate(chosen, 1):
        print(f"Wheel {i}/{len(chosen)} | {tag}", flush=True)
        build(tag, args.out.resolve(), args.verbose)


if __name__ == "__main__":
    main()
