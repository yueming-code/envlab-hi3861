#include "envlab_math.h"

uint8_t envlab_sht3x_crc8(const uint8_t *data, size_t length)
{
    uint8_t crc = 0xFFu;
    size_t i;
    uint8_t bit;

    if (data == NULL) {
        return 0u;
    }
    for (i = 0; i < length; ++i) {
        crc ^= data[i];
        for (bit = 0u; bit < 8u; ++bit) {
            if ((crc & 0x80u) != 0u) {
                crc = (uint8_t)((crc << 1) ^ 0x31u);
            } else {
                crc = (uint8_t)(crc << 1);
            }
        }
    }
    return crc;
}

int32_t envlab_sht_temp_cx100(uint16_t raw)
{
    /*
     * Datasheet: T(C) = -45 + 175 * raw / 65535.
     * Fixed point: T*100 = -4500 + round(17500 * raw / 65535).
     * The unsigned numerator fits in uint32_t on the 32-bit target.
     */
    uint32_t scaled = (17500u * (uint32_t)raw + 32767u) / 65535u;
    return (int32_t)scaled - 4500;
}

int32_t envlab_sht_hum_rhx100(uint16_t raw)
{
    /* Datasheet: RH(%) = 100 * raw / 65535; protocol unit is %RH * 100. */
    uint32_t scaled = (10000u * (uint32_t)raw + 32767u) / 65535u;
    return (int32_t)scaled;
}

int32_t envlab_bh1750_lux(uint16_t raw)
{
    /* High-resolution mode: lux = raw / 1.2; round to nearest whole lux. */
    return (int32_t)(((uint32_t)raw * 5u + 3u) / 6u);
}
