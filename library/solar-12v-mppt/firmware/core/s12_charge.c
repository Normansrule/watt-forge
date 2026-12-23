/* Charge stages. C port of watt_forge/library/charge.py (see the header there). */
#include "s12.h"

/* Typical chemistry values, not a product's: take real limits from the battery datasheet. */
const s12_profile_t S12_LEAD_ACID_AGM = {14400, 13600, 12700, 15500, -18, -200, 500, 1000, 600, 720000, 3000, 20};
const s12_profile_t S12_LIFEPO4_4S    = {14200, 13500, 13200, 14800,   0,    0, 450, 2500, 600, 180000, 3000, 20};

int32_t s12_target_mv(const s12_profile_t *p, int32_t state, int32_t t_dc)
{
    int32_t base = (state == S12_FLOAT) ? p->float_mv : p->absorb_mv;
    int32_t t = t_dc < 0 ? 0 : t_dc > 500 ? 500 : t_dc;
    return base + p->tc_mv_per_c * (t - 250) / 10;   /* C division truncates, as charge._tdiv */
}

int32_t s12_charge_step(s12_charge_t *cs, const s12_profile_t *p, int32_t vbat_mv, int32_t ibat_ma,
                        int32_t t_dc)
{
    if (cs->state == S12_INHIBIT) {
        int ok = (p->t_min_dc + p->t_hyst_dc <= t_dc) && (t_dc <= p->t_max_dc - p->t_hyst_dc)
                 && vbat_mv < p->absorb_mv;
        if (!ok)
            return 0;
        cs->state = cs->prev; cs->count = 0; cs->ticks = 0;
    } else if (t_dc < p->t_min_dc || t_dc > p->t_max_dc || vbat_mv >= p->ovp_mv) {
        cs->prev = cs->state; cs->state = S12_INHIBIT; cs->count = 0;
        return 0;
    }

    int32_t tgt = s12_target_mv(p, cs->state, t_dc);
    if (cs->state == S12_BULK) {
        if (vbat_mv >= tgt) { cs->state = S12_ABSORB; cs->ticks = 0; cs->count = 0; }
    } else if (cs->state == S12_ABSORB) {
        cs->ticks += 1;
        cs->count = (ibat_ma < p->tail_ma) ? cs->count + 1 : 0;
        if (cs->count >= p->tail_ticks || cs->ticks >= p->absorb_max_ticks) { cs->state = S12_FLOAT; cs->count = 0; }
    } else if (cs->state == S12_FLOAT) {
        cs->count = (vbat_mv < p->rebulk_mv) ? cs->count + 1 : 0;
        if (cs->count >= p->rebulk_ticks) { cs->state = S12_BULK; cs->count = 0; }
    }
    return s12_target_mv(p, cs->state, t_dc);
}
