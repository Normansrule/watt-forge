/* Port of watt_forge/library/loop.py::step. REFERENCE ONLY. */
#include "wf_loop.h"

void wf_loop_init(wf_loop_state *st)
{
    st->u = 0;
    st->e1 = 0;
    st->e2 = 0;
    st->ref = -1;
    st->fault = 0;
}

int32_t wf_loop_step(const wf_loop_cfg *cfg, wf_loop_state *st, int32_t meas)
{
    if (st->fault || meas > cfg->ovp) {
        st->fault = 1;
        st->u = 0;
        return 0;
    }
    if (st->ref < 0) {                       /* first tick: ramp from where the output is now */
        st->ref = meas;
        st->u = cfg->duty_min << WF_KI_SHIFT;
    }
    st->ref += cfg->ref_step;
    if (st->ref > cfg->ref)
        st->ref = cfg->ref;
    int32_t e = st->ref - meas;
    /* 64-bit sum: gains up to ~2^17 times errors up to 2^12 overflow 32 bits */
    int64_t u = (int64_t)st->u + (int64_t)cfg->k0 * e + (int64_t)cfg->k1 * st->e1 + (int64_t)cfg->k2 * st->e2;
    st->e2 = st->e1;
    st->e1 = e;
    int64_t lo = (int64_t)cfg->duty_min << WF_KI_SHIFT, hi = (int64_t)cfg->duty_max << WF_KI_SHIFT;
    if (u < lo)
        u = lo;
    if (u > hi)
        u = hi;
    st->u = (int32_t)u;                      /* clamping the state is the anti-windup */
    return st->u >> WF_KI_SHIFT;
}
