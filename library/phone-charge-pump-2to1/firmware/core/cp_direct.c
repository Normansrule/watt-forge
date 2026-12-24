/* Port of watt_forge/library/cp_direct.py. REFERENCE ONLY. C division truncates toward zero,
 * which is what the Python's _tdiv does. */
#include "cp_direct.h"

void cp_init(cp_state *st)
{
    st->mode = CP_START;
    st->req_mv = 0;
    st->i_tgt_ma = 0;
    st->acc = 0;
}

int32_t cp_step(const cp_cfg *c, cp_state *st, int32_t v_bat_mv, int32_t i_bat_ma)
{
    if (st->mode == CP_DONE || st->mode == CP_FAULT)
        return 0;
    if (v_bat_mv > c->ovp_mv || i_bat_ma > c->ocp_ma) {
        st->mode = CP_FAULT;
        return 0;
    }
    if (st->mode == CP_START) {
        st->req_mv = (2 * v_bat_mv + c->start_margin_mv + CP_PPS_STEP_MV - 1) / CP_PPS_STEP_MV * CP_PPS_STEP_MV;
        st->i_tgt_ma = c->i_set_ma;
        st->mode = CP_CC;
    } else {
        if (v_bat_mv > c->v_cv_mv) {
            st->mode = CP_CV;
            st->i_tgt_ma -= c->cv_backoff_ma * ((v_bat_mv - c->v_cv_mv + 9) / 10);
            if (st->i_tgt_ma < c->i_handoff_ma) {
                st->mode = CP_DONE;
                return 0;
            }
        }
        st->acc += c->k_i * (st->i_tgt_ma - i_bat_ma);
        int32_t n = st->acc / 1024;
        if (n > c->max_step || n < -c->max_step) {   /* rate limit; drop the remainder (no windup) */
            n = n > 0 ? c->max_step : -c->max_step;
            st->acc = 0;
        } else {
            st->acc -= n * 1024;
        }
        st->req_mv += n * CP_PPS_STEP_MV;
    }
    if (st->req_mv < c->v_req_min_mv || st->req_mv > c->v_req_max_mv) {
        st->mode = CP_FAULT;
        return 0;
    }
    return st->req_mv;
}
