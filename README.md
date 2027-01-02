# 抢车助手

在指定整点向 Mac 微信投递一次 Return。开始前请打开一个微信客户端、选好会话并准备好内容。程序只锁定微信进程，不识别联系人。定时期间不要切换会话。微信退出后，即使重新打开，原任务也不会改投新进程或前台应用。

## Mac 应用

从 [GitHub Releases](https://github.com/cherylEnkidu/QiangChe/releases) 下载适用于 Apple 芯片 Mac 的 ZIP，在自己的可写目录解压。下载版使用本地临时签名，未经 Apple 公证。也可以按下方步骤在本机从源码构建。

打开 `抢车助手.app`，选择 24 小时制整点，例如 `16:00`。窗口初始选中下一个整点。已过的整点会提示重新选择，`00:00` 表示下一个午夜。

- **默认**沿用旧版的「家里」提前量。全新安装初值为 80 毫秒。输入整数就会自动保存。正数提前，负数延后，0 准点。
- **动态测速**单独保存一个基础提前量，初值为 0 毫秒。程序在扣除基础提前量后的时刻前约 10 秒开始测量微信 RTT，再加上 0 至 15 毫秒的测速补偿。例如输入 20 毫秒，测速补偿为 6 毫秒，实际提前 26 毫秒。无法取得任何样本时停止。

点「开始定时」，首次使用时按系统提示开启辅助功能权限。倒计时期间可在窗口内取消。系统错过触发时间至少 250 毫秒时停止。显示的结果是本机投递时间，无法确认对方收到的时间。

## 命令行

脚本和应用共用项目目录中的 `config.local.json`。应用留在项目根目录或 `build/` 中即可读取同一份配置。两种模式分别使用 `default` 和 `dynamic`，修改时互不覆盖。旧版配置缺少 `default` 时读取 `home`，保存时移除旧的 `home` 和 `work` 字段。

```sh
python3 auto_enter.py set 80                     # 只保存默认值，不启动定时
python3 auto_enter.py set dynamic 20             # 只保存动态测速的基础提前量
python3 auto_enter.py -t 16:00 --dry-run        # 用保存的默认值模拟
python3 auto_enter.py -n --dynamic --dry-run    # 下一个整点，采样但不发按键
```

实发时去掉 `--dry-run`。使用 `-l` 可在实发时修改并保存当前模式的提前量。旧命令 `--wechat-rtt` 仍可用于动态测速。调试模式下 `-l` 只影响本次计算。目标只接受小时或整点，如 `16` 或 `16:00`。

## 安装与离线检查

首次安装运行 `python3 scripts/install_config.py --check`。全新安装用 `--init`，有旧安装时先按 [迁移说明](AGENTS.md) 备份。命令行实发需在 Mac 上用虚拟环境安装 `requirements.txt`，图形版无需 Python 按键依赖。

```sh
python3 -m unittest discover -s tests
bash macOS_App_Source/build.sh
codesign --verify --strict build/抢车助手.app
build/抢车助手.app/Contents/MacOS/抢车助手 --self-check
swiftc macOS_App_Source/Schedule.swift tests/ScheduleTests.swift -o build/ScheduleTests
build/ScheduleTests
```
