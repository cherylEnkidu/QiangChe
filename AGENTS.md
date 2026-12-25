# Auto-Enter 安装与维护指南

## Project Overview

这是一个本地定时回车工具。它在指定时刻向窗口投递一次 Return。用户事先在目标应用中准备好预约内容或消息。项目没有登录服务、预约 API、任务数据库或常驻调度器。

| 路径 | 职责 |
| --- | --- |
| `auto_enter.py` | Python CLI、预设读写、倒计时、macOS Quartz 或其他桌面的 PyAutoGUI 投递 |
| `requirements.txt` | 实发依赖。macOS 另需 Quartz 和 AppKit 的 Python 绑定 |
| `config.example.json`、`config.local.json` | 通用预设模板和当前安装的私有副本 |
| `scripts/install_config.py` | 检测旧版、备份及初始化，使用 Python 标准库 |
| `macOS_App_Source/` | SwiftUI 界面、应用描述、构建脚本及由 CLI 和 GUI 共用的 RTT 采样脚本 |
| `tests/test_release.py` | 使用临时目录、虚构预设和模拟时钟的离线测试 |

以下 shell 命令适用于 macOS。Python 模拟倒计时也能在没有图形桌面的环境运行。其他 Unix 桌面的实发依赖 PyAutoGUI 的图形后端。GUI、微信定向投递和 RTT 探测需要 macOS。

## Fresh Installation

1. 执行 `uname -s`、`uname -m`、`git --version`、`python3 --version`。macOS 再查 `sw_vers -productVersion` 和 `xcode-select -p`。CLI 使用 Python 3.8 或更新版本，优先使用仍受支持的 Python。GUI 要求 macOS 11 或更新版本、兼容本机架构的 Swift 编译器及 macOS SDK。用 `xcrun --find swiftc`、`xcrun --show-sdk-path` 和 `command -v codesign` 核实。缺少 Apple 命令行工具时执行 `xcode-select --install`，等待系统安装完成再复查。若已有 Homebrew，可用 `brew install python` 补齐 Python，也可使用 python.org 的 macOS 安装包。其他系统使用对应包管理器安装 Git、Python 3、venv 和桌面依赖。
2. 从用户提供的 GitHub 仓库链接或仓库页面 Code 菜单取得 HTTPS 地址，设为 shell 变量 `REPO_URL`。检查目标目录。已是同一仓库时按更新流程操作，旧下载目录按迁移流程操作。选择空的新目录并运行以下命令。

   ```sh
   git clone "$REPO_URL" AutoEnter-Git
   cd AutoEnter-Git
   python3 scripts/install_config.py --check
   ```

3. 检查结果报告旧项目文件、预设数量、当前运行进程数及本安装的配置状态。全新安装执行 `python3 scripts/install_config.py --init`。发现旧版则转下一节。私有文件已存在时工具保留原内容。检查 `git check-ignore -q config.local.json`。
4. 执行以下命令并确认所有测试通过，倒计时最终显示「模拟触发时间」。倒计时无需安装第三方包。

   ```sh
   python3 -m venv .venv
   .venv/bin/python -m unittest discover -s tests
   .venv/bin/python auto_enter.py -n --dry-run
   ```

5. 先用 `.venv/bin/python -m pip install --upgrade pip` 更新当前虚拟环境的安装器。安装 CLI 按键依赖时使用 `.venv/bin/python -m pip install -r requirements.txt`，随后执行 `.venv/bin/python -m pip check`。在 Mac 上运行 `.venv/bin/python -c 'import Quartz, AppKit, pyautogui'`。使用虚拟环境内解释器启动。用户确认实际投递后，可用 `.venv/bin/python auto_enter.py -n --home`，并切换到准备好的目标输入框。
6. 安装 Mac 图形版时从仓库根目录运行以下命令。确认签名校验退出成功，以及应用自检打印 `Native app ready.`。自检无需按键授权。正常启动用 `open build/AutoEnterApp.app`，用户可以设置时刻、提前量及 RTT 开关，再点击「开始定时」。

   ```sh
   bash macOS_App_Source/build.sh
   codesign --verify --strict build/AutoEnterApp.app
   build/AutoEnterApp.app/Contents/MacOS/AutoEnterApp --self-check
   ```

