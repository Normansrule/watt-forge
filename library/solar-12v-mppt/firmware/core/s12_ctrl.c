/* Control tick. C port of watt_forge/library/solar_12v.py::tick (see the docstring there). */
#include "s12.h"

static const s12_po_state_t PO_INIT = S12_PO_STATE_INIT;
static const s12_charge_t CH_INIT = S12_CHARGE_INIT;

void s12_ctrl_init(s12_ctrl_t *c)
{
    c->po = PO_INIT;
    c->ch = CH_INIT;
    c->mode = S12_SLEEP;
    c->limiting = 0;
}

int32_t s12_tick(s12_ctrl_t *c, uint32_t v_adc, uint32_t i_adc, uint32_t vb_adc, uint32_t ib_adc,
                 int32_t t_dc, const s12_ctrl_cfg_t *cfg)
{
    int32_t vpv = s12_adc_to(v_adc, S12_V_FS_MV);
    int32_t vb = s12_adc_to(vb_adc, S12_VB_FS_MV);
    int32_t ib = s12_adc_to(ib_adc, S12_IB_FS_MA);
    int32_t tgt = s12_charge_step(&c->ch, cfg->profile, vb, ib, t_dc);
    if (tgt == 0) {
        c->mode = S12_OFF; c->limiting = 0; c->po = PO_INIT;
        return c->mode;
    }
    if (c->mode != S12_RUN) {
        if (vpv > vb + cfg->wake_mv) {
            c->mode = S12_RUN;
            c->po = PO_INIT;
            c->po.duty_q15 = cfg->po.duty_min_q15;          /* start near open circuit */
        } else {
            c->mode = S12_SLEEP;
            return c->mode;
        }
    } else if (vpv < vb + cfg->sleep_mv) {
        c->mode = S12_SLEEP; c->limiting = 0;
        return c->mode;
    }
    if (vb > tgt) {
        int32_t d = c->po.duty_q15 - cfg->po.step_q15;
        c->po.duty_q15 = d > cfg->po.duty_min_q15 ? d : cfg->po.duty_min_q15;
        c->po.p_prev = -1;
        c->limiting = 1;
    } else {
        c->limiting = 0;
        if (s12_po_step(&c->po, v_adc, i_adc, &cfg->po) != 0)
            return S12_PO_TODO;
    }
    return c->mode;
}
