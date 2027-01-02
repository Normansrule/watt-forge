/* Flying-capacitor balance. Port of watt_forge/library/hd_control.py::balance_step (see there for why
 * the trim moves time between the two A pulses). C division truncates toward zero, like tdiv. */
#include "hd.h"

int32_t hd_balance_step(hd_balance_t *st, int32_t v2_mv, int32_t vh_mv)
{
    int32_t e = 2 * vh_mv / 3 - v2_mv;
    if (e >= -HD_BAL_DEAD_MV && e <= HD_BAL_DEAD_MV) e = 0;
    st->integ = hd_clamp(st->integ + HD_KI_BAL * e, -HD_TRIM_MAX_Q15 * 256, HD_TRIM_MAX_Q15 * 256);
    return hd_clamp((HD_KP_BAL * e + st->integ) / 256, -HD_TRIM_MAX_Q15, HD_TRIM_MAX_Q15);
}
