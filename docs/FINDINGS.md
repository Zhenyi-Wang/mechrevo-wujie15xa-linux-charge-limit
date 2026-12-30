# 寄存器笔记与实测记录

## 1. 寄存器表（WUJIE15XA / WUJIE15-GX5HRXG）

通过 `acpi_call` 调 DSDT 的 `\_SB.INOU.ECRR <addr>` / `\_SB.INOU.ECRW <addr> <val>`，底层是 0xFED50000 起始的 H2RAM 窗口字节访问（0x00–0xFF 可见，0x700–0x7FF 可写，0x800+ 主机不可写/读回 `0xFF`）。

| 地址 | 含义 | 备注 |
|---|---|---|
| `0x07B9` | 实时上限 bits[6:0]，bit7 = REACHED | 可写 |
| `0x087F` | 存储上限（固件持久保存） | 0x800+ 盲区，Linux ECRR 读不到；Windows 可用 WMI mailbox `AcpiTest_MULong` 只读确认 |
| `0x07C3` | 平台值/门控状态 | 出厂 `0x07`；固件判定 `0x04`/`0x05` 为授权产品线 |
| `0x0770` | ROMID[0] | 本机 `0xFF`，永不写 |
| `0x0742` | `SUPPORT_5`，bit2 = 限充控制环路激活 | 每秒更新，锁成功后保持 `0x26`（bit2=1） |
| `0x07A6` | OEM_4 充电档位（0 长效/1 均衡/2 工作站） | 内核 `charge_types` 写这里 |
| `0x0740` | PROJECT_ID | 本机 `0x1A` |

## 2. 门控逻辑（来自 w568w 逆向）

```c
bool state_is(uint8_t v) { return xram[0x07C3] == v || xram[0x0770] == v; }
bool limit_enabled = state_is(4) || state_is(5);
if (!limit_enabled) {
    uint8_t stored = xram[0x087F] & 0x7f;
    if (stored == 0 || stored > 100) { disable_control(); return; }
}
enable_control();
store_limit();
```

固件每秒跑一次：门控成立（`0x07C3` 或 `0x0770` 为 4/5）或存储值合法（1..100）时启用控制环路，并把实时上限 `0x07B9` 抄进 `0x087F`。

## 3. 旧固件 vs 新固件实测对比

| 项目 | BIOS `N.1.14MRO15` / EC 2.1（旧） | BIOS `N.1.15MRO27` / EC 2.15（新） |
|---|---|---|
| 脉冲期间（`0x07C3=0x04`，保持 2.5–15s） | `0x07B9=0xd0`, `0x0742=0x26` | `0x07B9=0xd0`, `0x0742=0x26` |
| 恢复 `0x07C3=0x07` 后 | 约 1 秒内 `0x07B9` 回到 `0x50`、`0x0742` 回到 `0x22`，存储未落盘 | `0x07B9=0xd0`, `0x0742=0x26` 持续保持；Windows WMI 读回 `0x087F=0x50` |
| 重新锁定在 100% 满电插电状态 | 失败（同上） | 成功，门控保持 |
| 实际充到 80% | 未测通过 | 75% 插电 → 80% 停充（`Not charging`，电流 0mA） |

结论：同一套脉冲算法在旧 EC 上失败、在 EC 2.15 上成功；差异来自固件/EC，不是 Linux 与 Windows 通道差异。

## 4. 其他路线记录

- 内核 `uniwill_laptop force=1` 暴露的 `charge_types`（写 `0x07A6`）：设为 `Long_Life` 后电池仍从 74% 充到 83%+（电流 2.1A 不降），无效。
- 内核 `force=1` 隐藏了 `charge_control_end_threshold`（CVE-2026-64143 防护），禁止强行使用。
- Pin & Keep-Alive（`0x07C3` 长时间保持 `0x04` + 守护重写）在新旧固件都有效，但需要常驻服务；仅作为旧固件备用方案（OpenRevo 插件、mechctl 使用此思路）。

## 5. 安全约束

- 只在已知平台值 `0x07/0x04/0x05` 时操作，且每次恢复后回读。
- `0x07C3` 临时开门控固定 2.5 秒，恢复失败重试一次并报错；整个窗口用 `systemd-inhibit` 阻止休眠/合盖。
- 不写 `0x0770`（ROMID），不写 `0x0800+` 盲区，不改 `0x07A6`。
