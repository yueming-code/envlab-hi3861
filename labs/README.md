# envlab 实训实验包 v1.0

这不是一份“按步骤截图点完就结束”的教程，而是一套可以拿去课堂/面试现场用的
**Hi3861 + OpenHarmony 南向实验包**：4 个实验、4 类真实故障、1 个自动验收命令和
一份可以让学生填写的实验记录册。

硬件：BearPi-HM Nano（Hi3861）+ E53_IA1（SHT30、BH1750、风扇、补光灯）。
软件：OpenHarmony 4.0.4 / LiteOS-M；主机端 Python 3.12。

## 包里有什么

| 文件 | 给谁用 | 内容 |
|---|---|---|
| [`student-workbook.md`](student-workbook.md) | 学生 | 4 个实验的步骤、记录表、思考题（留空） |
| [`instructor-guide.md`](instructor-guide.md) | 教师 | 参考答案、2 小时排课、评分表、常见翻车点 |
| [`fault-cards.md`](fault-cards.md) | 教师/学生 | 8 张“现象→排查”故障卡（可打印剪开） |
| [`auto-acceptance.md`](auto-acceptance.md) | 双方 | `lab-check` 自动生成的验收结果（真实证据） |
| [`run_auto_acceptance.bat`](run_auto_acceptance.bat) | 教师 | Windows 双击运行自动验收 |
| `../docs/board-validation-2026-12-29.md` | 参考 | 每个数字的原始证据与没做过的边界 |

## 先跑一次自动验收

```powershell
cd host
python -m unittest discover -s tests -v        # 31 项主机端测试
python -m envlab_host.cli lab-check             # 4 个实验，23 个检查
```

正常结果：`4/4 个实验通过；23/23 项检查通过`。它会读取仓库里的真实抓包，逐项检查：

| 实验 | 真实证据 | 自动验收看什么 |
|---|---|---|
| 1 上电基线与 1Hz 串口协议 | `evidence/postboard-envlab-baseline-32s.jsonl` | ≥30 帧；无协议错/缺帧/乱序；31/31 间隔 1000ms；无告警/故障/误输出 |
| 2 低光告警与补光灯 | `evidence/postboard-action-log.jsonl` | seq232 light=4 → alarm4/actuator2；seq237 light=333 → 低光位清零、灯灭 |
| 3 高湿告警、风扇与滞回 | action-log + 装回后的 after-wait 抓包 | 70.02% → alarm6/actuator3；69.88% 仍保持；64.59% → 0/0 |
| 4 传感器故障保护与恢复 | 无 E53 抓包 + 装回抓包 | fault=3、三路 null、alarm/actuator=0；装回 fault=0、三路读数有效 |

报告可重生成：

```powershell
python -m envlab_host.cli lab-check --out ..\labs\auto-acceptance.md
```

## 板端做实验的最短路线

1. **断电**接好 E53_IA1，插上能传数据的 Type-C 线；确认设备管理器出现 `COM11`（CH340，115200 8N1）。
2. 用 HiBurn 烧干净固件（本项目 2026-12-29 的 `envlab-only-OHOS_Image.bin`，790884 字节；不要带着旧的 `libe53_ia1_example.a` 重链）。
3. 录串口，或用主机端实时仪表盘：

   ```powershell
   cd host
   python -m envlab_host.cli serve --source serial --serial-port COM11 --port 8765
   ```

   浏览器打开 <http://127.0.0.1:8765/>，左上角应显示 **SERIAL · 真实串口**。
4. 按 `student-workbook.md` 做实验 1、2、3、4。每次只改变一个量，记录 `seq` / 时间 / 读数 / 三个 mask。
5. 做完把抓包放入 `evidence/`，运行 `lab-check`。**要求所有数据都是 `sim=false`**。

## 安全与边界

- 只碰 3.3V 低压板；不要短接引脚，不要在通电时拔插 E53。
- 不要用明火、热风枪或水滴去“测”温湿度；高湿可以用安全加湿器或在传感器附近轻哈气（不要让板子结露）。
- 没有验证过：温度≥30℃ 的告警支路、单路 CRC/I2C 故障注入、Wi‑Fi/MQTT、SPI/NFC/按键、小时级稳定性。
- 这是个人学习实验包，不是公司项目、不是产线产品。用到的 BearPi 官方 E53 例程是 Apache-2.0，详见仓库 `THIRD_PARTY_NOTICES.md`。

## 课堂建议

- 最短：**2 学时**。第 1 学时做实验 1+2，第 2 学时做实验 3+4，最后 10 分钟让学生用故障卡互测。
- 想加深：把“为什么阈值要有回差”“为什么故障时不给旧值”作为课堂讨论题；参考答案在
  `instructor-guide.md`，但不是唯一正确说法。
- 评分不是看“灯有没有亮”，而是看 **能不能用数据说明状态、能不能定位一个真实问题、能不能说清边界**。
