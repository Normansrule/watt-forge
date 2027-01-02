/*
 * NUCLEO-G474RE board map for hybrid-dickson-48v-12v-bidir. REFERENCE ONLY, unbuilt: compile-checked in
 * CI, never run on hardware. Check every pin against your own power board before connecting it.
 *
 *   PA8  HRTIM1_CHA1 (AF13)  gA    drives S1, S3   (both A pulses)
 *   PA9  HRTIM1_CHA2 (AF13)  gA_n  drives S5, S6   (complement, adaptive dead time)
 *   PA10 HRTIM1_CHB1 (AF13)  gB    drives S2       (the B pulse)
 *   PA11 HRTIM1_CHB2 (AF13)  gB_n  drives S4, S7
 *   PA12 HRTIM1_FLT1 (AF13)  LOW = over-current comparator tripped, or cable unplugged (pull-down on);
 *                            forces all four outputs low in hardware, without the processor
 *   PA0  ADC1_IN1            inductor current (bidirectional amplifier, 1.65 V at 0 A, +-66 A full scale)
 *   PA1  ADC1_IN2            12 V side       (divider, 16.5 V full scale)
 *   PC0  ADC1_IN6            48 V side       (divider, 66 V full scale)
 *   PC1  ADC2_IN7            top of C2 to ground (divider, 49.5 V full scale), sampled in a freewheel
 *                            interval, when the bottom of C2 sits at ground
 *   PB4  enable (high = run), PB5 direction (low = 48 V to 12 V, high = 12 V to 48 V), pull-downs on
 *   PA5  LD2 status LED: solid running, slow blink pre-charge or off, fast blink fault
 */
#ifndef BOARD_H
#define BOARD_H

#define SYSCLK_HZ      170000000u
#define F_CYCLE_HZ     150000u
#define HRTIM_PER      (SYSCLK_HZ / 1000u * 32u / (F_CYCLE_HZ / 1000u))   /* 36266 counts of 184 ps */
#define SLOT           (HRTIM_PER / 3u)
#define HRTIM_CMP_MIN  0x60u                      /* RM0440: compare limits with CKPSC = 0 */

#endif
