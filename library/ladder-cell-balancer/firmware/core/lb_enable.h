/* Ladder balancer enable: run the clock only while the cells disagree (hysteresis), never while a
 * cell is out of range. Port of watt_forge/library/sc_control.py::ladder_step (parity test).
 * REFERENCE ONLY, never run on hardware. */
#ifndef LB_ENABLE_H
#define LB_ENABLE_H
#include <stdint.h>

typedef struct {
    int32_t on_mv, off_mv, v_min_mv, v_max_mv;
} lb_cfg;

int32_t lb_step(const lb_cfg *c, int32_t enabled, const int32_t *cells_mv, int32_t n);

#endif
