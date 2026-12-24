/* Parity harness: argv = outer k0 k1 k2 ref ref_step duty_min duty_max ovp, then inner k0 k1 k2
 * duty_min duty_max ocp; stdin = "meas_v meas_i" per line; stdout = "duty fault" per line. */
#include <stdio.h>
#include <stdlib.h>
#include "wf_cascade.h"

int main(int argc, char **argv)
{
    if (argc != 15)
        return 2;
    wf_cascade_cfg c;
    int32_t *f[14] = {&c.outer.k0, &c.outer.k1, &c.outer.k2, &c.outer.ref, &c.outer.ref_step,
                      &c.outer.duty_min, &c.outer.duty_max, &c.outer.ovp,
                      &c.inner.k0, &c.inner.k1, &c.inner.k2, &c.inner.duty_min, &c.inner.duty_max, &c.inner.ocp};
    for (int i = 0; i < 14; i++)
        *f[i] = (int32_t)strtol(argv[i + 1], NULL, 10);
    wf_cascade_state st;
    wf_cascade_init(&st);
    long mv, mi;
    while (scanf("%ld %ld", &mv, &mi) == 2) {
        int32_t d = wf_cascade_step(&c, &st, (int32_t)mv, (int32_t)mi);
        printf("%ld %ld\n", (long)d, (long)st.fault);
    }
    return 0;
}
