# phone-charge-pump-2to1 direct-charging control: compile-check for the STM32G474 (Cortex-M4F).
# REFERENCE ONLY, never run on hardware.
BUILD = build
WARN  = -std=c99 -O2 -Wall -Wextra -Werror

all: $(BUILD)/cp_direct_m4.o

$(BUILD)/cp_direct_m4.o: core/cp_direct.c core/cp_direct.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb $(WARN) -Icore -c $< -o $@

clean:
	rm -rf $(BUILD)

.PHONY: all clean
