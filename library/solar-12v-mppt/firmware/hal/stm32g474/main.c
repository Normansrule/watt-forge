/*
 * solar-12v-mppt on the NUCLEO-G474RE: clock, HRTIM half-bridge PWM, ADC with DMA, control loop.
 *
 * Register-level CMSIS (no vendor HAL), so every peripheral setting is visible in this file.
 * The ADC is triggered by the HRTIM in the middle of each on-time and samples the five channels
 * once per PWM period; the DMA interrupt sums TICK_PERIODS periods and hands the averages to the
 * control tick (s12_tick, the same code as the Python model) at 100 Hz in the main loop.
 *
 * REFERENCE ONLY, unbuilt: compile-checked, never run on hardware. Missing before any real
 * power-up: a hardware over-current trip (comparator into an HRTIM fault input), a watchdog,
 * reverse-polarity and panel-reverse-current protection, and a bench bring-up at low voltage.
 */
#include <stdint.h>
#include "stm32g4xx.h"
#include "board.h"
#include "s12.h"

static volatile uint16_t adc_buf[N_ADC];
static volatile uint32_t acc[N_ADC], acc_n;
static volatile uint32_t avg[N_ADC];
static volatile uint32_t tick_ready;

static void delay_cycles(uint32_t n)
{
    while (n--) __NOP();
}

/* 170 MHz from HSI16 through the PLL (16 / 4 * 85 / 2), main regulator in boost mode. */
static void clock_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
    (void)RCC->APB1ENR1;
    PWR->CR5 &= ~PWR_CR5_R1MODE;                           /* range 1 boost: up to 170 MHz */
    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY) | FLASH_ACR_LATENCY_4WS
                 | FLASH_ACR_PRFTEN | FLASH_ACR_ICEN | FLASH_ACR_DCEN;
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_4WS) { }
    RCC->PLLCFGR = RCC_PLLCFGR_PLLSRC_HSI | (3u << RCC_PLLCFGR_PLLM_Pos)
                   | (85u << RCC_PLLCFGR_PLLN_Pos) | RCC_PLLCFGR_PLLREN;   /* PLLR = /2 */
    RCC->CR |= RCC_CR_PLLON;
    while (!(RCC->CR & RCC_CR_PLLRDY)) { }
    RCC->CFGR = (RCC->CFGR & ~(RCC_CFGR_HPRE | RCC_CFGR_SW)) | RCC_CFGR_HPRE_DIV2 | RCC_CFGR_SW_PLL;
    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) { }
    delay_cycles(200u);                                    /* >= 1 us at 85 MHz before full speed */
    RCC->CFGR &= ~RCC_CFGR_HPRE;
    SystemCoreClock = SYSCLK_HZ;
}

static void gpio_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOCEN;
    (void)RCC->AHB2ENR;
    /* PA8, PA9: alternate function 13 (HRTIM1 CHA1/CHA2), very high speed. Analog pins keep reset mode. */
    GPIOA->MODER = (GPIOA->MODER & ~(3u << 16 | 3u << 18 | 3u << 10)) | (2u << 16) | (2u << 18) | (1u << 10);
    GPIOA->OSPEEDR |= (3u << 16) | (3u << 18);
    GPIOA->AFR[1] = (GPIOA->AFR[1] & ~0xFFu) | (13u << 0) | (13u << 4);
}

static void hrtim_init(void)
{
    RCC->APB2ENR |= RCC_APB2ENR_HRTIM1EN;
    (void)RCC->APB2ENR;
    HRTIM1->sCommonRegs.DLLCR = HRTIM_DLLCR_CALRTE_0 | HRTIM_DLLCR_CALEN | HRTIM_DLLCR_CAL;
    while (!(HRTIM1->sCommonRegs.ISR & HRTIM_ISR_DLLRDY)) { }

    HRTIM_Timerx_TypeDef *ta = &HRTIM1->sTimerxRegs[0];
    ta->PERxR = HRTIM_PER;
    ta->REPxR = 0u;
    ta->CMP1xR = HRTIM_CMP_MIN;                          /* outputs stay disabled until RUN */
    ta->CMP3xR = HRTIM_CMP_MIN;
    ta->TIMxCR = HRTIM_TIMCR_CONT | HRTIM_TIMCR_PREEN | HRTIM_TIMCR_TREPU;   /* CKPSC = 0 */
    ta->SETx1R = HRTIM_SET1R_PER;                        /* high side on at period start ... */
    ta->RSTx1R = HRTIM_RST1R_CMP1;                       /* ... off at compare 1 (= duty) */
    ta->DTxR = (3u << HRTIM_DTR_DTPRSC_Pos) | (DEADTIME_COUNTS << HRTIM_DTR_DTR_Pos)
               | (DEADTIME_COUNTS << HRTIM_DTR_DTF_Pos);
    ta->OUTxR = HRTIM_OUTR_DTEN;                         /* CHA2 = complement of CHA1 with dead time */
    HRTIM1->sCommonRegs.ADC1R = HRTIM_ADC1R_AD1TAC3;     /* ADC trigger 1 at compare 3 (mid on-time) */
    HRTIM1->sMasterRegs.MCR |= HRTIM_MCR_TACEN;
}

static void pwm_set(int32_t duty_q15)
{
    uint32_t cmp = (uint32_t)duty_q15 * HRTIM_PER >> 15;
    if (cmp < HRTIM_CMP_MIN) cmp = HRTIM_CMP_MIN;
    if (cmp > HRTIM_PER - HRTIM_CMP_MIN) cmp = HRTIM_PER - HRTIM_CMP_MIN;
    uint32_t mid = cmp / 2u < HRTIM_CMP_MIN ? HRTIM_CMP_MIN : cmp / 2u;
    HRTIM1->sTimerxRegs[0].CMP1xR = cmp;                 /* preloaded: takes effect next period */
    HRTIM1->sTimerxRegs[0].CMP3xR = mid;
}

