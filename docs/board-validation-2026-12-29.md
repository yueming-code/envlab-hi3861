# envlab 上板验证记录（2026-12-29）

硬件：BearPi-HM Nano（Hi3861）+ E53_IA1（SHT30 温湿度 + BH1750 光照）
主机：Windows，USB-SERIAL CH340 **COM11**，115200 8N1

> 本记录来自真实板端串口抓取，不是模拟数据。原始抓包在 `evidence/postboard-*.txt/jsonl`。

## 1. 烧录链路

- 最初 Windows 未识别到 COM：换过一根**能传数据的 Type-C 线**后才枚举出 `USB-SERIAL CH340 (COM11)`。供电灯亮不代表数据线可用。
- 通过社区 `hi3861-hiburn` 的协议脚本先烧官方 E53_IA1 固件，串口读到 HiBurn 的 `Execution Successful`。
- 官方固件在接上 E53 后输出真实读数，例如：
  - `Lux Value is 277.50` / `274.17` / `275.00`
  - `Humidity is 64.23` / `64.04` / `63.85`
  - `Temperature is 18.54` / `18.50` / `18.47`
- 之后用官方 `HiBurn.exe` 命令行（`-com:11 -bin:... -signalbaud:115200`，配合 `AT+RST=20`）烧 `envlab` 闭环版，HiBurn 返回成功。
- **一次排障记录：** 第一次烧的 `envlab` 镜像里同时出现官方例程的 `E53_IA1_example` 输出。排查发现 Hi3861 的 SCons 链接脚本会扫描 `out/.../libs/*.a`，`hb clean` 没有删掉旧的 `libe53_ia1_example.a`，旧例程被一起链进镜像。删除旧库和旧对象目录后重新链接，得到 `envlab-only-OHOS_Image.bin`（sha256 `b69839ca...`，`E53_IA1_example` 字符串计数 0，仅有 `envlab.v1`），重烧后日志干净。之后不再出现传感器故障。

## 2. 核心验证结果

![按真实串口帧重绘的告警时间线](evidence-timeline.png)

上图用 `evidence/postboard-action-log.jsonl` 的 seq 225–247 重绘；滞回到 65% 以下清零的过程见 2.3、2.5 的文本记录。

### 2.1 干净基线（20 s）

`evidence/postboard-envlab-baseline-20s.jsonl`：

- 21 帧有效 JSON；seq 23..43；uptime 22570..42570 ms
- 相邻 uptime 差：**全部 1000 ms**（20/20）
- fault_mask=0、alarm_mask=0、actuator_mask=0（全部帧）
- 温度 **16.87–17.00 ℃**；湿度 **67.20–67.45 %RH**；光照 **347–351 lx**
- 主机 Parser：真实 21/21、协议错误 0、噪声行 0、缺帧 0、乱序/重启 0
  - 因为只有 21 帧且本段没有告警/故障，清单状态为 INCOMPLETE；这是单项基线的预期，不是解析失败。

### 2.2 低光 → 补光灯

操作：手指遮住 E53_IA1 的 Light Sensor 约 5 s 后松开。

`evidence/postboard-action-log.jsonl`：

| 事件 | seq | uptime ms | 温度 | 湿度 | lux | alarm | actuator |
|---|---:|---:|---:|---:|---:|---|---|
| 遮光前 | 231 | 230570 | 1687 | 6785 | 363 | 0 | 0 |
| 遮光后 | 232 | 231570 | 1704 | 6817 | **4** | **4**（LIGHT_LOW） | **2**（lamp） |
| 松开后回光 | 237 | 236570 | 1732 | 7148 | 333 | 2（仅余湿度） | 1（仅余风扇） |

- 日志出现 `[ENVLAB] ctrl mask=2 latency_ms=0`；操作时观察到**补光灯实际亮起**。
- 光照恢复后 LIGHT_LOW 位清零，补光灯关。

### 2.3 高湿 → 风扇（同时出现滞回）

遮光时手指使 SHT30 湿度从 68.17% 升到 **70.02%**，随即 `alarm_mask=6`、`actuator_mask=3`（灯+风扇同时开），操作时听到了**小风扇的嗡鸣声**。固件只控制 GPIO8 风扇和 GPIO14 补光灯，没有蜂鸣器驱动代码，声音来自风扇。

松开后：

- 湿度最高到 **71.48%**；光照回 333 lx 后，低光位清零，但湿度仍≥65% 的清除阈值
- 湿度回落到 **65.56%** 时仍保持 `alarm_mask=2`、`actuator_mask=1`（风扇继续转）
- 之后按 RESET：`seq` 从新开始，alarm=0、actuator=0，回到基线

