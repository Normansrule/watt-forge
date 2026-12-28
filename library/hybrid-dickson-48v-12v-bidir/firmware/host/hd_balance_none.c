/* Test stand-in for core/hd_balance.c: never trims (hd_control.no_trim). It lets the parity test cover
 * everything else while the real balance step is unwritten. Never linked into the firmware. */
#include "hd.h"

int32_t hd_balance_step(hd_balance_t *st, int32_t v2_mv, int32_t vh_mv)
{
    (void)st; (void)v2_mv; (void)vh_mv;
    return 0;
}
