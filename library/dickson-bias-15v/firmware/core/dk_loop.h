/* Dickson frequency loop: integrates the output error into the charge pump's clock frequency.
 * Line-for-line port of watt_forge/library/sc_control.py::dickson_step (bit-for-bit parity test).
 * Integer only. REFERENCE ONLY, never run on hardware. */
#ifndef DK_LOOP_H
#define DK_LOOP_H
#include <stdint.h>

typedef struct {
    int32_t ref, ref_step, k_i, f_min, f_max, ovp;
} dk_cfg;

typedef struct {
    int32_t f_q8, ref, fault;
} dk_state;

void    dk_init(dk_state *st);
int32_t dk_step(const dk_cfg *c, dk_state *st, int32_t meas);

#endif
