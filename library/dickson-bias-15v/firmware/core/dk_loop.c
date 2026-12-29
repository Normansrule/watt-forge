/* Port of watt_forge/library/sc_control.py::dickson_step. REFERENCE ONLY. */
#include "dk_loop.h"

void dk_init(dk_state *st)
{
    st->f_q8 = 0;
    st->ref = -1;
    st->fault = 0;
}

int32_t dk_step(const dk_cfg *c, dk_state *st, int32_t meas)
{
    if (st->fault || meas > c->ovp) {
        st->fault = 1;
        return 0;
    }
    if (st->ref < 0) {
        st->ref = meas;
        st->f_q8 = c->f_min << 8;
    }
    st->ref += c->ref_step;
    if (st->ref > c->ref)
        st->ref = c->ref;
    int64_t f = (int64_t)st->f_q8 + (int64_t)c->k_i * (st->ref - meas);
    int64_t lo = (int64_t)c->f_min << 8, hi = (int64_t)c->f_max << 8;
    if (f < lo)
        f = lo;
    if (f > hi)
        f = hi;
    st->f_q8 = (int32_t)f;
    return st->f_q8 >> 8;
}
