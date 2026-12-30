#include "serial.h"
#include <string.h>

volatile char USART1_RX_BUF[USART1_RX_BUF_SIZE]={0};
volatile uint16_t USART1_RX_LEN=0;

void Serial_Init(uint8_t USART_Name)
{
	if (USART_Name==1)
	{
		RCC_APB2PeriphClockCmd(RCC_APB2Periph_USART1,ENABLE);
		RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA,ENABLE);

		GPIO_InitTypeDef GPIO_InitStructure;
		GPIO_InitStructure.GPIO_Mode=GPIO_Mode_AF_PP;
		GPIO_InitStructure.GPIO_Pin=GPIO_Pin_9;
		GPIO_InitStructure.GPIO_Speed=GPIO_Speed_50MHz;
		GPIO_Init(GPIOA,&GPIO_InitStructure);

		GPIO_InitStructure.GPIO_Mode=GPIO_Mode_IPU;
		GPIO_InitStructure.GPIO_Pin=GPIO_Pin_10;
		GPIO_InitStructure.GPIO_Speed=GPIO_Speed_50MHz;
		GPIO_Init(GPIOA,&GPIO_InitStructure);

		USART_InitTypeDef USART_InitStructure;
		USART_InitStructure.USART_BaudRate=115200;
		USART_InitStructure.USART_HardwareFlowControl=USART_HardwareFlowControl_None;
		USART_InitStructure.USART_Mode=USART_Mode_Tx | USART_Mode_Rx;
		USART_InitStructure.USART_Parity=USART_Parity_No;
		USART_InitStructure.USART_StopBits=USART_StopBits_1;
		USART_InitStructure.USART_WordLength=USART_WordLength_8b;
		USART_Init(USART1,&USART_InitStructure);

		USART_ITConfig(USART1,USART_IT_RXNE,ENABLE);

		NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
		NVIC_InitTypeDef NVIC_InitStructure;
		NVIC_InitStructure.NVIC_IRQChannel=USART1_IRQn;
		NVIC_InitStructure.NVIC_IRQChannelCmd=ENABLE;
		NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority=1;
		NVIC_InitStructure.NVIC_IRQChannelSubPriority=1;
		NVIC_Init(&NVIC_InitStructure);

		USART_Cmd(USART1,ENABLE);
	}
}

void Serial_SendByte(uint8_t USART_Name, uint8_t Byte)
{
	if (USART_Name==1)
	{
		USART_SendData(USART1,Byte);
		while (USART_GetFlagStatus(USART1,USART_FLAG_TXE) == RESET);
	}
}

void Serial_SendString(uint8_t USART_Name, const char *String)
{
	uint16_t i=0;
	if (String==NULL) return;
	while (String[i]!='\0')
	{
		Serial_SendByte(USART_Name,(uint8_t)String[i]);
		i++;
	}
}

void Serial_ResetRxBuffer(void)
{
	__disable_irq();
	memset((void *)USART1_RX_BUF,0,sizeof(USART1_RX_BUF));
	USART1_RX_LEN=0;
	__enable_irq();
}

void USART1_IRQHandler(void)
{
	uint8_t temp;
	if (USART_GetITStatus(USART1, USART_IT_RXNE) != RESET)
	{
		temp = (uint8_t)USART_ReceiveData(USART1);
		/* 缓冲区满时丢弃旧帧，保证始终留出一个字节给字符串结束符 */
		if (USART1_RX_LEN >= USART1_RX_BUF_SIZE-1)
		{
			USART1_RX_LEN=0;
		}
		USART1_RX_BUF[USART1_RX_LEN++] = (char)temp;
		USART1_RX_BUF[USART1_RX_LEN] = '\0';

		USART_ClearITPendingBit(USART1, USART_IT_RXNE);
	}
}
