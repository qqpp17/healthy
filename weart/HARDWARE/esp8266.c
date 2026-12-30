#include "stm32f10x.h"
#include "../SYSTEM/serial.h"
#include "../SYSTEM/delay.h"
#include "oled.h"
#include "esp8266.h"
#include <stdio.h>
#include <string.h>

uint8_t ESP8266_Init_Success=0;
uint8_t MQTT_Init_Success=0;

#define ESP_CMD_BUF_SIZE 256
/* USART1_RX_BUF 为 ISR 写入的 volatile 缓冲，交给 strstr 前去掉 volatile 限定 */
#define ESP_RX_BUF ((const char *)USART1_RX_BUF)

void ESP8266_Init()
{
	char cmd[ESP_CMD_BUF_SIZE];

	Serial_Init(1);
	OLED_Init();
	delay_ms(500);

	/*1:AT test*/
	for (uint8_t i=0;i<=1;i++)
	{
		Serial_ResetRxBuffer();
		Serial_SendString(1,"AT\r\n");
		OLED_Clear();
		OLED_ShowString(0,0,"AT",16,1);
		OLED_Refresh();
		delay_ms(1000);
	}

	if (ESP_WaitResp("OK",6000))
	{
		OLED_Clear();
		OLED_ShowString(0,0,"OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	/*2:RST*/
	Serial_ResetRxBuffer();
	Serial_SendString(1,"AT+RST\r\n");
	OLED_Clear();
	OLED_ShowString(0,0,"RST",16,1);
	OLED_Refresh();
	delay_ms(1000);

	/*3:STA mode*/
	Serial_ResetRxBuffer();
	Serial_SendString(1,"AT+CWMODE=1\r\n");
	OLED_Clear();
	OLED_ShowString(0,0,"CWMODE",16,1);
	OLED_Refresh();
	delay_ms(300);

	/*4:connect WiFi*/
	Serial_ResetRxBuffer();
	snprintf(cmd,sizeof(cmd),"AT+CWJAP=\"%s\",\"%s\"\r\n",WEART_WIFI_NAME,WEART_WIFI_PASSWORD);
	Serial_SendString(1,cmd);
	OLED_Clear();
	OLED_ShowString(0,0,"WiFi",16,1);
	OLED_Refresh();

	uint8_t conn_flag=0;
	uint8_t ip_flag=0;
	uint32_t start_time=0;

	while (start_time<10000)
	{
		if (strstr(ESP_RX_BUF,"WIFI CONNECTED")!=NULL) conn_flag=1;
		if (strstr(ESP_RX_BUF,"WIFI GOT IP")!=NULL) ip_flag=1;
		if (conn_flag && ip_flag) break;
		delay_ms(10);
		start_time+=10;
	}

	if (conn_flag && ip_flag)
	{
		OLED_Clear();
		OLED_ShowString(0,0,"OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	ESP8266_Init_Success=1;
	delay_ms(2000);
}

void MQTT_Init()
{
	char cmd[ESP_CMD_BUF_SIZE];

	/*1:config user*/
	Serial_ResetRxBuffer();
	snprintf(cmd,sizeof(cmd),
		"AT+MQTTUSERCFG=0,1,\"%s\",\"%s\",\"%s\",0,0,\"\"\r\n",
		WEART_MQTT_CLIENT_ID,WEART_MQTT_USERNAME,WEART_MQTT_PASSWORD);
	Serial_SendString(1,cmd);
	OLED_Clear();
	OLED_ShowString(0,0,"MQTT USER",16,1);
	OLED_Refresh();

	if (ESP_WaitResp("OK",6000))
	{
		OLED_Clear();
		OLED_ShowString(0,0,"OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	/*2:connect OneNET*/
	delay_ms(3000);
	Serial_ResetRxBuffer();
	snprintf(cmd,sizeof(cmd),"AT+MQTTCONN=0,\"%s\",%d,1\r\n",WEART_ONENET_BROKER,WEART_ONENET_PORT);
	Serial_SendString(1,cmd);
	OLED_Clear();
	OLED_ShowString(0,0,"MQTT CONN",16,1);
	OLED_Refresh();

	if (ESP_WaitResp("OK",8000))
	{
		OLED_Clear();
		OLED_ShowString(0,0,"OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	/*3:subscribe reply*/
	delay_ms(1000);
	Serial_ResetRxBuffer();
	snprintf(cmd,sizeof(cmd),"AT+MQTTSUB=0,\"%s\",0\r\n",WEART_TOPIC_POST_REPLY);
	Serial_SendString(1,cmd);
	OLED_Clear();
	OLED_ShowString(0,0,"SUB:reply",16,1);
	OLED_Refresh();

	if (ESP_WaitResp("OK",6000))
	{
		OLED_Clear();
		OLED_ShowString(0,0,"OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	delay_ms(1000);
	Serial_ResetRxBuffer();
	snprintf(cmd,sizeof(cmd),"AT+MQTTSUB=0,\"%s\",0\r\n",WEART_TOPIC_SET);
	Serial_SendString(1,cmd);
	OLED_Clear();
	OLED_ShowString(0,0,"SUB:set",16,1);
	OLED_Refresh();

	if (ESP_WaitResp("OK",6000))
	{
		OLED_Clear();
		OLED_ShowString(0,0,"OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	MQTT_Init_Success=1;
	delay_ms(2000);
}

void MQTT_Publish_Data(uint8_t heartrate,uint8_t bloodoxygen)
{
	char data[128];
	char at_cmd[192];

	snprintf(data,sizeof(data),
		"{\"id\":\"123456\",\"params\":{\"heartrate\":{\"value\":%d},\"bloodoxygen\":{\"value\":%d}}}",
		heartrate,bloodoxygen);

	uint16_t data_len=strlen(data);
	snprintf(at_cmd,sizeof(at_cmd),"AT+MQTTPUBRAW=0,\"%s\",%d,0,0\r\n",WEART_TOPIC_POST,data_len);

	Serial_ResetRxBuffer();
	Serial_SendString(1,at_cmd);
	OLED_Clear();
	OLED_ShowString(0,0,"PUB",16,1);
	OLED_Refresh();

	if (ESP_WaitResp(">",6000))
	{
		OLED_ShowString(0,16,">OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_ShowString(0,16,">ERR",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	Serial_ResetRxBuffer();
	Serial_SendString(1,data);
	OLED_Clear();
	OLED_ShowString(0,0,"send..",16,1);
	OLED_Refresh();

	if (ESP_WaitResp("OK",6000))
	{
		OLED_Clear();
		OLED_ShowString(0,0,"SEND OK",16,1);
		OLED_Refresh();
	}
	else
	{
		OLED_Clear();
		OLED_ShowString(0,0,"FAIL",16,1);
		OLED_Refresh();
		delay_ms(500);
		return;
	}

	Serial_ResetRxBuffer();
}

uint8_t MQTT_Get_Data(const char *name,const char *data1,const char *data2)
{
	if (name==NULL || data1==NULL || data2==NULL) return 0;
	if (strstr(ESP_RX_BUF,name)!=NULL)
	{
		uint8_t data=0;
		if (strstr(ESP_RX_BUF,data1)!=NULL)
		{
			data=1;
		}
		else if (strstr(ESP_RX_BUF,data2)!=NULL)
		{
			data=2;
		}
		if (data!=0)
		{
			Serial_ResetRxBuffer();
		}

		return data;
	}
	return 0;
}

uint8_t ESP_WaitResp(const char *wait_str,uint16_t timeout_ms)
{
	uint32_t start=0;

	if (wait_str==NULL || wait_str[0]=='\0') return 0;

	while (start<timeout_ms)
	{
		if (strstr(ESP_RX_BUF,wait_str)!=NULL)
		{
			return 1;
		}
		delay_ms(1);
		start++;
	}
	return 0;
}
