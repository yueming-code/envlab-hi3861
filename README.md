# envlab — BearPi-HM Nano × OpenHarmony 4.0.4 环境监测闭环

一个已经上板验证过的 Hi3861 个人学习项目：读 SHT30 温湿度和 BH1750 光照，每 1 秒通过串口输出一行 `envlab.v1` JSON，并按阈值驱动风扇、补光灯；带滞回、传感器故障检测和 fail-safe 关断。

**状态：2026-12-29 真实板端验证通过（不是模拟数据）。**  
硬件：BearPi-HM Nano（Hi3861）+ E53_IA1。系统：OpenHarmony 4.0.4（LiteOS-M）。串口：CH340 在 COM11，115200 8N1。

> 个人学习项目，非公司项目、非官方产品。实现参考了 BearPi 官方 E53_IA1 示例（Apache-2.0），并在部分实现与文档整理中使用了 AI 编程助手；上板、读日志、核对结果和整理证据是本人完成的。

![接好 E53_IA1 并上电的 BearPi-HM Nano](docs/images/board-e53-powered.jpg)

*实物：BearPi-HM Nano 上插着 E53_IA1，Type-C 上电（红/蓝灯亮）。*

![手指遮住 Light Sensor 时补光灯亮起](docs/images/low-light-fill-light.jpg)

*遮住 Light Sensor 时的实测：补光灯亮起。[6.9 秒原始视频](docs/images/low-light-demo.mp4) 里可以看到手指遮住后亮、移开后灭。*

## 30 秒看懂

| 我验证了什么 | 真实结果 |
|---|---|
| 1 Hz 周期 | 32/32 帧有效；31/31 个 uptime 间隔 = **1000 ms** |
| 低光 → 补光灯 | lux 从约 350 掉到 **4**：`alarm_mask=4`，`actuator_mask=2`，补光灯亮 |
| 高湿 → 风扇 | 湿度 70.02%：`alarm_mask=6`，`actuator_mask=3`，风扇+灯；松开后灯灭，风扇仍按滞回转 |
| 滞回保持 | 湿度 69.88% / 65.56% 时 `alarm_mask=2` 仍保持；RESET 后装回 E53 的抓包在 **64.59%** 时已清零（非同一连续段） |
| 传感器断开保护 | 取下 E53：`fault_mask=3`、三路读数 `null`、`alarm_mask=0`、`actuator_mask=0` |
| 故障恢复 | 装回后 `fault_mask=0`、读数恢复；湿度降到 65% 以下后 `alarm_mask=0`、风扇停 |
| 无噪声基线 | 主机 parser：真实 32/32、协议错误 0、噪声行 0、缺帧 0、乱序/重启 0 |
| 主机端实时串口 | `serve --source serial --serial-port COM11`：184 帧 real=184/sim=0，parse_errors=0、missing=0、out_of_order=0；窗口内出现低光→灯、湿度 72.26%→风扇+灯、64.46%→全清 |
| 实训实验包 / 自动验收 | 4 个实验、23 项真实证据检查全部通过；学生版 + 教师版 + 故障卡 + `lab-check` 自动报告 |

完整证据、阈值和未验证项：[`docs/board-validation-2026-12-29.md`](docs/board-validation-2026-12-29.md)

![真实串口帧重绘的告警时间线](docs/evidence-timeline.png)

上图是用 `evidence/postboard-action-log.jsonl` 里的真实帧重绘的（seq 225–247）：遮光触发低光告警，遮光时手指抬高了湿度，随后触发高湿告警；松开后光照恢复、补光灯灭，湿度仍高于 65% 的清除阈值，风扇按滞回继续转。

![主机端实时串口仪表盘](docs/images/host-live-dashboard.png)

*主机端 `host/` 的本地仪表盘直接接 COM11 的界面（SERIAL · 真实串口）。截图为第 977 帧运行平稳时（19.1℃ / 63.1%RH / 193 lx）。这轮实时会话共 184 帧：real=184、sim=0，`parse_errors` / `missing_frames` / `out_of_order` 均为 0；120 帧的可视窗口内出现过低光→补光灯、湿度 72.26%→风扇+补光灯、湿度 74.62%→只留风扇、64.46%→全清。完整状态快照在 `evidence/postboard-host-live-state.json`。*

