/* Shared output-regulation loop for the converter library (wave 1). Line-for-line port of
 * watt_forge/library/loop.py::step; tests/test_library.py checks the two agree bit for bit.
 * Integer only: ADC counts in, Q15 duty out. REFERENCE ONLY, never run on hardware.
 * Over-current protection is NOT here: it belongs in hardware (comparator into the timer fault). */
#ifndef WF_LOOP_H
#define WF_LOOP_H
#include <stdint.h>

#define WF_KI_SHIFT 12          /* u holds duty_q15 << WF_KI_SHIFT */

typedef struct {
    int32_t k0, k1, k2;         /* PID, velocity form: u += k0*e[n] + k1*e[n-1] + k2*e[n-2] */
    int32_t ref;                /* target, ADC counts */
    int32_t ref_step;           /* soft-start ramp, counts per tick */
    int32_t duty_min, duty_max; /* Q15 */
    int32_t ovp;                /* latch threshold, ADC counts */
} wf_loop_cfg;

typedef struct {
    int32_t u, e1, e2, ref;     /* ref = -1 before the first tick */
    int32_t fault;
} wf_loop_state;

void    wf_loop_init(wf_loop_state *st);
int32_t wf_loop_step(const wf_loop_cfg *cfg, wf_loop_state *st, int32_t meas);

#endif
