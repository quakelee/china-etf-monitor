#!/usr/bin/env python3
"""管理当前 macOS 用户的看板登录项。仅在 launchd 与看板进程一致时报告成功。"""

import json, os, plistlib, re, shutil, signal, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

label = "local.etfboard.agent"
base = Path.home() / "Library/Application Support/LocalETFBoard"
plist = Path.home() / "Library/LaunchAgents" / (label + ".plist")
folder = Path(__file__).resolve().parent
domain = f"gui/{os.getuid()}"
target = domain + "/" + label
address = "http://127.0.0.1:8717/"
pidfile = base / "direct.pid"


def ctl(*args):
    return subprocess.run(["/bin/launchctl", *args], text=True, capture_output=True)


def job():
    result = ctl("print", target)
    if result.returncode:
        return False, None
    match = re.search(r"^\s*pid = (\d+)\s*$", result.stdout, re.M)
    return True, int(match.group(1)) if match else None


def status():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            address + "api/status", timeout=2
        ) as r:
            obj = json.load(r)
        if obj.get("service") == "LocalETFBoard":
            return obj
    except (OSError, ValueError):
        pass
    return {}


def listening():
    out = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-iTCP:8717", "-sTCP:LISTEN", "-Fp"],
        text=True,
        capture_output=True,
    )
    return {
        int(line[1:]) for line in out.stdout.splitlines() if re.fullmatch(r"p\d+", line)
    }


def managed():
    registered, pid = job()
    return bool(
        registered and pid and status().get("pid") == pid and listening() == {pid}
    )


def owns_direct(pid):
    if (
        not pid
        or pid <= 1
        or not pidfile.exists()
        or pidfile.read_text().strip() != str(pid)
    ):
        return False
    if status().get("pid") != pid or listening() != {pid} or job()[1] == pid:
        return False
    files = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-Fn"],
        text=True,
        capture_output=True,
    )
    return "n" + str(base / "data/etf.sqlite3") in files.stdout.splitlines()


def stop_direct(pid):
    if not owns_direct(pid):
        raise RuntimeError("无法核对临时服务身份，保留原进程。")
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        if pid not in listening():
            pidfile.unlink(missing_ok=True)
            return
        time.sleep(0.15)
    raise RuntimeError("临时进程未退出，请检查端口。")


def wait_healthy(exclude=None):
    for _ in range(100):
        registered, pid = job()
        if registered and pid and pid != exclude and managed():
            print("已验证 launchd 和 8717 端口均由看板进程", pid, "提供服务。")
            print(address)
            return pid
        time.sleep(0.25)
    raise RuntimeError("未通过进程一致性检查，请查看 " + str(base / "startup.log"))


def start():
    if managed():
        print("登录项已加载，端口与服务进程一致。")
        return
    old = status().get("pid")
    loaded, pid = job()
    if old and old != pid and not owns_direct(old):
        raise RuntimeError("8717 上的进程无法安全识别，未停止任何进程。")
    if not old and not loaded and listening():
        raise RuntimeError("8717 已有其他监听进程，未做改动。")
    if not loaded:
        if not plist.exists():
            raise RuntimeError("缺少启动项，请先安装。")
        r = ctl("bootstrap", domain, str(plist))
        if not job()[0]:
            raise RuntimeError(
                f"加载失败（{r.returncode}） {r.stderr.strip()}。保留现有服务；请从本机 Finder 双击「修复并验证自启动.command」。"
            )
    if old and old != job()[1]:
        # 注册后等待新进程启动。新程序会等待旧进程释放端口。
        for _ in range(50):
            if job()[1]:
                break
            time.sleep(0.2)
        if not job()[1]:
            raise RuntimeError("登录项未能启动，已保留原服务。")
        stop_direct(old)
    if not job()[1]:
        ctl("kickstart", target)
    wait_healthy()


def stop():
    if job()[0]:
        r = ctl("bootout", target)
        if r.returncode and job()[0]:
            raise RuntimeError(r.stderr)
        for _ in range(50):
            if not job()[0] and not status():
                break
            time.sleep(0.2)
    pid = status().get("pid")
    if pid:
        stop_direct(pid)


def config():
    return dict(
        Label=label,
        ProgramArguments=[
            sys.executable,
            "-B",
            "-u",
            str(base / "server.py"),
            "--launch-agent",
        ],
        WorkingDirectory=str(base),
        RunAtLoad=True,
        KeepAlive=True,
        ThrottleInterval=15,
        ProcessType="Background",
        StandardErrorPath=str(base / "startup.log"),
    )


def install():
    os.umask(0o077)
    base.mkdir(parents=True, exist_ok=True)
    plist.parent.mkdir(parents=True, exist_ok=True)
    for f in ("server.py", "market.py", "index.html", "seed.json.gz"):
        if folder != base:
            with tempfile.NamedTemporaryFile(dir=base, delete=False) as tmp:
                tmp.write((folder / f).read_bytes())
            os.replace(tmp.name, base / f)
    contents = plistlib.dumps(config())
    if not plist.exists() or plist.read_bytes() != contents:
        plist.write_bytes(contents)
    plist.chmod(0o644)
    subprocess.run(["/usr/bin/plutil", "-lint", str(plist)], check=True)


def verify():
    start()
    old = job()[1]
    print("验证系统能否重新拉起看板，网页会短暂重连。", flush=True)
    r = ctl("kickstart", "-k", target)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    wait_healthy(old)


def main():
    cmd = sys.argv[1] if len(sys.argv) == 2 else "help"
    if cmd == "install":
        install()
        start()
    elif cmd == "prepare":
        install()
    elif cmd == "verify":
        verify()
    elif cmd == "stop":
        stop()
    elif cmd == "start":
        start()
    elif cmd == "status":
        registered, pid = job()
        current = status()
        print(
            "系统已登记" if registered else "系统尚未登记",
            "· launchd PID",
            pid,
            "· 端口 PID",
            listening(),
            "· 网页 PID",
            current.get("pid"),
        )
        if not managed():
            raise SystemExit(1)
        print("服务正常", current.get("started"), current.get("asOf"))
    elif cmd == "uninstall":
        stop()
        plist.unlink(missing_ok=True)
        print("已取消自启动，保留数据库和程序。")
    else:
        print(
            "用法：python3 manage.py install / status / verify / stop / start / uninstall"
        )


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        raise SystemExit(str(e))
