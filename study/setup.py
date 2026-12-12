"""PEP 517 wheel build. Compile all native artifacts inside the temporary build area."""
import os
from pathlib import Path
import sys

from setuptools import Distribution, setup
from setuptools.command.bdist_wheel import bdist_wheel
from setuptools.command.build_py import build_py

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_build import build_native, host_platform

TARGET = os.environ.get("BETTER_GARCH_WHEEL_PLATFORM", host_platform())


class NativeDistribution(Distribution):
    def has_ext_modules(self):
        return True


class BuildFromSource(build_py):
    def run(self):
        super().run()
        build_native(TARGET, Path(self.build_lib) / "better_garch" / "bin")


class NativeWheel(bdist_wheel):
    def get_tag(self):
        # ctypes loads the C ABI directly. The pricing engine never links libpython.
        return "py3", "none", TARGET


setup(distclass=NativeDistribution,
      cmdclass={"build_py": BuildFromSource, "bdist_wheel": NativeWheel})
