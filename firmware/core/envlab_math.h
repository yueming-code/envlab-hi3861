#ifndef ENVLAB_MATH_H
#define ENVLAB_MATH_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* SHT3x CRC-8: poly 0x31, init 0xFF, MSB-first, no final XOR. */
uint8_t envlab_sht3x_crc8(const uint8_t *data, size_t length);

/* Convert raw SHT30/SHT3x 16-bit words to protocol fixed-point units. */
int32_t envlab_sht_temp_cx100(uint16_t raw);
int32_t envlab_sht_hum_rhx100(uint16_t raw);

/* Convert a raw BH1750 H-resolution reading to whole lux (datasheet /1.2). */
int32_t envlab_bh1750_lux(uint16_t raw);

#ifdef __cplusplus
}
#endif

#endif /* ENVLAB_MATH_H */
