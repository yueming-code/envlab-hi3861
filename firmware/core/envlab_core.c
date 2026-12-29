#include "envlab_core.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static int is_id_char(char c)
{
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
           (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
}

void envlab_init(envlab_device_t *dev, const char *device_id)
{
    size_t i;
    const char *fallback = "envlab01";

    if (dev == NULL) {
        return;
    }
    memset(dev, 0, sizeof(*dev));
    if (device_id == NULL || device_id[0] == '\0') {
        device_id = fallback;
    }
    for (i = 0; i < ENVLAB_DEVICE_ID_MAX && device_id[i] != '\0'; ++i) {
        dev->device_id[i] = is_id_char(device_id[i]) ? device_id[i] : '_';
    }
    dev->device_id[i] = '\0';
    if (i == 0) {
        for (i = 0; fallback[i] != '\0' && i < ENVLAB_DEVICE_ID_MAX; ++i) {
            dev->device_id[i] = fallback[i];
        }
        dev->device_id[i] = '\0';
    }
}

static uint8_t next_alarm(uint8_t active, int32_t value, int32_t enter_level,
                          int32_t clear_level)
{
    if (active) {
        return (uint8_t)(value < clear_level ? 0u : 1u);
    }
    return (uint8_t)(value >= enter_level ? 1u : 0u);
}

static uint8_t next_low_alarm(uint8_t active, int32_t value, int32_t enter_level,
                              int32_t clear_level)
{
    if (active) {
        return (uint8_t)(value >= clear_level ? 0u : 1u);
    }
    return (uint8_t)(value < enter_level ? 1u : 0u);
}

uint8_t envlab_control_mask(uint8_t alarm_mask, uint8_t fault_mask)
{
    uint8_t outputs = 0u;

    if ((fault_mask & ENVLAB_FAULT_SHT30) == 0u &&
        (alarm_mask & (ENVLAB_ALARM_TEMP_HIGH | ENVLAB_ALARM_HUM_HIGH)) != 0u) {
        outputs |= ENVLAB_ACTUATOR_FAN;
    }
    if ((fault_mask & ENVLAB_FAULT_BH1750) == 0u &&
        (alarm_mask & ENVLAB_ALARM_LIGHT_LOW) != 0u) {
        outputs |= ENVLAB_ACTUATOR_LAMP;
    }
    return (uint8_t)(outputs & ENVLAB_ACTUATOR_ALL);
}

const envlab_device_t *envlab_step(envlab_device_t *dev, uint32_t now_ms,
                                   int32_t temp_cx100, int32_t hum_rhx100,
                                   int32_t light_lux, uint8_t fault_mask)
{
    uint8_t alarms;
    uint8_t faults;

    if (dev == NULL) {
        return NULL;
    }

    faults = (uint8_t)(fault_mask & ENVLAB_FAULT_ALL);
    if (temp_cx100 < ENVLAB_TEMP_MIN_CX100 || temp_cx100 > ENVLAB_TEMP_MAX_CX100 ||
        hum_rhx100 < ENVLAB_HUM_MIN_RHX100 || hum_rhx100 > ENVLAB_HUM_MAX_RHX100) {
        faults |= ENVLAB_FAULT_SHT30;
    }
    if (light_lux < ENVLAB_LIGHT_MIN_LUX || light_lux > ENVLAB_LIGHT_MAX_LUX) {
        faults |= ENVLAB_FAULT_BH1750;
    }

    dev->uptime_ms = now_ms;
    dev->fault_mask = faults;
    alarms = dev->alarm_mask;

    if (faults & ENVLAB_FAULT_SHT30) {
        dev->temp_cx100 = 0;
        dev->hum_rhx100 = 0;
        alarms &= (uint8_t)(ENVLAB_ALARM_ALL ^
                            (ENVLAB_ALARM_TEMP_HIGH | ENVLAB_ALARM_HUM_HIGH));
    } else {
        dev->temp_cx100 = temp_cx100;
        dev->hum_rhx100 = hum_rhx100;
        if (next_alarm((uint8_t)(alarms & ENVLAB_ALARM_TEMP_HIGH), temp_cx100,
                       ENVLAB_TEMP_ENTER_CX100, ENVLAB_TEMP_CLEAR_CX100)) {
            alarms |= ENVLAB_ALARM_TEMP_HIGH;
        } else {
            alarms &= (uint8_t)(ENVLAB_ALARM_ALL ^ ENVLAB_ALARM_TEMP_HIGH);
        }
        if (next_alarm((uint8_t)(alarms & ENVLAB_ALARM_HUM_HIGH), hum_rhx100,
                       ENVLAB_HUM_ENTER_RHX100, ENVLAB_HUM_CLEAR_RHX100)) {
            alarms |= ENVLAB_ALARM_HUM_HIGH;
        } else {
            alarms &= (uint8_t)(ENVLAB_ALARM_ALL ^ ENVLAB_ALARM_HUM_HIGH);
        }
    }

    if (faults & ENVLAB_FAULT_BH1750) {
        dev->light_lux = 0;
        alarms &= (uint8_t)(ENVLAB_ALARM_ALL ^ ENVLAB_ALARM_LIGHT_LOW);
    } else {
        dev->light_lux = light_lux;
        if (next_low_alarm((uint8_t)(alarms & ENVLAB_ALARM_LIGHT_LOW), light_lux,
                           ENVLAB_LIGHT_ENTER_LUX, ENVLAB_LIGHT_CLEAR_LUX)) {
            alarms |= ENVLAB_ALARM_LIGHT_LOW;
        } else {
            alarms &= (uint8_t)(ENVLAB_ALARM_ALL ^ ENVLAB_ALARM_LIGHT_LOW);
        }
    }

    dev->alarm_mask = (uint8_t)(alarms & ENVLAB_ALARM_ALL);
    dev->actuator_mask = envlab_control_mask(dev->alarm_mask, dev->fault_mask);
    dev->seq++;
    if (dev->seq == 0u) {
        dev->seq = 1u;
    }
    return dev;
}

static int append(char *buf, size_t capacity, size_t *used, const char *fmt, ...)
{
    va_list args;
    int written;

    if (*used >= capacity) {
        return 0;
    }
    va_start(args, fmt);
    written = vsnprintf(buf + *used, capacity - *used, fmt, args);
    va_end(args);
    if (written < 0 || (size_t)written >= capacity - *used) {
        return 0;
    }
    *used += (size_t)written;
    return 1;
}

size_t envlab_format_json(const envlab_device_t *dev, char *buf, size_t capacity)
{
    size_t used = 0;

    if (dev == NULL || buf == NULL || capacity == 0u) {
        return 0;
    }
    buf[0] = '\0';

    if (!append(buf, capacity, &used,
                "{\"schema\":\"%s\",\"device\":\"%s\",\"seq\":%lu,\"uptime_ms\":%lu,",
                ENVLAB_SCHEMA, dev->device_id, (unsigned long)dev->seq,
                (unsigned long)dev->uptime_ms)) {
        goto fail;
    }

    if (dev->fault_mask & ENVLAB_FAULT_SHT30) {
        if (!append(buf, capacity, &used,
                    "\"temp_cx100\":null,\"hum_rhx100\":null,")) {
            goto fail;
        }
    } else if (!append(buf, capacity, &used, "\"temp_cx100\":%ld,\"hum_rhx100\":%ld,",
                       (long)dev->temp_cx100, (long)dev->hum_rhx100)) {
        goto fail;
    }

    if (dev->fault_mask & ENVLAB_FAULT_BH1750) {
        if (!append(buf, capacity, &used, "\"light_lux\":null,")) {
            goto fail;
        }
    } else if (!append(buf, capacity, &used, "\"light_lux\":%ld,",
                       (long)dev->light_lux)) {
        goto fail;
    }

    if (!append(buf, capacity, &used,
                "\"fault_mask\":%u,\"alarm_mask\":%u,\"actuator_mask\":%u}",
                (unsigned)dev->fault_mask, (unsigned)dev->alarm_mask,
                (unsigned)dev->actuator_mask)) {
        goto fail;
    }
    return used;

fail:
    buf[0] = '\0';
    return 0;
}
