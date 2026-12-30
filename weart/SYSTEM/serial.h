#ifndef __SERIAL_H__
#define __SERIAL_H__
#include "stm32f10x.h"

#define USART1_RX_BUF_SIZE 1024

void Serial_Init(uint8_t USART_Name);
void Serial_SendByte(uint8_t USART_Name, uint8_t Byte);
void Serial_SendString(uint8_t USART_Name, const char *String);
/** 安全清空接收缓冲（短暂关中断，避免与 USART1 接收中断竞争） */
void Serial_ResetRxBuffer(void);

extern volatile char USART1_RX_BUF[USART1_RX_BUF_SIZE];
extern volatile uint16_t USART1_RX_LEN;

#endif
