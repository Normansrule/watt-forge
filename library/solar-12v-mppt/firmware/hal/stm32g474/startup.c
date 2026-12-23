/* Minimal Cortex-M4 start-up for the STM32G474: vector table, .data copy, .bss clear, FPU on. */
#include <stdint.h>
#include "stm32g4xx.h"

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;
int main(void);
void Reset_Handler(void);
void DMA1_Channel1_IRQHandler(void);

uint32_t SystemCoreClock = 16000000u;

void SystemInit(void)
{
    SCB->CPACR |= (0xFu << 20);           /* CP10 and CP11 full access: hardware FPU */
}

static void Default_Handler(void)
{
    for (;;) { }
}

void Reset_Handler(void)
{
    uint32_t *src = &_sidata, *dst = &_sdata;
    while (dst < &_edata) *dst++ = *src++;
    for (dst = &_sbss; dst < &_ebss; ) *dst++ = 0u;
    SystemInit();
    (void)main();
    for (;;) { }
}

#define N_VECTORS (16 + 102)
__attribute__((section(".isr_vector"), used))
void (*const vectors[N_VECTORS])(void) = {
    [0] = (void (*)(void))(&_estack),
    [1] = Reset_Handler,
    [2 ... 15] = Default_Handler,
    [16 ... 16 + DMA1_Channel1_IRQn - 1] = Default_Handler,
    [16 + DMA1_Channel1_IRQn] = DMA1_Channel1_IRQHandler,
    [16 + DMA1_Channel1_IRQn + 1 ... N_VECTORS - 1] = Default_Handler,
};
