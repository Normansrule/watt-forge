/* Battery temperature from a generic 10 kOhm B3950 NTC (to ground, 10 kOhm pull-up to the ADC
 * reference). Table and interpolation copied from watt_forge/library/solar_12v.py::ntc_dc;
 * tests/test_library.py checks every one of the 4096 codes against Python. */
#include "s12.h"

static const int16_t NTC_TABLE[33] = {
    1250, 1250, 1016, 866, 763, 685, 621, 567, 520, 477, 439, 403, 369, 338, 308, 278, 250, 222, 194, 167, 139, 111, 82, 53, 22, -12, -47, -87, -132, -186, -257, -365, -400
};

int32_t s12_ntc_dc(uint32_t adc)
{
    uint32_t k = (adc >> 7) & 31u, f = adc & 127u;
    int32_t a = NTC_TABLE[k], b = NTC_TABLE[k + 1];
    return a + (b - a) * (int32_t)f / 128;
}
