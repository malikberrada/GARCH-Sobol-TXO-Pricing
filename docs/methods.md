# Two-component GARCH and stratified Sobol integration

## Pricing model

The model combines a fast and a slow conditional variance with weight $w$ on the slow component. Both respond to the same standardized index return $z_t$. The two speeds $q_j$ govern their response to news. In the notation of the [native transition](../study/native/model.hpp), the update is

$$
h_t=(1-w)h_{f,t}+wh_{s,t},
\qquad
h_{j,t+1}=q_j\left[\omega+\alpha(z_t-\gamma\sqrt{h_{j,t}})^2\right]
+\left[1-q_j(1-\beta)\right]h_{j,t}.
$$

The leverage term makes shocks of opposite signs affect the next variance differently. [The component parameterization](../study/src/better_garch/components.py) maps the two persistence coefficients to the speeds and checks positivity. A separate risk state adjusts the variance used for pricing.

The risk-neutral innovation is a centered, standardized mixture of two normals. A Bernoulli indicator with probability $p$ selects the stress branch. Given the current volatility scale $v$, the one-step log forward return is $vZ-\log E_Q[\exp(vZ)]$. The drift adjustment preserves the conditional forward in the model. The engine simulates the first $T-1$ steps. At the final step it computes two conditional lognormal put values and mixes them with weights $1-p$ and $p$.

## Stress strata and the two estimators

The [allocation rule](../study/src/better_garch/stratified.py) enumerates all binary stress patterns for the first $m=\min(4,T-1)$ steps. For a pattern $b$ with $k$ events the probability is $\pi_b=p^k(1-p)^{m-k}$. A fixed design probability of 10% determines the power-of-two sample sizes. Each stratum mean uses its actual model probability. For $T>5$ the remaining preterminal indicators are sampled.

In each stratum, the first half of a scrambled Sobol net is shared. The antithetic rule reflects both Gaussian shocks while keeping the indicators. The [full-net rule](../study/src/better_garch/sobol7.py) uses the remaining points in the same scrambled net. Both estimators have the same path count and the same conditional terminal payoff. Two additional unstratified Sobol estimators serve as controls.

## Variance decomposition

For each price, let $X$ denote the weighted first-half estimate, $Y$ its continuation and $R$ the reflected estimate. At the primary budget all strata have even sizes. The paired and full estimates are $A=(X+R)/2$ and $B=(X+Y)/2$. Expanding both variances gives

$$
\operatorname{Var}(A)-\operatorname{Var}(B)
=\frac{\operatorname{Var}(R)-\operatorname{Var}(Y)}{4}
+\frac{\operatorname{Cov}(X,R)-\operatorname{Cov}(X,Y)}{2}.
$$

The calculation uses variation across the 24 scrambles at each price and then averages across prices. Pooling price levels across strikes before taking covariances would mix strike differences into the variance estimate. The [recorded half nets](../study/jcf070/mesures_cpu/halves.csv) make both identities checkable. On the primary panel the covariance contribution is 0.046358319 of the 0.046470196 squared-point variance difference. A separate centering term connects this variance difference to the MSE difference relative to the numerical reference.

## Numerical comparison

The [protocol](../study/jcf070/protocol.json) specifies four volatility states, six strike-to-forward ratios and a forward of 40,000. Four primary expiries of two through five sessions give 96 prices. The eight-session extension adds 24 prices. The primary comparison uses 16,384 paths and 24 paired scrambles, with 4,096 paths as a second budget. The protocol was fixed locally without independent timestamping.

- At two sessions the target uses Gauss–Hermite quadrature of order 128, checked at order 96.
- At longer horizons the primary reference averages two stratified estimates, each using eight independent scrambles of 131,072 paths. A separate ordinary Sobol reference assesses sensitivity.
- For each comparison the reduction is $100(1-\mathrm{RMSE}_B/\mathrm{RMSE}_A)$. A percentile bootstrap resamples whole paired scramble panels 10,000 times, preserving dependence across the 96 prices. Intervals condition on the selected states and numerical reference. Individual maturities, timing and removal diagnostics are descriptive.

The primary result measures integration error at fixed parameters. It gives no general asymptotic rate for Sobol integration. The [French mathematical note](../study/jcf070/methode.md) describes the relationship to previous work on conditioning and antithetic nets.

## TXO comparison

The [market pipeline](../study/src/better_garch/panel7.py) fits each estimator to the same available quotes. A permanent mask removes both calls and puts at the held-out strikes before inferring the forward. The evaluation uses puts with $0.93\le K/F<1$ and one through five sessions remaining. The target is the same-close midpoint. The filter and calibration use 512 paths, the surface uses 2,048 and the calibrated price uses 8,192. The main seed is 7841.

The common correction combines 75% of the earlier smile adjustment with 25% of a smoother trained on 2024–25 quotes. The blend was selected after inspecting 2026, so the comparison is retrospective. A [paired circular block bootstrap](../study/src/better_garch/robust.py) draws 10,000 replicates of five-session blocks while keeping all strikes from each date together. Intervals for the two integration comparisons are simultaneous across raw and corrected results. Additional block lengths and seeds are reported separately.

The [control table](../study/results_v7/main/v07/intervals.csv) includes Heston–Nandi, an adapted Hansen–Tong specification, a one-speed specification and two reductions of the two-speed model. The corrected intervals for these controls all include zero. The experiment assesses cross-sectional pricing and provides no test of trading profitability.
