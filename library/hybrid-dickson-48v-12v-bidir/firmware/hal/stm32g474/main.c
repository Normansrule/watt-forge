/*
 * hybrid-dickson-48v-12v-bidir on the NUCLEO-G474RE: clock, seven gates from two complementary HRTIM
 * outputs, synchronised ADCs, and the control core once per 150 kHz cycle.
 *
 * Register-level CMSIS (no vendor HAL), so every peripheral setting is visible in this file. Timers A
 * and B run in step with the same period, one cycle = three slots:
 *
 *     slot 0          slot 1          slot 2
 *     gA ####____     gA ####____     gB ####____
 *        ^ IL, VL, VH sampled here, in the middle of the first pulse
 *             ^ V2 sampled here, in the freewheel interval after it
 *
 * REFERENCE ONLY, unbuilt: compile-checked, never run on hardware. The interrupt's run time and the
 * dead-time register's preload behaviour have not been measured either; check both on a bare board
 * with a logic analyser before any power stage is connected. Bring-up needs a current-limited supply
 * at low voltage and an engineer who has read SAFETY.md.
 */
#include <stdint.h>
#include "stm32g4xx.h"
#include "board.h"
#include "hd.h"

static hd_ctrl_t ctrl = HD_CTRL_INIT;
static volatile uint16_t adc_buf[3];                       /* IL, VL, VH */
static volatile uint32_t cycles;
static uint32_t started;                                    /* gates connected */

static void delay_cycles(uint32_t n)
{
    while (n--) __NOP();
}

/* 170 MHz from HSI16 through the PLL (16 / 4 * 85 / 2), main regulator in boost mode. */
static void clock_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
    (void)RCC->APB1ENR1;
    PWR->CR5 &= ~PWR_CR5_R1MODE;
    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY) | FLASH_ACR_LATENCY_4WS
                 | FLASH_ACR_PRFTEN | FLASH_ACR_ICEN | FLASH_ACR_DCEN;
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_4WS) { }
    RCC->PLLCFGR = RCC_PLLCFGR_PLLSRC_HSI | (3u << RCC_PLLCFGR_PLLM_Pos)
                   | (85u << RCC_PLLCFGR_PLLN_Pos) | RCC_PLLCFGR_PLLREN;
    RCC->CR |= RCC_CR_PLLON;
    while (!(RCC->CR & RCC_CR_PLLRDY)) { }
    RCC->CFGR = (RCC->CFGR & ~(RCC_CFGR_HPRE | RCC_CFGR_SW)) | RCC_CFGR_HPRE_DIV2 | RCC_CFGR_SW_PLL;
    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) { }
    delay_cycles(200u);
    RCC->CFGR &= ~RCC_CFGR_HPRE;
    SystemCoreClock = SYSCLK_HZ;
}

static void gpio_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOBEN | RCC_AHB2ENR_GPIOCEN;
    (void)RCC->AHB2ENR;
    /* Pull the gate signals down first: they must be low whenever the timer does not drive them. PA12, the
     * over-current input, is pulled down too: low means tripped, so an unplugged cable stops the bridge. */
    GPIOA->PUPDR = (GPIOA->PUPDR & ~(0x3FFu << 16)) | (0x2AAu << 16);
    GPIOA->AFR[1] = (GPIOA->AFR[1] & ~0xFFFFFu) | 0xDDDDDu;                     /* PA8..PA12: AF13 */
    GPIOA->OSPEEDR |= 0xFFu << 16;
    GPIOA->MODER = (GPIOA->MODER & ~(0x3FFu << 16 | 3u << 10)) | (0x2AAu << 16) | (1u << 10);
    /* PB4, PB5: inputs with pull-downs, so a loose wire means "disabled, step down". */
    GPIOB->MODER &= ~(0xFu << 8);
    GPIOB->PUPDR = (GPIOB->PUPDR & ~(0xFu << 8)) | (0xAu << 8);
}

static void outputs(int on)
{
    if (on)
        HRTIM1->sCommonRegs.OENR = HRTIM_OENR_TA1OEN | HRTIM_OENR_TA2OEN | HRTIM_OENR_TB1OEN | HRTIM_OENR_TB2OEN;
    else
        HRTIM1->sCommonRegs.ODISR = HRTIM_ODISR_TA1ODIS | HRTIM_ODISR_TA2ODIS
                                    | HRTIM_ODISR_TB1ODIS | HRTIM_ODISR_TB2ODIS;
}

