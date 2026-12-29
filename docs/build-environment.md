# 板到货前的编译环境与离线构建记录

> 完成时间：2026-12-22 18:50 左右（Asia/Shanghai）  
> 结论：**OpenHarmony 4.0.4 环境已搭好；官方 E53_IA1 例程和我们的 `envlab_app` 都编译/链接成功。尚未烧录到任何真实板卡，不能算板端验证。**
>
> **2026-12-23 上午补充**：已把闭环输出（风扇/补光灯）和双任务/消息队列版重新装入源码树并 `hb build` 成功。新产物、新哈希和日志见第 6 节；**仍是离线编译，没有上板**。下面第 1–5 节保留 12-22 的采集版记录。
>
> **2026-12-23 晚 · WSL 迁移**：为释放 C 盘，已用 `wsl --manage envlab-ohos --move` 把发行版迁到 `D:\1-qym\OpenHarmony-WSL\envlab-ohos`；迁移后 `wsl -d envlab-ohos` 可正常启动，`/home/ohos/ohos/openharmony` 的 45G 源码树和 `/mnt/c/.../envlab` 路径均可访问。WSL 原路仅剩 318MB 的 `ubuntu-jammy-wsl-amd64-ubuntu22.04lts.rootfs.tar.gz` 基础镜像，未删除。

## 1. 现在的状态

| 项目 | 状态 |
|---|---|
| Ubuntu 22.04 WSL2 发行版 `envlab-ohos` | 已安装，默认用户 `ohos`，可正常启动 |
| OpenHarmony 源码 | `OpenHarmony-v4.0.4-Release`，位于 WSL 的 `/home/ohos/ohos/openharmony` |
| `hb` 产品配置 | 已 `hb set -p bearpi_hm_nano`，`ohos_config.json` 存在 |
| Hi3861 交叉工具链 | `gcc_riscv32 7.3.0`，命令 `riscv32-unknown-elf-gcc` 可用 |
| Python 构建依赖 | SCons、setuptools、pycryptodome、ecdsa、kconfiglib、源码自带 hb 1.0.0 等已装 |
| 官方 E53_IA1 示例 | 编译/链接成功，固件已归档 |
| 自定义 `envlab_app` | 编译/链接成功，固件已归档；**未烧录、未运行** |
| Windows 烧录工具 | 已从源码树提取 `HiBurn.exe` 到 `envlab/tools/`；CH340 驱动待装/确认 |

主机 C 盘仍有约 30GB 可用空间。WSL 虚拟磁盘不要去清理/移动；源码、工具链和构建缓存都在里面。

## 2. 产物与哈希

归档在 `envlab/evidence/preboard/`：

- `official-e53_ia1-OHOS_Image.bin`：官方示例（LED 已验证编译后，再切到 C2 E53_IA1 示例）  
  SHA-256：`d0fca2abbdc3e8c3219b40db82148af11f86de5f7d8759d77d7a44b2c231385b`，771KB
- `envlab-boardcompile-OHOS_Image.bin`：自定义 `envlab_app` 的 Linux 构建产物  
  SHA-256：`d4f417e93e069184139835830d9f277af608ec8925c23eeb9fa12117a3b7fa99`，约 792KB  
  二进制中可检索到 `envlab.v1`、`EnvlabTask`、`format failed` 字符串；链接无报错
- 对应 `*_burn.bin` 也一并备份；实际烧录用哪个文件以板到后 HiBurn/官方 4.0.4 烧录步骤为准（Linux SConstruct 将 `OHOS_Image.bin` 作为 all-in-one 目标；文档里的旧文件名 `Hi3861_wifiiot_app_allinone.bin` 不一定适用）。
- `build-e53-official.log`、`build-envlab.log`：成功构建日志。

最新一次 `envlab_app` 源码（开发中版本）在 `envlab/firmware/board/envlab_app/`，核心仍在 `envlab/firmware/core/`：

- `envlab_app.c`：创建 8KB 栈、优先级 25 的 `EnvlabTask`，约每秒输出一帧 `envlab.v1` JSON；uptime 由内核 tick 换算；
- `envlab_sensors.c/.h`：沿用 BearPi E53_IA1 的引脚/I2C 配置，分别读 BH1750 与 SHT30；SHT30 两段 CRC 均检查，失败或 I2C 错误按传感器分别置故障位；不调用 `E53IA1ReadData` 的“任一失败全返回 -1”逻辑；
- `envlab_core.c/.h` + `envlab_math.c/.h`：故障/滞回/JSON 和定点换算，已链接进固件。

## 3. 复现构建

在 Windows PowerShell 进入 WSL：

```powershell
wsl -d envlab-ohos
```

在 WSL 中：

```bash
export PATH="$HOME/.local/bin:$HOME/bin:$HOME/gcc_riscv32/bin:$PATH"
cd ~/ohos/openharmony

# 把 Windows 工作区中的 envlab 应用装进源码树，并编译
bash "/mnt/c/path/to/envlab/firmware/board/build_envlab.sh"
```