static void outputs(int on)
{
    if (on)
        HRTIM1->sCommonRegs.OENR = HRTIM_OENR_TA1OEN | HRTIM_OENR_TA2OEN;
    else
        HRTIM1->sCommonRegs.ODISR = HRTIM_ODISR_TA1ODIS | HRTIM_ODISR_TA2ODIS;
}

static void adc_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN | RCC_AHB1ENR_DMAMUX1EN;
    RCC->AHB2ENR |= RCC_AHB2ENR_ADC12EN;
    (void)RCC->AHB2ENR;
    ADC12_COMMON->CCR = (ADC12_COMMON->CCR & ~ADC_CCR_CKMODE) | ADC_CCR_CKMODE_0 | ADC_CCR_CKMODE_1; /* HCLK/4 = 42.5 MHz */

    ADC1->CR &= ~ADC_CR_DEEPPWD;
    ADC1->CR |= ADC_CR_ADVREGEN;
    delay_cycles(170u * 25u);                            /* regulator start-up, >= 20 us */
    ADC1->CR &= ~ADC_CR_ADCALDIF;
    ADC1->CR |= ADC_CR_ADCAL;
    while (ADC1->CR & ADC_CR_ADCAL) { }
    delay_cycles(100u);
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) { }

    /* 5 conversions: IN1, IN2, IN6, IN7, IN8; 24.5 ADC cycles sampling each (~0.9 us per channel). */
    ADC1->SQR1 = (4u << ADC_SQR1_L_Pos) | (1u << ADC_SQR1_SQ1_Pos) | (2u << ADC_SQR1_SQ2_Pos)
                 | (6u << ADC_SQR1_SQ3_Pos) | (7u << ADC_SQR1_SQ4_Pos);
    ADC1->SQR2 = (8u << ADC_SQR2_SQ5_Pos);
    ADC1->SMPR1 = (3u << ADC_SMPR1_SMP1_Pos) | (3u << ADC_SMPR1_SMP2_Pos) | (3u << ADC_SMPR1_SMP6_Pos)
                  | (3u << ADC_SMPR1_SMP7_Pos) | (3u << ADC_SMPR1_SMP8_Pos);
    ADC1->CFGR = (ADC1->CFGR & ~(ADC_CFGR_EXTSEL | ADC_CFGR_EXTEN | ADC_CFGR_RES | ADC_CFGR_CONT))
                 | (21u << ADC_CFGR_EXTSEL_Pos)          /* hrtim_adc_trg1 */
                 | ADC_CFGR_EXTEN_0                      /* rising edge */
                 | ADC_CFGR_DMAEN | ADC_CFGR_DMACFG;     /* circular DMA */

    DMAMUX1_Channel0->CCR = 5u;                          /* DMAMUX request 5 = ADC1 */
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)adc_buf;
    DMA1_Channel1->CNDTR = N_ADC;
    DMA1_Channel1->CCR = DMA_CCR_MINC | DMA_CCR_PSIZE_0 | DMA_CCR_MSIZE_0 | DMA_CCR_CIRC
                         | DMA_CCR_TCIE | DMA_CCR_EN;
    NVIC_SetPriority(DMA1_Channel1_IRQn, 1u);
    NVIC_EnableIRQ(DMA1_Channel1_IRQn);
    ADC1->CR |= ADC_CR_ADSTART;                          /* now waits for HRTIM triggers */
}

/* Once per PWM period: sum the five channels; every TICK_PERIODS hand the averages to main. */
void DMA1_Channel1_IRQHandler(void)
{
    DMA1->IFCR = DMA_IFCR_CGIF1;
    for (uint32_t k = 0; k < N_ADC; k++) acc[k] += adc_buf[k];
    if (++acc_n >= TICK_PERIODS) {
        for (uint32_t k = 0; k < N_ADC; k++) { avg[k] = acc[k] / acc_n; acc[k] = 0u; }
        acc_n = 0u;
        tick_ready = 1u;
    }
}

int main(void)
{
    static s12_ctrl_t ctrl;
    static const s12_ctrl_cfg_t cfg = { S12_PO_CFG_DEFAULT, &S12_LEAD_ACID_AGM, 1500, 500 };
    uint32_t blink = 0u;

    clock_init();
    gpio_init();
    s12_ctrl_init(&ctrl);
    hrtim_init();
    outputs(0);
    adc_init();

    for (;;) {
        if (!tick_ready) { __WFI(); continue; }
        __disable_irq();
        uint32_t v = avg[0], i = avg[1], vb = avg[2], ib = avg[3], t = avg[4];
        tick_ready = 0u;
        __enable_irq();

        int32_t mode = s12_tick(&ctrl, v, i, vb, ib, s12_ntc_dc(t), &cfg);
        if (mode == S12_RUN) {
            pwm_set(ctrl.po.duty_q15);
            outputs(1);
        } else {
            outputs(0);                                  /* OFF, SLEEP, or S12_PO_TODO */
        }
        /* LD2: solid = running, slow blink = asleep, fast blink = off or step not written */
        blink++;
        uint32_t led = mode == S12_RUN ? 1u : mode == S12_SLEEP ? (blink / 50u) & 1u : (blink / 10u) & 1u;
        GPIOA->BSRR = led ? (1u << 5) : (1u << 21);
    }
}
