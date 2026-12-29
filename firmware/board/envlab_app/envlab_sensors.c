/*
 * E53_IA1 board sensor adapter for envlab.
 *
 * The pin mapping, I2C addresses and command bytes follow the BearPi-HM_Nano
 * E53_IA1 example (Apache-2.0, Nanjing Xiaoxiongpai Intelligent Technology).
 * Unlike the sample, this version reports a fault per sensor, validates both
 * SHT30 CRC bytes, and converts readings with integer math.
 */

#include "envlab_sensors.h"

#include "cmsis_os2.h"
#include "envlab_core.h"
#include "envlab_math.h"
#include "iot_errno.h"
#include "iot_gpio.h"
#include "iot_gpio_ex.h"
#include "iot_i2c.h"
#include "iot_i2c_ex.h"

#define ENVLAB_I2C_IDX 1u
#define ENVLAB_I2C_BAUD 400000u
#define ENVLAB_I2C_SDA_GPIO 0u
#define ENVLAB_I2C_SCL_GPIO 1u
#define ENVLAB_SDA_I2C_FUNC 6u
#define ENVLAB_SCL_I2C_FUNC 6u

#define BH1750_ADDR 0x23u
#define SHT30_ADDR 0x44u

/* SHT30 periodic measurement, 1 mps, high repeatability; fetch data. */
#define SHT30_CMD_MEASURE_H 0x22u
#define SHT30_CMD_MEASURE_L 0x36u
#define SHT30_CMD_FETCH_H 0xE0u
#define SHT30_CMD_FETCH_L 0x00u

/* BH1750 power-on and continuous H-resolution mode. */
#define BH1750_CMD_POWER_ON 0x01u
#define BH1750_CMD_CONT_H_RES 0x10u
#define SENSOR_CONVERSION_MS 180u

int envlab_sensors_init(void)
{
    unsigned int ret = IOT_SUCCESS;

    ret |= IoTGpioInit(ENVLAB_I2C_SDA_GPIO);
    ret |= IoTGpioSetFunc(ENVLAB_I2C_SDA_GPIO, ENVLAB_SDA_I2C_FUNC);
    ret |= IoTGpioInit(ENVLAB_I2C_SCL_GPIO);
    ret |= IoTGpioSetFunc(ENVLAB_I2C_SCL_GPIO, ENVLAB_SCL_I2C_FUNC);
    ret |= IoTI2cInit(ENVLAB_I2C_IDX, ENVLAB_I2C_BAUD);
    return (ret == IOT_SUCCESS) ? 0 : -1;
}

static void wait_conversion(void)
{
    uint32_t freq = osKernelGetTickFreq();
    uint32_t ticks = (uint32_t)(((uint64_t)SENSOR_CONVERSION_MS * freq + 999u) / 1000u);

    if (ticks == 0u) {
        ticks = 1u;
    }
    (void)osDelay(ticks);
}

static int bh1750_start(void)
{
    uint8_t cmd[1];

    cmd[0] = BH1750_CMD_POWER_ON;
    if (IoTI2cWrite(ENVLAB_I2C_IDX, (uint16_t)(BH1750_ADDR << 1), cmd, 1) != IOT_SUCCESS) {
        return -1;
    }
    cmd[0] = BH1750_CMD_CONT_H_RES;
    if (IoTI2cWrite(ENVLAB_I2C_IDX, (uint16_t)(BH1750_ADDR << 1), cmd, 1) != IOT_SUCCESS) {
        return -1;
    }
    return 0;
}

static int bh1750_read_raw(uint16_t *raw)
{
    uint8_t rx[2] = { 0, 0 };

    if (IoTI2cRead(ENVLAB_I2C_IDX, (uint16_t)((BH1750_ADDR << 1) | 0x01u), rx, 2) != IOT_SUCCESS) {
        return -1;
    }
    *raw = (uint16_t)(((uint16_t)rx[0] << 8) | (uint16_t)rx[1]);
    return 0;
}

static int sht30_start(void)
{
    uint8_t cmd[2];

    cmd[0] = SHT30_CMD_MEASURE_H;
    cmd[1] = SHT30_CMD_MEASURE_L;
    if (IoTI2cWrite(ENVLAB_I2C_IDX, (uint16_t)(SHT30_ADDR << 1), cmd, 2) != IOT_SUCCESS) {
        return -1;
    }
    return 0;
}

static int sht30_read_words(uint16_t *raw_temp, uint16_t *raw_hum)
{
    IotI2cData i2c_data = { 0 };
    uint8_t cmd[2];
    uint8_t rx[6] = { 0, 0, 0, 0, 0, 0 };

    cmd[0] = SHT30_CMD_FETCH_H;
    cmd[1] = SHT30_CMD_FETCH_L;
    i2c_data.sendBuf = cmd;
    i2c_data.sendLen = sizeof(cmd);
    i2c_data.receiveBuf = rx;
    i2c_data.receiveLen = sizeof(rx);
    if (IoTI2cWriteread(ENVLAB_I2C_IDX, (uint16_t)(SHT30_ADDR << 1), &i2c_data) != IOT_SUCCESS) {
        return -1;
    }

    /*
     * SHT3x CRC covers the two data bytes in transmission order: MSB, LSB.
     * The CRC byte follows immediately.  A single bad CRC invalidates the
     * whole SHT30 sample because both values come from the same read.
     */
    if (envlab_sht3x_crc8(&rx[0], 2) != rx[2] || envlab_sht3x_crc8(&rx[3], 2) != rx[5]) {
        return -1;
    }
    *raw_temp = (uint16_t)(((uint16_t)rx[0] << 8) | (uint16_t)rx[1]);
    *raw_hum = (uint16_t)(((uint16_t)rx[3] << 8) | (uint16_t)rx[4]);
    return 0;
}

uint8_t envlab_sensors_read(envlab_sensors_reading_t *out)
{
    uint8_t faults = 0u;
    int sht_started;
    int bh_started;
    uint16_t raw_temp;
    uint16_t raw_hum;
    uint16_t raw_light;

    if (out == NULL) {
        return (uint8_t)ENVLAB_FAULT_ALL;
    }
    out->temp_cx100 = 0;
    out->hum_rhx100 = 0;
    out->light_lux = 0;

    sht_started = (sht30_start() == 0);
    bh_started = (bh1750_start() == 0);
    if (sht_started || bh_started) {
        /*
         * Wait in the sensor task only.  The control/telemetry task is a
         * separate consumer, so this conversion wait cannot delay applying
         * an already queued actuator command.
         */
        wait_conversion();
    }

    if (!sht_started) {
        faults |= ENVLAB_FAULT_SHT30;
    } else if (sht30_read_words(&raw_temp, &raw_hum) != 0) {
        faults |= ENVLAB_FAULT_SHT30;
    } else {
        out->temp_cx100 = envlab_sht_temp_cx100(raw_temp);
        out->hum_rhx100 = envlab_sht_hum_rhx100(raw_hum);
    }

    if (!bh_started) {
        faults |= ENVLAB_FAULT_BH1750;
    } else if (bh1750_read_raw(&raw_light) != 0) {
        faults |= ENVLAB_FAULT_BH1750;
    } else {
        out->light_lux = envlab_bh1750_lux(raw_light);
    }
    return faults;
}
