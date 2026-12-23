/* Perturb and observe. C port of watt_forge/library/solar_12v.py::po_step.
 *
 * Waiting for Alek's Python po_step: once it is written, this becomes a line-for-line copy of it
 * (integer only, so the parity test in tests/test_library.py is exact). Until then the step reports
 * S12_PO_TODO and leaves the state untouched, and the firmware keeps its outputs off.
 */
#include "s12.h"

int s12_po_step(s12_po_state_t *st, uint32_t v_adc, uint32_t i_adc, const s12_po_cfg_t *cfg)
{
    (void)st; (void)v_adc; (void)i_adc; (void)cfg;
    return S12_PO_TODO;
}
