"""Retrieve TAIFEX/TWSE public data and project a reproducible short-dated panel."""
import calendar
import csv
import gzip
import hashlib
import html
from http.client import HTTPException
import io
import json
import os
import re
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from bisect import bisect_right
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np

from .progress import Progress

RATE = 0.01


def reserved(strike):
    key = f"better-garch-txo-v1|{int(strike)}".encode("ascii")
    return int.from_bytes(hashlib.sha256(key).digest()[:4], "big") % 4 == 0


def sources():
    urls = {}
    for year in range(2020, 2027):
        for month in range(1, 13):
            ym = f"{year}{month:02}"
            if ym > "202601":
                continue
            urls["spot_" + ym] = "https://www.twse.com.tw/rwd/en/TAIEX/MI_5MINS_HIST?date=" + ym + "01&response=json"
            if "202201" <= ym <= "202512":
                base = f"{year}%2F{month:02}%2F"
                last = calendar.monthrange(year, month)[1]
                segments = [("",1,last)] if ym != "202512" else [("a",1,15),("b",16,last)]
                for suffix,first,final in segments:
                    urls["opt_"+ym+suffix] = ("https://www.taifex.com.tw/cht/3/optDataDown?down_type=1&commodity_id=TXO"
                                              f"&queryStartDate={base}{first:02}&queryEndDate={base}{final:02}")
            if year >= 2022 and month in (1, 4, 7, 10):
                end = min(12, month + 2)
                urls["cal_" + ym] = ("https://www.taifex.com.tw/enl/eng5/optIndxFSP?commodityIds=2"
                                      f"&start_year={year}&start_month={month:02}&end_year={year}&end_month={end:02}")
    for year in range(2022, 2027):
        urls[f"holiday_{year}"] = f"https://www.twse.com.tw/rwd/en/holidaySchedule/holidaySchedule?date={year}0101&response=json"
    return urls


def parse_cal(data):
    expiries = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", data.decode("utf-8", "replace"), re.I | re.S):
        fields = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
                  for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)]
        for day, series, settlement in zip(fields, fields[1:], fields[2:]):
            if re.fullmatch(r"\d{4}/\d{2}/\d{2}", day) and re.fullmatch(r"\d{6}(?:[WF]\d)?", series) and re.fullmatch(r"[\d,.]+", settlement):
                expiries[series] = day.replace("/", "-")
    return expiries


def valid(key, payload):
    if key.startswith("spot"):
        return json.loads(payload)["data"][0][0].replace("/", "")[:6] == key[5:]
    if key.startswith("holiday"):
        doc = json.loads(payload)
        return str(key[-4:]) in doc["title"] and len(doc["data"]) >= 8
    if key.startswith("cal"):
        return bool(parse_cal(payload))
    return "最後最佳買價" in payload[:800].decode("cp950", "ignore") and len(payload) > 5000


def fetch(key, url, cache):
    path = cache / (key + ".raw")
    if path.exists() and valid(key, path.read_bytes()):
        return path
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers={"User-Agent": "Better-GARCH research/1.0"}), timeout=55) as resp:
                payload = resp.read()
            if not valid(key, payload):
                raise ValueError("unexpected source content")
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
                tmp.write(payload)
            os.replace(tmp.name, path)
            return path
        except (OSError, HTTPException, ValueError, KeyError, IndexError) as exc:
            if attempt == 3:
                raise RuntimeError(f"{key} ({url}): {exc}") from exc
            time.sleep(1 + attempt)


def download(cache, quiet=False):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    urls = sources()
    prog = Progress("TAIFEX / TWSE", len(urls), not quiet, "files")
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {pool.submit(fetch, k, u, cache): k for k, u in urls.items()}
        for i, task in enumerate(as_completed(tasks), 1):
            task.result()
            prog.update(i, tasks[task])
    return urls


def write_csv(path, fields, rows):
    with path.open("wb") as file, gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as compressed:
        with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as out:
            w = csv.writer(out, lineterminator="\n")
            w.writerow(fields)
            w.writerows(rows)


