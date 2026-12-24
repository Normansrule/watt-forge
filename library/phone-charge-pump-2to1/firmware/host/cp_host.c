/* Parity harness: argv = the 11 cp_cfg fields in order; stdin = "v_bat_mv i_bat_ma" per line;
 * stdout = "req_mv mode" per line. */
#include <stdio.h>
#include <stdlib.h>
#include "cp_direct.h"

int main(int argc, char **argv)
{
    if (argc != 12)
        return 2;
    cp_cfg c;
    int32_t *f[11] = {&c.i_set_ma, &c.v_cv_mv, &c.i_handoff_ma, &c.cv_backoff_ma, &c.k_i, &c.max_step,
                      &c.start_margin_mv, &c.v_req_min_mv, &c.v_req_max_mv, &c.ovp_mv, &c.ocp_ma};
    for (int i = 0; i < 11; i++)
        *f[i] = (int32_t)strtol(argv[i + 1], NULL, 10);
    cp_state st;
    cp_init(&st);
    long v, i;
    while (scanf("%ld %ld", &v, &i) == 2) {
        int32_t r = cp_step(&c, &st, (int32_t)v, (int32_t)i);
        printf("%ld %ld\n", (long)r, (long)st.mode);
    }
    return 0;
}
