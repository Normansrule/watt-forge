# solar-12v-mppt firmware. `make` cross-compiles the NUCLEO-G474RE image; `make host` builds the
# parity harness. Needs arm-none-eabi-gcc (apt: gcc-arm-none-eabi libnewlib-arm-none-eabi).
# REFERENCE ONLY: compile-checked, never run on hardware.
CC      = arm-none-eabi-gcc
OBJCOPY = arm-none-eabi-objcopy
SIZE    = arm-none-eabi-size
CMSIS   = .cache/cmsis
BUILD   = build
CFLAGS  = -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 -std=gnu11 -O2 -g \
          -Wall -Wextra -Werror -ffunction-sections -fdata-sections -DSTM32G474xx \
          -Icore -Ihal/stm32g474 -isystem $(CMSIS)
LDFLAGS = -T hal/stm32g474/stm32g474re.ld -nostartfiles -Wl,--gc-sections --specs=nano.specs --specs=nosys.specs
SRCS    = core/s12_po.c core/s12_charge.c core/s12_ctrl.c core/s12_ntc.c \
          hal/stm32g474/startup.c hal/stm32g474/main.c

all: $(BUILD)/s12_g474.bin

$(CMSIS)/.ok: fetch_cmsis.sh
	sh fetch_cmsis.sh $(CMSIS)

$(BUILD)/s12_g474.elf: $(SRCS) core/s12.h hal/stm32g474/board.h $(CMSIS)/.ok
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) $(SRCS) $(LDFLAGS) -o $@
	$(SIZE) $@

$(BUILD)/s12_g474.bin: $(BUILD)/s12_g474.elf
	$(OBJCOPY) -O binary $< $@

host: $(BUILD)/s12_host
$(BUILD)/s12_host: core/*.c core/s12.h host/s12_host.c
	mkdir -p $(BUILD)
	cc -std=c99 -O2 -Wall -Wextra -Werror -Wconversion -Icore -o $@ core/*.c host/s12_host.c

clean:
	rm -rf $(BUILD)

.PHONY: all host clean
