/*
 * solar-12v-mppt firmware core: perturb and observe, charge stages and the control tick.
 *
 * C port of watt_forge/library/solar_12v.py and charge.py. Integer only (ADC counts, mV, mA,
 * deci-degrees C, Q15 duty), so it matches the Python model bit for bit; tests/test_library.py
 * runs both on the same inputs. No hardware access here: the STM32G474 layer is in ../hal/.
 *
 * REFERENCE ONLY: a design and simulation aid, not a build-and-energize guide. Unbuilt.
 */
#ifndef S12_H
#define S12_H

#include <stdint.h>

#define S12_Q15        32768
#define S12_ADC_MAX    4095u
#define S12_V_FS_MV    33000u   /* panel voltage at S12_ADC_MAX */
#define S12_I_FS_MA    10000u   /* panel current */
#define S12_VB_FS_MV   20000u   /* battery voltage */
#define S12_IB_FS_MA   10000u   /* battery current */

/* ------------------------------------------------------------ perturb and observe */
typedef struct {
    int32_t step_q15;       /* duty perturbation per tick */
    int32_t deadband;       /* |dP| at or below this (v_adc*i_adc units) counts as no change */
    int32_t duty_min_q15;
    int32_t duty_max_q15;
} s12_po_cfg_t;

typedef struct {
    int32_t duty_q15;
    int32_t p_prev;         /* -1 = no sample yet */
    int32_t direction;      /* +1 raises duty (lowers panel voltage), -1 lowers it */
} s12_po_state_t;

#define S12_PO_CFG_DEFAULT   { 98, 2000, 19661, 31130 }
#define S12_PO_STATE_INIT    { 23831, -1, 1 }

/* Returns 0, or S12_PO_TODO while the step is not written yet. */
#define S12_PO_TODO (-1)
int s12_po_step(s12_po_state_t *st, uint32_t v_adc, uint32_t i_adc, const s12_po_cfg_t *cfg);

/* ------------------------------------------------------------ charge stages */
enum { S12_BULK = 0, S12_ABSORB = 1, S12_FLOAT = 2, S12_INHIBIT = 3 };

typedef struct {
    int32_t absorb_mv, float_mv, rebulk_mv, ovp_mv, tc_mv_per_c;
    int32_t t_min_dc, t_max_dc, tail_ma, tail_ticks, absorb_max_ticks, rebulk_ticks, t_hyst_dc;
} s12_profile_t;

extern const s12_profile_t S12_LEAD_ACID_AGM;
extern const s12_profile_t S12_LIFEPO4_4S;

typedef struct {
    int32_t state, ticks, count, prev;
} s12_charge_t;

#define S12_CHARGE_INIT { S12_BULK, 0, 0, S12_BULK }

int32_t s12_target_mv(const s12_profile_t *p, int32_t state, int32_t t_dc);
int32_t s12_charge_step(s12_charge_t *cs, const s12_profile_t *p, int32_t vbat_mv, int32_t ibat_ma,
                        int32_t t_dc);

/* Battery temperature, deci-degrees C, from the NTC ADC code. */
int32_t s12_ntc_dc(uint32_t adc);

/* ------------------------------------------------------------ control tick */
enum { S12_OFF = 0, S12_SLEEP = 1, S12_RUN = 2 };

typedef struct {
    s12_po_cfg_t po;
    const s12_profile_t *profile;
    int32_t wake_mv, sleep_mv;
} s12_ctrl_cfg_t;

typedef struct {
    s12_po_state_t po;
    s12_charge_t ch;
    int32_t mode, limiting;
} s12_ctrl_t;

void s12_ctrl_init(s12_ctrl_t *c);
static inline int32_t s12_adc_to(uint32_t n, uint32_t fs) { return (int32_t)(n * fs / S12_ADC_MAX); }
/* Returns c->mode, or S12_PO_TODO if the perturb-and-observe step is not written yet. */
int32_t s12_tick(s12_ctrl_t *c, uint32_t v_adc, uint32_t i_adc, uint32_t vb_adc, uint32_t ib_adc,
                 int32_t t_dc, const s12_ctrl_cfg_t *cfg);

#endif