## Migration from Legacy Installation

旧 HTTP 下载可能只有 `auto_enter.py`、应用包或一个解压目录。旧 CLI 在当前账户的 `~/.auto_enter_config.json` 存放预设。GUI 每次打开后设置参数。

1. 将 Git 版克隆到单独目录，保留旧目录、应用、原下载和正在运行的任务。在新目录执行 `python3 scripts/install_config.py --check`。检测范围包括当前安装、`~/QiangChe`、`~/Downloads/QiangChe`、下载目录中的同名脚本或应用、用户及系统 Applications 中的同名应用，以及旧版主目录预设。自定义目录可追加 `--legacy-dir "$LEGACY_DIR"`，先将变量指向已知的旧项目目录。仅在这些位置检查项目文件。检测到 Python 定时器或打开的 GUI 后，等待任务自然完成，由用户空闲时退出 GUI，再检查进程数。工具不会终止进程。
2. 执行 `python3 scripts/install_config.py --migrate`，需要时带上同一个 `--legacy-dir`。工具将识别出的旧脚本、源码目录、应用包、预设等复制到当次独立的 `~/.auto-enter/backups/migration-*` 目录，核对文件副本，并只在当前安装缺少配置时创建权限为 0600 的 `config.local.json`。备份中的 `locations.json` 记录原位置，仅供本机恢复。旧文件仍在原处。自定义数据、启动器及其他未识别项留在原安装，切换前检查已知项目目录中是否另有需要保留的文件。
3. 核对新旧预设的完整内容（程序内比较，只输出一致性），确认 `--check` 显示已配置，分别用 `-n --home --dry-run` 和 `-n --work --dry-run` 验证。检查新 CLI、原生自检及签名后才切换快捷方式。若使用过旧 Bundle ID，系统可能需要为新构建单独授予辅助功能权限。让用户操作授权界面。
4. 遇到格式错误、多个预设内容不一致或新配置与旧配置冲突时，保留各文件并在本地确认应采用哪一份。脚本拒绝覆盖。若需回滚，待新进程结束后重新使用旧路径和原入口。需要恢复某个文件时按私有备份清单定位，先为当前副本另做备份，再恢复所选版本。两个版本不要同时定时。不要把旧源码、整份目录或备份复制进 Git 暂存区。

## Configuration

| 配置 | 行为 |
| --- | --- |
| `-t / --target` | 本机当天的 24 小时时刻，可用 HH:MM、HH:MM:SS、HH:MM:SS.mmm。已过时刻请重新设定 |
| `-n / --next` | 自动选下一整分钟，剩余时间不足或等于 5 秒则再顺延一分钟。与显式目标同时给出时优先 |
| `-l / --lead-ms` | 单次提前毫秒数。正数提前、负数延后、零为准点。手动默认 80，显式值覆盖预设 |
| `--home`、`--work` | 每次二选一。对应私有 JSON 中的同名整数毫秒字段，两个通用初值均为 100。用 `python3 auto_enter.py set home 0` 等命令单独修改 |
| `--target-wechat` | 向当前 Mac 微信进程投递，需运行一个客户端并选定会话。默认 CLI 目标为前台输入框 |
| `--wechat-rtt` | 用 macOS nettop 读取微信连接的汇总往返时间，替代手动提前量。采样失败则停止 |
| `--rtt-stat min` 或 `avg` | 需同时开启 RTT。默认选最小 RTT，avg 使用各次有效样本均值的平均值 |
| `--extra-lead-ms` | RTT 模式下给正的自动提前量再加非负整数毫秒，自动值为零则跳过 |
| `--dry-run` | 运行倒计时并报告模拟触发，不加载按键后端。与 RTT 同用仍读取本机微信连接统计 |

