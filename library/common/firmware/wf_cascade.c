/* Port of watt_forge/library/cascade.py. REFERENCE ONLY. */
#include "wf_cascade.h"

void wf_cascade_init(wf_cascade_state *st)
{
    wf_loop_init(&st->outer);
    st->inner.u = 0;
    st->inner.e1 = 0;
    st->inner.e2 = 0;
    st->inner.started = 0;
    st->fault = 0;
}

int32_t wf_current_step(const wf_current_cfg *cfg, wf_current_state *st, int32_t ref, int32_t meas)
{
    if (!st->started) {
        st->started = 1;
        st->u = cfg->duty_min << WF_KI_SHIFT;
    }
    int32_t e = ref - meas;
    int64_t u = (int64_t)st->u + (int64_t)cfg->k0 * e + (int64_t)cfg->k1 * st->e1 + (int64_t)cfg->k2 * st->e2;
    st->e2 = st->e1;
    st->e1 = e;
    int64_t lo = (int64_t)cfg->duty_min << WF_KI_SHIFT, hi = (int64_t)cfg->duty_max << WF_KI_SHIFT;
    if (u < lo)
        u = lo;
    if (u > hi)
        u = hi;
    st->u = (int32_t)u;
    return st->u >> WF_KI_SHIFT;
}

int32_t wf_cascade_step(const wf_cascade_cfg *cfg, wf_cascade_state *st, int32_t meas_v, int32_t meas_i)
{
    if (st->fault || meas_i > cfg->inner.ocp) {
        st->fault = 1;
        return 0;
    }
    int32_t iq = wf_loop_step(&cfg->outer, &st->outer, meas_v);
    if (st->outer.fault) {
        st->fault = 1;
        return 0;
    }
    return wf_current_step(&cfg->inner, &st->inner, iq >> WF_REF_SHIFT, meas_i);
}
