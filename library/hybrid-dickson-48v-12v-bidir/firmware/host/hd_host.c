/* Host harness for the C-versus-Python parity test. Reads lines "vh vl v2 il request" (ADC codes) and
 * prints the full controller state after each tick. argv[1]: initial pre-charge count. */
#include <stdio.h>
#include <stdlib.h>
#include "hd.h"

int main(int argc, char **argv)
{
    hd_ctrl_t c = HD_CTRL_INIT;
    long vh, vl, v2, il, rq;
    if (argc > 1) c.count = (int32_t)atol(argv[1]);
    while (scanf("%ld %ld %ld %ld %ld", &vh, &vl, &v2, &il, &rq) == 5) {
        hd_tick(&c, (int32_t)vh, (int32_t)vl, (int32_t)v2, (int32_t)il, (int32_t)rq);
        printf("%ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld\n", (long)c.mode, (long)c.fault, (long)c.direction,
               (long)c.i_ref, (long)c.integ_v, (long)c.integ_i, (long)c.d_q15, (long)c.w1_q15, (long)c.w2_q15,
               (long)c.dt_rise, (long)c.dt_fall, (long)c.bal.trim_q15);
    }
    return 0;
}
