# 机械革命 无界15X (WUJIE15XA) Linux 电池充电上限 80%

> **MECHREVO WUJIE15XA / WUJIE 15X Linux battery charge limit (80%) — Uniwill EC pulse write via `acpi_call`**
>
> 单按钮 GTK 界面，一键锁定 80% / 解除锁定；写入 EC 固件（`0x087F`）持久生效，**不需要后台常驻进程**。

![Linux](https://img.shields.io/badge/Linux-Debian%2013-1793d1)
![BIOS](https://img.shields.io/badge/BIOS-N.1.15MRO27-success)
![EC](https://img.shields.io/badge/EC-2.15-success)
![License](https://img.shields.io/badge/license-MIT-blue)

## ⚠️ 风险提示与免责声明

> 使用本项目前请完整阅读本节；继续安装、刷写或运行即表示你理解并**自行承担全部风险**。

- **非官方社区逆向成果**：本项目与机械革命（MECHREVO）、同方（TongFang）/Uniwill 及其关联公司**没有任何关联**，未获其认可、授权或支持。本项目写入的是**未公开的 EC 寄存器**，属于社区逆向出来的非官方功能。
- **Linux 内核明确警告**：内核文档对同类操作有明确警告——*某些设备未正确实现充电阈值接口，强行启用**可能损坏电池***。本项目已在 `WUJIE15XA` + BIOS `N.1.15MRO27` / EC `2.15` 上实测正常（精确停充、可逆、温度/风扇无异常），但**长期风险无法保证**，也不能保证其他机型、固件或电池状态下安全。
- **修改范围**：脉冲限充本身只写 EC RAM（`0x07B9` / `0x07C3`，以及固件自动保存的 `0x087F`），**不刷固件、不碰闪存**；但本仓库同时提供了 BIOS/EC 升级资料，**刷 BIOS 是单独的高风险操作**，有变砖、无法开机、数据丢失、清除 Secure Boot/MOK、Wi-Fi 驱动异常等风险，需 Windows 环境并自行核对固件来源与 SHA256。
- **不要做的事**：不要为了限充**盲刷 BIOS/EC**；不要使用来源不明的「万能 EC 写工具」（WinRing0 一类既有签名/授权问题，也可能写坏充电参数）；**绝不写 `0x0770`（ROMID）**；不要用内核 `force=1` 暴露的 `charge_control_end_threshold`（CVE-2026-64143）；读到未知的 `0x07C3` 值不要强行写入。
- **机型/固件限制**：仅在 `WUJIE15XA` / 主板 `WUJIE15-GX5HRXG`、BIOS `N.1.15MRO27` + EC `2.15` 上实测通过；旧 EC（如 `N.1.14MRO15` / EC 2.1）脉冲不会落盘，其他 Uniwill 机型寄存器语义也可能不同，**不要直接照抄**。先只读探测、确认寄存器值，再考虑写入。
- **无担保与责任限制**：本软件按 MIT 协议「AS IS」提供，不附带任何明示或默示担保（包括适销性、特定用途适用性、不侵权及无错误运行）。作者及贡献者**不对任何硬件损坏、电池损坏/鼓包、充电异常、数据丢失、设备变砖、保修失效或其他直接/间接/附带/后果性损失承担责任**。
- **这些情况请不要使用**：不确定自己的机型或固件版本；设备已有电池鼓包、异常发热、进水/摔伤；没有 Windows 环境却想刷 BIOS；无法承担刷机或改 EC 后果。操作前请备份重要数据和 BitLocker 恢复密钥，刷机时保持供电、不要中断。
- **合规与保修**：请自行确认当地法律及厂商保修条款；刷 BIOS、修改 EC 或拆机可能影响保修。

## 这是什么

机械革命无界 15X（`WUJIE15XA` / 主板 `WUJIE15-GX5HRXG`，Uniwill/同方 EC）在 Linux 上的电池充电上限工具（80%）。机械革命官方控制中心的「电池保护模式」在很多 BIOS/EC 上不生效；社区 Leo-stro 的 [mechrevo-charge-limit](https://github.com/Leo-stro/mechrevo-charge-limit) 在 Windows 上通过 `UWACPIDriver.sys` 直接读写 EC，本项目把它同样的寄存器流程移植到 Linux：不用 Windows、不用 OEM 驱动，通过 ACPI `acpi_call` 调 `\_SB.INOU.ECRW/ECRR` 直接读写 EC XRAM。

- 界面只有一个按钮：打开时 `pkexec` 弹一次密码（类似 Windows UAC），显示当前电量/是否已锁定，点一下切换「锁定 80% / 解除锁定」
- 锁定成功会写进 EC 存储区 `0x087F`，断电/重启保持（EC 由电池供电），**无需 keeper/守护进程**
- 不写 ROMID 身份字节 `0x0770`，只在 `0x07C3` 的 `0x07 ↔ 0x04` 之间做 2.5 秒脉冲
- 支持 Secure Boot：首次使用点界面里的「配置驱动」按钮会安装 `acpi-call-dkms`、用 DKMS 密钥签名、排队 MOK 证书并提示重启注册
- 实测（Debian 13，内核 `7.3.8+deb13-amd64`）：插电从 75% 充到 **80% 整**停充（`Not charging`，电流 0mA），没有过冲

## 测试机型与固件（重要）

| 项目 | 值 |
|---|---|
| 机型 | MECHREVO WUJIE15XA（无界 15X） |
| 主板 | WUJIE15-GX5HRXG |
| 可用 BIOS/EC | **BIOS `N.1.15MRO27`（2026-02-09）+ EC `2.15`** |
| 已知不可用 | BIOS `N.1.14MRO15` / EC `2.1`：旧 EC 不会把脉冲写进 `0x087F`，恢复 `0x07C3` 后门控位 `0x0742` bit2 约 1 秒后自动掉回 0 |
| 系统 | Debian 13 trixie，GNOME Wayland，Secure Boot enabled |

> ⚠️ 旧 BIOS/EC 也能用内核 `uniwill_laptop` 的 `charge_types`（改成 `Long_Life`），但实测**不会停充**（一直充到 100%）。要本项目的无守护脉冲方案，需要先把 BIOS/EC 升到 `N.1.15MRO27` 或更新版本。升级资料、下载链接和 SHA256 见 [docs/BIOS-UPGRADE.md](docs/BIOS-UPGRADE.md)。
>
> ⚠️ **升级 BIOS 需要 Windows 系统**：机械革命官方升级程序是 Windows `.exe`，不能在纯 Linux 下刷；需要重启进 Windows 分区（双系统）、临时装 Windows 或借一台 Windows 电脑。没有 Windows 环境的用户请先不要动 BIOS。

其他 Uniwill 机型可能寄存器语义不同，**不要直接照抄**；先用只读方式核对寄存器 `0x07C3/0x07B9/0x0742/0x0770`（见[安全边界](#安全边界)）。

## 原理（Uniwill EC 寄存器）

| EC 地址 | 含义 |
|---|---|
| `0x07B9` | 实时上限 bits[6:0]，bit7 = REACHED |
| `0x087F` | 固件存储上限（H2RAM 窗口读不到，恒读 `0xFF`，只在 `0x800+`/WMI mailbox 可见） |
| `0x07A6` | 充电档位（官方控制中心的 100/80/60% 写这里，很多机型不生效） |
| `0x07C3` | 平台值/门控状态，本机出厂 `0x07`；固件只认 `0x04`/`0x05` 为「限充授权产品线」 |
| `0x0770` | ROMID[0]（身份字节），本机 `0xFF`，**永远不要写** |
| `0x0742` | `SUPPORT_5`，bit2 = 限充控制环路是否激活 |

固件每秒检查一次：若 `0x07C3`（或 `0x0770`）为 4/5，或存储区 `0x087F & 0x7f` 在 1–100 之间，就启用控制环路并按 `0x07B9` 执行限充。

**脉冲写入流程**（Linux/Windows 通用）：

```text
1. 写 0x07B9 = 80 (0x50)
2. 保存原 0x07C3 (0x07)，临时写 0x07C3 = 0x04，保持 2.5 秒
   → 固件在这期间把实时上限抄进存储区 0x087F
3. 写回 0x07C3 = 0x07，回读确认恢复
4. 等约 7 秒：0x0742 bit2 = 1（门控保持），0x07B9 = 0xd0（80% + REACHED）→ 成功
```

解锁：`0x07B9 = 0`，同样走一次 2.5 秒门控脉冲把存储值清零，门控位回落。

寄存器细节和实测记录见 [docs/FINDINGS.md](docs/FINDINGS.md)。

## 安装

### 1. 装依赖

```bash
sudo apt-get update
sudo apt-get install -y acpi-call-dkms "linux-headers-$(uname -r)"
```

（对应内核升级时也要装匹配的 `linux-headers-$(uname -r)`，DKMS 会自动重建 `acpi_call`。）

### 2. 安装启动器

```bash
git clone https://github.com/Zhenyi-Wang/mechrevo-wujie15xa-linux-charge-limit.git
cd mechrevo-wujie15xa-linux-charge-limit
./install.sh
```

脚本会把 `charge-limit-toggle.py`、`charge-limit-gui` 装到 `~/.local/bin/`，并在 `~/.local/share/applications/` 创建「电池充电上限 (WUJIE15XA)」应用启动器。之后在应用列表搜「电池充电上限」或 `WUJIE15XA` 打开。

> 首次打开可能显示「限充驱动未就绪」。点按钮「配置驱动（首次，需要重启）」，它会自动装包、用 DKMS 签名并排队 MOK 证书，然后弹窗给出一次性密码和重启步骤（重启 → `MOK management` → `Enroll MOK` → 输入密码 → `Reboot`）。回来后打开应用即可。

也可以手动注册 MOK：

```bash
sudo mokutil --generate-hash=你的8位数密码 > /root/mok.hash
sudo mokutil --import /var/lib/dkms/mok.der --hash-file /root/mok.hash
# 重启，在 MOK management 选 Enroll MOK -> Continue -> Yes -> 输密码 -> Reboot
mokutil --test-key /var/lib/dkms/mok.der   # 应显示 is already enrolled
sudo modprobe acpi_call && ls -l /proc/acpi/call
```

如果 Secure Boot 被关闭（disabled），`acpi_call` 也可以直接加载，不需要 MOK。

## 使用

- 图形界面：打开「电池充电上限」→ 输密码 → 一个按钮：
  - 「锁定充电上限 80%」→ 写 EC 并验证
  - 「解除锁定（恢复充满）」→ 清除存储上限
- 命令行（需 root）：

```bash
sudo /usr/bin/python3 ~/.local/bin/charge-limit-toggle.py --status
sudo /usr/bin/python3 ~/.local/bin/charge-limit-toggle.py --lock 80
sudo /usr/bin/python3 ~/.local/bin/charge-limit-toggle.py --do-unlock
```

`--status` 示例（已锁定 80% 时）：
`{'pct': 80, 'limit': 80, 'gate': 1, 'platform': 7, 'romid': 255, 'ac': 1, 'error': None, 'need_setup': False}`

注意：`--lock`/`--do-unlock` 与 GUI 是同一套脉冲流程；GUI 还会用 `systemd-inhibit` 阻止写入那 10 秒内休眠/合盖。

## 实测结果

- 脉冲落盘：写完后 `0x07C3=0x07`、`0x07B9=0xd0`、`0x0742=0x26` 持续保持（不再掉）；重跑日志 `PULSE_RESULT=PASS`
- 实测日志：充到 80% 后 `Not charging`、`current_now=0` 持续保持（日志留在测试机本地）
- 解锁：`0x07B9=0`、`0x07C3=0x07`、`0x0742=0x22`

## 安全边界（请先读）

- 只操作 EC XRAM `0x0700–0x07FF`，不碰 `0x0800+` 盲区与 WMI mailbox。
- **绝不写 `0x0770`（ROMID）**：改了机型身份有副作用风险且易失。
- `0x07C3` 只允许 `0x07/0x04/0x05`；读到其他值直接拒绝写入。
- 写门控的 2.5 秒窗口内工具用 `systemd-inhibit --what=sleep:handle-lid-switch --mode=block` 阻止休眠；恢复 `0x07C3` 后会回读确认，失败会重试一次并报错。
- `/proc/acpi/call` 是「写-再读」接口，脚本用 `flock` 串行化，避免和其他 `acpi_call` 用户冲突。
- 本项目是社区逆向成果，非机械革命官方支持；内核 CVE-2026-64143 提示部分老 Uniwill 机型启用限充可能损伤电池。**仅在你确认机型和固件版本后使用，风险自担**。`force=1` 暴露的 `charge_control_end_threshold` 内核明确禁止，不要用。
- 固件更新/BIOS 刷写有变砖风险，见 [docs/BIOS-UPGRADE.md](docs/BIOS-UPGRADE.md)。

## 常见问题

**`modprobe acpi_call` 报 `Key was rejected by service`**
Secure Boot 开着且 MOK 证书没注册（刷 BIOS 会清 MOK）。按上面「安装 → 2」重新排队 MOK 并重启注册。

**刷完 BIOS 后 Wi-Fi 没了（MT7922 `mt7921e: firmware own failed`）**
不是驱动坏了，是刷 BIOS 后无线芯片固件状态卡住。实测恢复步骤：

1. 正常关机
2. 拔掉充电器和所有连线/外接设备（USB、HDMI、扩展坞等）
3. 按住电源键约 1 分钟（期间机器可能自己启动、出现 logo，随后自动关闭）
4. 松手后静置约 5 分钟
5. 插上充电器，按电源键正常开机

之后 `wlan0` 会恢复；如果 `nmcli radio wifi` 仍是禁用状态，执行 `nmcli radio wifi on` 再连已保存网络。

**界面显示门控未置位 / `firmware own failed` 类似**
先确认 BIOS/EC 是 `N.1.15MRO27`/EC `2.15` 或更新；旧版 EC 不支持脉冲落盘。旧版可暂时用常驻 pin 方式（保持 `0x07C3=0x04` + 定时重写）但需要后台 daemon，不推荐长期使用。

**重启后设置还在吗？**
脉冲把上限写进 EC 存储区 `0x087F`，断电/重启保持；只有电池彻底耗尽才可能丢，重新点一次锁定即可。

**Screen 黑屏/锁屏下写入安全吗？**
不要合盖或休眠时操作；GUI 写入期间用 `systemd-inhibit` 阻止休眠，失败会恢复 `0x07C3`。

## 参考资料 / References

本项目在寄存器语义、EC 访问方式和固件版本判断上参考了以下公开资料：

- **Leo-stro/mechrevo-charge-limit**（Windows 版实现，寄存器与脉冲流程来源，MIT）
  - README: <https://github.com/Leo-stro/mechrevo-charge-limit>
  - 技术笔记: <https://github.com/Leo-stro/mechrevo-charge-limit/blob/main/docs/FINDINGS.md>
  - Windows GUI 原文件: <https://github.com/Leo-stro/mechrevo-charge-limit/blob/main/%E7%94%B5%E6%B1%A0%E5%85%85%E7%94%B5%E4%B8%8A%E9%99%90.pyw>
- **w568w — My Battery Charging Limit Fix for the MECHREVO Wujie 14XA**（EC 固件门控逻辑逆向、EC 2.08/2.12 修复说明、EC 固件反汇编线索）
  - <https://gist.github.com/w568w/957976b59906e0ce5d6c13ad342e1593>
  - 固件镜像/反汇编资料: <https://github.com/minortex/GX4HRXL-firmware>
- **mattcarvercom/mechctl**（Linux 通过 `acpi_call` 调 `\_SB.INOU.ECRR/ECRW`、`flock`、安全状态机参考）
  - <https://github.com/mattcarvercom/mechctl>
  - EC 笔记: <https://github.com/mattcarvercom/mechctl/blob/main/docs/ec-notes.md>
- **faintonce/open-revo**（OpenRevo 控制中心；`battery-hardware-limit` 插件记录了 Pulse/pin 两种模式及旧固件不落盘现象）
  - <https://github.com/faintonce/open-revo>
  - 插件源码: <https://github.com/faintonce/open-revo/blob/main/plugins_sample/webview2/battery-hardware-limit/index.html>
- **losewayy/uniwill-ec-charge-limit**（WMI mailbox `AcpiTest_MULong` 读写 `0x087F` 的资料、ROMID pin 方案对比）
  - <https://github.com/losewayy/uniwill-ec-charge-limit>
  - 调研记录: <https://github.com/losewayy/uniwill-ec-charge-limit/blob/main/docs/RESEARCH.md>
  - WMI 存储区脚本: <https://github.com/losewayy/uniwill-ec-charge-limit/blob/main/tools/wmi_stored_limit.ps1>
- **m20191201/mechrevo-wujie15xa-wiki**（WUJIE15XA Arch Linux 兼容指南，确认主板 `WUJIE15-GX5HRXG` 和 BIOS 版本线索）
  - <https://github.com/m20191201/mechrevo-wujie15xa-wiki>
- **YYplus/Mechrevo-BIOS**（机械革命 BIOS/EC 归档，N.1.15MRO27 / N.1.14MRO50 官方下载链接与校验值）
  - <https://github.com/YYplus/Mechrevo-BIOS>
  - N.1.15MRO27 提交记录: <https://github.com/YYplus/Mechrevo-BIOS/issues/8>
  - 无界 14XA 条目: <https://github.com/YYplus/Mechrevo-BIOS/tree/main/models/%E6%97%A0%E7%95%8C14XA-8845HS>
- **Linux 内核 uniwill-laptop 驱动文档**（`charge_types` / `charge_control_end_threshold` / CVE-2026-64143 防护说明）
  - <https://docs.kernel.org/admin-guide/laptops/uniwill-laptop.html>
  - 驱动源码: <https://github.com/torvalds/linux/blob/master/drivers/platform/x86/uniwill/uniwill-acpi.c>
- **tuxedocomputers/tuxedo-drivers**（Uniwill 充电档位 `0x07A6` 与 `charging_profile` 的交叉参考）
  - <https://github.com/tuxedocomputers/tuxedo-drivers>
- **ArchWiki — Mechrevo WUJIE14X**（同平台机型 Linux 兼容参考）
  - <https://wiki.archlinux.org/title/Mechrevo_WUJIE14X>

## 致谢

感谢以上项目作者和社区（Leo-stro、w568w、mattcarvercom、faintonce/open-revo、losewayy、m20191201、YYplus 等）公开的逆向记录、代码和固件资料；没有这些资料本项目无法定位到 `0x07B9/0x07C3/0x087F` 这套脉冲写入机制。

## License

MIT，见 [LICENSE](LICENSE)。
