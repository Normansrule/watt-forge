/* See hd.h. Port of watt_forge/library/hd_control.py::tick; keep the two in step. */
#include "hd.h"

static int32_t trip(int32_t vh, int32_t vl, int32_t v2, int32_t i, int32_t direction)
{
    if (i > HD_I_TRIP_MA || i < -HD_I_TRIP_MA) return HD_F_CURRENT;
    int32_t e2 = v2 - 2 * vh / 3;
    if (e2 > HD_V2_WIN_MV || e2 < -HD_V2_WIN_MV) return HD_F_FLYCAP;
    if (vl > HD_VL_OV_MV) return HD_F_VL_HIGH;
    if (vh > HD_VH_OV_MV) return HD_F_VH_HIGH;
    if (direction == HD_STEP_DOWN && vh < HD_VH_UV_MV) return HD_F_VH_LOW;
    return HD_F_NONE;
}

/* Dead time for an edge whose current pushes the node the right way with help_ma. */
static int32_t dead(int32_t help_ma)
{
    if (help_ma <= 0) return HD_DT_HARD;
    return hd_clamp(HD_DT_CHARGE / help_ma, HD_DT_MIN, HD_DT_MAX);
}

static int32_t fail(hd_ctrl_t *c, int32_t why)
{
    c->mode = HD_FAULT;
    c->fault = why;
    return HD_FAULT;
}

int32_t hd_tick(hd_ctrl_t *c, int32_t vh_adc, int32_t vl_adc, int32_t v2_adc, int32_t il_adc, int32_t request)
{
    int32_t vh = vh_adc * HD_VH_FS_MV / 4095, vl = vl_adc * HD_VL_FS_MV / 4095;
    int32_t v2 = v2_adc * HD_V2_FS_MV / 4095, i = (il_adc - 2048) * HD_IL_FS_MA / 2048;
    int32_t f, t;

    if (c->mode == HD_FAULT) return HD_FAULT;                 /* latched until a reset */
    if (request == HD_STOP) {
        c->mode = HD_OFF;
        c->count = 0;
        return HD_OFF;
    }
    if (c->mode != HD_RUN) {
        /* All gates off: three equal resistors put the capacitors at 1/3 and 2/3 of Vh. */
        c->mode = HD_PRECHARGE;
        int ok = trip(vh, vl, v2, i, request) == HD_F_NONE && vh >= HD_VH_UV_MV && vh > 3 * vl;
        c->count = ok ? c->count + 1 : 0;
        if (c->count < HD_PRE_CYCLES) return HD_PRECHARGE;
        c->mode = HD_RUN;
        c->direction = request;
        c->i_ref = c->integ_v = c->integ_i = 0;
        c->acc_v2 = c->acc_vh = c->acc_n = 0;
        c->bal.integ = c->bal.trim_q15 = 0;
        t = hd_balance_step(&c->bal, v2, vh);
        if (t == HD_BALANCE_TODO) return fail(c, HD_F_TODO);
        c->bal.trim_q15 = hd_clamp(t, -HD_TRIM_MAX_Q15, HD_TRIM_MAX_Q15);
    }

    f = trip(vh, vl, v2, i, c->direction);
    if (f != HD_F_NONE) return fail(c, f);

    /* outer loop: voltage error to signed current reference */
    if (request != c->direction) {
        c->direction = request;
        c->integ_v = c->i_ref * 256;                          /* start from the present current */
    }
    int32_t e, kp, ki, lo, hi, ref;
    if (c->direction == HD_STEP_DOWN) {
        e = HD_VL_SET_MV - vl; kp = HD_KP_VL; ki = HD_KI_VL; lo = -HD_I_BACK_MA; hi = HD_I_MAX_MA;
    } else {
        e = vh - HD_VH_SET_MV; kp = HD_KP_VH; ki = HD_KI_VH; lo = -HD_I_MAX_MA; hi = HD_I_BACK_MA;
    }
    e = hd_clamp(e, -4000, 4000);
    c->integ_v = hd_clamp(c->integ_v + ki * e / 256, lo * 256, hi * 256);
    ref = hd_clamp((kp * e + c->integ_v) / 256, lo, hi);
    c->i_ref = hd_clamp(ref, c->i_ref - HD_SLEW_MA, c->i_ref + HD_SLEW_MA);

    /* inner loop: current error to duty, on top of 3 Vl / Vh */
    e = hd_clamp(c->i_ref - i, -20000, 20000);
    int32_t ff = 3 * vl * HD_Q15 / vh;
    c->integ_i = hd_clamp(c->integ_i + HD_KI_I * e / 256, -838912, 838912);
    c->d_q15 = hd_clamp(ff + (HD_KP_I * e / 256 + c->integ_i) / 256, HD_D_MIN_Q15, HD_D_MAX_Q15);

    /* flying-capacitor balance on averaged measurements */
    c->acc_v2 += v2;
    c->acc_vh += vh;
    if (++c->acc_n == HD_BAL_DIV) {
        t = hd_balance_step(&c->bal, c->acc_v2 / c->acc_n, c->acc_vh / c->acc_n);
        if (t == HD_BALANCE_TODO) return fail(c, HD_F_TODO);
        c->bal.trim_q15 = hd_clamp(t, -HD_TRIM_MAX_Q15, HD_TRIM_MAX_Q15);
        c->acc_v2 = c->acc_vh = c->acc_n = 0;
    }
    c->w1_q15 = hd_clamp(c->d_q15 + c->bal.trim_q15, HD_D_MIN_Q15, HD_D_MAX_Q15);
    c->w2_q15 = hd_clamp(c->d_q15 - c->bal.trim_q15, HD_D_MIN_Q15, HD_D_MAX_Q15);

    /* dead time per edge from the predicted edge currents */
    int32_t half = vl * (HD_Q15 - c->d_q15) / HD_Q15 * HD_RIPPLE_K / 1024;
    c->dt_rise = dead(half - i);
    c->dt_fall = dead(i + half);
    return HD_RUN;
}