/* Load the next cycle: pulse widths in Q15 of a slot, dead times in ticks of 0.735 ns. */
static void pwm_set(int32_t w1, int32_t w2, int32_t wb, int32_t dt_rise, int32_t dt_fall)
{
    HRTIM_Timerx_TypeDef *ta = &HRTIM1->sTimerxRegs[0], *tb = &HRTIM1->sTimerxRegs[1];
    uint32_t c1 = (uint32_t)w1 * SLOT >> 15, c2 = (uint32_t)w2 * SLOT >> 15, cb = (uint32_t)wb * SLOT >> 15;
    uint32_t dt = ((uint32_t)dt_rise << HRTIM_DTR_DTR_Pos) | ((uint32_t)dt_fall << HRTIM_DTR_DTF_Pos);
    HRTIM1->sCommonRegs.CR1 |= HRTIM_CR1_TAUDIS | HRTIM_CR1_TBUDIS;     /* no half-written set may load */
    ta->CMP1xR = c1;
    ta->CMP3xR = SLOT + c2;
    tb->CMP2xR = 2u * SLOT + cb;
    tb->CMP3xR = c1 / 2u;                                               /* samples IL, VL, VH */
    tb->CMP4xR = (c1 + SLOT) / 2u;                                      /* samples V2 */
    ta->DTxR = dt;                                                      /* DTPRSC = 0: 0.735 ns */
    tb->DTxR = dt;
    HRTIM1->sCommonRegs.CR1 &= ~(HRTIM_CR1_TAUDIS | HRTIM_CR1_TBUDIS);
}

static void hrtim_init(void)
{
    RCC->APB2ENR |= RCC_APB2ENR_HRTIM1EN;
    (void)RCC->APB2ENR;
    HRTIM1->sCommonRegs.DLLCR = HRTIM_DLLCR_CALRTE_0 | HRTIM_DLLCR_CALEN | HRTIM_DLLCR_CAL;
    while (!(HRTIM1->sCommonRegs.ISR & HRTIM_ISR_DLLRDY)) { }

    HRTIM_Timerx_TypeDef *ta = &HRTIM1->sTimerxRegs[0], *tb = &HRTIM1->sTimerxRegs[1];
    ta->PERxR = tb->PERxR = HRTIM_PER;
    ta->REPxR = tb->REPxR = 0u;
    ta->TIMxCR = tb->TIMxCR = HRTIM_TIMCR_CONT | HRTIM_TIMCR_PREEN | HRTIM_TIMCR_TREPU;
    ta->CMP2xR = SLOT;                                     /* second A pulse starts */
    tb->CMP1xR = 2u * SLOT;                                /* B pulse starts */
    ta->SETx1R = HRTIM_SET1R_PER | HRTIM_SET1R_CMP2;
    ta->RSTx1R = HRTIM_RST1R_CMP1 | HRTIM_RST1R_CMP3;
    tb->SETx1R = HRTIM_SET1R_CMP1;
    tb->RSTx1R = HRTIM_RST1R_CMP2;
    /* Output 2 is the complement of output 1 with dead time. Idle and fault levels are all low. */
    ta->OUTxR = tb->OUTxR = HRTIM_OUTR_DTEN | HRTIM_OUTR_FAULT1_1 | HRTIM_OUTR_FAULT2_1;
    /* Fault input 1: active-low pin (FLT1P clear), short digital filter, then enabled on both timers. */
    HRTIM1->sCommonRegs.FLTINR1 = 2u << HRTIM_FLTINR1_FLT1F_Pos;
    HRTIM1->sCommonRegs.FLTINR1 |= HRTIM_FLTINR1_FLT1E;
    ta->FLTxR = tb->FLTxR = HRTIM_FLTR_FLT1EN;

    HRTIM1->sCommonRegs.ADC1R = HRTIM_ADC1R_AD1TBC3;
    HRTIM1->sCommonRegs.ADC3R = HRTIM_ADC3R_AD3TBC4;
    outputs(0);
    pwm_set(HD_Q15 / 2, HD_Q15 / 2, HD_Q15 / 2, HD_DT_MAX, HD_DT_MAX);
    HRTIM1->sMasterRegs.MCR |= HRTIM_MCR_TACEN | HRTIM_MCR_TBCEN;       /* one write: they start together */
}

static void adc_on(ADC_TypeDef *a)
{
    a->CR &= ~ADC_CR_DEEPPWD;
    a->CR |= ADC_CR_ADVREGEN;
    delay_cycles(170u * 25u);
    a->CR &= ~ADC_CR_ADCALDIF;
    a->CR |= ADC_CR_ADCAL;
    while (a->CR & ADC_CR_ADCAL) { }
    delay_cycles(100u);
    a->ISR = ADC_ISR_ADRDY;
    a->CR |= ADC_CR_ADEN;
    while (!(a->ISR & ADC_ISR_ADRDY)) { }
}