## 实训实验包 v1.0（本轮新增）

[`labs/`](labs/README.md) 是一套可以直接拿去教学/面试的作品：4 个实验、4 类真实故障、学生记录册、教师参考答案、8 张故障卡和自动验收。

- 学生版：[`labs/student-workbook.md`](labs/student-workbook.md)
- 教师版：[`labs/instructor-guide.md`](labs/instructor-guide.md)（2 学时排课、答案、100 分评分表、翻车点）
- 故障卡：[`labs/fault-cards.md`](labs/fault-cards.md)
- 自动验收报告：[`labs/auto-acceptance.md`](labs/auto-acceptance.md)（**4/4 实验通过，23/23 检查通过**）

```powershell
cd host
python -m envlab_host.cli lab-check                 # 重跑自动验收
python -m envlab_host.cli lab-check --out ..\labs\auto-acceptance.md
```

`lab-check` 会按实验读取真实抓包，逐项核对：1Hz 基线；低光 → 补光灯；高湿 → 风扇及 65%–70% 滞回；拔掉 E53 的 `fault_mask=3` / null / 输出强制关、装回恢复。它还会对全部证据逐帧校验 `actuator_mask == expected_actuator_mask(alarm_mask, fault_mask)`（共 338 帧、0 不一致）。

## 配套学习手册

[`docs/study-guide-final-v2.0.pdf`](docs/study-guide-final-v2.0.pdf)（21 页）是把板前《学习手册》的“项目理解”、源码精读和逐行注释、2026-12-29 上板实测、实训实验包，以及两个既有项目（智能饮食、PBD5K）的知识点/代码入口合成的一本最终学习版。适合面试前复习；不含个人联系方式。

## 程序结构

```text
SHT30 (I2C) ─┐
             ├─> envlab_sensors_read() ─> EnvlabSensorTask ─┐
BH1750 (I2C)─┘          │                                  │ 1 Hz snapshot
                        └─> envlab_core: 量程/CRC/滞回/故障   │
                                                   message queue (depth 4)
                                                           │
                                                           v
                                             EnvlabOutputTask
                                               ├─> GPIO8  风扇
                                               ├─> GPIO14 补光灯
                                               └─> UART: envlab.v1 JSON
```

- 每帧字段：`schema` / `device` / `seq` / `uptime_ms` / `temp_cx100` / `hum_rhx100` / `light_lux` / `fault_mask` / `alarm_mask` / `actuator_mask`
- 位定义：fault bit0=SHT30、bit1=BH1750；alarm bit0=高温、bit1=高湿、bit2=低光；actuator bit0=风扇、bit1=补光灯
- 阈值：温度 ≥30.00℃ 报、≤28.50℃ 清；湿度 ≥70.00% 报、<65.00% 清；光照 <100 lx 报、≥120 lx 清
- 故障位会清掉对应告警位；执行器在故障时强制关闭（不拿失效读数做控制）

## 真正花时间的两个问题

### 1. 红/蓝灯都亮，但电脑没有 COM

换了根**能传数据的 Type-C 线**，CH340 才在设备管理器里出现（`USB-SERIAL CH340 (COM11)`）。主板供电亮灯不代表 USB 数据通。这个问题不像“烧录参数错了”那么技术，但确实占了一个上午——所以后来把“只连主板、换线、看设备管理器”作为第一步。

### 2. 烧完 envlab，日志里却同时出现官方 E53 例程和我的 JSON

串口里一直是：

```text
E53_IA1_example
Lux Value is ...
...
{"schema":"envlab.v1","device":"bearpi01", ...}
```

而且还偶发 `fault_mask=1`。最初以为是 SHT30 CRC 读不稳，后来在镜像里 `strings` 搜到了官方示例的字符串。

根因：Hi3861 的 SCons 链接脚本 `get_app_libs()` 会扫描 `out/.../libs/*.a`，而 `hb clean` 没删掉之前生成的旧 `libe53_ia1_example.a`，于是**官方例程和 envlab 两个应用被一起链接进镜像**。两个任务都在轮询同一组 I2C 传感器，出现偶发 CRC/读数错误。删掉旧库和旧对象目录、重新链接后：

