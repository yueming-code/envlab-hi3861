#include "envlab_core.h"
#include "envlab_math.h"

#include <stdio.h>
#include <string.h>

#define CHECK(condition)                                                           \
    do {                                                                           \
        if (!(condition)) {                                                        \
            fprintf(stderr, "CHECK failed at line %d: %s\n", __LINE__, #condition); \
            return 1;                                                              \
        }                                                                          \
    } while (0)

static int test_normal_json(void)
{
    envlab_device_t dev;
    char buf[512];
    const char *expected =
        "{\"schema\":\"envlab.v1\",\"device\":\"bearpi01\",\"seq\":1,"
        "\"uptime_ms\":0,\"temp_cx100\":2465,\"hum_rhx100\":5230,"
        "\"light_lux\":310,\"fault_mask\":0,\"alarm_mask\":0,\"actuator_mask\":0}";
    size_t n;

    envlab_init(&dev, "bearpi01");
    CHECK(dev.seq == 0);
    CHECK(envlab_step(&dev, 0, 2465, 5230, 310, 0) == &dev);
    n = envlab_format_json(&dev, buf, sizeof(buf));
    CHECK(n == strlen(expected));
    CHECK(strcmp(buf, expected) == 0);
    CHECK(dev.fault_mask == 0);
    CHECK(dev.alarm_mask == 0);
    CHECK(dev.actuator_mask == 0);

    envlab_step(&dev, 1000, 2500, 5300, 320, 0);
    CHECK(dev.seq == 2);
    CHECK(dev.uptime_ms == 1000);
    return 0;
}

static int test_hysteresis(void)
{
    envlab_device_t dev;
    envlab_init(&dev, "t");

    envlab_step(&dev, 1, 2999, 5000, 500, 0);
    CHECK(dev.alarm_mask == 0);
    envlab_step(&dev, 2, 3000, 5000, 500, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_TEMP_HIGH);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    envlab_step(&dev, 3, 2900, 5000, 500, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_TEMP_HIGH);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    envlab_step(&dev, 4, 2849, 5000, 500, 0);
    CHECK(dev.alarm_mask == 0);
    CHECK(dev.actuator_mask == 0);

    envlab_step(&dev, 5, 2500, 6999, 500, 0);
    CHECK(dev.alarm_mask == 0);
    envlab_step(&dev, 6, 2500, 7000, 500, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_HUM_HIGH);
    envlab_step(&dev, 7, 2500, 6600, 500, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_HUM_HIGH);
    envlab_step(&dev, 8, 2500, 6499, 500, 0);
    CHECK(dev.alarm_mask == 0);

    envlab_step(&dev, 9, 2500, 5000, 100, 0);
    CHECK(dev.alarm_mask == 0);
    envlab_step(&dev, 10, 2500, 5000, 99, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_LIGHT_LOW);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_LAMP);
    envlab_step(&dev, 11, 2500, 5000, 119, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_LIGHT_LOW);
    envlab_step(&dev, 12, 2500, 5000, 120, 0);
    CHECK(dev.alarm_mask == 0);
    CHECK(dev.actuator_mask == 0);
    return 0;
}

static int test_fault_null_and_recovery(void)
{
    envlab_device_t dev;
    char buf[512];
    const char *text;

    envlab_init(&dev, "board-01");
    envlab_step(&dev, 10, 3100, 7500, 50, 0);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_ALL);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_ALL);
    envlab_step(&dev, 20, 0, 0, 50, ENVLAB_FAULT_SHT30);
    CHECK(dev.fault_mask == ENVLAB_FAULT_SHT30);
    CHECK(dev.alarm_mask == ENVLAB_ALARM_LIGHT_LOW);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_LAMP);
    CHECK(envlab_format_json(&dev, buf, sizeof(buf)) > 0);
    text = strstr(buf, "\"temp_cx100\":null,\"hum_rhx100\":null,\"light_lux\":50");
    CHECK(text != NULL);
    text = strstr(buf, "\"fault_mask\":1,\"alarm_mask\":4,\"actuator_mask\":2}");
    CHECK(text != NULL);

    envlab_step(&dev, 30, 2400, 5000, 500, 0);
    CHECK(dev.fault_mask == 0);
    CHECK(dev.alarm_mask == 0);
    CHECK(dev.actuator_mask == 0);
    CHECK(envlab_format_json(&dev, buf, sizeof(buf)) > 0);
    CHECK(strstr(buf, "\"temp_cx100\":2400,\"hum_rhx100\":5000,\"light_lux\":500") != NULL);

    envlab_step(&dev, 40, 2400, 5000, 0, ENVLAB_FAULT_BH1750);
    CHECK(dev.fault_mask == ENVLAB_FAULT_BH1750);
    CHECK(dev.actuator_mask == 0);
    CHECK(envlab_format_json(&dev, buf, sizeof(buf)) > 0);
    CHECK(strstr(buf, "\"light_lux\":null,\"fault_mask\":2,") != NULL);
    return 0;
}

static int test_range_validation_becomes_fault(void)
{
    envlab_device_t dev;
    envlab_init(&dev, "range");

    envlab_step(&dev, 1, 3000, 5000, 50, 0);
    CHECK(dev.alarm_mask == (ENVLAB_ALARM_TEMP_HIGH | ENVLAB_ALARM_LIGHT_LOW));
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_ALL);

    envlab_step(&dev, 2, 12501, 5000, 500, 0);
    CHECK(dev.fault_mask == ENVLAB_FAULT_SHT30);
    CHECK(dev.alarm_mask == 0);
    CHECK(dev.actuator_mask == 0);

    envlab_step(&dev, 3, 2400, 5000, 500, 0);
    CHECK(dev.fault_mask == 0);
    envlab_step(&dev, 4, 2400, 10001, 500, 0);
    CHECK(dev.fault_mask == ENVLAB_FAULT_SHT30);
    envlab_step(&dev, 5, 2400, 5000, 65536, 0);
    CHECK(dev.fault_mask == ENVLAB_FAULT_BH1750);
    CHECK(dev.alarm_mask == 0);
    CHECK(dev.actuator_mask == 0);
    return 0;
}

