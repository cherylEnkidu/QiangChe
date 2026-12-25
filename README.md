# 定时回车助手

在本机指定时刻投递一次 Return。命令行支持提前量预设和模拟倒计时。macOS 另提供 SwiftUI 应用、微信定向投递和基于微信 TCP 往返时间的补偿。窗口、会话和待发送内容由使用者选择。

## 安装

从本仓库的 **Code → HTTPS** 复制克隆地址，或把仓库链接交给 Codex，请它按 [AGENTS.md](AGENTS.md) 安装。曾通过 HTTP 下载脚本或应用的用户请先按该指南迁移。

```sh
git clone "$REPO_URL" AutoEnter-Git  # 先将 REPO_URL 设为复制的地址
cd AutoEnter-Git
python3 scripts/install_config.py --check
```

首次安装使用 `python3 scripts/install_config.py --init`。检测到旧版时使用 `--migrate`。预设保存在此安装目录的私有文件 `config.local.json`。可用以下命令验证倒计时，终端显示「模拟触发时间」即已完成。

```sh
python3 auto_enter.py -n --dry-run
```

## 使用

实发前按 [安装指南](AGENTS.md) 配置虚拟环境和按键依赖。以下示例均为模拟运行。正式使用时，由操作人确认目标并移除 `--dry-run`。

```sh
python3 auto_enter.py -n --home --dry-run
python3 auto_enter.py -t 12:34:56.250 -l 0 --dry-run
```

`python3 auto_enter.py set work 0` 可修改此安装的工作预设。`python3 auto_enter.py --help` 列出全部运行选项。Mac 图形界面从源码构建，启动后填写目标时刻或选择下一分钟，再手动开始。完整参数、构建命令、更新和回滚步骤见 [AGENTS.md](AGENTS.md)。
