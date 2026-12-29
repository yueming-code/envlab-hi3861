/*
 * envlab: OpenHarmony southbound peripheral experiment module.
 * Board: BearPi-HM_Nano (Hi3861) + E53_IA1 expansion board.
 *
 * Two tasks:
 *   EnvlabSensorTask  - periodic sampling + protocol state; posts snapshots.
 *   EnvlabOutputTask  - applies fan/light outputs, then prints one JSON frame.
 * The message queue decouples the 180 ms sensor conversion wait from output
 * and control work.  Only the output task prints per-frame telemetry.
 *
 * Verified on a real BearPi-HM_Nano + E53_IA1 on 2026-12-29: see
 * docs/board-validation-2026-12-29.md for captured frames and known limits.
 */

#include <stdio.h>

#include "cmsis_os2.h"
#include "ohos_init.h"

#include "envlab_core.h"
#include "envlab_outputs.h"
#include "envlab_sensors.h"

#define ENVLAB_SENSOR_TASK_STACK_SIZE (1024u * 8u)
#define ENVLAB_OUTPUT_TASK_STACK_SIZE (1024u * 8u)
#define ENVLAB_SENSOR_TASK_PRIO 25u
#define ENVLAB_OUTPUT_TASK_PRIO 26u
#define ENVLAB_SAMPLE_QUEUE_DEPTH 4u
#define ENVLAB_DEVICE_ID "bearpi01"

static osMessageQueueId_t g_sample_queue;

static uint32_t envlab_uptime_ms(void)
{
    uint32_t freq = osKernelGetTickFreq();
    uint64_t ticks = (uint64_t)osKernelGetTickCount();

    if (freq == 0u) {
        return 0u;
    }
    return (uint32_t)((ticks * 1000u) / freq);
}

static void EnvlabSensorTask(void)
{
    envlab_device_t dev;
    envlab_sensors_reading_t reading;
    uint8_t faults;
    uint32_t period;
    uint32_t next_tick;

    envlab_init(&dev, ENVLAB_DEVICE_ID);
    period = osKernelGetTickFreq();
    if (period == 0u) {
        period = 1u;
    }
    next_tick = osKernelGetTickCount() + period;

    for (;;) {
        faults = envlab_sensors_read(&reading);
        envlab_step(&dev, envlab_uptime_ms(), reading.temp_cx100, reading.hum_rhx100,
                    reading.light_lux, faults);

        (void)osMessageQueuePut(g_sample_queue, &dev, 0u, osWaitForever);

        /* Absolute deadline keeps the sample period at ~1 s, not 1 s + read. */
        osDelayUntil(next_tick);
        next_tick += period;
    }
}

static void EnvlabOutputTask(void)
{
    envlab_device_t sample;
    char line[384];
    uint8_t last_mask = 0u;

    for (;;) {
        if (osMessageQueueGet(g_sample_queue, &sample, NULL, osWaitForever) != osOK) {
            continue;
        }

        /* Apply before reporting: a published actuator_mask has been sent to GPIO. */
        if (envlab_outputs_apply(sample.actuator_mask) != 0) {
            printf("[ENVLAB] warning: actuator GPIO write failed, will retry\r\n");
        }

        /*
         * On a control transition, log one trace line for bench measurement.
         * latency is measured from the post-sample uptime stamp to after the
         * GPIO write calls; it is a diagnostic line, not a JSON frame.
         */
        if (sample.actuator_mask != last_mask) {
            uint32_t now_ms = envlab_uptime_ms();
            uint32_t latency_ms = now_ms - sample.uptime_ms;
            printf("[ENVLAB] ctrl mask=%u latency_ms=%lu\r\n",
                   (unsigned)sample.actuator_mask, (unsigned long)latency_ms);
            last_mask = sample.actuator_mask;
        }

        if (envlab_format_json(&sample, line, sizeof(line)) == 0u) {
            printf("[ENVLAB] format failed\r\n");
        } else {
            printf("%s\r\n", line);
        }
    }
}

static int create_task(const char *name, osThreadFunc_t entry, uint32_t stack_size,
                       uint32_t priority)
{
    osThreadAttr_t attr;

    attr.name = name;
    attr.attr_bits = 0U;
    attr.cb_mem = NULL;
    attr.cb_size = 0U;
    attr.stack_mem = NULL;
    attr.stack_size = stack_size;
    attr.priority = priority;
    return (osThreadNew(entry, NULL, &attr) == NULL) ? -1 : 0;
}

static void EnvlabEntry(void)
{
    /* Safe initial state first: both outputs low before any measurement. */
    if (envlab_outputs_init() != 0) {
        printf("[ENVLAB] warning: actuator setup returned an error\r\n");
    }
    if (envlab_sensors_init() != 0) {
        printf("[ENVLAB] warning: sensor bus setup returned an error\r\n");
    }

    g_sample_queue = osMessageQueueNew(ENVLAB_SAMPLE_QUEUE_DEPTH,
                                      (uint32_t)sizeof(envlab_device_t), NULL);
    if (g_sample_queue == NULL) {
        printf("[ENVLAB] failed to create sample queue\r\n");
        return;
    }

    if (create_task("EnvlabOutput", (osThreadFunc_t)EnvlabOutputTask,
                    ENVLAB_OUTPUT_TASK_STACK_SIZE, ENVLAB_OUTPUT_TASK_PRIO) != 0) {
        printf("[ENVLAB] failed to create output task\r\n");
        return;
    }
    if (create_task("EnvlabSensor", (osThreadFunc_t)EnvlabSensorTask,
                    ENVLAB_SENSOR_TASK_STACK_SIZE, ENVLAB_SENSOR_TASK_PRIO) != 0) {
        printf("[ENVLAB] failed to create sensor task\r\n");
        return;
    }

    printf("[ENVLAB] boot: %s, 1 frame/s, sensor->queue->output; actuator policy armed\r\n",
           ENVLAB_SCHEMA);
}

APP_FEATURE_INIT(EnvlabEntry);
