# SnipLite AI 协作规则

本文件供在本仓库工作的 AI 会话阅读。多个 AI 会话可能共享同一个本地目录和 Git 仓库，必须遵守以下纪律。

## Git 提交纪律（多会话共享工作区）

1. 提交前先执行 `git status` 和 `git diff --stat`，确认改动范围。
2. 只 `git add` 本次任务实际修改的文件；**禁止** `git add -A`、`git add .`、`git commit -a`，避免把其他会话未提交的 WIP 一起打包。
3. 发现不属于当前任务的未提交改动时，不要提交、不要还原、不要删除，先向用户说明并确认。
4. 不要在其他会话可能正在使用的工作目录里切换分支；需要并行开发时，用 `git worktree add <目录> -b <分支>` 隔离工作区。
5. 提交信息只描述本次改动，按 `feat/fix/docs/chore` 等前缀书写。
6. 以下操作必须得到用户明确同意后才能执行：`git push`、`git push --force`、`git reset`、`git rebase` 改写已推送历史、删除分支或文件。
7. 合并分支、删除分支按用户指令执行；合并前确认工作区干净、目标分支无未合入提交。

## 运行与验证

- 运行环境：Python 3.13 + PySide6，用本机已装此环境的解释器启动（Windows 上 `py -3` 或该解释器的完整路径）。
- 启动：`python main.py`。
- 改动后至少执行 `python -m py_compile <改动文件>`；`tests/` 下的脚本可设置 `QT_QPA_PLATFORM=offscreen` 后直接运行。
- 配置位于 `%APPDATA%\SnipLite\config.json`；多实例并行调试时用独立的 `APPDATA` 目录隔离。
