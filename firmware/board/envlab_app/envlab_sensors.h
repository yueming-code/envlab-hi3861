#ifndef ENVLAB_SENSORS_H
#define ENVLAB_SENSORS_H

#include <stdint.h>

typedef struct {
    int32_t temp_cx100;  /* Celsius * 100; valid only when SHT30 fault bit is clear */
    int32_t hum_rhx100;  /* %RH * 100; valid only when SHT30 fault bit is clear */
    int32_t light_lux;   /* whole lux; valid only when BH1750 fault bit is clear */
} envlab_sensors_reading_t;

/*
 * Configure E53_IA1 pins and I2C1 once.  Returns 0 when every setup call
 * reported success, otherwise -1 (the read function still attempts both
 * sensors and reports per-sensor fault bits).
 */
int envlab_sensors_init(void);

/*
 * Try one reading of both onboard E53_IA1 sensors.  Returns envlab fault bits
 * (ENVLAB_FAULT_SHT30 / ENVLAB_FAULT_BH1750).  A sensor that failed I2C or
 * checksum validation is marked faulty; the other sensor is still reported.
 * This function uses the official BearPi APIs, not raw register pokes.
 */
uint8_t envlab_sensors_read(envlab_sensors_reading_t *out);

#endif /* ENVLAB_SENSORS_H */
