#ifndef ENVLAB_CORE_H
#define ENVLAB_CORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* envlab.v1 wire protocol identifiers. */
#define ENVLAB_SCHEMA "envlab.v1"
#define ENVLAB_DEVICE_ID_MAX 31u

/* fault_mask bits: a set bit means that sensor's current readings are invalid. */
#define ENVLAB_FAULT_SHT30 0x01u
#define ENVLAB_FAULT_BH1750 0x02u
#define ENVLAB_FAULT_ALL (ENVLAB_FAULT_SHT30 | ENVLAB_FAULT_BH1750)

/* alarm_mask bits: threshold states with hysteresis. */
#define ENVLAB_ALARM_TEMP_HIGH 0x01u
#define ENVLAB_ALARM_HUM_HIGH 0x02u
#define ENVLAB_ALARM_LIGHT_LOW 0x04u
#define ENVLAB_ALARM_ALL \
    (ENVLAB_ALARM_TEMP_HIGH | ENVLAB_ALARM_HUM_HIGH | ENVLAB_ALARM_LIGHT_LOW)

/*
 * actuator_mask bits: commands to the E53_IA1 outputs (active high).
 *   0x01: fan, requested by temperature-high or humidity-high alarm
 *   0x02: fill light, requested by light-low alarm
 * The mask is the output of the hysteresis alarms.  A faulted sensor forces
 * its related outputs off; this is a deliberate fail-safe policy.
 */
#define ENVLAB_ACTUATOR_FAN 0x01u
#define ENVLAB_ACTUATOR_LAMP 0x02u
#define ENVLAB_ACTUATOR_ALL (ENVLAB_ACTUATOR_FAN | ENVLAB_ACTUATOR_LAMP)

/* Fixed-point limits. Temperature/humidity use hundredths; light uses lux. */
#define ENVLAB_TEMP_ENTER_CX100 3000   /* >= 30.00 C raises high-temperature alarm */
#define ENVLAB_TEMP_CLEAR_CX100 2850   /* < 28.50 C clears it */
#define ENVLAB_HUM_ENTER_RHX100 7000   /* >= 70.00 %RH raises high-humidity alarm */
#define ENVLAB_HUM_CLEAR_RHX100 6500   /* < 65.00 %RH clears it */
#define ENVLAB_LIGHT_ENTER_LUX 100     /* < 100 lux raises low-light alarm */
#define ENVLAB_LIGHT_CLEAR_LUX 120     /* >= 120 lux clears it */

#define ENVLAB_TEMP_MIN_CX100 -4000
#define ENVLAB_TEMP_MAX_CX100 12500
#define ENVLAB_HUM_MIN_RHX100 0
#define ENVLAB_HUM_MAX_RHX100 10000
#define ENVLAB_LIGHT_MIN_LUX 0
#define ENVLAB_LIGHT_MAX_LUX 65535

typedef struct {
    char device_id[ENVLAB_DEVICE_ID_MAX + 1u];
    uint32_t seq;
    uint32_t uptime_ms;
    int32_t temp_cx100;
    int32_t hum_rhx100;
    int32_t light_lux;
    uint8_t fault_mask;
    uint8_t alarm_mask;
    uint8_t actuator_mask; /* last computed command; board code applies it to GPIO */
} envlab_device_t;

/*
 * Initialise a device state.  device_id is restricted to 1..31 characters
 * from [A-Za-z0-9._-]; other characters become '_'.  NULL/empty becomes
 * "envlab01".  The caller owns the storage (no dynamic memory is used).
 */
void envlab_init(envlab_device_t *dev, const char *device_id);

/*
 * Record one sampling attempt at uptime now_ms.
 *
 * fault_mask asks the core to treat a sensor as failed (the application could
 * not communicate with it).  Out-of-range values are also promoted into a
 * sensor fault.  Readings for a faulted sensor are stored as zero and must be
 * formatted as JSON null; alarm bits belonging to it are cleared.  On return,
 * dev->seq has advanced by one and dev->alarm_mask holds the hysteresis state.
 */
const envlab_device_t *envlab_step(envlab_device_t *dev, uint32_t now_ms,
                                   int32_t temp_cx100, int32_t hum_rhx100,
                                   int32_t light_lux, uint8_t fault_mask);

/*
 * Closed-loop output policy.  Hysteresis is handled by alarm_mask first.
 *   fan  <- temperature-high OR humidity-high (requires trustworthy SHT30)
 *   lamp <- light-low (requires trustworthy BH1750)
 * A fault bit overrides the corresponding output command (fail-safe off).
 */
uint8_t envlab_control_mask(uint8_t alarm_mask, uint8_t fault_mask);

/*
 * Format the current state as one envlab.v1 JSON line (without newline).
 * Returns the number of characters written, or 0 when the buffer is too small
 * (in which case buf[0] is set to '\0').  No floating point is used.
 */
size_t envlab_format_json(const envlab_device_t *dev, char *buf, size_t capacity);

#ifdef __cplusplus
}
#endif

#endif /* ENVLAB_CORE_H */
