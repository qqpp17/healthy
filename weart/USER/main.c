#include "stm32f10x.h"
#include "../SYSTEM/delay.h"
#include "../SYSTEM/sys.h"
#include "../SYSTEM/timer.h"
#include "../HARDWARE/led.h"
#include "../HARDWARE/oled.h"
#include "../HARDWARE/max30102.h"
#include "../HARDWARE/esp8266.h"

#define MAX_BRIGHTNESS 255
#define MAX30102_TIMEOUT 20000

uint32_t aun_ir_buffer[500];
int32_t n_ir_buffer_length;
uint32_t aun_red_buffer[500];
int32_t n_sp02;
int8_t ch_spo2_valid;
int32_t n_heart_rate;
int8_t ch_hr_valid;

uint32_t un_min, un_max, un_prev_data;
int i;
int32_t n_brightness;
float f_temp;
u8 temp[6];
u8 dis_hr=0, dis_spo2=0;

uint8_t MQTT_Publish_Flag=0;

int main(void)
{
	delay_init(72);
	LED_Init();

	OLED_Init();
	delay_ms(50);
	OLED_Clear();

	MAX30102_Init();

	OLED_ShowChinese(0,0,0,16,1);
	OLED_ShowChinese(16,0,1,16,1);
	OLED_ShowChar(40,0,':',16,1);
	OLED_ShowString(80,0,(u8*)"BPM",16,1);

	OLED_ShowChinese(0,16,2,16,1);
	OLED_ShowChinese(16,16,3,16,1);
	OLED_ShowChar(40,16,':',16,1);
	OLED_ShowChar(80,16,'%',16,1);

	ESP8266_Init();

	if (ESP8266_Init_Success==0)
	{
		delay_ms(3500);
		ESP8266_Init();
	}

	if (ESP8266_Init_Success)
	{
		MQTT_Init();

		if (MQTT_Init_Success==0)
		{
			delay_ms(3500);
			ESP8266_Init();
			MQTT_Init();
		}
	}

	OLED_Clear();
	OLED_ShowChinese(0,0,0,16,1);
	OLED_ShowChinese(16,0,1,16,1);
	OLED_ShowChar(40,0,':',16,1);
	OLED_ShowString(80,0,(u8*)"BPM",16,1);
	OLED_ShowChinese(0,16,2,16,1);
	OLED_ShowChinese(16,16,3,16,1);
	OLED_ShowChar(40,16,':',16,1);
	OLED_ShowChar(80,16,'%',16,1);

	Timer_Init();

	un_min=0x3FFFF;
	un_max=0;

	n_ir_buffer_length=500;
	for(i=0;i<n_ir_buffer_length;i++)
	{
		uint32_t to=0;
		while(MAX30102_INT==1)
		{
			delay_us(10);
			to++;
			if(to>MAX30102_TIMEOUT) break;
		}
		max30102_FIFO_ReadBytes(REG_FIFO_DATA,temp);
		aun_red_buffer[i] =  (long)((long)((long)temp[0]&0x03)<<16) | (long)temp[1]<<8 | (long)temp[2];
		aun_ir_buffer[i] = (long)((long)((long)temp[3] & 0x03)<<16) |(long)temp[4]<<8 | (long)temp[5];

		if(un_min>aun_red_buffer[i])
			un_min=aun_red_buffer[i];
		if(un_max<aun_red_buffer[i])
			un_max=aun_red_buffer[i];
	}
	un_prev_data=aun_red_buffer[i];

	maxim_heart_rate_and_oxygen_saturation(aun_ir_buffer, n_ir_buffer_length, aun_red_buffer, &n_sp02, &ch_spo2_valid, &n_heart_rate, &ch_hr_valid);

	while(1)
	{
		for(i=100;i<500;i++)
		{
			aun_red_buffer[i-100]=aun_red_buffer[i];
			aun_ir_buffer[i-100]=aun_ir_buffer[i];

			if(un_min>aun_red_buffer[i])
				un_min=aun_red_buffer[i];
			if(un_max<aun_red_buffer[i])
				un_max=aun_red_buffer[i];
		}

		for(i=400;i<500;i++)
		{
			un_prev_data=aun_red_buffer[i-1];
			{
				uint32_t to=0;
				while(MAX30102_INT==1)
				{
					delay_us(10);
					to++;
					if(to>MAX30102_TIMEOUT) break;
				}
			}
			max30102_FIFO_ReadBytes(REG_FIFO_DATA,temp);
			aun_red_buffer[i] =  (long)((long)((long)temp[0]&0x03)<<16) | (long)temp[1]<<8 | (long)temp[2];
			aun_ir_buffer[i] = (long)((long)((long)temp[3] & 0x03)<<16) |(long)temp[4]<<8 | (long)temp[5];

			/* 避免首次采样或传感器无变化时 un_max == un_min 导致除零 */
			if (un_max>un_min)
			{
				if(aun_red_buffer[i]>un_prev_data)
				{
					f_temp=aun_red_buffer[i]-un_prev_data;
					f_temp/=(un_max-un_min);
					f_temp*=MAX_BRIGHTNESS;
					n_brightness-=(int)f_temp;
					if(n_brightness<0)
						n_brightness=0;
				}
				else
				{
					f_temp=un_prev_data-aun_red_buffer[i];
					f_temp/=(un_max-un_min);
					f_temp*=MAX_BRIGHTNESS;
					n_brightness+=(int)f_temp;
					if(n_brightness>MAX_BRIGHTNESS)
						n_brightness=MAX_BRIGHTNESS;
				}
			}

			if(ch_hr_valid == 1 && n_heart_rate<120)
			{
				dis_hr = n_heart_rate;
				dis_spo2 = n_sp02;
			}
			else
			{
				dis_hr = 0;
				dis_spo2 = 0;
			}
		}

		maxim_heart_rate_and_oxygen_saturation(aun_ir_buffer, n_ir_buffer_length, aun_red_buffer, &n_sp02, &ch_spo2_valid, &n_heart_rate, &ch_hr_valid);

		if(dis_hr==0)
			OLED_ShowNum(47,0,0,3,16,1);
		else
			OLED_ShowNum(47,0,dis_hr-20,3,16,1);

		OLED_ShowNum(47,16,dis_spo2,2,16,1);

		if (MQTT_Init_Success && MQTT_Publish_Flag==1)
		{
			MQTT_Publish_Flag=0;
			if (dis_hr > 0 && dis_spo2 > 0)
			{
				MQTT_Publish_Data(dis_hr, dis_spo2);
				OLED_Clear();
				OLED_ShowChinese(0,0,0,16,1);
				OLED_ShowChinese(16,0,1,16,1);
				OLED_ShowChar(40,0,':',16,1);
				OLED_ShowString(80,0,(u8*)"BPM",16,1);
				OLED_ShowChinese(0,16,2,16,1);
				OLED_ShowChinese(16,16,3,16,1);
				OLED_ShowChar(40,16,':',16,1);
				OLED_ShowChar(80,16,'%',16,1);
			}
		}

		if (MQTT_Init_Success)
		{
			uint8_t mode=MQTT_Get_Data("\"LED\"","\"on\"","\"off\"");
			if (mode==1)
			{
				LED_On();
			}
			else if (mode==2)
			{
				LED_Off();
			}
		}
	}
}

void TIM2_IRQHandler(void)
{
	static uint16_t time=0;

	if (TIM_GetFlagStatus(TIM2, TIM_FLAG_Update)==SET)
	{
		time++;
		if (time>=5000)
		{
			time=0;
			MQTT_Publish_Flag=1;
		}
		TIM_ClearITPendingBit(TIM2, TIM_FLAG_Update);
	}
}