这说明：**≥70% 触发高湿告警；在 65% 以下才清除的滞回逻辑**已被板端观察到（65.56% 仍保持，64.59% 以下已清除）。注意两段之间按过一次 RESET：65.56% 来自 RESET 前，64.59% 的清除状态来自装回后另一次抓包；中间 65% 临界帧没完整录到。

### 2.4 移除 E53 → 传感器故障 → 输出强制关闭

移除 E53_IA1（主板保持运行）后的真实帧（`evidence/postboard-no-e53-fault-raw.txt`，seq 437–441）：

```json
{"schema":"envlab.v1","device":"bearpi01","seq":437,"uptime_ms":436030,
 "temp_cx100":null,"hum_rhx100":null,"light_lux":null,
 "fault_mask":3,"alarm_mask":0,"actuator_mask":0}
```

- 两路传感器故障位都置位：`fault_mask=3`（SHT30 bit0 + BH1750 bit1）
- 三路读数都是 `null`
- `alarm_mask=0`、`actuator_mask=0`：**风扇/补光灯强制关闭（fail-safe）**
- 串口仍每秒输出，没有死机

### 2.5 装回 E53 → 传感器恢复

- 重新上电后读数恢复：如 seq67（uptime 66210）temp=1738、hum=6771、light=337，`fault_mask=0`。
- 此时仍有之前的湿度高滞回状态：hum 66.57% 时 `alarm_mask=2`、`actuator_mask=1`；继续降到 64.59% 时 seq103 已为 `alarm_mask=0`、`actuator_mask=0`，自动清告警、风扇停。
- 说明传感器拔插故障后能恢复；读数重新有效。

### 2.6 最终干净基线（32 s）

`evidence/postboard-envlab-baseline-32s.jsonl`：

- **32 帧有效真实帧**，seq 116..147，uptime 115210..146210 ms
- 相邻 uptime 差全部 **1000 ms**（31/31）
- fault=0、alarm=0、actuator=0（全部帧）
- 温度约 17.59–17.76 ℃；湿度 64.51–65.02 %RH；光照 318–330 lx
- 主机 Parser：真实 32/32、模拟 0、协议错误 0、噪声行 0、缺帧 0、乱序/重启 0
- 主机清单的前三项全部 `[x]`；告警/故障/执行器三项在这个**纯基线**分段仍是 `[ ]`，因为本段本来就没制造告警/故障。告警与故障在 2.2–2.5 的单独抓包中验证。

### 2.7 主机端真实串口实时仪表盘

`host/` 此前只有模拟数据界面。2026-12-29 11:28 用真实串口启动：

```text
python -m envlab_host.cli serve --source serial --serial-port COM11 --port 8765
```

`/api/state` 快照（`evidence/postboard-host-live-state.json`，生成于 11:31:15）：

- `source.serial.connected=true`，`port=COM11`，`baud=115200`，`source.simulated=false`
- `metrics.frames_total=184`、`real_frames=184`、`sim_frames=0`
- `parse_errors=0`、`missing_frames=0`、`out_of_order=0`、`last_parse_error=null`；`noise_lines=11` 是控制切换时串口的 `[ENVLAB] ctrl ...` 等非 JSON 诊断行，不进入遥测
- 184 帧中 `alarm_frames=50`、`lamp_on_frames=36`、`fan_on_frames=15`、`fault_frames=0`
- 最近 120 帧窗口（seq 869..988）里，实时界面也看到了两条闭环：
  - seq954 光照 87 lx → alarm4/actuator2；seq956 光照 191 lx → 0/0
  - seq958 光照 79 lx → 4/2；seq960 湿度 72.26%、光照 92 lx → alarm6/actuator3（风扇+灯）；seq961 湿度 74.62%、光照 147 lx → alarm2/actuator1（只留风扇）；seq975 湿度 64.46% → 0/0
  - seq984 光照 6 lx → 4/2；seq987 光照 466 lx → 0/0
- 界面截图：`docs/images/host-live-dashboard.png`（SERIAL·真实串口，第 977 帧运行平稳时：19.1℃ / 63.1%RH / 193 lx；同一实时会话里发生过上述告警）

这是原有界面第一次接真实板（不是新写的页面），说明“板端 JSON → 主机解析/记录/界面”整条链路能通。实时界面里看到了低光→补光灯和高湿→风扇；故障与恢复仍来自 2.2–2.5 的独立串口抓包。

