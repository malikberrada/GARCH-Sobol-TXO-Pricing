"""The wheel builder accepts no previously compiled pricing library."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]


class SourceInput(unittest.TestCase):
    def test_dirty_folder_is_not_a_wheel_input(self):
        spec = importlib.util.spec_from_file_location("test_builder", BASE/"build_wheels.py")
        builder = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", [str(BASE), *sys.path]):
            spec.loader.exec_module(builder)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"input"
            builder.stage_sources(root)
            for name in ("libbetter_garch.so", "better_garch.dll", "engine.ptx", "engine_sm86.cubin"):
                f = root/"src"/"better_garch"/"bin"/name
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(b"stale artifact")
            (root/"dist").mkdir()
            (root/"dist"/"stale.whl").write_bytes(b"old wheel")
            stage = Path(tmp)/"stage"
            with patch.object(builder,"ROOT",root):
                builder.stage_sources(stage)
            for name in ("engine.cu", "engine.cpp", "model.hpp"):
                self.assertEqual((stage/"native"/name).read_bytes(), (BASE/"native"/name).read_bytes())
            self.assertTrue((stage/"src/better_garch/sobol7.py").is_file())
            self.assertFalse(any(f.suffix in {".so",".exe",".ptx",".dll",".whl",".cubin",".lib",".pyc"}
                                 for f in stage.rglob("*")))


if __name__ == "__main__":
    unittest.main()