只做增量编译：

```bash
cd ~/ohos/openharmony
hb build
```

新的固件仍在：

```text
~/ohos/openharmony/out/bearpi_hm_nano/bearpi_hm_nano/OHOS_Image.bin
~/ohos/openharmony/out/bearpi_hm_nano/bearpi_hm_nano/Hi3861_wifiiot_app_burn.bin
```

脚本会把产物、源码哈希等打印出来。`install_to_ohos.sh` 会替换 `device/board/bearpi/bearpi_hm_nano/app/BUILD.gn` 来选择 `envlab_app`；原版文件可用 git 恢复。

## 4. 已解决的问题（避免下次再踩）

1. **`repo` 默认下载源访问不了 Google**：`repo init` 默认去 `gerrit.googlesource.com` 拉 git-repo，超时/不可达。改用 USTC 镜像和较新的 repo launcher：  
   `--repo-url=https://mirrors.ustc.edu.cn/aosp/git-repo --repo-rev=stable`
2. **旧版 prompt_toolkit 与 Python 3.10 不兼容**：源码自带 hb 依赖 `prompt_toolkit==1.0.14`，它使用已移除的 `collections.Mapping`。已在 `~/.local/lib/python3.10/site-packages/prompt_toolkit/styles/from_dict.py` 改为 `collections.abc.Mapping`。
3. **Python 下载器访问华为云 prebuilt 返回 403**：curl/wget 同 URL 200，但 urllib 默认 UA 被拒。在源码 `build/prebuilts_download.py` 的 `urlopen` 处加 `User-Agent: Mozilla/5.0` 后 `prebuilts_download.sh --disable-rich` 成功。
4. **首次编译在链接 `libhistreaminglink.a` 失败**：该文件是未拉取的 Git LFS 指针文本（132 字节），不是有效 archive。在 `device/soc/hisilicon/hi3861v100` 执行 `git lfs pull` 后增量编译成功。
5. **Hi3861 GCC 不随 prebuilts 一起安装**：另从华为云官方镜像下载 `gcc_riscv32-linux-7.3.0.tar.gz`（43MB）并解压到 `/home/ohos/gcc_riscv32`，加入 PATH。
6. **不要把旧的 `bearpi-hm_nano` 仓库当作 4.0 源码**：它可运行但属于旧打包体系；我们采用 OpenHarmony 4.0.4 manifest 的 `bearpi_hm_nano` 目标。

## 5. 板到后要验证的、当前尚未证明的事

- [ ] Windows 设备管理器是否出现 CH340 COM（数据线、驱动）；
- [ ] `HiBurn.exe` 是否认可 `OHOS_Image.bin` 并成功烧录；
- [ ] 启动日志是否出现 `[ENVLAB] boot...`，是否每秒输出一行 JSON；
- [ ] SHT30 温度/湿度、BH1750 光照读数是否合理（与参考/环境变化对照）；
- [ ] I2C 故障、CRC 错误、断开/恢复时 fault_mask/null/告警是否符合协议；
- [ ] 主机端 `serve --source serial --serial-port COMx` 能否实时收帧、导出真实 CSV；
- [ ] 运行稳定性与真实测量时间（不得用模拟数据或推测数字代替）。

在完成这些之前，对外只能表述为：“已完成 OpenHarmony 4.0.4 主机编译环境与固件离线构建，等待真实板端烧录验证。”

## 6. 2026-12-23 闭环 + 任务解耦版离线构建

- 新增/修改：`envlab_core.[ch]` 的 `actuator_mask` 策略；`envlab_outputs.[ch]` 的 GPIO8/GPIO14 输出模块；`envlab_app.c` 的双任务 + 消息队列 + `osDelayUntil`；`envlab_sensors.c` 的等待改为 `osDelay`；`envlab.v1` 可选字段 `actuator_mask`。
- 主机验证：MSVC `/W4` 下 7 组 C 核心测试通过；Python 26 项主机测试通过。
- 交叉编译：WSL2 `envlab-ohos` 下 `hb build` 成功（2026-12-23 08:36 左右），日志 `evidence/preboard/build-envlab-closedloop.log`。
- 镜像：`evidence/preboard/envlab-closedloop-OHOS_Image.bin`，792900 bytes，SHA-256 `a3fdd2d20ed569d130ff66d4e0aa2f1dd86c5d517d4bc0ce609221b15c82163e`。
- Burn 镜像：`evidence/preboard/envlab-closedloop-burn.bin`，777392 bytes，SHA-256 `86cbce3678d2855179ad298de82b8863b3445668c1a7fdb17275d722d8b8e66e`。
- 镜像中可检索到 `actuator_mask`、`EnvlabSensor`、`EnvlabOutput`、`ctrl mask=` 等字符串；这也只是构建产物检查。
- **尚未烧录**：真实双任务调度、周期、执行器动作、故障关断与延迟均未验证；不要把这些测试/构建当成板上结果。
