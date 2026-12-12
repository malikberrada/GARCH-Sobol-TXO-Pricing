# Better-GARCH option pricing with stratified Sobol integration

**Abdelmalik Berrada** · Better-GARCH 0.7.0 · Python 3.12 · C++17 · Optional CUDA

**Better-GARCH outperformed standard Sobol at every maturity from two to five trading sessions.** At 16,384 paths per price, its stratified Sobol estimator reduced numerical RMSE by **[59.37%](#better-garch-vs-standard-sobol)** across 96 synthetic option prices, from 0.347467 to 0.141191 index points.

Both estimators use the same two-component GARCH model. Better-GARCH allocates paths to specific stress scenarios and weights each scenario by its probability. Standard Sobol samples the stress events directly.

The primary experiment compares two stratified estimators. Completing the Sobol net reduced numerical RMSE by **45.59%** compared with pairing Gaussian shocks with their opposites. On 3,377 held-out TAIEX index puts, the corresponding reduction after a common smile correction was **0.0257%**. The market confidence interval includes zero.

[Methods](docs/methods.md) · [Reproduction guide](docs/reproduction.md) · [Data sources](docs/data.md) · [Rapport complet en français](study/jcf070/reference/rapport_complet.md)

## Verify the results

Clone the repository and recalculate the primary antithetic comparison and the TXO results from archived prices. This first check uses only the Python standard library. It verifies the readable CSVs and prepares the local files expected by the original pricing engine.

```sh
git clone https://github.com/malikberrada/GARCH-Sobol-TXO-Pricing.git
cd GARCH-Sobol-TXO-Pricing
python reproduce.py audit
```

To compile and test the CPU engine, use Python 3.12 on Linux x86-64 with G++ or Windows x64. The Windows requirements include the Zig C++ compiler. No GPU, API key or live market feed is needed.

**Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python reproduce.py check
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe reproduce.py check
```

Use the same virtual environment for the following commands. Each simulation writes a fresh directory under `runs/`. The [reproduction guide](docs/reproduction.md) lists outputs and verification criteria.

| Command | What it runs |
|---|---|
| `python reproduce.py audit` | Integrity checks, RMSE and covariance decomposition from archived prices |
| `python reproduce.py check` | Native build, both test suites, archived report reconstruction and a TXO pricing example |
| `python reproduce.py numerical` | New reference estimates and all fixed-budget simulations with the archived seeds |
| `python reproduce.py market --workers 4` | TXO calibration and pricing, matched comparisons and the separate pilot day |
| `python reproduce.py all --workers 4` | Checks, historical numerical controls, market study, seed sensitivity and fixed-budget simulations |

Add `--timing` to repeat the equal-time comparison or `--refit` to re-estimate the historical smoothing weights with the relevant task. The reference results remain untouched.

## Results

### Better-GARCH vs. standard Sobol

Both methods use scrambled Sobol points. Only Better-GARCH stratifies the stress scenarios. Each method uses 16,384 paths per price and 24 paired scrambles. The table reports numerical RMSE in index points against the same [reference prices](study/jcf070/reference/targets.csv).

| Sessions to expiry | Prices | Standard Sobol | Better-GARCH | RMSE reduction |
|---|---:|---:|---:|---:|
| 2 | 24 | 0.051723 | 0.012957 | 74.95% |
| 3 | 24 | 0.145665 | 0.020239 | 86.11% |
| 4 | 24 | 0.287277 | 0.062429 | 78.27% |
| 5 | 24 | 0.613606 | 0.274344 | 55.29% |
| **2–5 pooled** | 96 | 0.347467 | 0.141191 | **59.37%** |
| 8 (extension) | 24 | 1.311149 | 1.754086 | −33.78% |

To verify the pooled reduction, use `100 × (1 − rmse_stratified / rmse_sobol)` on the [benchmark row](study/jcf070/reference/fixed.csv) with `reference=primary`, `budget=16384` and `steps=core`.

In the separate eight-session test, standard Sobol was more accurate. This comparison measures numerical integration error at fixed model parameters.

### Full net vs. antithetic pairs

The [primary experiment](study/jcf070/protocol.json) holds the stress allocation fixed. Within each scenario, the antithetic method reflects the Gaussian shocks from the first half of the net. The full-net method uses the remaining Sobol points. Both RMSE columns are in index points.

| Comparison | Antithetic pairs | Full net | RMSE reduction | 95% interval |
|---|---:|---:|---:|---:|
| Synthetic, 2–5 sessions, 16,384 paths | 0.259493 | 0.141191 | **45.59%** | 34.89% to 55.29% |
| Synthetic, 2–5 sessions, 4,096 paths | 0.825440 | 0.716963 | 13.14% | −23.57% to 38.29% |
| Synthetic, 250 ms per method and maturity | 0.188484 | 0.167429 | 11.17% | −19.48% to 34.34% |
| TXO, calibrated | 6.945257 | 6.944397 | 0.0124% | −0.6090% to 0.6299% |
| TXO, common smile correction | 5.960838 | 5.959309 | 0.0257% | −0.0387% to 0.0900% |

![Numerical RMSE reduction and conditional 95% intervals at 16,384 paths. Gains vary by expiry.](docs/rmse.svg)

**Why does the full net help?** Over the primary panel, the covariance of the first half with the continuation averages −0.081566 points². With the reflected half it averages +0.011151 points². This covariance difference accounts for **99.76% of the estimated variance gap**. The [decomposition](study/jcf070/reference/mechanism.csv) is evaluated separately at each price before averaging.

**How far does the result extend?** Five-session prices account for 98.88% of the decrease in mean squared error. Removing them leaves a 17.60% RMSE reduction. At two and eight sessions, antithetic pairs have the lower point estimate at this budget. The timed trial depends on the host. Its interval includes zero.

**What does the market study measure?** Both engines estimate same-close bid–ask midpoints on held-out strikes. The 2026 exercise is retrospective. The evidence does not establish superior market pricing by the full net or a reliable gain from the second variance component after smile correction.

[Fixed-budget estimates](study/jcf070/reference/fixed.csv) · [Timing](study/jcf070/reference/time.csv) · [Maturity influence](study/jcf070/reference/influence.csv) · [TXO intervals](study/results_v7/main/vs_v06.csv) · [Model controls](study/results_v7/main/v07/intervals.csv)

## Repository guide

| Path | Role |
|---|---|
| [reproduce.py](reproduce.py) | Entry point for verification and CPU replay |
| [scripts](scripts) | Independent arithmetic audit, CPU build and figure generator |
| [study/native](study/native) | Shared C++ and CUDA transition law and conditional terminal payoff |
| [study/src/better_garch](study/src/better_garch) | Model, Sobol grids, calibration, pricing and inference |
| [study/jcf070](study/jcf070) | Paired numerical experiment, protocol, measurements and reports |
| [study/results_v7](study/results_v7) | TXO prices, statistical comparisons and numerical controls |
| [study/tests](study/tests) | Model identities, calibration isolation, pricing and integration tests |

The [public CSV inventory](docs/csv-files.json) lists the sample sizes and file digests. The launcher reconstructs the compact research snapshot in `study/` and verifies its original checksums. Earlier result folders contain fixtures required by regression tests and archived controls. The numerical supplement uses the same pricing engine.

## Citation and data

Use [CITATION.cff](CITATION.cff) to cite the software. The [data notice](docs/data.md) identifies the transformed TAIFEX and TWSE datasets and their attribution terms. Third-party notices are included under [licenses](study/src/better_garch/licenses). No separate license for the original research code is granted in this repository.