static int test_actuator_policy_fail_safe(void)
{
    envlab_device_t dev;

    envlab_init(&dev, "control");
    envlab_step(&dev, 1, 2400, 5000, 500, 0);
    CHECK(dev.actuator_mask == 0);

    /* A high-temperature or high-humidity alarm asks the fan to run. */
    envlab_step(&dev, 2, 3000, 5000, 500, 0);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    envlab_step(&dev, 3, 2900, 5000, 500, 0); /* still above clear level */
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    envlab_step(&dev, 4, 2400, 7000, 500, 0); /* temp clears, humidity raises */
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    envlab_step(&dev, 5, 2400, 6600, 500, 0); /* still above humidity clear level */
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    envlab_step(&dev, 6, 2400, 6499, 500, 0);
    CHECK(dev.actuator_mask == 0);

    /* Low-light alarm asks for the fill light; combined alarms ask for both. */
    envlab_step(&dev, 7, 2400, 5000, 99, 0);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_LAMP);
    envlab_step(&dev, 8, 3100, 7500, 50, 0);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_ALL);

    /* A failed sensor overrides its related output (fail-safe off). */
    envlab_step(&dev, 9, 0, 0, 50, ENVLAB_FAULT_SHT30);
    CHECK(dev.fault_mask == ENVLAB_FAULT_SHT30);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_LAMP);
    envlab_step(&dev, 10, 3100, 7500, 0, ENVLAB_FAULT_BH1750);
    CHECK(dev.fault_mask == ENVLAB_FAULT_BH1750);
    CHECK(dev.actuator_mask == ENVLAB_ACTUATOR_FAN);
    CHECK(envlab_control_mask(ENVLAB_ALARM_ALL, ENVLAB_FAULT_ALL) == 0);
    CHECK(envlab_control_mask(ENVLAB_ALARM_ALL, 0) == ENVLAB_ACTUATOR_ALL);

    /* Recovery re-evaluates from fresh readings; no stale actuator state. */
    envlab_step(&dev, 11, 2400, 5000, 500, 0);
    CHECK(dev.actuator_mask == 0);
    return 0;
}

static int test_buffer_and_id_edges(void)
{
    envlab_device_t dev;
    char storage[64];
    char fallback[32];

    envlab_init(&dev, NULL);
    CHECK(strcmp(dev.device_id, "envlab01") == 0);
    envlab_init(&dev, "a b/c");
    CHECK(strcmp(dev.device_id, "a_b_c") == 0);
    memset(fallback, 'a', sizeof(fallback) - 1);
    fallback[sizeof(fallback) - 1] = '\0';
    envlab_init(&dev, fallback);
    CHECK(strlen(dev.device_id) == ENVLAB_DEVICE_ID_MAX);

    envlab_init(&dev, "bearpi01");
    envlab_step(&dev, 0, 2465, 5230, 310, 0);
    memset(storage, 'Z', sizeof(storage));
    CHECK(envlab_format_json(&dev, storage, 20) == 0);
    CHECK(storage[0] == '\0');
    CHECK(storage[20] == 'Z');
    CHECK(envlab_format_json(&dev, storage, 0) == 0);
    CHECK(envlab_format_json(NULL, storage, sizeof(storage)) == 0);
    CHECK(envlab_step(NULL, 0, 1, 1, 1, 0) == NULL);
    return 0;
}

static int test_sensor_math(void)
{
    const uint8_t crc_vector[2] = { 0xBE, 0xEF };
    const uint8_t temp_vector[2] = { 0x61, 0x9A };

    /* Worked CRC example from the Sensirion SHT3x datasheet. */
    CHECK(envlab_sht3x_crc8(crc_vector, 2) == 0x92u);
    CHECK(envlab_sht3x_crc8(temp_vector, 2) == 0xC2u);
    CHECK(envlab_sht_temp_cx100(0u) == -4500);
    CHECK(envlab_sht_temp_cx100(65535u) == 13000);
    CHECK(envlab_sht_hum_rhx100(0u) == 0);
    CHECK(envlab_sht_hum_rhx100(65535u) == 10000);
    CHECK(envlab_bh1750_lux(0u) == 0);
    CHECK(envlab_bh1750_lux(54612u) == 45510);
    CHECK(envlab_bh1750_lux(65535u) == 54613);
    return 0;
}

static int run(const char *name, int (*test)(void))
{
    int result = test();
    if (result == 0) {
        printf("PASS %s\n", name);
    }
    return result;
}

int main(void)
{
    int failed = 0;
    failed += run("normal_json", test_normal_json);
    failed += run("hysteresis", test_hysteresis);
    failed += run("fault_null_and_recovery", test_fault_null_and_recovery);
    failed += run("range_validation_becomes_fault", test_range_validation_becomes_fault);
    failed += run("actuator_policy_fail_safe", test_actuator_policy_fail_safe);
    failed += run("buffer_and_id_edges", test_buffer_and_id_edges);
    failed += run("sensor_math", test_sensor_math);
    if (failed != 0) {
        fprintf(stderr, "%d test group(s) failed\n", failed);
        return 1;
    }
    printf("All C core tests passed.\n");
    return 0;
}
