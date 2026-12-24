/* Cascaded loop for the converter library: outer voltage loop (wf_loop_step, with soft start and
 * over-voltage latch) sets the reference of an inner average-current loop that sets the duty.
 * Line-for-line port of watt_forge/library/cascade.py::step; tests/test_library.py checks the two
 * agree bit for bit. Integer only. REFERENCE ONLY, never run on hardware. */
#ifndef WF_CASCADE_H
#define WF_CASCADE_H
#include "wf_loop.h"

#define WF_REF_SHIFT 3          /* outer output, Q15 of current full scale -> 12-bit counts */

typedef struct {
    int32_t k0, k1, k2;         /* PID, velocity form, (duty_q15 << WF_KI_SHIFT) per count */
    int32_t duty_min, duty_max; /* Q15 */
    int32_t ocp;                /* over-current latch, ADC counts */
} wf_current_cfg;

typedef struct {
    wf_loop_cfg outer;
    wf_current_cfg inner;
} wf_cascade_cfg;

typedef struct {
    int32_t u, e1, e2, started;
} wf_current_state;

typedef struct {
    wf_loop_state outer;
    wf_current_state inner;
    int32_t fault;
} wf_cascade_state;

void    wf_cascade_init(wf_cascade_state *st);
int32_t wf_current_step(const wf_current_cfg *cfg, wf_current_state *st, int32_t ref, int32_t meas);
int32_t wf_cascade_step(const wf_cascade_cfg *cfg, wf_cascade_state *st, int32_t meas_v, int32_t meas_i);

#endif
