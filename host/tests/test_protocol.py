from __future__ import annotations

import json
import unittest

from envlab_host.protocol import (
    ALARM_TEMP_HIGH,
    ACTUATOR_FAN,
    ACTUATOR_LAMP,
    ALARM_HUM_HIGH,
    ALARM_LIGHT_LOW,
    FAULT_BH1750,
    FAULT_SHT30,
    NoiseLine,
    ProtocolError,
    expected_actuator_mask,
    parse_frame,
)


def wire(**overrides):
    data = {
        "schema": "envlab.v1",
        "device": "bearpi01",
        "seq": 1,
        "uptime_ms": 0,
        "temp_cx100": 2465,
        "hum_rhx100": 5230,
        "light_lux": 310,
        "fault_mask": 0,
        "alarm_mask": 0,
        "actuator_mask": 0,
    }
    data.update(overrides)
    return data


class ProtocolTests(unittest.TestCase):
    def test_valid_frame_roundtrip(self):
        frame = parse_frame(json.dumps(wire()))
        self.assertEqual(frame.seq, 1)
        self.assertEqual(frame.temperature_c, 24.65)
        self.assertEqual(frame.humidity_rh, 52.3)
        self.assertEqual(frame.light_lux, 310)
        self.assertEqual(frame.actuator_mask, 0)
        self.assertFalse(frame.sim)
        reparsed = parse_frame(frame.to_json())
        self.assertEqual(frame, reparsed)

    def test_log_prefix_and_crlf_tolerated(self):
        line = "[uart] telemetry: " + json.dumps(wire(seq=9)) + "\r\n"
        self.assertEqual(parse_frame(line).seq, 9)

    def test_non_json_line_is_noise_not_a_parse_error(self):
        with self.assertRaises(NoiseLine):
            parse_frame("[ENVLAB] booting...")

    def test_truncated_json_is_protocol_error(self):
        with self.assertRaises(ProtocolError):
            parse_frame('{"schema":"envlab.v1","device":"bearpi01"')

    def test_flags_unknown_bits_and_bad_types(self):
        bad_cases = [
            wire(schema="envlab.v2"),
            wire(device="bad id!"),
            wire(seq=True),
            wire(seq=-1),
            wire(fault_mask=4),
            wire(alarm_mask=8),
            wire(alarm_mask=1, temp_cx100=None, hum_rhx100=None, fault_mask=FAULT_SHT30),
            wire(sim="yes"),
        ]
        for item in bad_cases:
            with self.subTest(item=item):
                with self.assertRaises(ProtocolError):
                    parse_frame(json.dumps(item))

    def test_fault_must_match_null_fields(self):
        frame = parse_frame(
            json.dumps(
                wire(
                    temp_cx100=None,
                    hum_rhx100=None,
                    fault_mask=FAULT_SHT30,
                )
            )
        )
        self.assertIsNone(frame.temperature_c)
        self.assertIsNone(frame.humidity_rh)
        self.assertEqual(frame.light_lux, 310)

        for item in [
            wire(fault_mask=FAULT_SHT30),
            wire(temp_cx100=None, hum_rhx100=None),
            wire(fault_mask=FAULT_SHT30, temp_cx100=None, hum_rhx100=None, alarm_mask=ALARM_TEMP_HIGH),
        ]:
            with self.assertRaises(ProtocolError):
                parse_frame(json.dumps(item))

    def test_range_checks(self):
        for item in [
            wire(temp_cx100=12501),
            wire(temp_cx100=-4001),
            wire(hum_rhx100=10001),
            wire(hum_rhx100=-1),
            wire(light_lux=65536),
            wire(light_lux=-1),
        ]:
            with self.subTest(item=item):
                with self.assertRaises(ProtocolError):
                    parse_frame(json.dumps(item))

    def test_sim_marker_is_explicit_and_roundtrips(self):
        frame = parse_frame(json.dumps(wire(sim=True)))
        self.assertTrue(frame.sim)
        self.assertEqual(json.loads(frame.to_json())["sim"], True)
        self.assertNotIn("sim", json.loads(parse_frame(json.dumps(wire())).to_json()))

    def test_actuator_mask_is_optional_and_checked(self):
        legacy = wire()
        del legacy["actuator_mask"]
        self.assertIsNone(parse_frame(json.dumps(legacy)).actuator_mask)

        frame = parse_frame(json.dumps(wire(alarm_mask=ALARM_TEMP_HIGH, actuator_mask=ACTUATOR_FAN)))
        self.assertEqual(frame.actuator_mask, ACTUATOR_FAN)

        for item in [
            wire(actuator_mask=4),
            wire(actuator_mask=True),
            wire(fault_mask=FAULT_SHT30, temp_cx100=None, hum_rhx100=None, actuator_mask=ACTUATOR_FAN),
            wire(fault_mask=FAULT_BH1750, light_lux=None, actuator_mask=ACTUATOR_LAMP),
        ]:
            with self.subTest(item=item):
                with self.assertRaises(ProtocolError):
                    parse_frame(json.dumps(item))

    def test_expected_actuator_policy(self):
        self.assertEqual(expected_actuator_mask(0, 0), 0)
        self.assertEqual(expected_actuator_mask(ALARM_TEMP_HIGH, 0), ACTUATOR_FAN)
        self.assertEqual(expected_actuator_mask(ALARM_HUM_HIGH, 0), ACTUATOR_FAN)
        self.assertEqual(expected_actuator_mask(ALARM_LIGHT_LOW, 0), ACTUATOR_LAMP)
        self.assertEqual(expected_actuator_mask(7, 0), ACTUATOR_FAN | ACTUATOR_LAMP)
        self.assertEqual(expected_actuator_mask(7, FAULT_SHT30), ACTUATOR_LAMP)
        self.assertEqual(expected_actuator_mask(7, FAULT_BH1750), ACTUATOR_FAN)
        self.assertEqual(expected_actuator_mask(7, FAULT_SHT30 | FAULT_BH1750), 0)


if __name__ == "__main__":
    unittest.main()
