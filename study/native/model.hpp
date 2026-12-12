// One transition shared, without numerical approximation of its martingale drift.
#pragma once
#ifdef __CUDACC__
#define BG_FN __device__ __forceinline__
#else
#include <cmath>
#define BG_FN inline
#endif

enum Param { OMEGA, BETA, ALPHA, GAMMA, LAMBDA, H, LEVEL, FAST, SLOW,
             PHIF, PHIS, SIGF, SIGS, PROB, SHIFT, STRESS, NPARAM };

struct Shape { double p, m0, m1, s0, s1; };
struct Conditional { double f0, f1, sd0, sd1, weight; };

// The ordinary engine passes uniforms in [0,1]. A forced branch carries
// its sign and an inverse allocation factor in the third coordinate.
// Its likelihood stays a smooth function of p while fitting the smile.
BG_FN bool branch(double marker, double p, double& weight) {
    if (marker >= 0.0 && marker <= 1.0) return marker < p;
    bool event = marker < 0.0;
    weight *= (event ? p : 1.0-p) * fabs(marker);
    return event;
}

BG_FN Shape distribution(const double* a) {
    double p = a[PROB], d = a[SHIFT], k = a[STRESS];
    double scale = sqrt(1.0 - p + p * k * k + p * (1.0 - p) * d * d);
    return {p, p * d / scale, -(1.0 - p) * d / scale, 1.0 / scale, k / scale};
}

BG_FN double log_mgf(double root, Shape s) {
    if (s.p == 0.0) return 0.5 * root * root;
    double g0 = root * s.m0 + 0.5 * root * root * s.s0 * s.s0;
    double g1 = root * s.m1 + 0.5 * root * root * s.s1 * s.s1;
    double peak = fmax(g0, g1);
    return peak + log((1.0-s.p)*exp(g0-peak) + s.p*exp(g1-peak));
}

BG_FN Conditional condition(const double* a, int steps, const double* draws) {
    double h = a[H], fast = a[FAST], slow = a[SLOW], logf = 0.0, weight = 1.;
    Shape s = distribution(a);
    for (int t = 0; t < steps-1; ++t) {
        double root = sqrt(h * exp(a[LEVEL]+fast+slow));
        bool stress = branch(draws[3*t+2],s.p,weight);
        double y = (stress ? s.m1 : s.m0) + (stress ? s.s1 : s.s0) * draws[3*t];
        double ret = root * y - log_mgf(root,s);
        double news = ret / sqrt(h) - (a[LAMBDA] - 0.5 + a[GAMMA]) * sqrt(h);
        h = a[OMEGA] + a[BETA]*h + a[ALPHA]*news*news;
        logf += ret;
        double shock = draws[3*t+1];
        fast = a[PHIF]*fast + a[SIGF]*shock;
        slow = a[PHIS]*slow + a[SIGS]*shock;
    }
    double root = sqrt(h * exp(a[LEVEL]+fast+slow));
    if (s.p == 0.0) return {exp(logf), 0.0, root, 0.0,weight};
    double adjust = logf - log_mgf(root,s), sd0 = root*s.s0, sd1 = root*s.s1;
    return {exp(adjust+root*s.m0+0.5*sd0*sd0), exp(adjust+root*s.m1+0.5*sd1*sd1), sd0, sd1,weight};
}

BG_FN double normal_cdf(double x) { return 0.5*erfc(-0.70710678118654752440*x); }

BG_FN double black_put(double forward, double k, double sd) {
    if (sd <= 1e-14) return fmax(k-forward,0.0);
    double d1 = log(forward/k)/sd + 0.5*sd;
    return fmax(0.0, k*normal_cdf(sd-d1) - forward*normal_cdf(-d1));
}

BG_FN double payoff(Conditional c, double k, double p) {
    double normal = black_put(c.f0,k,c.sd0);
    return p == 0.0 ? normal : (1.0-p)*normal + p*black_put(c.f1,k,c.sd1);
}

// A negative private query requests the conditional first moment of the forward.
BG_FN double curve_integrand(Conditional c, double k, double p) {
    if (k < 0.) return c.weight*((1.-p)*c.f0 + p*c.f1);
    return c.weight*payoff(c,k,p);
}

// Extension layout after the original 16 parameters. The components share the
// standardized index return and the leverage coefficient.
enum Components { FAST_H = NPARAM, SLOW_H, FAST_RATE, SLOW_RATE, SLOW_WEIGHT, NCOMP };
struct ComponentState { double fast_h, slow_h; };

BG_FN double total_variance(ComponentState s, double weight) {
    return (1.0-weight)*s.fast_h + weight*s.slow_h;
}

BG_FN double update_component(const double* a, double h, double standardized, double scale) {
    double innovation = standardized - a[GAMMA]*sqrt(h);
    return scale*(a[OMEGA] + a[ALPHA]*innovation*innovation)
           + (1.0-scale*(1.0-a[BETA]))*h;
}

BG_FN void update_components(const double* a, ComponentState& s, double ret) {
    const double h = total_variance(s,a[SLOW_WEIGHT]);
    const double z = ret/sqrt(h) - (a[LAMBDA]-0.5)*sqrt(h);
    s.fast_h = update_component(a,s.fast_h,z,a[FAST_RATE]);
    s.slow_h = update_component(a,s.slow_h,z,a[SLOW_RATE]);
}

BG_FN Conditional component_condition(const double* a, int steps, const double* draws) {
    ComponentState s = {a[FAST_H],a[SLOW_H]};
    Shape law = distribution(a);
    double f = a[FAST], logf = 0., weight = 1.;
    for (int t=0; t<steps-1; ++t) {
        const double vol = sqrt(total_variance(s,a[SLOW_WEIGHT])*exp(a[LEVEL]+f));
        const bool stress = branch(draws[3*t+2],law.p,weight);
        const double y = (stress ? law.m1 : law.m0) + (stress ? law.s1 : law.s0)*draws[3*t];
        const double ret = vol*y-log_mgf(vol,law);
        update_components(a,s,ret);
        f = a[PHIF]*f + a[SIGF]*draws[3*t+1];
        logf += ret;
    }
    const double vol = sqrt(total_variance(s,a[SLOW_WEIGHT])*exp(a[LEVEL]+f));
    if (law.p == 0.) return {exp(logf),0.,vol,0.,weight};
    const double adj = logf-log_mgf(vol,law);
    const double sd0=vol*law.s0,sd1=vol*law.s1;
    return {exp(adj+vol*law.m0+.5*sd0*sd0),exp(adj+vol*law.m1+.5*sd1*sd1),sd0,sd1,weight};
}
