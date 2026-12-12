#include "model.hpp"
#include <vector>
#include <limits>
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

template<Conditional (*conditional)(const double*,int,const double*)>
static int integrate(const double* a, int steps, int paths, const double* draws,
                 const double* strikes, int count, double* prices) {
    try {
        std::vector<Conditional> states(paths);
        int stride = 3*(steps-1);
        for (int i=0; i<paths; ++i) states[i] = conditional(a,steps,draws+i*stride);
        for (int j=0; j<count; ++j) {
            double sum = 0.0;
            for (const auto& c : states) sum += curve_integrand(c,strikes[j],a[PROB]);
            prices[j] = sum/paths;
        }
    } catch (...) { return -1; }
    return 0;
}


API int bg_price(const double* a, int steps, int paths, const double* draws,
                 const double* strikes, int count, double* prices) {
    return integrate<condition>(a,steps,paths,draws,strikes,count,prices);
}

API int bg_component_price(const double* a, int steps, int paths, const double* draws,
                           const double* strikes, int count, double* prices) {
    return integrate<component_condition>(a,steps,paths,draws,strikes,count,prices);
}

API void bg_component_filter(const double* a, const double* returns, int count, double* out) {
    ComponentState s = {a[FAST_H],a[SLOW_H]};
    for (int i=0; i<count; ++i) {
        update_components(a,s,returns[i]);
        out[2*i]=s.fast_h;
        out[2*i+1]=s.slow_h;
    }
}

API void bg_iv(const double* strikes, const double* prices, int count, double* result) {
    for (int i=0; i<count; ++i) {
        double k = strikes[i], price = prices[i];
        if (!(price > fmax(k-1.,0.) && price < k)) {
            result[i] = std::numeric_limits<double>::quiet_NaN(); continue;
        }
        double lo=0., hi=.125;
        while (black_put(1.,k,hi)<price && hi<32.) hi*=2.;
        for (int j=0;j<40;++j) {
            double mid=.5*(lo+hi);
            if (black_put(1.,k,mid)<price) lo=mid; else hi=mid;
        }
        result[i]=.5*(lo+hi);
    }
}

API void bg_filter(const double* a, double initial, const double* excess, int count, double* next_h) {
    double h=initial;
    for (int i=0;i<count;++i) {
        double news=excess[i]/sqrt(h)-(a[LAMBDA]-.5+a[GAMMA])*sqrt(h);
        h=a[OMEGA]+a[BETA]*h+a[ALPHA]*news*news;
        next_h[i]=h;
    }
}

// Greatest convex minorant of a normalized put slice with its martingale boundary values.
// Monotone secants are the discrete terminal distribution function.
API int bg_convex_grid(const double* k, const double* raw, int n, double* out) {
    if (n < 3 || k[0] != 0.0 || k[n-1] <= 1.0) return -1;
    try {
        std::vector<int> hull(n);
        int used=0;
        for (int i=0; i<n; ++i) {
            if (!std::isfinite(k[i]) || !std::isfinite(raw[i]) || (i>0 && k[i]<=k[i-1])) return -2;
            out[i]=fmin(k[i],fmax(fmax(k[i]-1.,0.),raw[i]));
            if (i==n-1) out[i]=k[i]-1.;
            while (used>=2) {
                int a=hull[used-2], b=hull[used-1];
                if ((out[b]-out[a])*(k[i]-k[b]) <= (out[i]-out[b])*(k[b]-k[a])) break;
                --used;
            }
            hull[used++]=i;
        }
        for (int j=1;j<used;++j) {
            int a=hull[j-1], b=hull[j];
            double slope=(out[b]-out[a])/(k[b]-k[a]);
            for (int i=a+1;i<b;++i) out[i]=out[a]+slope*(k[i]-k[a]);
        }
    } catch (...) {return -3;}
    return 0;
}

API void bg_black_grid(const double* k, const double* sd, int n, double* out) {
    for (int i=0;i<n;++i) out[i]=black_put(1.,k[i],sd[i]);
}
