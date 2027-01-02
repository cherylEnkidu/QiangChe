#!/usr/bin/env python3
"""Schedule one Return to the WeChat instance selected at startup."""

import argparse
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

CONFIG_PATH = Path(__file__).resolve().with_name("config.local.json")
DEFAULT_LEAD_MS = 80
WECHAT_ID = "com.tencent.xinWeChat"


def milliseconds(text):
    value = int(text)
    if not -sys.maxsize - 1 <= value <= sys.maxsize:
        raise ValueError("提前量超出整数范围。")
    return value


def load_config() -> dict:
    try:
        with CONFIG_PATH.open(encoding="utf-8") as stream:
            data = json.load(stream)
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError):
        sys.exit("无法读取本地配置，请检查 config.local.json。")
    if not isinstance(data, dict):
        sys.exit("请检查 config.local.json 的格式。")
    # An explicit saved default takes priority after upgrading a legacy installation.
    data.setdefault("default", data.pop("home", DEFAULT_LEAD_MS))
    data.pop("work", None)
    for key in ("default", "dynamic"):
        if key not in data:
            continue
        if type(data[key]) is not int:
            sys.exit(f"请检查 config.local.json 中的 {key} 整数毫秒值。")
        try:
            milliseconds(data[key])
        except ValueError:
            sys.exit("提前量超出整数范围。")
    return data


def save_default(ms: int, *, dynamic=False) -> None:
    config = load_config()
    config["dynamic" if dynamic else "default"] = ms
    stream = tempfile.NamedTemporaryFile(mode="w", dir=CONFIG_PATH.parent, delete=False,
                                         prefix=".auto-enter-")
    path = Path(stream.name)
    try:
        with stream:
            json.dump(config, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(path, CONFIG_PATH)
    finally:
        path.unlink(missing_ok=True)


def parse_target(text: str, now=None) -> float:
    """Explicit hours are today, with 00:00 denoting the next midnight."""
    if not re.fullmatch(r"(?:[01]?[0-9]|2[0-3])(?::00)?", text):
        raise ValueError("请输入 24 小时制整点，例如 16 或 16:00。")
    now = now or datetime.datetime.now()
    hour = int(text.split(":")[0])
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0, fold=0)
    if hour == 0:
        target += datetime.timedelta(days=1)
    stamp = target.timestamp()
    if datetime.datetime.fromtimestamp(stamp) != target:
        raise ValueError("当天没有这个整点。")
    if stamp <= now.timestamp():
        raise ValueError("目标时间已过。")
    return stamp


def next_hour(now=None) -> float:
    now = now or datetime.datetime.now()
    return now.replace(minute=0, second=0, microsecond=0).timestamp() + 3600


def clock_text(timestamp):
    return datetime.datetime.fromtimestamp(timestamp).strftime("%H:%M:%S.%f")[:-3]


def prepare_macos_return():
    import Quartz
    from AppKit import NSRunningApplication

    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_(WECHAT_ID)
    if len(apps) != 1:
        sys.exit("请只打开一个 Mac 微信客户端，并选好会话。")
    app = apps[0]
    pid = app.processIdentifier()
    if pid <= 0 or app.isTerminated():
        sys.exit("微信已退出。")
    if not Quartz.CGPreflightPostEventAccess():
        sys.exit("请在 macOS 辅助功能中授权运行脚本的终端，再重新打开终端。")
    down = Quartz.CGEventCreateKeyboardEvent(None, 36, True)
    up = Quartz.CGEventCreateKeyboardEvent(None, 36, False)
    if down is None or up is None:
        sys.exit("无法创建回车事件。")
    for event in (down, up):
        Quartz.CGEventSetFlags(event, 0)
    post = Quartz.CGEventPostToPid
    stamp = Quartz.CGEventSetTimestamp

    def press():
        if app.isTerminated():
            sys.exit("微信已退出，未发送回车。")
        stamp(down, time.monotonic_ns())
        post(pid, down)
        pressed = time.time()
        stamp(up, time.monotonic_ns())
        post(pid, up)
        return pressed, time.time()

    return press


