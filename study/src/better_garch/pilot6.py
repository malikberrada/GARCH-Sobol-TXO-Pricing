"""Next official regular trading date. Not a participant in any model selection."""
import json
import hashlib
from pathlib import Path

from .acquire import write_csv,fetch
from .books import ROOT
from .cli import save
from .forward_test import project,links,digest
from .market import make_chain
from .pilot import URL,DAY
from .short_panel import FIELDS,compressed_csv


def prepare(raw,folder):
    source=links()
    urls={'opt_202612_11':URL,'spot_202612':source['spot_202612'],'holiday_2026':source['holiday_2026']}
    raw=Path(raw);raw.mkdir(exist_ok=True,parents=True)
    files={k:fetch(k,v,raw) for k,v in urls.items()}
    close,rows=project(files,DAY,DAY,True)
    if not rows:raise ValueError('Regular session missing')
    folder=Path(folder);folder.mkdir(exist_ok=True,parents=True)
    out=folder/'regular11.csv.gz'
    write_csv(out,FIELDS,rows)
    manifest=dict(day=DAY,spot=close[DAY],rows=len(rows),sha256=digest(out),
                  sources={k:dict(url=urls[k],sha256=digest(v)) for k,v in files.items()},
                  licence='Taiwan Open Government Data License 1.0, TAIFEX and TWSE, transformed quotes')
    save(folder/'regular11.json',manifest)
    return manifest


def extend(workdir):
    """Append projections to a new folder. The 0.5 data and lock remain unchanged."""
    import shutil
    folder=Path(workdir)
    if folder.resolve()==ROOT.resolve():raise ValueError('Separate folder required')
    folder.mkdir(parents=True,exist_ok=True)
    meta=json.loads((ROOT/'regular11.json').read_bytes())
    extra=ROOT/'regular11.csv.gz'
    if digest(extra)!=meta['sha256']:raise ValueError('New data checksum')
    for n in ('book_sources.json','spot_v2.csv.gz','books.csv.gz'):shutil.copyfile(ROOT/n,folder/n)
    def rows(n):return [list(r.values()) for r in compressed_csv(ROOT/n)]
    books='december_books.csv.gz';spot='december_spot.csv.gz'
    write_csv(folder/books,FIELDS,rows(books)+rows(extra))
    write_csv(folder/spot,('date','close'),rows(spot)+[[DAY,meta['spot']]])
    save(folder/'december_sources.json',dict(base_sha256=json.loads((ROOT/'book_sources.json').read_bytes())['sha256'],
         sha256={n:digest(folder/n) for n in (books,spot)},pilot=meta))
    return folder
