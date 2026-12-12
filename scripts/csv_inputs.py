"""Check public CSV files and prepare the local streams used by the research snapshot."""

import gzip
import hashlib
import io
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study"


def install_inputs(archive):
    """Keep CSV readable in Git. Match the exact deterministic compression of acquire.write_csv."""
    index = json.loads((ROOT / "docs" / "csv-files.json").read_bytes())
    if {k + ".gz" for k in index} != {k for k in archive if k.endswith(".csv.gz")}:
        raise ValueError("CSV index differs from the original release")
    for rel, spec in index.items():
        data = (STUDY / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"] or data.count(b"\n") != spec["rows"] + 1:
            raise ValueError(f"Missing or changed rows in {rel}")
        dest = STUDY / (rel + ".gz")
        if dest.exists():
            if hashlib.sha256(dest.read_bytes()).hexdigest() != archive[rel + ".gz"]:
                raise ValueError(f"Unexpected local file {dest}. Move it aside and run again.")
            continue
        stream = io.BytesIO()
        with gzip.GzipFile(fileobj=stream, filename="", mode="wb", compresslevel=9, mtime=0) as out:
            out.write(data)
            out.flush()
        content = stream.getvalue()
        if hashlib.sha256(content).hexdigest() != archive[rel + ".gz"]:
            raise ValueError(f"Compression differs for {rel}. Use CPython 3.12 with standard zlib.")
        with NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
            tmp.write(content)
        os.replace(tmp.name, dest)
