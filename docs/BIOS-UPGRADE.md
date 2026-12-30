# BIOS/EC 升级说明（WUJIE15XA）

如果机器还是旧 `N.1.14MRO15` / EC `2.1`，脉冲限充无法落盘，需要先升级到 `N.1.15MRO27`（或更新）再使用本项目。

> ⚠️ **需要 Windows 系统**：机械革命官方 BIOS 升级程序是 Windows `.exe`，只能在 Windows 下运行（双系统重启到 Windows，或临时安装/借一台 Windows 环境）；不能在纯 Debian/Linux 下刷写。
>
> ⚠️ **风险自负**：刷 BIOS/EC 有变砖、无法开机、数据丢失、UEFI 设置/MOK/BitLocker/驱动异常等风险；本项目及作者不对刷机后果承担任何责任。请确认机型/固件匹配、校验 SHA256、全程插电，并先备份重要数据和恢复密钥。

## 下载

官方下载页（目前只有驱动合集，BIOS 不挂公开列表）：
`https://www.mechrevo.com/cn/products/wu-jie-15-x/downloads`

目标文件（N.1.15MRO27，同板 `WUJIE15-GX5HRXG` 测试）：

- 官方直链：`https://driver.mechrevo.com/d.mechrevo.com/driver/BIOS/HPT_QB4/GXxHXxxN115MRO27_CAP.EXE`
- GitHub 归档镜像：`https://github.com/YYplus/Mechrevo-BIOS/blob/main/models/%E6%97%A0%E7%95%8C14XA-8845HS/firmware/GXxHXxxN115MRO27_CAP.exe`
- 文件名：`GXxHXxxN115MRO27_CAP.EXE`
- 大小：`10631040` 字节
- SHA256：`32991f7a7b267b32300371ee8b571c648093797a6b3a228feb3461cd41c9e1e4`
- MD5：`1b031d8258918f70cf10da522544d628`

> 归档条目在「无界14XA」目录，但文件名 `GXxHXxx` 为通配包，15X（`GX5HRXG`）同板实测可以用 `N.1.15MRO27`；其他具体版本可到官网服务页 `https://www.mechrevo.com/cn/service/` 按序列号确认。

## 刷前准备

- 插电源，电量 > 50%，全程不断电、不合盖
- 关闭/保存任务；准备 Windows 账户密码（刷完 Windows Hello PIN 可能失效）
- 如开 BitLocker，先记好恢复密钥
- 关掉 Linux 侧任何电池限充守护/脚本，保持 `0x07C3=0x07, 0x07B9=0`（本项目的脉冲设置不会自动恢复，但别在刷写前运行它）

## 刷写

1. 进 Windows，管理员运行 `GXxHXxxN115MRO27_CAP.EXE`
2. 若提示机型/平台不匹配或版本检查失败：取消退出，不要强行继续
3. 开始后黑屏、自动重启 1–2 次均属正常，等待 10–15 分钟；中途不要按电源键/拔电
4. 进 Windows 后用 PowerShell 验证：
   ```powershell
   Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion,ReleaseDate | Format-List
   ```
   应为 `N.1.15MRO27` / 2026-02-09

异常处理：升级程序拒绝——退出即可；中途断电——保持电源、别反复重启，完全无反应可长按电源键 10 秒后插电重试一次，仍不行联系售后，不要乱刷其他型号固件。

## 刷完后 Linux 侧要处理的副作用

1. **启动顺序被重置**（可能 Windows 优先）：`sudo efibootmgr -o 0002,0003`（编号看 `efibootmgr` 实际输出），或开机按启动菜单键选 Debian
2. **MOK 证书被清空**：`mokutil --test-key /var/lib/dkms/mok.der` 显示 not enrolled，`modprobe acpi_call` 报 `Key was rejected by service`；按 README「安装 → 2」重新排队 MOK 并重启注册（DKMS 密钥文件 `/var/lib/dkms/mok.*` 仍在）
3. **MT7922 Wi-Fi 消失（`mt7921e: firmware own failed`）**：实测恢复步骤——正常关机 → 拔掉充电器和所有连线/外接设备 → 按住电源键约 1 分钟（期间机器可能自己启动、出现 logo，随后自动关闭）→ 松手静置约 5 分钟 → 插电按电源键开机。`wlan0` 回来后若 `nmcli radio wifi` 是 disabled，执行 `nmcli radio wifi on`
4. 验证 EC 版本：`cat /sys/class/dmi/id/bios_version /sys/class/dmi/id/ec_firmware_release`（期望 `N.1.15MRO27` / `2.15`）
5. 再打开本项目界面锁定 80%，用 `--status` 确认 `gate=1, platform=7, romid=255`
