#include "model.hpp"
extern "C" __global__ void bg_prepare(const double* a, int steps, int paths, const double* draws, Conditional* out) {
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if (i<paths) out[i]=condition(a,steps,draws+i*3*(steps-1));
}
extern "C" __global__ void bg_values(const double* a, int paths, const Conditional* states,
                                     const double* strikes, double* prices) {
    __shared__ double scratch[128];
    int t=threadIdx.x, j=blockIdx.x;
    double sum=0.;
    for (int i=t;i<paths;i+=blockDim.x) sum+=curve_integrand(states[i],strikes[j],a[PROB]);
    scratch[t]=sum;
    __syncthreads();
    for (int width=64;width>0;width/=2) {
        if (t<width) scratch[t]+=scratch[t+width];
        __syncthreads();
    }
    if (t==0) prices[j]=scratch[0]/paths;
}

extern "C" __global__ void bg_component_prepare(const double* a, int steps, int paths,
                                                 const double* draws, Conditional* out) {
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if (i<paths) out[i]=component_condition(a,steps,draws+i*3*(steps-1));
}
