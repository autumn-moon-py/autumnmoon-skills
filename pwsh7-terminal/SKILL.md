---
name: "pwsh7-terminal"
description: "项目终端命令强制使用 PowerShell 7（pwsh）。凡涉及PowerShell 命令（tasks.json、ps1 脚本、进程管理、终端操作）时调用，禁止回退到 Windows PowerShell 5.1（powershell）与 cmd.exe。"
---

# PowerShell 7（pwsh）终端规范

## 为什么

- 本项目默认环境为 Windows，本机已安装 PowerShell 7，完整路径 `C:\Program Files\PowerShell\7\pwsh.exe`。
- Windows 自带的 `powershell` 是 5.1 版本，与 7 在语法、编码、命令解析、转义行为上存在差异，容易引发隐蔽的兼容性问题。
- 项目基准 AGENTS.md 已规定：终端命令必须使用 PowerShell 7 执行，禁止 `cmd.exe` 与 Windows PowerShell 5.1。

## 强制规则

1. 所有涉及 PowerShell 的终端命令、脚本、tasks.json 命令一律使用 `pwsh`：
   - 完整路径：`C:\Program Files\PowerShell\7\pwsh.exe`
   - 若 PATH 已配置，可直接使用命令 `pwsh`。
2. 禁止使用以下任何形式：
   - `powershell` / `powershell.exe`（Windows PowerShell 5.1）
   - `cmd.exe` / `command.exe`
3. 在 `.vscode/tasks.json`、`.vscode/launch.json`、`.ps1` 脚本、CI 配置中编写命令时，同样必须使用 `pwsh`，不得出现 `powershell` 字样。

## 用法示例

### 直接执行单条命令

```powershell
pwsh -NoProfile -Command "Get-Process axj_ptool -ErrorAction SilentlyContinue"
```

### 在 tasks.json 中杀死残留进程（preLaunchTask 场景）

```json
{
    "label": "kill-axj_ptool",
    "type": "shell",
    "command": "C:\\Program Files\\PowerShell\\7\\pwsh.exe -NoProfile -Command \"Stop-Process -Name axj_ptool -Force -ErrorAction SilentlyContinue; exit 0\"",
    "presentation": {
        "reveal": "silent",
        "panel": "shared",
        "close": true
    },
    "problemMatcher": []
}
```

### 验证版本

```powershell
pwsh -NoProfile -Command "$PSVersionTable.PSVersion"
```

## 转义与编码注意事项

- 外层 shell（如 pwsh 或 VS Code 任务）会在双引号字符串内展开 `$变量` 与 `$_`，向 `pwsh -Command` 传参时应使用单引号包裹整个内层命令，避免变量被外层抢先展开。
- 需要向 `pwsh -Command` 内层传双引号字符串时，复杂逻辑建议先写成 `.ps1` 脚本文件再执行，避免转义地狱。
- 禁止把旧版 `powershell` 的转义习惯直接套用到 `pwsh`；遇到解析错误优先改用脚本文件方式。

## 执行前自检

- 命令中出现 `powershell`（不带 7）或 `cmd` 时，立即改为 `pwsh`。
- 不确定是否真的在使用 7，先执行 `pwsh -NoProfile -Command "$PSVersionTable.PSVersion"` 确认主版本大于等于 7。