- 镜像大小从 792900 降到 **790884**
- 字符串里 `E53_IA1_example` 计数从 1 变 **0**
- 重烧之后串口只有 `envlab.v1`，故障位恢复全 0

这也说明了一件事：**`build success` 不等于产物就是我以为的那个产物**，最后要检查实际烧进去的文件。

原文和排查过程：[`docs/build-environment.md`](docs/build-environment.md)、[`docs/board-validation-2026-12-29.md`](docs/board-validation-2026-12-29.md)

## 仓库里有什么

```text
firmware/           OpenHarmony 4.0.4 板端 C 代码、E53 适配、核心逻辑、C 测试
host/               Python 主机端：协议解析、模拟器、本地调试台、lab-check、31 项单测
labs/               学生记录册、教师用书、8 张故障卡、自动验收报告
docs/               串口协议、构建环境、闭环设计、2026-12-29 上板验证
evidence/           真实串口抓包 JSONL/原始 txt、清理后的 envlab-only 镜像
samples/            明确标注 sim=true 的模拟样例
tools/serial_monitor.py  串口录日志的小脚本
```

## 快速验证

只看主机端逻辑（不需要开发板）：

```powershell
cd host
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m envlab_host.cli analyze ..\evidence\postboard-envlab-baseline-32s.jsonl
python -m envlab_host.cli lab-check
```

测试是 31 项，上次本地运行 OK；`lab-check` 为 4/4 实验、23/23 检查通过。`analyze` 对纯基线会显示 `INCOMPLETE`：基线只有正常帧，没有告警/故障/恢复段；告警、故障和恢复在 `postboard-action-log.jsonl`、`postboard-no-e53-fault-raw.txt` 等单独抓包里。

## 板端复现（有 BearPi-HM Nano + E53_IA1 再看）

1. 装 OpenHarmony 4.0.4 `bearpi_hm_nano` 编译环境，在 WSL 里执行 `bash firmware/board/build_envlab.sh <openharmony-root>` 前先检查 `out/.../libs/` 没有旧 `libe53_ia1_example.a`。
2. 用 HiBurn 烧 `OHOS_Image.bin`（官方 HiBurn 可用 `-com:11 -bin:... -signalbaud:115200`；GUI 模式就是选 COM、Auto burn、Connect、短按 RESET）。
3. 串口 115200 8N1，1 秒一行 JSON。手指遮住 E53_IA1 的 Light Sensor 约 5 秒，应看到 `alarm_mask=4` / `actuator_mask=2`；松开后补光灯灭。高湿或温度高会触发风扇；拿掉 E53 会 `fault_mask=3`、读数 null、输出归零。
4. 完整证据：[`docs/board-validation-2026-12-29.md`](docs/board-validation-2026-12-29.md)

## 已验证 / 还没验证

**已验证**：官方固件与 envlab-only 烧录；1Hz 真帧、无缺帧无噪声；低光补光；高湿风扇；湿度滞回保持与清除；移除 E53 的故障保护；装回恢复；RESET 回基线；主机端真实串口实时仪表盘（184 帧、sim=0）；实训实验包自动验收（4/4 实验、23/23 检查）；31 项主机端单测。

**没验证，别替我吹**：
- 温度 ≥30℃ 的高温支路（这次仅用湿度触发了风扇；风扇的 OR 策略只验证了湿度那一路）
- 单路 CRC/I2C 故障注入（取下 E53 是两路同时失效）
- 小时/天级稳定性、Wi-Fi/MQTT、云端接入
- 真实工业现场、任何公司项目

## 参考与边界

- BearPi-HM Nano E53_IA1 官方示例（Apache-2.0）与 OpenHarmony 4.0.4。
- HiBurn 烧录工具和芯片 SDK 属于各自权利人，未在本仓库分发；烧录工具需从官方 SDK/官网获取。
- 串口记录是本机 COM11 的真实抓包，没有修改读数；模拟数据会带 `sim=true`，本仓库的真实证据均无该字段。
- 这是一个**个人嵌入式入门实验**，定位是学习与作品展示，不是可直接放上产线的产品。
