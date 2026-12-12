"""Generate the README interval plot directly from the archived bootstrap table."""

import argparse
from csv import DictReader
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "study" / "jcf070" / "reference" / "fixed.csv"
OUT = ROOT / "docs" / "rmse.svg"


def draw():
    with PATH.open(encoding="utf-8", newline="") as fp:
        records = {r["steps"]: r for r in DictReader(fp)
                   if r["reference"] == "primary" and r["budget"] == "16384"}

    def x(value):
        if not -80 <= value <= 60:
            raise ValueError("Interval out of range")
        return 200 + (value + 80) * 4.65

    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 500" role="img" aria-labelledby="title desc">',
        '<title id="title">Change in numerical RMSE by time to expiry</title>',
        '<desc id="desc">Full versus antithetic stratified Sobol nets. The pooled effect is positive. '
        'Two and eight sessions have negative point estimates.</desc>',
        '<rect width="1050" height="500" rx="12" fill="#f7f9fc"/>',
        '<g font-family="Arial, Helvetica, sans-serif" fill="#18344c">',
    ]
    put = elements.append

    def label(px, y, text, size=17, weight=400, anchor="start", color="#18344c"):
        put(f'<text x="{px}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{text}</text>')

    def line(x1, y1, x2, y2, color, width=1):
        put(f'<line x1="{x1:.2f}" y1="{y1}" x2="{x2:.2f}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')

    label(34, 44, "Numerical RMSE reduction by expiry", 28, 700)
    label(34, 76, "16,384 paths per price   /   24 paired scrambles   /   95% conditional intervals", 18)
    label(34, 121, "Sessions", 16, 700)
    label(200, 121, "Favors antithetic pairs", 16, 600, color="#99452a")
    label(851, 121, "Favors the full net", 16, 600, "end", "#066b65")
    label(1012, 121, "Reduction", 16, 700, "end")
    put('<rect x="16" y="330" width="1018" height="50" fill="#e2f2f0" rx="6"/>')
    for tick in range(-80, 61, 20):
        pos = x(tick)
        line(pos, 138, pos, 432, "#71869a" if tick == 0 else "#d3dce6", 2 if tick == 0 else 1)
        label(pos, 459, f"{tick:+d}%" if tick else "0%", 16, 400, "middle")
    for key, y, name in [("2", 164, "2"), ("3", 210, "3"), ("4", 256, "4"), ("5", 302, "5"),
                         ("core", 355, "2–5 pooled"), ("8", 411, "8 (extension)")]:
        r = records[key]
        lo, mid, hi = (float(r[c]) for c in ("lo_pct", "gain_pct", "hi_pct"))
        color = "#066b65" if mid > 0 else "#99452a"
        label(34, y + 6, name, 18, 700 if key == "core" else 400)
        line(x(lo), y, x(hi), y, color, 3)
        for end in (lo, hi):
            line(x(end), y-6, x(end), y+6, color, 2)
        put(f'<circle cx="{x(mid):.2f}" cy="{y}" r="7" fill="{color}" stroke="#fff" stroke-width="2"/>')
        label(1012, y+6, f"{mid:+.2f}%", 19, 700, "end", color)
    label(34, 487, "Only the pooled 2–5 session comparison is primary. The 8-session extension is separate.", 15)
    put("</g></svg>")
    return "\n".join(elements) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        if OUT.read_text(encoding="utf-8") != draw():
            raise SystemExit("The figure differs from fixed.csv. Regenerate it with python scripts/plot.py")
        print("PASS | README figure matches group estimates")
    else:
        OUT.write_text(draw(), encoding="utf-8", newline="\n")