static void adc_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN | RCC_AHB1ENR_DMAMUX1EN;
    RCC->AHB2ENR |= RCC_AHB2ENR_ADC12EN;
    (void)RCC->AHB2ENR;
    ADC12_COMMON->CCR = (ADC12_COMMON->CCR & ~ADC_CCR_CKMODE) | ADC_CCR_CKMODE_0 | ADC_CCR_CKMODE_1; /* 42.5 MHz */
    adc_on(ADC1);
    adc_on(ADC2);

    /* ADC1: IL (IN1), VL (IN2), VH (IN6), 6.5 ADC cycles sampling: 0.45 us each, 1.3 us in all. */
    ADC1->SQR1 = (2u << ADC_SQR1_L_Pos) | (1u << ADC_SQR1_SQ1_Pos) | (2u << ADC_SQR1_SQ2_Pos)
                 | (6u << ADC_SQR1_SQ3_Pos);
    ADC1->SMPR1 = (1u << ADC_SMPR1_SMP1_Pos) | (1u << ADC_SMPR1_SMP2_Pos) | (1u << ADC_SMPR1_SMP6_Pos);
    ADC1->CFGR = (ADC1->CFGR & ~(ADC_CFGR_EXTSEL | ADC_CFGR_EXTEN | ADC_CFGR_RES | ADC_CFGR_CONT))
                 | (21u << ADC_CFGR_EXTSEL_Pos) | ADC_CFGR_EXTEN_0      /* hrtim_adc_trg1 */
                 | ADC_CFGR_DMAEN | ADC_CFGR_DMACFG;
    /* ADC2: V2 (IN7) alone, read directly; a missed read must not stop the next conversion. */
    ADC2->SQR1 = (7u << ADC_SQR1_SQ1_Pos);
    ADC2->SMPR1 = (1u << ADC_SMPR1_SMP7_Pos);
    ADC2->CFGR = (ADC2->CFGR & ~(ADC_CFGR_EXTSEL | ADC_CFGR_EXTEN | ADC_CFGR_RES | ADC_CFGR_CONT))
                 | (22u << ADC_CFGR_EXTSEL_Pos) | ADC_CFGR_EXTEN_0      /* hrtim_adc_trg3 */
                 | ADC_CFGR_OVRMOD;

    DMAMUX1_Channel0->CCR = 5u;                            /* DMAMUX request 5 = ADC1 */
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)adc_buf;
    DMA1_Channel1->CNDTR = 3u;
    DMA1_Channel1->CCR = DMA_CCR_MINC | DMA_CCR_PSIZE_0 | DMA_CCR_MSIZE_0 | DMA_CCR_CIRC | DMA_CCR_TCIE | DMA_CCR_EN;
    NVIC_SetPriority(DMA1_Channel1_IRQn, 0u);
    NVIC_EnableIRQ(DMA1_Channel1_IRQn);
    ADC2->CR |= ADC_CR_ADSTART;
    ADC1->CR |= ADC_CR_ADSTART;
}

static int32_t request(void)
{
    uint32_t in = GPIOB->IDR;
    return !(in & (1u << 4)) ? HD_STOP : (in & (1u << 5)) ? HD_STEP_UP : HD_STEP_DOWN;
}

/* Connect the gates in the middle of the second A pulse. There the inductor current's ripple passes
 * through its average, so starting from zero current leaves no offset. Starting in a freewheel interval
 * instead would drive the 12 V side straight into the inductor. */
static void start_mid_pulse(void)
{
    uint32_t at = SLOT + ((uint32_t)ctrl.w2_q15 * SLOT >> 15) / 2u;
    if (HRTIM1->sTimerxRegs[0].CNTxR >= at) return;        /* too late in this cycle: try the next */
    while (HRTIM1->sTimerxRegs[0].CNTxR < at) { }
    outputs(1);
    started = 1u;
}

/* Once per cycle, about 2.4 us after its start: control, then load the next cycle's widths. */
void DMA1_Channel1_IRQHandler(void)
{
    DMA1->IFCR = DMA_IFCR_CGIF1;
    for (uint32_t k = 0; k < 200u && !(ADC2->ISR & ADC_ISR_EOC); k++) { }  /* V2 may finish just after VH */
    int32_t v2 = (int32_t)ADC2->DR;
    if (HRTIM1->sCommonRegs.ISR & HRTIM_ISR_FLT1) {         /* the comparator already stopped the bridge */
        ctrl.mode = HD_FAULT;
        ctrl.fault = HD_F_CURRENT;
    }
    if (ctrl.mode == HD_RUN && !started) start_mid_pulse(); /* last cycle's widths are active by now */
    if (hd_tick(&ctrl, adc_buf[2], adc_buf[1], v2, adc_buf[0], request()) == HD_RUN) {
        pwm_set(ctrl.w1_q15, ctrl.w2_q15, ctrl.d_q15, ctrl.dt_rise, ctrl.dt_fall);
    } else {
        outputs(0);                                         /* off, pre-charge or fault */
        started = 0u;
    }
    cycles++;
}

int main(void)
{
    uint32_t seen = 0u;
    clock_init();
    gpio_init();
    hrtim_init();
    adc_init();
    IWDG->KR = 0xCCCCu;                                     /* watchdog: reset if control stops, ~10 ms */
    IWDG->KR = 0x5555u;
    IWDG->PR = 0u;
    IWDG->RLR = 80u;
    IWDG->KR = 0xAAAAu;
    for (;;) {
        __WFI();
        uint32_t n = cycles;
        if (n - seen < 150u) continue;                      /* 1 ms of completed control cycles */
        seen = n;
        IWDG->KR = 0xAAAAu;
        uint32_t ms = n / 150u, on = ctrl.mode == HD_RUN ? 1u : (ms / (ctrl.mode == HD_FAULT ? 60u : 500u)) & 1u;
        GPIOA->BSRR = on ? (1u << 5) : (1u << 21);
    }
}
