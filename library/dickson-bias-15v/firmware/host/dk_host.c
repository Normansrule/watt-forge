/* Parity harness: argv = ref ref_step k_i f_min f_max ovp; stdin = one measurement per line;
 * stdout = "f fault" per line. */
#include <stdio.h>
#include <stdlib.h>
#include "dk_loop.h"

int main(int argc, char **argv)
{
    if (argc != 7)
        return 2;
    dk_cfg c;
    int32_t *f[6] = {&c.ref, &c.ref_step, &c.k_i, &c.f_min, &c.f_max, &c.ovp};
    for (int i = 0; i < 6; i++)
        *f[i] = (int32_t)strtol(argv[i + 1], NULL, 10);
    dk_state st;
    dk_init(&st);
    long m;
    while (scanf("%ld", &m) == 1) {
        int32_t r = dk_step(&c, &st, (int32_t)m);
        printf("%ld %ld\n", (long)r, (long)st.fault);
    }
    return 0;
}
