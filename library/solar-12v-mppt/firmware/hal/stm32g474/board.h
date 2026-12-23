/*
 * NUCLEO-G474RE board map for solar-12v-mppt. REFERENCE ONLY, unbuilt: compile-checked in CI,
 * never run on hardware. Check every pin against your own power board before connecting it.
 *
 *   PA8  HRTIM1_CHA1 (AF13)  high-side gate (to an isolated or bootstrap half-bridge driver)
 *   PA9  HRTIM1_CHA2 (AF13)  low-side gate, complementary with 100 ns dead time
 *   PA0  ADC1_IN1            panel voltage   (divider, 33 V full scale)
 *   PA1  ADC1_IN2            panel current   (shunt amplifier, 10 A full scale)
 *   PC0  ADC1_IN6            battery voltage (divider, 20 V full scale)
 *   PC1  ADC1_IN7            battery current (shunt amplifier, 10 A full scale)
 *   PC2  ADC1_IN8            battery NTC     (10 kOhm B3950 to ground, 10 kOhm pull-up to 3.3 V)
 *   PA5  LD2                 status LED
 */
#ifndef BOARD_H
#define BOARD_H

#define SYSCLK_HZ        170000000u
#define PWM_HZ           100000u
#define HRTIM_PER        (SYSCLK_HZ / PWM_HZ * 32u)  /* 54400 high-resolution counts (184 ps) */
#define HRTIM_CMP_MIN    0x60u                       /* RM0440: compare limits with CKPSC = 0 */
#define DEADTIME_COUNTS  17u                         /* x 5.88 ns = 100 ns, DTPRSC = 3 */
#define TICK_PERIODS     1000u                       /* control tick every 1000 PWM periods (100 Hz) */
#define N_ADC            5u

#endif
