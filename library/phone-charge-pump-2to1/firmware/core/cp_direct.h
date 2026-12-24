/* Direct-charging control for a 2:1 charge pump: regulates battery current by stepping the USB PD
 * programmable supply's voltage request. Line-for-line port of watt_forge/library/cp_direct.py;
 * tests/test_library.py checks the two agree bit for bit. Integer only: mV, mA, 10 Hz ticks.
 * Not here: the USB PD protocol stack, temperature limits, the charge pump's start-up.
 * REFERENCE ONLY, never run on hardware. */
#ifndef CP_DIRECT_H
#define CP_DIRECT_H
#include <stdint.h>

enum { CP_START, CP_CC, CP_CV, CP_DONE, CP_FAULT };
#define CP_PPS_STEP_MV 20

typedef struct {
    int32_t i_set_ma, v_cv_mv, i_handoff_ma, cv_backoff_ma, k_i, max_step, start_margin_mv;
    int32_t v_req_min_mv, v_req_max_mv, ovp_mv, ocp_ma;
} cp_cfg;

typedef struct {
    int32_t mode, req_mv, i_tgt_ma, acc;
} cp_state;

void    cp_init(cp_state *st);
int32_t cp_step(const cp_cfg *c, cp_state *st, int32_t v_bat_mv, int32_t i_bat_ma);

#endif
