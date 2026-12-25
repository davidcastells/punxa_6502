#include <stdio.h> // For basic printf, if you implement putchar
#include <stdint.h> // For fixed-width integer types

#define SDRAM_BASE  0x2000
#define UART_BASE  0xE000
#define PIO_BASE   0xE010
#define TEMP_BASE  0xE020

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

#define SS_A 1
#define SS_B 2
#define SS_C 4
#define SS_D 8
#define SS_E 16
#define SS_F 32
#define SS_G 64

char lut[] = 
{
    SS_A | SS_B | SS_C | SS_D | SS_E | SS_F,        // 0
    SS_B | SS_C,                                    // 1
    SS_A | SS_B | SS_D | SS_E | SS_G,               // 2
    SS_A | SS_B | SS_C | SS_D | SS_G,               // 3
    SS_B | SS_C | SS_F | SS_G ,                     // 4
    SS_A | SS_C | SS_D | SS_F | SS_G,               // 5
    SS_A | SS_C | SS_D | SS_E | SS_F | SS_G,        // 6
    SS_A | SS_B | SS_C ,                            // 7
    SS_A | SS_B | SS_C | SS_D | SS_E | SS_F | SS_G, // 8
    SS_A | SS_B | SS_C | SS_D | SS_F | SS_G,        // 9
};

//   a 
// f   b
//   g
// e   c
//   d
void displayNum(signed char i)
{
    unsigned char* pDisplay = (unsigned char*) PIO_BASE;
    
    pDisplay[3] = 0;

    if (i < 0)
    {
        pDisplay[2] = SS_G ;
        i = -i;
    }
    else
    {
        pDisplay[2] = 0;
    }
    
    pDisplay[1] = lut[(char) i / 10] ;
    pDisplay[0] = lut[(char) i % 10] ;
}

int delay(unsigned int v)
{
    unsigned int w = 0;
    unsigned int x = 0;
    unsigned int y = 0;
    unsigned int z = 0;
    unsigned int r = 0;
    for (w = 0; w < v; w++)
    {
        r += 1;
    }
    
    return r;
}

void printTemp()
{
    unsigned char* pTemp = (unsigned char*) TEMP_BASE;
    
    unsigned long int t0 = pTemp[0];
    unsigned long int t1 = pTemp[1];
    unsigned long int t2 = pTemp[2];
    unsigned long int t3 = pTemp[3];
    unsigned long int t;

    /* printf("Temperature 0  = %d\n\r", t0);
    printf("Temperature 1  = %d\n\r", t1);
    printf("Temperature 2  = %d\n\r", t2);
    printf("Temperature 3  = %d\n\r", t3);*/
       
    t = t0 | (t1 << 8) | (t2 << 16) | (t3 << 24);
        
    printf("Temperature   = %lu\n\r", t);
}

void testMem()
{
    volatile unsigned char* pSDRAM = (unsigned char*) SDRAM_BASE;
    int i;
    unsigned char v;
    unsigned char buffer[4];
    
    for (i = 0; i < 0x4; i++)
    {
        v = (unsigned char) (i & 0xFF);
        pSDRAM[i] = v;
        // printf("Write %04X=%02Xn", (unsigned int) &pSDRAM[i], v);
    }
    
    //delay(-1);
    v = 0;
    
    for (i = 0; i < 0x4; i++)
    {
        buffer[i] = pSDRAM[i];
    }
    
    for (i = 0; i < 0x4; i++)
    {
        printf("Rread %04X=%02Xn", (unsigned int) &pSDRAM[i], buffer[i]);
    }
}

void main(void) 
{
    signed char i = 0;
    
    //printf("Hello World 6502!\n");
    
    
    while (1) testMem();
    /*
    {
        displayNum(i);
        i++;
        
        //delay(-1);
        
        if (i > 99)
            i = -99;
            
        printTemp();
    }*/
}
