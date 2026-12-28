# hybrid-dickson-48v-12v-bidir firmware. `make` cross-compiles the NUCLEO-G474RE image; `make host`
# builds the parity harness. Shares the start-up code, linker script and pinned CMSIS headers with
# solar-12v-mppt. REFERENCE ONLY: compile-checked, never run on hardware.
CC      = arm-none-eabi-gcc
SOLAR   = ../../solar-12v-mppt/firmware
CMSIS   = .cache/cmsis
BUILD   = build
CFLAGS  = -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 -std=gnu11 -O2 -g \
          -Wall -Wextra -Werror -ffunction-sections -fdata-sections -DSTM32G474xx \
          -Icore -Ihal/stm32g474 -isystem $(CMSIS)
LDFLAGS = -T $(SOLAR)/hal/stm32g474/stm32g474re.ld -nostartfiles -Wl,--gc-sections --specs=nano.specs --specs=nosys.specs
SRCS    = core/hd.c core/hd_balance.c hal/stm32g474/main.c $(SOLAR)/hal/stm32g474/startup.c

all: $(BUILD)/hd_g474.bin

$(CMSIS)/.ok: $(SOLAR)/fetch_cmsis.sh
	sh $(SOLAR)/fetch_cmsis.sh $(CMSIS)

$(BUILD)/hd_g474.elf: $(SRCS) core/hd.h core/hd_config.h hal/stm32g474/board.h $(CMSIS)/.ok
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) $(SRCS) $(LDFLAGS) -o $@
	arm-none-eabi-size $@

$(BUILD)/hd_g474.bin: $(BUILD)/hd_g474.elf
	arm-none-eabi-objcopy -O binary $< $@

host: $(BUILD)/hd_host
$(BUILD)/hd_host: core/hd.c core/hd.h core/hd_config.h host/hd_host.c host/hd_balance_none.c
	mkdir -p $(BUILD)
	cc -std=c99 -O2 -Wall -Wextra -Werror -Wconversion -Icore -o $@ core/hd.c host/hd_balance_none.c host/hd_host.c

clean:
	rm -rf $(BUILD)

.PHONY: all host clean
