# Evidence guide

All files here were captured from the physical BearPi-HM Nano + E53_IA1 over
USB-SERIAL CH340 (COM11), 115200 8N1, on 2026-12-29.

- `postboard-envlab-baseline-20s.jsonl` — 21 clean frames, seq 23..43, 1000 ms spacing.
- `postboard-envlab-baseline-32s.jsonl` — 32 clean frames, seq 116..147, 1000 ms spacing.
- `postboard-action-log.jsonl` — baseline → cover light → low/high alarm changes → reset boot → new baseline. Contains JSON frames and a few `[ENVLAB] ctrl`/boot text lines.
- `postboard-no-e53-fault-raw.txt` — E53 removed: `fault_mask=3`, all three readings `null`, `alarm_mask=0`, `actuator_mask=0`.
- `postboard-e53-recovered-raw.txt` — E53 reattached: `fault_mask=0`, readings back; humidity hysteresis still keeps `alarm_mask=2`, `actuator_mask=1`.
- `postboard-e53-recovered-afterwait.txt` — after humidity fell to 64.59% and below: `alarm_mask=0`, `actuator_mask=0`.
- `postboard-official-boot.txt`, `postboard-official-e53-boot.txt` — official E53 example readings, before/after attaching E53.
- `hiburn-envlab-only-console.log` — flash log for the cleaned envlab-only image.
- `postboard-host-live-state.json` — `/api/state` from host dashboard in real-serial mode (184 real frames, 0 simulated; includes recent low-light and high-humidity/fan transitions).
- `preboard/envlab-only-OHOS_Image.bin` — cleaned envlab-only image; SHA-256 in the validation record.

See `../docs/board-validation-2026-12-29.md` for the interpretation, thresholds,
and what was **not** verified.
