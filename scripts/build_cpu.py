"""Assemble an offline, host-only wheel from the frozen C++ and Python sources."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

STUDY = Path(__file__).resolve().parents[1] / "study"

# This file becomes setup.py only inside an isolated build directory. The
# original build compiles CUDA in addition to C++ and stays available as-is.
SETUP = """from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from setuptools import Distribution, setup
from setuptools.command.bdist_wheel import bdist_wheel
from setuptools.command.build_py import build_py
from native_build import cpu_command, host_platform, CPU_NAMES


class NativeDistribution(Distribution):
    def has_ext_modules(self):
        return True


class BuildCPU(build_py):
    def run(self):
        super().run()
        target = host_platform()
        path = Path(self.build_lib).resolve() / "better_garch" / "bin" / CPU_NAMES[target]
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(cpu_command(target, path), check=True)


class NativeWheel(bdist_wheel):
    def get_tag(self):
        return "py3", "none", host_platform()


setup(distclass=NativeDistribution, cmdclass={"build_py": BuildCPU, "bdist_wheel": NativeWheel})
"""


def build(destination):
    sys.path.insert(0, str(STUDY))
    try:
        from build_wheels import stage_sources
        from native_build import CPU_NAMES, host_platform
    finally:
        sys.path.pop(0)

    destination = Path(destination).resolve()
    target = host_platform()
    with TemporaryDirectory(prefix="bg-cpu-") as temp:
        stage = Path(temp)
        stage_sources(stage)
        (stage / "setup.py").write_text(SETUP, encoding="utf-8")
        print(f"Compiling C++17 for {target}", flush=True)
        subprocess.run([
            sys.executable, "-m", "pip", "wheel", "--quiet", "--no-deps", "--no-index",
            "--disable-pip-version-check", "--no-build-isolation", "--no-cache-dir",
            "--wheel-dir", "dist", ".",
        ], cwd=stage, check=True)
        wheel, = (stage / "dist").glob("*.whl")
        with ZipFile(wheel) as archive:
            native = [n for n in archive.namelist() if "/bin/" in n]
            if native != ["better_garch/bin/" + CPU_NAMES[target]] or archive.testzip():
                raise ValueError("Invalid CPU wheel")
            for f in (stage / "src" / "better_garch").rglob("*"):
                if f.is_file() and archive.read(f.relative_to(stage / "src").as_posix()) != f.read_bytes():
                    raise ValueError(f"Wheel changed {f.name}")
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--quiet", "--no-index", "--no-deps",
            "--disable-pip-version-check", "--no-compile", "--target", str(destination), str(wheel),
        ], check=True)


if __name__ == "__main__":
    build(sys.argv[1])
