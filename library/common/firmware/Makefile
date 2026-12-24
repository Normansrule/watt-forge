# Shared converter-library loop: compile-check for both wave 1 targets (Cortex-M4F STM32G474 and
# Cortex-M0+ RP2040) and build the host parity harness. REFERENCE ONLY, never run on hardware.
BUILD = build
WARN  = -std=c99 -O2 -Wall -Wextra -Werror

all: $(BUILD)/wf_loop_m4.o $(BUILD)/wf_loop_m0plus.o $(BUILD)/wf_cascade_m4.o $(BUILD)/wf_cascade_m0plus.o

$(BUILD)/wf_loop_m4.o: wf_loop.c wf_loop.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb $(WARN) -c $< -o $@

$(BUILD)/wf_loop_m0plus.o: wf_loop.c wf_loop.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m0plus -mthumb $(WARN) -c $< -o $@

$(BUILD)/wf_cascade_m4.o: wf_cascade.c wf_cascade.h wf_loop.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb $(WARN) -c $< -o $@

$(BUILD)/wf_cascade_m0plus.o: wf_cascade.c wf_cascade.h wf_loop.h
	mkdir -p $(BUILD)
	arm-none-eabi-gcc -mcpu=cortex-m0plus -mthumb $(WARN) -c $< -o $@

host: $(BUILD)/wf_loop_host $(BUILD)/wf_cascade_host
$(BUILD)/wf_cascade_host: wf_cascade.c wf_loop.c wf_cascade.h wf_loop.h host/wf_cascade_host.c
	mkdir -p $(BUILD)
	cc $(WARN) -Wconversion -I. -o $@ wf_cascade.c wf_loop.c host/wf_cascade_host.c

$(BUILD)/wf_loop_host: wf_loop.c wf_loop.h host/wf_loop_host.c
	mkdir -p $(BUILD)
	cc $(WARN) -Wconversion -I. -o $@ wf_loop.c host/wf_loop_host.c

clean:
	rm -rf $(BUILD)

.PHONY: all host clean