### 2.8 实训实验包 + 自动验收

`labs/` 把上述证据整理成 4 个实验；`host/envlab_host/lab_check.py` + `envlab_host.cli lab-check` 负责自动核对并生成 `labs/auto-acceptance.md`：

- 4/4 个实验通过、23/23 项检查通过
- 覆盖：1Hz 基线；低光→补光灯；高湿→风扇及滞回；拔掉 E53 的 fault_mask=3 / null / 输出关闭 + 装回恢复
- 对参与的 338 帧逐帧校验 `actuator_mask` 与策略一致，0 不一致
- 主机端单测由 26 项增至 **31 项**（新增 5 项 lab-check 正/反例测试）

注意：这是对已保存真实抓包的回放核对，不是新一轮板端实验；“通过”只代表这 4 个实验涉及的已做项目，不代表未做的温度高温支路、单路故障注入等也通过。

## 3. 已验证 / 尚未验证（要诚实）

### 已验证

- CH340 枚举、官方 E53 固件烧录与实际读数
- 清理旧库后的 envlab-only 固件烧录
- 真实 1 Hz 串口 JSON、无噪声/无缺帧（干净基线）
- 低光告警 → 补光灯亮/灭
- 高湿告警 → 风扇；湿度滞回保持至 65% 以下清除
- 移除 E53 → fault_mask=3、null 读数、输出强制关闭
- 装回 E53 → fault_mask 归零、读数恢复
- RESET 后回到基线（alarm=0/actuator=0）
- 主机端真实串口实时仪表盘（COM11；184 帧 real=184/sim=0，missing/out_of_order/parse_error 均 0）
- 实训实验包：4 个学生实验 + 教师版 + 故障卡 + 自动验收（23/23 真实证据检查）

### 尚未验证 / 不要说成已验证

- 温度≥30℃ 的高温告警路径（本次只通过湿度触发了风扇，风扇 OR 策略的高温支路未做热源实测）
- 人为 CRC/I2C 单路故障分别注入；本次移除 E53 是两路同时失效
- 更长时间稳定性（小时级/天级）、反复崩溃恢复
- 风扇/补光灯负载长期运行、供电余量与发热
- 实时仪表盘上的故障/恢复操作（实时界面观察到低光与高湿闭环；故障与恢复由独立串口抓包验证）
- 该实验的"板端结论"只属于 BearPi-HM Nano + E53_IA1，不外推到其他板卡/工业现场

## 4. 原始证据索引

| 文件 | 用途 |
|---|---|
| `evidence/postboard-official-boot.txt` | 未接 E53 的官方固件启动：传感器初始化失败 |
| `evidence/postboard-official-e53-boot.txt` | 接 E53 的官方 E53 固件真实读数 |
| `evidence/preboard/envlab-only-OHOS_Image.bin` | 清理旧库后的 envlab-only 镜像 |
| `evidence/postboard-envlab-baseline-20s.jsonl` | 21 帧干净基线，1000ms 周期 |
| `evidence/postboard-action-log.jsonl` | 低光/高湿/滞回及 RESET 全过程 |
| `evidence/postboard-no-e53-fault-raw.txt` | fault_mask=3 / null 读数 / 输出关闭 |
| `evidence/postboard-e53-recovered-raw.txt` | 装回 E53 后 fault_mask=0，但湿度滞回仍保持 |
| `evidence/postboard-e53-recovered-afterwait.txt` | 湿度降到 64.59% 后 alarm/actuator 清零 |
| `evidence/postboard-envlab-baseline-32s.jsonl` | 32 帧最终干净基线 |
| `evidence/hiburn-envlab-only-console.log` | HiBurn 烧录 envlab-only 成功的命令行日志 |
| `evidence/postboard-host-live-state.json` | 主机端真实串口实时仪表盘 `/api/state` 快照（184 帧） |
| `docs/images/host-live-dashboard.png` | 实时串口仪表盘截图（SERIAL·真实串口） |

## 5. 仍值得下一步做

1. 温度阈值支路：用安全热源（不推荐明火/热风枪）验证 ≥30℃ 与 <28.5℃ 的清除滞回，或明确在报告里写"未测"。
2. 给板端测试补上 30 帧以上的多状态统计；保留原始 JSON 文件。
3. 若把本实验放进个人作品集，只写已经验证过的能力与范围。
4. 实验包之后可再扩展：单路故障注入、演示脚本自动化；Wi‑Fi/NFC/F1/F2 暂未纳入本包。
