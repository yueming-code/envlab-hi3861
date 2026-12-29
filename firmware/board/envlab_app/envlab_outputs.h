#ifndef ENVLAB_OUTPUTS_H
#define ENVLAB_OUTPUTS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Configure the E53_IA1 fan (GPIO8) and fill light (GPIO14) as outputs and
 * drive both low.  Returns 0 only when every GPIO call succeeds.
 */
int envlab_outputs_init(void);

/*
 * Apply the actuator_mask computed by envlab_control_mask():
 *   0x01 -> fan on, 0x02 -> fill light on.  Both outputs are active high,
 * following the BearPi E53_IA1 example.
 *
 * This function reports whether the GPIO write calls succeeded.  There is
 * no independent output read-back; the caller must not claim a hardware
 * verification from a successful call alone.  On error both GPIOs are
 * retried with the same command on the next frame.
 */
int envlab_outputs_apply(uint8_t actuator_mask);

#ifdef __cplusplus
}
#endif

#endif /* ENVLAB_OUTPUTS_H */
