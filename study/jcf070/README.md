# Paired Sobol experiments

The numerical supplement is already integrated into this checkout. Start at the [repository guide](../../README.md) for Linux and Windows.

The [protocol](protocol.json) fixes the primary panel, simulation budgets, seeds, and comparisons. The [mathematical note](methode.md) and [full report](reference/rapport_complet.md) are in French. An [English overview](../../docs/methods.md) explains the two estimators.

## Reproduce from the repository root

```sh
python reproduce.py audit
python -m pip install -r requirements.txt
python reproduce.py numerical --out runs/fixed
python reproduce.py numerical --timing --out runs/timed
```

The last two commands run independent experiments in separate directories. Omit the timed run if you only need the primary estimand. Both commands verify the fixed-budget tables against the same CPU reference. Use a new output directory for each run.

## Inspect the measurements

| Input | Contents |
|---|---|
| [Run metadata](mesures_cpu/run.json) | Protocol digest, execution environment and checksums of the source files and measurements |
| [Reference draws](mesures_cpu/ref_draws.csv) | Quadrature at two sessions, plus three sets of randomized high-budget estimates |
| [Prices](mesures_cpu/prices.csv) | Four methods, five maturities, two budgets, four states and six strikes per row group |
| [Half nets](mesures_cpu/halves.csv) | The shared half, continuation and Gaussian reflection at 16,384 paths |
| [Timing log](mesures_cpu/time_log.csv) and [prices](mesures_cpu/time_prices.csv) | Completed batches, deadlines and resulting estimates |
| [Fixed-budget table](reference/fixed.csv) | Primary and alternative targets, RMSE, reductions and conditional intervals |
| [Variance decomposition](reference/mechanism.csv) | Marginal variance, covariance and squared centering terms |
| [Influence diagnostics](reference/influence.csv) | Leave-one-maturity-out summaries |

Columns k1 to k6 follow the strike order in the protocol. For the original lower-level commands after installing the full native wheel, see the [reproduction guide](../../docs/reproduction.md).
