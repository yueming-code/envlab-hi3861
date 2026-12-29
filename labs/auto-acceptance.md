# envlab 实训实验包 · 自动验收报告

- 生成时间：2026-12-29 11:51:49 中国标准时间
- 证据目录：`evidence/`
- 总结果：**4/4 个实验通过；23/23 项检查通过**
- 说明：这是对真实抓包的回放核对，不是新的板端测试；通过不代表温度≥30℃、单路故障注入等未做的项目也通过。

| 实验 | 结果 | 检查项 |
|---|---:|---:|
| [实验 1：上电基线与 1Hz 串口协议](#lab1) | PASS | 5/5 |
| [实验 2：低光告警与补光灯](#lab2) | PASS | 6/6 |
| [实验 3：高湿告警、风扇与滞回](#lab3) | PASS | 5/5 |
| [实验 4：传感器故障保护与装回恢复](#lab4) | PASS | 7/7 |

<a id="lab1"></a>

## 实验 1：上电基线与 1Hz 串口协议

**目标**：确认板子 1Hz 出帧、协议字段可用、基线没有告警/故障/误输出。

**证据文件**：`postboard-envlab-baseline-32s.jsonl`

- [x] **有效帧 ≥ 30 且来自真实板端** — 32 帧；真实 32 帧 / 模拟 0 帧
- [x] **协议错误、噪声行、缺帧、乱序均为 0** — parse_errors=0, noise_lines=0, missing_frames=0, out_of_order=0
- [x] **相邻帧 uptime 间隔均为 1000 ms** — 31/31 个相邻帧间隔 = 1000 ms
- [x] **基线无告警、无故障、无执行器输出** — alarm_mask / fault_mask / actuator_mask 全部为 0
- [x] **逐帧输出策略一致** — 逐帧 actuator_mask 与策略一致（32 帧）

**备注**：
- 32 帧为同一次连续抓取，不是拼接数据。

**本实验结论**：PASS

<a id="lab2"></a>

## 实验 2：低光告警与补光灯

**目标**：遮住 Light Sensor，观察光照低于 100 lx 的进入条件与补光灯联动。

**证据文件**：`postboard-action-log.jsonl`

- [x] **动作段来自真实板端且无协议错误** — 真实 289 帧 / 模拟 0 帧；parse_errors=0
- [x] **抓到了遮光后 light<100 lx 且低光告警置位** — seq232 / 光照 4 lx / alarm=4 / actuator=2
- [x] **低光告警帧同时请求补光灯** — actuator=2 在 seq232 / 光照 4 lx / alarm=4 / actuator=2
- [x] **回光后光照≥120 lx、低光告警位清零且补光灯关** — seq237 / 光照 333 lx / alarm=2 / actuator=1
- [x] **动作段没有传感器故障帧** — fault_frames=0
- [x] **逐帧输出策略一致** — 逐帧 actuator_mask 与策略一致（289 帧）

**备注**：
- action-log 含一次 RESET（seq 回绕），因此不对整段要求 out_of_order=0。
- 遮光时湿度也被手指抬高，所以 seq235 后同时出现高湿告警；这不影响低光位的检查。

**本实验结论**：PASS

<a id="lab3"></a>

## 实验 3：高湿告警、风扇与滞回

**目标**：观察湿度≥70% 触发风扇、在 65%–70% 之间保持、低于 65% 才清除。

**证据文件**：`postboard-action-log.jsonl`、`postboard-e53-recovered-raw.txt`、`postboard-e53-recovered-afterwait.txt`

- [x] **相关抓包均为真实帧、无协议错误、无传感器故障** — 真实帧总数 301；parse_errors=0；fault_frames=0
- [x] **抓到了湿度≥70% 且高湿告警置位并开启风扇** — seq235 / 湿度 70.02% / alarm=6 / actuator=3
- [x] **湿度回落到 65%–70% 时仍保持告警并开着风扇** — seq249 / 湿度 69.88% / alarm=2 / actuator=1
- [x] **湿度<65% 的抓包中告警位清零、风扇关闭** — seq103 / 湿度 64.59% / alarm=0 / actuator=0
- [x] **逐帧输出策略一致** — 逐帧 actuator_mask 与策略一致（301 帧）

**备注**：
- 高湿触发/保持来自 action-log；<65% 的清除状态来自装回 E53 后同一轮的 after-wait 抓包。
- 中间未完整录下 65% 临界那一帧；本检查验证的是“触发—保持—清除状态”都实际出现过，不伪造连续性。

**本实验结论**：PASS

<a id="lab4"></a>

## 实验 4：传感器故障保护与装回恢复

**目标**：拔掉 E53，观察 fault_mask、null 读数和输出强制关闭；装回后确认恢复。

**证据文件**：`postboard-no-e53-fault-raw.txt`、`postboard-e53-recovered-raw.txt`、`postboard-e53-recovered-afterwait.txt`

- [x] **移除 E53 后 fault_mask=3（SHT30 + BH1750 两路故障）** — fault_frames=5，fault_mask 集合=[3]
- [x] **故障帧的三路读数均为 null，不沿用旧值** — temp/hum/light 均为 null（5 帧）
- [x] **故障期间 alarm_mask=0、actuator_mask=0（风扇/补光灯强制关）** — 全部故障帧 alarm=0 / actuator=0
- [x] **故障期间串口仍按 1Hz 出帧** — 4/4 个相邻帧间隔 = 1000 ms
- [x] **装回 E53 后 fault_mask 归零** — 12 帧故障位全为 0
- [x] **装回后温湿度、光照读数恢复有效** — 三路读数非 null（12 帧）
- [x] **逐帧输出策略一致** — 逐帧 actuator_mask 与策略一致（17 帧）

**备注**：
- 这是“整块 E53 取下”的测试：两路同时故障。单路故障注入尚未做，实验报告里要写明。
- 装回后的抓包仍有湿度滞回状态（alarm=2）；传感器故障位已经归零，不能把滞回误报成故障。

**本实验结论**：PASS

## 边界

- 这 4 个实验只覆盖已做过的真实现象：1Hz 基线、低光补光、高湿/滞回、整块 E53 拔插故障与恢复。
- 未验证：温度≥30℃ 高温路径、单路 CRC/I2C 故障注入、Wi‑Fi/MQTT、小时级稳定性、SPI/NFC/按键。
- 模拟数据（`sim=true`）可用于练习，但不能作为本报告的板端证据。
