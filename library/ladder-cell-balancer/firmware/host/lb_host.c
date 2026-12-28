/* Parity harness: argv = on_mv off_mv v_min_mv v_max_mv; stdin = four cell voltages (mV) per line;
 * stdout = the enable state after each line. */
#include <stdio.h>
#include <stdlib.h>
#include "lb_enable.h"

int main(int argc, char **argv)
{
    if (argc != 5)
        return 2;
    lb_cfg c = {(int32_t)strtol(argv[1], NULL, 10), (int32_t)strtol(argv[2], NULL, 10),
                (int32_t)strtol(argv[3], NULL, 10), (int32_t)strtol(argv[4], NULL, 10)};
    long a, b, d, e;
    int32_t en = 0;
    while (scanf("%ld %ld %ld %ld", &a, &b, &d, &e) == 4) {
        int32_t v[4] = {(int32_t)a, (int32_t)b, (int32_t)d, (int32_t)e};
        en = lb_step(&c, en, v, 4);
        printf("%ld\n", (long)en);
    }
    return 0;
}
