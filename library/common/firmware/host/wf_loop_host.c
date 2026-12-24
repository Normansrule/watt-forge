/* Parity harness: argv = k0 k1 k2 ref ref_step duty_min duty_max ovp; stdin = one measurement per
 * line; stdout = "duty fault" per line. */
#include <stdio.h>
#include <stdlib.h>
#include "wf_loop.h"

int main(int argc, char **argv)
{
    if (argc != 9)
        return 2;
    wf_loop_cfg c;
    int32_t *f[8] = {&c.k0, &c.k1, &c.k2, &c.ref, &c.ref_step, &c.duty_min, &c.duty_max, &c.ovp};
    for (int i = 0; i < 8; i++)
        *f[i] = (int32_t)strtol(argv[i + 1], NULL, 10);
    wf_loop_state st;
    wf_loop_init(&st);
    long m;
    while (scanf("%ld", &m) == 1) {
        int32_t d = wf_loop_step(&c, &st, (int32_t)m);
        printf("%ld %ld\n", (long)d, (long)st.fault);
    }
    return 0;
}
