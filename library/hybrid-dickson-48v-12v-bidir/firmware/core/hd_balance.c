/* Flying-capacitor balance. C port of watt_forge/library/hd_control.py::balance_step.
 *
 * Waiting for Alek's Python balance_step: once it is written, this becomes a line-for-line copy of it
 * (C division already truncates toward zero, like tdiv). Until then it reports HD_BALANCE_TODO and the
 * firmware never enables its outputs.
 */
#include "hd.h"

int32_t hd_balance_step(hd_balance_t *st, int32_t v2_mv, int32_t vh_mv)
{
    (void)st; (void)v2_mv; (void)vh_mv;
    return HD_BALANCE_TODO;
}