RTT 模式在目标前约 10 秒启动采样，取所选 RTT 的四分之一向下取整，再减 5 毫秒，限制在 0 至 15 毫秒。少于三轮有效样本取零。Mac CLI 实发时还测量按键准备耗时，整数部分加入正的自动提前量，自动部分仍封顶 15；额外提前量在封顶后加入。

图形版使用当天 HH:mm:ss.SSS、手动提前量或 RTT 开关，向触发时的前台应用投递。CLI 的 home/work 预设仅供 CLI 使用。项目没有日期范围、角色、预约对象、账号或消息正文配置项。用户在业务应用中选择这些内容，工具只负责按键。

私有预设、环境文件、真实业务数据、数据库、日志、代理设置、缓存、迁移备份、虚拟环境及本机构建的应用均不得提交。公开模板只使用通用参数。新克隆默认不加载旧版主目录预设。

## Updating and Troubleshooting

- **更新**。先检查是否运行任务，再核对 `git status --short --branch`、`git fetch origin`、`git remote show origin` 以及当前分支的上游。确认在 main、上游正确、已追踪文件干净，私有预设已备份且受忽略。旧版若曾追踪根目录的应用包，先在旧目录外复制完整应用、校验签名并等待定时结束，首次升级优先使用并排迁移流程，避免 Git 更新删除现用应用包。常规更新执行 `git pull --ff-only`。遇到分叉或本地功能改动先比较差异，保留双方内容。更新后重装有变化的依赖，对照 `git rev-parse HEAD origin/main`，重复测试和模拟触发。图形版退出后再重新构建和自检。
- **状态和日志**。用 `python3 scripts/install_config.py --check` 检查进程数。CLI 在终端显示倒计时、模拟时间或实际投递时间，GUI 在窗口内显示状态。程序没有持久日志服务。需要诊断时用模拟模式复现，避免共享含实际时刻、用户名或连接信息的输出。
- **模拟没有触发**。检查本机日期、时区、目标格式及提前量，用 `-n -l 0 --dry-run` 复测并核对最终输出。脚本对部分已过的时刻打印提示后正常返回，单看退出码无法确认倒计时完成。
- **组件或编译错误**。用同一个虚拟环境的 Python 重查导入和 `pip check`，检查系统及解释器架构、SDK 和命令行工具，补齐后重新构建。图形版签名失败时先确认构建已退出、目录可写，再重新构建验证。
- **实际按键权限或微信探测失败**。在 Mac 的「系统设置 → 隐私与安全性 → 辅助功能」由用户授权实际使用的终端或应用，重开授权对象。在微信模式下检查客户端数量及联网状态。可用 `-n --wechat-rtt --dry-run` 只读验证采样，无法取得 RTT 时用户可选手动提前量。客户端投递时间只能说明本机调用完成。
- **配置错误**。私下备份配置，检查顶层 JSON 对象及两个预设的整数类型。在独立目录使用模板复现，确认有效后修复原文件。不得用新模板静默替换用户设置。

## Instructions for Coding Agents

主动核对环境、仓库来源、正在运行的安装、依赖和已有数据，自动完成可执行的安装、备份、迁移、调试及验证。只在需要用户提供私有配置、登录授权、系统管理员权限或选择冲突数据等重要决定时暂停。

仅读取此项目和已识别的安装位置，不遍历无关个人文件，不索取账号、密码、Cookie 或预约详情。不得上传用户配置或日志，不得未经授权修改远程仓库。更新前核对已追踪路径，忽略规则不能保护已经纳入版本控制的文件。

安装测试使用模拟时钟、虚构数据、CLI `--dry-run` 和原生 `--self-check`。不在真实输入框投递，不产生预约或消息。等待模拟触发并检查输出、核对配置、检查签名和进程，不以命令退出成功代替实际验证。
