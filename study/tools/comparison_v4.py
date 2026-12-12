"""Flatten both archived runs, including horizon spreads and the two controls before adjustment."""
import csv
import json
from pathlib import Path

RESULT = Path(__file__).resolve().parents[1]/"results_v4"
CONTROLS = ("Legacy03","OneSpeed","Collapsed","HN","HT")
MODES = ("prior","local","common","smile")


def comparisons(precision, label, segment, data, paired, unit):
    for mode in MODES:
        new = "TwoSpeed_"+mode
        row = {"precision":precision,"sample":label,"segment":segment,"mode":mode,
               "unit":unit,"quotes":data.get("quotes"),"dates":data["dates"],
               "rmse_v04":data["rmse"][new],"mae_v04":data["mae"][new],
               "bias_v04":data["bias"][new],"inside_spread_pct_v04":data.get("inside_pct",{}).get(new),
               "rmse_v04_before_adjustment":data["rmse"].get("TwoSpeed_raw_"+mode)}
        for name in CONTROLS:
            field = name+"_"+mode
            baseline = data["rmse"][field]
            interval = paired.get(field,{}).get("gain_pct_CI95") or (None,None)
            row["rmse_"+name] = baseline
            row["mae_"+name] = data["mae"][field]
            row["gain_pct_vs_"+name] = 100*(1-data["rmse"][new]/baseline) if baseline else None
            row["lower95_pct_vs_"+name],row["upper95_pct_vs_"+name] = interval
        yield row


def rows(result=RESULT, precisions=("high","reference")):
    for precision in precisions:
        obj = json.loads((result/precision/"summary.json").read_text(encoding="utf8"))
        samples = obj["cohorts"]
        order = ["regular_combined","additional_short"]+[s for s in samples if s not in ("regular_combined","additional_short")]
        for label in order:
            sample = samples[label]
            for segment,data in sample["segments"].items():
                paired = sample["paired"] if segment=="all" else {}
                yield from comparisons(precision,label,segment,data,paired,"TAIEX points")
        for label,spread in obj["term"].items():
            if spread["dates"]:
                yield from comparisons(precision,label,"term",spread,spread["paired"],"annualized IV percentage points")


def write_table(result, precisions):
    values = list(rows(result, precisions))
    with (result/"comparaison.csv").open("w",encoding="utf-8-sig",newline="") as dest:
        writer = csv.DictWriter(dest,fieldnames=list(values[0]))
        writer.writeheader()
        writer.writerows(values)
    print(len(values),"rows")


if __name__=="__main__":
    write_table(RESULT, ("high","reference"))
