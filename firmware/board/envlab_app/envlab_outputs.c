/*
 * E53_IA1 actuator adapter for envlab.
 *
 * GPIO numbers and function multiplexing follow the BearPi-HM_Nano official
 * E53_IA1 example (Apache-2.0).  The outputs are explicitly driven low before
 * the first sample, then follow the closed-loop policy in envlab_core.
 */

#include "envlab_outputs.h"

#include "envlab_core.h"
#include "iot_errno.h"
#include "iot_gpio.h"
#include "iot_gpio_ex.h"

#define ENVLAB_MOTOR_GPIO 8u
#define ENVLAB_LIGHT_GPIO 14u
#define ENVLAB_MOTOR_GPIO_FUNC 0u
#define ENVLAB_LIGHT_GPIO_FUNC 4u

int envlab_outputs_init(void)
{
    unsigned int ret = IOT_SUCCESS;

    ret |= IoTGpioInit(ENVLAB_MOTOR_GPIO);
    ret |= IoTGpioSetFunc(ENVLAB_MOTOR_GPIO, ENVLAB_MOTOR_GPIO_FUNC);
    ret |= IoTGpioSetDir(ENVLAB_MOTOR_GPIO, IOT_GPIO_DIR_OUT);
    ret |= IoTGpioSetOutputVal(ENVLAB_MOTOR_GPIO, 0);

    ret |= IoTGpioInit(ENVLAB_LIGHT_GPIO);
    ret |= IoTGpioSetFunc(ENVLAB_LIGHT_GPIO, ENVLAB_LIGHT_GPIO_FUNC);
    ret |= IoTGpioSetDir(ENVLAB_LIGHT_GPIO, IOT_GPIO_DIR_OUT);
    ret |= IoTGpioSetOutputVal(ENVLAB_LIGHT_GPIO, 0);

    return (ret == IOT_SUCCESS) ? 0 : -1;
}

int envlab_outputs_apply(uint8_t actuator_mask)
{
    unsigned int ret = IOT_SUCCESS;
    unsigned int fan_on = (actuator_mask & ENVLAB_ACTUATOR_FAN) ? 1u : 0u;
    unsigned int lamp_on = (actuator_mask & ENVLAB_ACTUATOR_LAMP) ? 1u : 0u;

    ret |= IoTGpioSetOutputVal(ENVLAB_MOTOR_GPIO, fan_on);
    ret |= IoTGpioSetOutputVal(ENVLAB_LIGHT_GPIO, lamp_on);
    return (ret == IOT_SUCCESS) ? 0 : -1;
}