def build(cache, out, quiet=False):
    cache, out = Path(cache), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    urls = download(cache, quiet)
    closes, expires, quotes = {}, {}, []
    holidays, extra_open = set(), set()
    manifest = {}
    audit = defaultdict(int)
    for k, url in urls.items():
        raw = (cache / (k + ".raw")).read_bytes()
        manifest[k] = {"url": url, "sha256": hashlib.sha256(raw).hexdigest()}
        if k.startswith("spot"):
            for row in json.loads(raw)["data"]:
                closes[row[0].replace("/", "-")] = float(row[-1].replace(",", ""))
        elif k.startswith("cal"):
            expires.update(parse_cal(raw))
        elif k.startswith("holiday"):
            for day, description in json.loads(raw)["data"]:
                target = extra_open if description.lower() in ("market open","last trading day","first trading day") else holidays
                target.add(day)
    days = sorted(closes)
    scheduled = []
    current = date(2022,1,1)
    while current <= date(2026,3,31):
        key = current.isoformat()
        if (current.weekday() < 5 and key not in holidays) or key in extra_open:
            scheduled.append(key)
        current += timedelta(days=1)
    projected = {}
    for series, actual in expires.items():
        first = date(int(series[:4]),int(series[4:6]),1)
        weekday = 4 if "F" in series else 2
        ordinal = int(series[-1]) if len(series)>6 else 3
        nominal = first + timedelta(days=(weekday-first.weekday())%7+7*(ordinal-1))
        ix = bisect_right(scheduled,(nominal-timedelta(days=1)).isoformat())
        if ix<len(scheduled):
            projected[series] = scheduled[ix]
            if actual != scheduled[ix]:
                audit["expiry_calendar_disagreements"] += 1
    months = sorted(k for k in urls if k.startswith("opt"))
    progress = Progress("Regular-session books", len(months), not quiet, "months")
    for i, key in enumerate(months, 1):
        groups = defaultdict(dict)
        data = (cache / (key + ".raw")).read_bytes().decode("cp950")
        for row in csv.DictReader(io.StringIO(data)):
            if row["契約"] != "TXO" or row["交易時段"].strip() != "一般":
                continue
            day, series = row["交易日期"].replace("/", "-"), row["到期月份(週別)"].strip()
            expiry = projected.get(series, "")
            if day not in closes or not expiry:
                continue
            dt = bisect_right(scheduled,expiry) - bisect_right(scheduled,day)
            if not 1 <= dt <= 5:
                continue
            try:
                bid, ask, strike = float(row["最後最佳買價"]), float(row["最後最佳賣價"]), int(float(row["履約價"]))
            except ValueError:
                continue
            if not (0 < bid <= ask):
                continue
            side = row["買賣權"].strip()
            groups[day, series, expiry, dt][strike, side] = (bid, ask)
        for (day, series, expiry, dt), book in sorted(groups.items()):
            disc = np.exp(-RATE * (date.fromisoformat(expiry) - date.fromisoformat(day)).days / 365)
            spot = closes[day]
            pairs = []
            for strike, side in book:
                if side != "買權" or reserved(strike) or abs(strike / spot - 1) > .035:
                    continue
                pb = book.get((strike, "賣權"))
                cb = book[strike, side]
                if pb and cb[1] - cb[0] + pb[1] - pb[0] <= .003 * spot:
                    pairs.append((abs(strike - spot), strike, strike + (sum(cb) - sum(pb)) / (2 * disc)))
            if len(pairs) < 3:
                audit["few_forward_pairs"] += 1
                continue
            used = sorted(pairs)[:9]
            forward = float(np.median([v for _, _, v in used]))
            for (strike, side), (bid, ask) in sorted(book.items()):
                if side != "賣權" or not .93 <= strike / forward < 1:
                    continue
                if ask - bid > max(2., .35 * (bid + ask) / 2) or ask >= disc * strike:
                    continue
                quotes.append((day, series, expiry, dt, f"{forward:.8f}", strike, bid, ask, int(reserved(strike)),
                               len(used), f"{disc:.12f}"))
        progress.update(i, key)
    write_csv(out / "spot.csv.gz", ["date", "close"], [(d, closes[d]) for d in days if d <= "2025-12-31"])
    write_csv(out / "quotes.csv.gz", ["date", "series", "expiry", "steps", "forward", "strike", "bid", "ask",
                                     "reserved", "forward_pairs", "discount"], sorted(quotes))
    if not quotes:
        raise ValueError("No qualifying options")
    checks = {n: hashlib.sha256((out / n).read_bytes()).hexdigest() for n in ["spot.csv.gz", "quotes.csv.gz"]}
    (out / "sources.json").write_text(json.dumps({"sources": manifest, "sha256": checks, "audit": audit,
        "rows": len(quotes), "license": "Open Government Data License, version 1.0, Taiwan"}, indent=2), encoding="utf-8")
    return len(quotes)
