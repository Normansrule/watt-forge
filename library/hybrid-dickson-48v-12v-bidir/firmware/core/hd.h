/* Bidirectional hybrid Dickson control core. Line-for-line port of watt_forge/library/hd_control.py
 * (Python is canonical; tests/test_hybrid_dickson.py compares them bit for bit). Integers only, no
 * hardware calls. REFERENCE ONLY: never run on hardware. */
#ifndef HD_H
#define HD_H
#include <stdint.h>
#include "hd_config.h"

#define HD_Q15 32768
enum { HD_OFF, HD_PRECHARGE, HD_RUN, HD_FAULT };
enum { HD_STOP, HD_STEP_DOWN, HD_STEP_UP };
enum { HD_F_NONE, HD_F_CURRENT, HD_F_FLYCAP, HD_F_VL_HIGH, HD_F_VH_HIGH, HD_F_VH_LOW, HD_F_TODO };

#define HD_BALANCE_TODO INT32_MIN    /* hd_balance_step is not written yet: switching stays disabled */

typedef struct { int32_t integ, trim_q15; } hd_balance_t;

typedef struct {
    int32_t mode, fault, direction, count;
    int32_t i_ref, integ_v, integ_i, d_q15;
    int32_t w1_q15, w2_q15;          /* the two A pulses; the B pulse is d_q15 */
    int32_t dt_rise, dt_fall;        /* dead time before and after each pulse, timer ticks */
    int32_t acc_v2, acc_vh, acc_n;
    hd_balance_t bal;
} hd_ctrl_t;

#define HD_CTRL_INIT { HD_OFF, HD_F_NONE, HD_STOP, 0, 0, 0, 0, 0, 0, 0, 82, 82, 0, 0, 0, { 0, 0 } }

static inline int32_t hd_clamp(int32_t x, int32_t lo, int32_t hi)
{
    return x < lo ? lo : x > hi ? hi : x;
}

int32_t hd_balance_step(hd_balance_t *st, int32_t v2_mv, int32_t vh_mv);
int32_t hd_tick(hd_ctrl_t *c, int32_t vh_adc, int32_t vl_adc, int32_t v2_adc, int32_t il_adc, int32_t request);

#endif
