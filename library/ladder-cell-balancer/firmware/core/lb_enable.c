/* Port of watt_forge/library/sc_control.py::ladder_step. REFERENCE ONLY. */
#include "lb_enable.h"

int32_t lb_step(const lb_cfg *c, int32_t enabled, const int32_t *cells_mv, int32_t n)
{
    int32_t lo = cells_mv[0], hi = cells_mv[0];
    for (int32_t k = 1; k < n; k++) {
        if (cells_mv[k] < lo)
            lo = cells_mv[k];
        if (cells_mv[k] > hi)
            hi = cells_mv[k];
    }
    if (lo < c->v_min_mv || hi > c->v_max_mv)
        return 0;
    int32_t spread = hi - lo;
    if (spread > c->on_mv)
        return 1;
    if (spread < c->off_mv)
        return 0;
    return enabled;
}
