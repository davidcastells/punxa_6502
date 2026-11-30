#include <stdio.h> // For basic printf, if you implement putchar
#include <stdint.h> // For fixed-width integer types

#define UART_BASE  0xE000

#define UART_DR 0   // Receive Data Register / Transmit Data Register
#define UART_SR 1   // Status Register
#define UART_MR 2   // Command Register
#define UART_CR 3   // Control Register

// MOS 6551 ACIA Status Register (SR) bit masks 
#define UART_SR_PERR   (1U << 0) /* Bit 0: Parity Error */
#define UART_SR_FERR   (1U << 1) /* Bit 1: Framing Error */
#define UART_SR_OVRN   (1U << 2) /* Bit 2: Overrun */
#define UART_SR_RDRF   (1U << 3) /* Bit 3: Receiver Data Register Full */
#define UART_SR_TDRE   (1U << 4) /* Bit 4: Transmitter Data Register Empty */
#define UART_SR_DCD    (1U << 5) /* Bit 5: Data Carrier Detect (0 = low/detect, 1 = high/not detected) */
#define UART_SR_DSR    (1U << 6) /* Bit 6: Data Set Ready (0 = low/ready, 1 = high/not ready) */
#define UART_SR_IRQ    (1U << 7) /* Bit 7: Interrupt Request (1 = interrupt occurred) */

// You will likely need to implement putchar if you use printf
// This is a common requirement for embedded systems.
// For a 6502 system, this would write to a UART or display hardware.
int putchar(int c) 
{
    unsigned char* pUart = (unsigned char*) UART_BASE;
    
    while (!(pUart[UART_SR] & UART_SR_TDRE))
    {
        // loop while TDR is not empty
    }
    
    pUart[UART_DR] = c;
    
    return c;
}

void main(void) 
{
    printf("Hello World 6502!\n");
}