def wechat_lead(target):
    probe = Path(__file__).resolve().parent / "macOS_App_Source" / "wechat-rtt.sh"
    print("将在触发前约 10 秒开始动态测速…", flush=True)
    time.sleep(max(0, target - time.time() - 10))
    count = max(1, min(10, int(target - time.time() + 0.25)))
    try:
        result = subprocess.check_output(["/bin/bash", str(probe), str(count)], timeout=count + 3)
        lead = int(result)
        if not 0 <= lead <= 15:
            raise ValueError
        return lead
    except (OSError, subprocess.SubprocessError, ValueError):
        sys.exit("动态测速失败，未发送回车。")


def countdown(fire):
    if fire <= time.time():
        sys.exit("补偿后的触发时间已过。")
    while True:
        remaining = fire - time.time()
        if remaining <= 0:
            if remaining <= -0.25:
                sys.exit("系统错过了触发时刻，已停止。")
            return
        if remaining > 0.2:
            print(f"\r剩余 {remaining:.1f} 秒   ", end="", flush=True)
            time.sleep(min(0.1, remaining - 0.2))


def main():
    parser = argparse.ArgumentParser(description="在指定整点向微信投递一次回车。用 set 80 或 set dynamic 10 单独保存提前量。")
    if sys.argv[1:2] == ["set"]:
        dynamic = sys.argv[2:3] == ["dynamic"]
        if len(sys.argv) != (4 if dynamic else 3):
            parser.error("例如 python3 auto_enter.py set 80 或 set dynamic 10")
        try:
            save_default(milliseconds(sys.argv[-1]), dynamic=dynamic)
        except (OSError, ValueError):
            parser.error("保存失败，请检查整数毫秒值及目录权限。")
        print("已保存动态测速提前量。" if dynamic else "已保存默认提前量。")
        return
    targets = parser.add_mutually_exclusive_group(required=True)
    targets.add_argument("-t", "--target", help="今天的整点，例如 16 或 16:00，00 表示下一个午夜")
    targets.add_argument("-n", "--next", action="store_true", help="下一个整点")
    parser.add_argument("-l", "--lead-ms", type=milliseconds, help="修改并保存所选模式的提前量（毫秒）")
    parser.add_argument("--dynamic", "--wechat-rtt", action="store_true", help="动态测速，在输入值上加测速补偿")
    parser.add_argument("--dry-run", action="store_true", help="仅调试，不发按键、不更改默认值")
    args = parser.parse_args()
    try:
        target = next_hour() if args.next else parse_target(args.target)
    except ValueError as exc:
        parser.error(str(exc))
    if not args.dry_run and sys.platform != "darwin":
        parser.error("实发仅支持 Mac 微信。")

    lead = args.lead_ms
    if lead is None:
        config = load_config()
        lead = config.get("dynamic", 0) if args.dynamic else config["default"]
    fire = target - lead / 1000
    if fire <= time.time():
        parser.error("补偿后的触发时间已过。")
    try:
        clock_text(fire)
    except (OverflowError, ValueError, OSError):
        parser.error("触发时间超出系统支持范围。")
    if args.lead_ms is not None and not args.dry_run:
        try:
            save_default(lead, dynamic=args.dynamic)
        except OSError:
            parser.error("无法保存提前量，请检查目录权限。")
    if not args.dry_run:
        try:
            press = prepare_macos_return()
        except ImportError as exc:
            parser.error(f"按键组件加载失败：{exc}")
    print("目标整点", datetime.datetime.fromtimestamp(target).strftime("%H:%M"))
    if args.dynamic:
        measured = wechat_lead(fire)
        print(f"动态测速 · 基础提前量 {lead} ms，测速补偿 {measured} ms")
        lead += measured
        fire = target - lead / 1000
    print(f"提前量 {lead} ms，计划触发 {clock_text(fire)}")
    countdown(fire)
    if args.dry_run:
        print("\n模拟触发时间", clock_text(time.time()))
    else:
        down, up = press()
        print(f"\n微信回车按下 {clock_text(down)}，释放 {clock_text(up)}")


if __name__ == "__main__":
    main()
