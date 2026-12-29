# dickson-bias-15v control: compile-check for the RP2040 (Cortex-M0+). REFERENCE ONLY, never run on hardware.
BUILD = build
WARN  = -std=c99 -O2 -Wall -Wextra -Werror

all: $(BUILD)/dk_loop_m0plus.o

$(BUILD)/dk_loop_m0plus.o: core/dk_loop.c core/dk_loop.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m0plus -mthumb $(WARN) -Icore -c $< -o $@

clean:
	rm -rf $(BUILD)

.PHONY: all clean
