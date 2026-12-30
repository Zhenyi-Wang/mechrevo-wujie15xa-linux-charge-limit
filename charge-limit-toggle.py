#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""电池充电上限（一键版，Debian/Linux，Uniwill EC via acpi_call）。

Public project: https://github.com/Zhenyi-Wang/mechrevo-wujie15xa-linux-charge-limit

- 启动时由桌面入口经 pkexec 提权（弹一次密码），界面只有一个按钮。
- 锁定：0x07B9=上限 -> 临时写 0x07C3=0x04 保持 2.5 秒让固件存入 0x087F -> 恢复 0x07C3 -> 等门控 0x0742 bit2=1。
- 解锁：0x07B9=0，同样触发一次存储 -> 等门控回落。
- 未就绪时（缺 acpi_call / Secure Boot 未注册 MOK）按钮变为“配置驱动（首次）”，
  自动装 DKMS 模块、签名并排队 MOK 证书，然后弹窗说明要手动做什么。
"""
import fcntl
import os
import secrets
import subprocess
import sys
import threading
import time

BAT = "/sys/class/power_supply/BAT0"
AC = "/sys/class/power_supply/AC0/online"
ACPI_CALL = "/proc/acpi/call"
LOCK_PATH = "/run/acpi_call.lock"
OP_LOCK = "/run/charge-limit-toggle.lock"
MODPROBE = "/usr/sbin/modprobe"
DKMS = "/usr/sbin/dkms"
MOK_CERT = "/var/lib/dkms/mok.der"
MOK_HASH = "/root/.cache/charge-limit-mok.hash"

REG_ROMID = 0x0770
REG_PLATFORM = 0x07C3
REG_GATE = 0x0742
REG_LIMIT = 0x07B9
STORE_MAGIC = 0x04
STORE_HOLD_SEC = 2.5
GATE_SETTLE_SEC = 10.0
TARGET_LIMIT = 80


# ---------------- acpi_call EC 通道 ----------------
class EcError(Exception):
    pass


def _acpi_call_raw(cmd):
    with open(LOCK_PATH, "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(ACPI_CALL, "w") as f:
                f.write(cmd)
            with open(ACPI_CALL, "r") as f:
                raw = f.read()
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
    return raw.replace("\0", "").strip()


def ec_read(reg):
    s = _acpi_call_raw("\\_SB.INOU.ECRR 0x%04x" % reg)
    if not s or s.startswith("Error"):
        raise EcError("ECRR 0x%04x 失败: %s" % (reg, s or "空返回"))
    try:
        return int(s, 16) & 0xFF
    except ValueError:
        raise EcError("ECRR 0x%04x 返回异常: %r" % (reg, s))


def ec_write(reg, val):
    s = _acpi_call_raw("\\_SB.INOU.ECRW 0x%04x 0x%02x" % (reg, val & 0xFF))
    if s.startswith("Error"):
        raise EcError("ECRW 0x%04x=0x%02x 失败: %s" % (reg, val, s))


def acpi_module_present():
    return os.path.exists(ACPI_CALL)


def try_load_acpi_call():
    """尝试加载 acpi_call。返回 (ok, 说明)。"""
    if os.path.exists(ACPI_CALL):
        return True, ""
    if not os.path.exists(MODPROBE):
        return False, "缺少 modprobe"
    r = subprocess.run([MODPROBE, "acpi_call"], capture_output=True, text=True, timeout=30)
    if os.path.exists(ACPI_CALL):
        return True, ""
    err = (r.stderr or r.stdout or "").strip().replace("\n", "；")
    return False, err or "modprobe 失败"


def module_built_for_running_kernel():
    rel = os.uname().release
    base = "/lib/modules/%s/updates/dkms" % rel
    for name in ("acpi_call.ko.xz", "acpi_call.ko.zst", "acpi_call.ko"):
        if os.path.exists(os.path.join(base, name)):
            return True
    return False


def mok_enrolled():
    if not os.path.exists(MOK_CERT):
        return False
    r = subprocess.run(["mokutil", "--test-key", MOK_CERT], capture_output=True, text=True, timeout=20)
    out = (r.stdout or "") + (r.stderr or "")
    return "already enrolled" in out.lower() or r.returncode == 0


def read_state():
    st = {"error": None, "need_setup": False, "pct": None, "status": None, "ac": None,
          "limit": None, "gate": None, "platform": None, "romid": None}
    try:
        st["pct"] = int(open(os.path.join(BAT, "capacity")).read().strip())
    except Exception:
        pass
    try:
        st["status"] = open(os.path.join(BAT, "status")).read().strip()
    except Exception:
        pass
    try:
        st["ac"] = int(open(AC).read().strip())
    except Exception:
        pass
    ok, why = try_load_acpi_call()
    if not ok:
        st["error"] = why
        st["need_setup"] = True
        return st
    try:
        st["limit"] = ec_read(REG_LIMIT) & 0x7F
        st["gate"] = (ec_read(REG_GATE) >> 2) & 1
        st["platform"] = ec_read(REG_PLATFORM)
        st["romid"] = ec_read(REG_ROMID)
    except Exception as exc:
        st["error"] = str(exc)
    return st


def _assert_gate_locked(limit):
    orig = ec_read(REG_PLATFORM)
    if orig not in (0x07, 0x04, 0x05):
        raise EcError("平台寄存器 0x07C3 当前是 %#04x，不是已知状态，为安全起见不改" % orig)
    ec_write(REG_LIMIT, limit & 0x7F)
    ec_write(REG_PLATFORM, STORE_MAGIC)
    time.sleep(0.8)
    st = ec_read(REG_GATE)
    live = ec_read(REG_LIMIT) & 0x7F
    return (st >> 2) & 1, live, ec_read(REG_PLATFORM)


def _gate_store_locked(platform_orig):
    """持有操作锁期间：临时把 0x07C3 写成 0x04 保持 2.5 秒，再恢复原值。"""
    if platform_orig in (STORE_MAGIC, 5):
        time.sleep(STORE_HOLD_SEC)
        return
    ec_write(REG_PLATFORM, STORE_MAGIC)
    try:
        time.sleep(STORE_HOLD_SEC)
    finally:
        ec_write(REG_PLATFORM, platform_orig)
        time.sleep(0.3)
        v = ec_read(REG_PLATFORM)
        if v != platform_orig:
            ec_write(REG_PLATFORM, platform_orig)
            time.sleep(0.5)
            v = ec_read(REG_PLATFORM)
            if v != platform_orig:
                raise EcError("平台寄存器 0x07C3 恢复失败，当前 %#04x（应为 %#04x），请立即手动恢复！" % (v, platform_orig))


def apply_limit(limit):
    """脉冲写入：写 0x07B9=limit → 临时 0x07C3=0x04 保持 2.5 秒 → 恢复 → 检查门控/上限。"""
    ok, why = try_load_acpi_call()
    if not ok:
        return False, "acpi_call 未加载：" + why
    if not (1 <= limit <= 100):
        return False, "上限范围应为 1~100"
    try:
        with open(OP_LOCK, "a+") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                orig = ec_read(REG_PLATFORM)
                if orig not in (0x07, 0x04, 0x05):
                    return False, "平台寄存器 0x07C3 当前是 %#04x，不是已知状态，为安全起见不改" % orig
                ec_write(REG_LIMIT, limit & 0x7F)
                _gate_store_locked(orig)
                deadline = time.time() + GATE_SETTLE_SEC
                gate = 0; live = 0
                while time.time() < deadline:
                    dead = ec_read(REG_GATE)
                    gate = (dead >> 2) & 1
                    live = ec_read(REG_LIMIT) & 0x7F
                    if gate == 1 and live == limit:
                        break
                    time.sleep(0.3)
                if gate != 1:
                    return False, "写入完成但门控未置位（0x0742=%#04x），请重试" % ec_read(REG_GATE)
                if live != limit:
                    return False, "上限被固件改成了 %d%%，没达到 %d%%" % (live, limit)
                if ec_read(REG_PLATFORM) != orig:
                    return False, "平台寄存器状态异常，请检查 0x07C3"
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)
        return True, "已锁定：充到 %d%% 停" % limit
    except Exception as exc:
        return False, "写入失败：" + str(exc)


def clear_limit():
    """脉冲清除：写 0x07B9=0 → 临时 0x07C3=0x04 保持 2.5 秒 → 恢复 → 等门控回落。"""
    ok, why = try_load_acpi_call()
    if not ok:
        return False, "acpi_call 未加载：" + why
    try:
        with open(OP_LOCK, "a+") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                orig = ec_read(REG_PLATFORM)
                if orig not in (0x07, 0x04, 0x05):
                    return False, "平台寄存器 0x07C3 当前是 %#04x，不是已知状态，为安全起见不改" % orig
                ec_write(REG_LIMIT, 0x00)
                _gate_store_locked(orig)
                deadline = time.time() + GATE_SETTLE_SEC
                gate = 1; live = 0
                while time.time() < deadline:
                    gate = (ec_read(REG_GATE) >> 2) & 1
                    live = ec_read(REG_LIMIT) & 0x7F
                    if gate == 0 and live == 0:
                        break
                    time.sleep(0.3)
                if gate == 1:
                    return False, "门控没回落（0x0742 bit2 仍为 1），电池可能还受限，请再试一次"
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)
        return True, "已解锁：电池恢复充满"
    except Exception as exc:
        return False, "写入失败：" + str(exc)


# ---------------- 首次配置（驱动签名 / MOK） ----------------
def setup_driver():
    """装包、编译签名、排队 MOK。返回 (ok, 说明或手动步骤文本, 密码)。"""
    rel = os.uname().release
    env = dict(os.environ)
    env["DEBIAN_FRONTEND"] = "noninteractive"
    if not module_built_for_running_kernel():
        r = subprocess.run(
            ["apt-get", "install", "-y", "acpi-call-dkms", "linux-headers-%s" % rel],
            capture_output=True, text=True, env=env, timeout=600)
        if r.returncode != 0:
            tail = ((r.stderr or r.stdout or "").strip().splitlines() or ["apt 失败"])[-3:]
            return False, "安装驱动包失败：" + "；".join(tail)[:300], None
        subprocess.run([DKMS, "autoinstall", "-k", rel], capture_output=True, text=True, timeout=600)
    if os.path.exists(ACPI_CALL):
        return True, "", None
    if not module_built_for_running_kernel():
        return False, "驱动模块仍未编译成功（内核 %s 可能缺少匹配的头文件）" % rel, None
    if mok_enrolled():
        ok, why = try_load_acpi_call()
        if ok:
            return True, "", None
        return False, "MOK 已登记但模块仍无法加载：" + why, None
    if not os.path.exists(MOK_CERT):
        return False, "找不到 MOK 证书 %s（DKMS 签名密钥未生成）" % MOK_CERT, None
    pw = "%08d" % (secrets.randbelow(90000000) + 10000000)
    os.makedirs(os.path.dirname(MOK_HASH), exist_ok=True)
    h = subprocess.run(["mokutil", "--generate-hash=%s" % pw], capture_output=True, text=True, timeout=20)
    if h.returncode != 0 or not h.stdout.strip():
        return False, "生成 MOK 密码哈希失败", None
    fd = os.open(MOK_HASH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(h.stdout.strip())
    imp = subprocess.run(["mokutil", "--import", MOK_CERT, "--hash-file", MOK_HASH],
                         capture_output=True, text=True, timeout=30)
    if imp.returncode != 0:
        return False, "mokutil 导入失败：" + (imp.stderr or imp.stdout or "").strip()[:200], None
    steps = (
        "驱动和签名证书已准备好，还差最后一步（需要你手动重启一次）：\n\n"
        "1. 重启电脑\n"
        "2. 开机出现 MOK management 蓝灰界面时，选「Enroll MOK」\n"
        "   （别选 Continue boot，也别选 Enroll key from disk）\n"
        "3. 看到「DKMS module signing key」后选 Continue\n"
        "4. 「Enroll the key(s)?」选 Yes\n"
        "5. 输入一次性密码：%s\n"
        "6. 选 Reboot，回到系统后重新打开本程序，直接点按钮即可\n\n"
        "如果开机没看到 MOK 界面，重启时留意别先进了 Windows。"
    ) % pw
    return False, steps, pw


# ---------------- 界面 ----------------
def run_gui():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    BG, FG, MUTED, OK, WARN, BAD = "#f5f6f8", "#222222", "#6b7280", "#15803d", "#b45309", "#b91c1c"
    win = Gtk.Window(title="电池充电上限")
    win.set_default_size(360, 200)
    win.set_resizable(False)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.set_keep_above(True)
    GLib.timeout_add(1500, lambda: win.set_keep_above(False) or False)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_margin_top(28); box.set_margin_bottom(18); box.set_margin_start(20); box.set_margin_end(20)
    win.add(box)

    status = Gtk.Label(label="读取中…")
    box.pack_start(status, False, False, 0)
    detail = Gtk.Label(label="")
    detail.set_line_wrap(True)
    detail.set_max_width_chars(42)
    box.pack_start(detail, False, False, 0)
    btn = Gtk.Button(label="读取中…")
    btn.set_size_request(280, 46)
    btn.set_margin_top(14)
    btn.set_sensitive(False)
    box.pack_start(btn, False, False, 0)

    S = {"busy": False, "mode": None, "msg": None, "msg_bad": False, "proc": None, "active": False}

    def set_label(widget, text, size=10, weight="normal", color=FG):
        widget.set_markup('<span font_desc="Sans %d" weight="%s" foreground="%s">%s</span>'
                          % (size, weight, color, GLib.markup_escape_text(text)))

    def refresh():
        if S["busy"]:
            return True
        st = read_state()
        pct = st["pct"]
        pct_txt = ("%d%%" % pct) if pct is not None else "—"
        if st.get("need_setup"):
            S["mode"] = "setup"
            S["active"] = False
            set_label(status, "限充驱动未就绪", 15, "bold", WARN)
            btn.set_label("配置驱动（首次，需要重启）")
            btn.set_sensitive(True)
            if S["msg"]:
                set_label(detail, S["msg"], 10, "normal", BAD if S["msg_bad"] else OK)
                S["msg"] = None
            else:
                set_label(detail, "当前 %s · 点按钮安装并配置签名" % pct_txt, 10, "normal", MUTED)
            return True
        if st["error"]:
            S["mode"] = "setup"
            S["active"] = False
            set_label(status, "EC 读取失败", 15, "bold", BAD)
            btn.set_label("重试")
            btn.set_sensitive(True)
            set_label(detail, st["error"][:120], 10, "normal", BAD)
            return True
        active = st["gate"] == 1 and 0 < st["limit"] <= 100
        S["mode"] = "normal"
        S["active"] = active
        if active:
            set_label(status, "已锁定 %d%%" % st["limit"], 15, "bold", OK)
            btn.set_label("解除锁定（恢复充满）")
            btn.set_sensitive(True)
            if pct is not None and pct >= st["limit"]:
                extra = "当前 %s · 已到上限，插电不再充" % pct_txt
            else:
                extra = "当前 %s · 充到 %d%% 会停" % (pct_txt, st["limit"])
        else:
            set_label(status, "未限充 · 当前 %s" % pct_txt, 15, "bold", FG)
            btn.set_label("锁定充电上限 %d%%" % TARGET_LIMIT)
            btn.set_sensitive(True)
            extra = "电池会一直充到 100%"
        if S["msg"]:
            set_label(detail, S["msg"], 10, "normal", BAD if S["msg_bad"] else OK)
            S["msg"] = None
        else:
            set_label(detail, extra, 10, "normal", MUTED)
        return True

    def show_steps_dialog(title, text):
        dlg = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, title=title)
        dlg.set_markup('<span font_desc="Sans 12" weight="bold">%s</span>' % GLib.markup_escape_text(title))
        dlg.format_secondary_text(text)
        dlg.run()
        dlg.destroy()

    def poll_proc():
        p = S["proc"]
        rc = p.poll()
        if rc is None:
            return True
        err = ""
        try:
            err = p.stderr.read().decode("utf-8", "replace").strip()
        except Exception:
            pass
        if S["mode"] == "setup":
            if rc == 0:
                S["msg"] = "配置步骤已完成，按提示重启"; S["msg_bad"] = False
            elif rc == 10:
                # helper 退出码 10：需要重启注册 MOK；详细步骤已写入 stderr
                show_steps_dialog("首次配置：还差一次重启", err)
                S["msg"] = "已排队 MOK 证书，重启完成注册后再打开"; S["msg_bad"] = False
            else:
                S["msg"] = "配置失败：" + (err.replace("\n", "；")[:160] or ("退出码 %d" % rc)); S["msg_bad"] = True
        else:
            if rc == 0:
                S["msg"] = "已解锁：电池恢复充满" if S.get("was_active") else "已锁定：充到约 80% 停"
                S["msg_bad"] = False
            else:
                S["msg"] = "失败：" + (err.replace("\n", "；")[:160] or ("退出码 %d" % rc)); S["msg_bad"] = True
        S["busy"] = False
        S["proc"] = None
        refresh()
        return False

    def launch(argv, was_active=False):
        S["busy"] = True
        S["was_active"] = was_active
        btn.set_sensitive(False)
        try:
            S["proc"] = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except Exception as exc:
            S["busy"] = False
            S["msg"] = "启动失败：%s" % exc; S["msg_bad"] = True
            refresh()
            return

        def wait():
            S["proc"].wait()
            GLib.idle_add(poll_proc)
        threading.Thread(target=wait, daemon=True).start()

    def on_click(_b):
        if S["busy"]:
            return
        if S["mode"] == "setup":
            btn.set_label("正在配置，请稍候…")
            set_label(detail, "安装/编译/签名可能需要一两分钟…", 10, "normal", MUTED)
            launch(["/usr/bin/python3", os.path.abspath(__file__), "--setup"])
        elif S["mode"] == "normal":
            was_active = S["active"]
            btn.set_label("正在写入固件，等约 10 秒…")
            set_label(detail, "别关机 / 别合盖", 10, "normal", MUTED)
            cmd = ["--do-unlock"] if was_active else ["--do-lock", str(TARGET_LIMIT)]
            launch(["/usr/bin/systemd-inhibit", "--what=sleep:handle-lid-switch", "--mode=block",
                    "--who=charge-limit-toggle", "--why=写入 EC 充电上限",
                    "/usr/bin/python3", os.path.abspath(__file__)] + cmd, was_active=was_active)
        else:
            S["msg"] = None
            refresh()

    btn.connect("clicked", on_click)
    win.connect("destroy", Gtk.main_quit)
    refresh()
    GLib.timeout_add(4000, refresh)
    win.show_all()
    Gtk.main()


def cli_setup():
    ok, text, pw = setup_driver()
    if ok:
        print("驱动已就绪")
        return 0
    if pw:
        print(text, file=sys.stderr)
        return 10
    print(text, file=sys.stderr)
    return 1


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--do-lock":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else TARGET_LIMIT
        ok, msg = apply_limit(n)
        print(msg, file=sys.stdout if ok else sys.stderr)
        sys.exit(0 if ok else 1)
    if len(sys.argv) >= 2 and sys.argv[1] == "--do-unlock":
        ok, msg = clear_limit()
        print(msg, file=sys.stdout if ok else sys.stderr)
        sys.exit(0 if ok else 1)
    if len(sys.argv) >= 2 and sys.argv[1] == "--status":
        st = read_state()
        print({k: st[k] for k in ("pct", "limit", "gate", "platform", "romid", "ac", "error", "need_setup")})
        sys.exit(0 if not st["error"] else 1)
    if len(sys.argv) >= 2 and sys.argv[1] == "--setup":
        sys.exit(cli_setup())
    run_gui()
