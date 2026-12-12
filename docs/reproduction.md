# Reproducing the experiments

Start in the repository root. CPython 3.12 on Linux x86-64 with G++ is the reference platform. The CPU launcher also supports Windows x64 with the Zig compiler specified in [requirements.txt](../requirements.txt). For Windows, use a short checkout path and run the commands from PowerShell.

## 1. Check the public inputs and results

```sh
python reproduce.py audit
python scripts/plot.py --check
```

The audit requires only the standard library. It validates the public CSV contents and reconstructs local gzip streams with the study writer's compression level, timestamp and final flush. A second check verifies the original SHA-256 digests. These generated files are excluded from Git. The launcher never replaces an existing stream with a different hash.

The arithmetic check reads the stored price estimates, their half nets, the target table and the paired market sample. Expected output, rounded for display, includes the following values.

| Quantity | Antithetic pairs | Full net | Reduction |
|---|---:|---:|---:|
| Synthetic RMSE, 16,384 paths | 0.259493 | 0.141191 | 45.59% |
| TXO RMSE after correction | 5.960838 | 5.959309 | 0.0257% |

The covariance term is 0.046358319 out of a variance difference of 0.046470196 in squared index points. Run `python scripts/plot.py` to regenerate the SVG from the reference table.

## 2. Create a CPU environment

On Linux, install G++ and the Python venv package if needed. No CUDA toolchain is required.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python reproduce.py check
```

On Windows, the Python launcher can create the environment. Activation is optional.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe reproduce.py check
```

In the examples below, substitute the virtual environment's Python executable for `python`. The CPU launcher stages the original pricing sources in a temporary directory, builds a host wheel locally and installs it into a temporary target. Pip runs offline for those steps. The compiler uses the original C++17 flags. The temporary package is removed at exit. The checks cover the native implementation, the two test suites, the stored numerical experiment, the matched market reports and one put price. For the January 2 example at strike 27,550 the corrected value is approximately 6.8824601 index points.

## 3. Regenerate estimates

Choose one of the following runs. Supply a new output directory each time. If omitted, the launcher creates one under `runs/` using the current time.

```sh
python reproduce.py numerical --out runs/numerical
python reproduce.py market --workers 4 --out runs/market
python reproduce.py all --workers 4 --out runs/full
```

| Task | Generated artifacts relative to the output directory |
|---|---|
| numerical | `sobol/ref_draws.csv`, `sobol/prices.csv`, `sobol/halves.csv`, `sobol/report/fixed.csv`, `sobol/report/mechanism.csv` and the related reports |
| market | `v07/main/` and `v07/pilot/`, including recalibrated predictions, paired errors, confidence intervals and results by maturity |
| all | Both tasks, tests, historical numerical controls in `v07/numerics/` and three further seeds in `v07/stability/` |

For the extended checks, use the following command.

```sh
python reproduce.py all --workers 4 --refit --timing --out runs/extended
```

- `--refit` verifies the two historical 106-weight vectors on 2,458 and 7,996 quotes from 2024–25. Both pricing branches still use the archived coefficients. The CPU comparison stops if the maximum coefficient discrepancy exceeds 0.00001.
- `--timing` runs 16 balanced rounds at 250 ms per method and maturity. It only counts complete batches. Run on an otherwise idle machine. A host that cannot complete even one batch in the interval should use the fixed-budget protocol.
- `--workers` controls parallel TXO jobs. Use 1 to reduce peak memory. Seed selection and strike masks do not depend on the process count.

The fixed-budget comparison uses the same seeds as the reference experiment. It checks five deterministic CSV tables at an absolute tolerance of 0.000001. The market comparison checks row identities, contract coverage, prices, metrics, decisions and intervals with the same numerical tolerance. Timed results must agree with the locally recorded measurements and can differ across machines.

## Optional full native wheel and CUDA

Run `python reproduce.py audit` at the repository root **before** entering `study/`. This prepares the local data streams for the original build and its input checks. Follow the [platform-specific build instructions](../study/README.md) in that directory to install the full wheel with the pinned NVIDIA compiler packages. With that environment active, the following commands run the supplement from inside `study/` on a compatible NVIDIA system.

```sh
python jcf070/run.py preflight --backend cuda
python jcf070/run.py fixed --backend cuda --out ../runs/cuda
python jcf070/run.py verify --out ../runs/cuda
```

The GPU backend fails explicitly if unavailable. The supplied reference run used Linux on an x86-64 CPU.

## Integrity and troubleshooting

- If an integrity check fails, inspect `git status` and compare the named path to the committed version. The study files retain their original byte order and line endings. For a compression mismatch, use standard CPython 3.12 with zlib. A fresh clone isolates any locally changed files.
- The original [compact research inventory](../study/SHA256SUMS.json) and [supplement inventory](experiment-files.json) cover different files. The supplemental run metadata records the full release manifest used at the time. The archived protocol checker recognizes both the original and compact inventories. The compact copy retains earlier fixtures used in the tests.
- A new simulation is a replay of a specified experiment. Repeating the same seeds provides a consistency check. It does not create additional independent observations.
