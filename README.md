# Antigravity Skill Launcher（双栏分类命令面板）

独立运行的 Windows 桌面悬浮命令面板（不修改 Antigravity 本体文件），专为解决在 Google Antigravity 对话框中安装过多 Skill / 插件后原生 `/` 列表单列过长、难以查找的问题而设计。

在 Antigravity 对话框中快速连按两次斜杠 **`//`**（或按 **`Alt + /`**），即在输入框正上方弹出双栏 Skill 分类面板，选好后按 `Enter` 自动转换为原生带超链接的蓝色胶囊。

![Preview](preview.png)

## 核心功能

- **双击 `//` 精准呼出**：仅当 `Antigravity.exe` 处于前台焦点窗口时生效；内置 `https://`、`C://` 冒号后防误触保护；自动收起原生 `/` 弹窗并清理首个 `/`，锚定在对话框正上方。
- **常用置顶与智能分类**：左侧竖向分类栏包含 `全部`、⭐ **`常用`**、`内置命令`、`学术写作`、`文献检索`、`前端调试`、`系统工具`、`其他技能`，支持新建自定义分类、单条更改分类与单条停用。
- **刷新按钮**：点击顶栏「刷新」或按 `R`，即时重新扫描 `~/.gemini/config/skills/`、`~/.gemini/config/plugins/`、`~/.gemini/antigravity/builtin/skills/` 及额外配置的项目 `.agents/skills/`。
- **开启 / 关闭总开关**：顶栏开关与系统托盘菜单双向同步，可随时一键暂停或恢复双击 `//` 监听。
- **自动转为原生蓝色胶囊**：`Enter` 通过 `KEYEVENTF_UNICODE` 激活 Antigravity 原生 `/` 补全并用 `Tab` 确认，直接生成带超链接的原生蓝色胶囊（完整支持普通 Skill 与 `/plan`、`/compact` 等内置命令）；`Shift + Enter` 可直接插入完整技能引导语；`Space` 可内嵌预览 `SKILL.md`。

## 安装与运行

1. 环境要求：Windows 10/11 + Python 3.10+
2. 安装依赖：
   ```bash
   pip install -r requirements.txt
   ```
3. 启动方式：
   - **已与 Antigravity 完全关联启动（推荐）**：通过 `~/.gemini/config/mcp_config.json` 注册了零工具轻量生命周期桥接器 `mcp_bridge.py`；每次打开或重启 Antigravity 时自动拉起悬浮启动器，关闭 Antigravity 时自动退出，零模型工具开销。
   - **手动无黑框启动**：双击 `launch.vbs`（或运行 `launch.bat`）
   - **立即弹出预览窗口**：`python app.py --show`

## 快捷键

| 快捷键 | 功能 |
| :--- | :--- |
| `//`（双击）或 `Alt + /` | 在 Antigravity 输入框正上方呼出面板 |
| `↑` / `↓` 或鼠标悬停 | 上下选择 Skill（悬停行自动展开「分类 / 预览 / 停用」） |
| `Tab` / `Shift + Tab` | 切换左侧分类 |
| `Enter` | 将选中 Skill 转为原生蓝色胶囊上屏（无论搜索栏是否为空） |
| `Backspace` | 搜索有字符时删除字符；**搜索栏为空时关闭面板** |
| **单击列表行** | 直接将选中 Skill 转为原生蓝色胶囊上屏 |
| `Shift + Enter` | 插入完整技能调用引导语 |
| `Space` | 预览 / 关闭 `SKILL.md` 说明 |
| `F` | 加入 / 移出「常用」分类 |
| `R` | 刷新扫描磁盘上的全部 Skill |
| `Esc` | 关闭面板 |

---

## 🙏 社区求助 / Help Wanted

目前 Google Antigravity 的官方插件（MCP Apps / Sidecar UI）仅支持挂载在右侧辅助面板或左侧全局视图，尚未开放替换或注入对话框 `/` 弹出菜单的官方接口。因此本项目目前采用 **「Windows 桌面级位置跟随浮窗 + 低级键盘钩子 + `SendInput` 触发原生补全」** 的外部方案，在不修改客户端安装文件的前提下实现接近原生的双栏体验。

**真诚向各位开发者与开源社区求助：**
- **能否做出一个直接原生集成/注入 Antigravity（不依赖外部 Python 悬浮窗）、在对话框输入 `/` 时即可直接使用的插件或扩展方案？**
- 如果你有更好的 Electron / 客户端扩展思路、或者知道 Antigravity 更优雅的原生扩展点，非常欢迎提 **Issue / PR / Discussion** 一起完善！

---

*Currently Antigravity's official plugin APIs do not allow replacing the composer's native `/` popup, so this project uses an external Windows overlay + low-level keyboard hook as a non-invasive workaround. **Help Wanted:** Can anyone build a plugin or extension that natively integrates/injects directly into Antigravity's composer `/` menu so users can use this categorized two-pane palette natively without an external desktop launcher? PRs, issues, and ideas are warmly welcomed!*
