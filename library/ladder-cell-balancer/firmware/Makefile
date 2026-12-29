# ladder-cell-balancer control: compile-check for the RP2040 (Cortex-M0+). REFERENCE ONLY, never run on hardware.
BUILD = build
WARN  = -std=c99 -O2 -Wall -Wextra -Werror

all: $(BUILD)/lb_enable_m0plus.o

$(BUILD)/lb_enable_m0plus.o: core/lb_enable.c core/lb_enable.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m0plus -mthumb $(WARN) -Icore -c $< -o $@

clean:
	rm -rf $(BUILD)

.PHONY: all clean
