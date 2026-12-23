/* Host harness for the C-versus-Python parity tests (tests/test_library.py). Reads stdin.
 *   s12_host profiles                     print both charge profiles
 *   s12_host ntc                          temperature for every ADC code
 *   s12_host charge <agm|lfp>             lines "vbat_mv ibat_ma t_dc" -> "target state ticks count prev"
 *   s12_host tick <agm|lfp>               lines "v i vb ib t_dc" -> "mode limiting duty p_prev dir state"
 * Exit 3 when the perturb-and-observe step is not written yet. */
#include <stdio.h>
#include <string.h>
#include "s12.h"

static void pp(const s12_profile_t *p)
{
    printf("%ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld\n", (long)p->absorb_mv, (long)p->float_mv,
           (long)p->rebulk_mv, (long)p->ovp_mv, (long)p->tc_mv_per_c, (long)p->t_min_dc, (long)p->t_max_dc,
           (long)p->tail_ma, (long)p->tail_ticks, (long)p->absorb_max_ticks, (long)p->rebulk_ticks,
           (long)p->t_hyst_dc);
}

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    if (!strcmp(argv[1], "profiles")) { pp(&S12_LEAD_ACID_AGM); pp(&S12_LIFEPO4_4S); return 0; }
    if (!strcmp(argv[1], "ntc")) {
        for (uint32_t c = 0; c <= S12_ADC_MAX; c++) printf("%ld\n", (long)s12_ntc_dc(c));
        return 0;
    }
    if (argc < 3) return 2;
    const s12_profile_t *prof = !strcmp(argv[2], "lfp") ? &S12_LIFEPO4_4S : &S12_LEAD_ACID_AGM;
    if (!strcmp(argv[1], "charge")) {
        s12_charge_t cs = S12_CHARGE_INIT;
        long v, i, t;
        while (scanf("%ld %ld %ld", &v, &i, &t) == 3) {
            long tgt = s12_charge_step(&cs, prof, (int32_t)v, (int32_t)i, (int32_t)t);
            printf("%ld %ld %ld %ld %ld\n", tgt, (long)cs.state, (long)cs.ticks, (long)cs.count, (long)cs.prev);
        }
        return 0;
    }
    if (!strcmp(argv[1], "tick")) {
        s12_ctrl_cfg_t cfg = { S12_PO_CFG_DEFAULT, 0, 1500, 500 };
        cfg.profile = prof;
        s12_ctrl_t c;
        s12_ctrl_init(&c);
        unsigned long v, i, vb, ib; long t;
        while (scanf("%lu %lu %lu %lu %ld", &v, &i, &vb, &ib, &t) == 5) {
            if (s12_tick(&c, (uint32_t)v, (uint32_t)i, (uint32_t)vb, (uint32_t)ib, (int32_t)t, &cfg) == S12_PO_TODO)
                return 3;
            printf("%ld %ld %ld %ld %ld %ld\n", (long)c.mode, (long)c.limiting, (long)c.po.duty_q15,
                   (long)c.po.p_prev, (long)c.po.direction, (long)c.ch.state);
        }
        return 0;
    }
    return 2;
}
