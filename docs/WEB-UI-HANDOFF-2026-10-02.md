# 观鸟记录管理器 WebView2 UI 交接

> 最新交付：`dist/BirdRecorderWeb_v1.2.exe`。两份名录已按确认同种合并字段，编辑器、档案、统计采用相同结果，新旧名共用统计身份。56 项单元测试及 65 步实际程序验证通过。见 [最新交接日志](UNIFIED-CATALOGUE-FIXES-2026-11-03.md)。以下内容为历史快照。

> 2026-11-03 最新修复：两份名录已合并为候选，保护等级卡片与标签口径统一。当前 `dist/BirdRecorderWeb_v1.1.exe` 已通过 60 步验证；最新交接见 `docs/MERGED-CATALOGUE-FIXES-2026-11-03.md`。

> 2026-10-28 最新更新：已支持用户提供的 AviList CSV，11,172 个种，中文/英文/学名检索。最新程序指纹、数据保护和 54 步实际 EXE 验证见 `docs/AVILIST-HANDOFF-2026-10-28.md`。下方 10 月 2–3 日的产物与验证数字保留为历史记录。

> 2026-10-03 更新：当前版本已新增纯文字“一鸟一档”及鸟名后的国家保护/IUCN 标签。最新程序指纹与 48 步实际 EXE 验证见 `docs/SPECIES-BADGES-HANDOFF-2026-10-03.md`、`docs/SPECIES-BADGES-VERIFICATION.json`；档案实现详情见 `docs/SPECIES-PROFILE-HANDOFF-2026-10-03.md`。下文保留 2026-10-02 的交接快照，EXE 大小、哈希及当时验证数字不是最新版本。

## 当前结果

已按获批的浅色界面方案完成 Python 本地业务桥接、HTML/CSS/JavaScript 界面、WebView2 桌面入口和独立打包。新构建输出为 `dist/BirdRecorderWeb.exe`，不覆盖旧的 `dist/BirdRecorder.exe`。

新界面包括观鸟记录搜索与排序、记录查看/新增/编辑/删除、鸟种名录候选及别名去重、照片 EXIF 日期/器材导入、统计卡片、鸟种明细和累计曲线/加新柱状图。鼠标悬停显示日期、加新和累计数；记录概览显示鸟种数、最近日期和从最早记录到今天的日历天数。软件与页面统一使用像素仙八色鸫头像。底色采用暖白与浅绿；字体使用系统字体栈和 Per-Monitor V2 DPI 感知。

## 构建证据

- 构建命令：`.\build-web.ps1`
- 结果：PyInstaller 以退出码 0 完成，生成 one-file Windows GUI 程序。
- 构建环境：Python 3.10.6、PyInstaller 6.20.0、pywebview 6.2.1。
- 产物：`dist/BirdRecorderWeb.exe`，31,782,896 bytes，时间 2026-10-02 20:25:04 北京时间。已包含最新图表、概览、笔记和统一头像调整，实际启动验证通过。
- 新 EXE SHA-256：`A24AEC245AE3BEC1E28173FF02C7E511DFAD0C07B393EBE11E10A644BE9D7E42`。
- PyInstaller 日志指出无法收集可选的 Android 子模块（本机没有 `android` 包）；Windows WebView2 后端构建成功。`build/BirdRecorderWeb/BirdRecorderWeb/warn-BirdRecorderWeb.txt` 也列出 Python 包常见的其他系统平台及可选依赖缺失项。
- 生成的 `BirdRecorderWeb.spec` 排除了 PyQt5、PyQt6、PySide2、PySide6，并包含前端、鸟类 XLS 名录和 `resources/exiftool.exe`。

## 数据库位置与保护

冻结后的程序继续使用 `DB_PATH`，即 EXE 同目录的 `dist/bird_records.db`。它与项目根目录的 `bird_records.db` 是两份不同数据库；本次构建没有复制、迁移或写入任何数据库。构建前后文件哈希一致：

- `dist/BirdRecorder.exe`：`49C36D41FBA008B6F49ABC48B6AFB9FAA1006354C602210FA0D8FBDF96A199AB`
- `dist/bird_records.db`：`31947C3858365E7526289CD6CE3646708ADCE76EE67D97E2927628C751A4E311`（本轮开始时已为此值，与上一轮快照不同；本轮未回退、覆盖或更改）。
- 项目根 `bird_records.db`：`13FCA5E59AF36CA5770A164FA64CDFD241A8D32BBD4D2FC45AA91E63FE0AB5EE`

## 依赖、启动与重建

依赖版本集中在 `requirements-web.txt`。在 Windows 项目目录安装依赖并从源码启动：

```powershell
& 'C:\Program Files\Python310\python.exe' -m pip install -r requirements-web.txt
& 'C:\Program Files\Python310\python.exe' -m bird_app.desktop
```

重建独立程序：

```powershell
.\build-web.ps1
```

桌面程序依赖 Microsoft Edge WebView2 Evergreen Runtime。当前机器已检测到 Runtime；入口会在缺失时显示官方安装地址。

## 本轮静态检查及范围

- `node --check` 对 `app.js`、`editor.js`、`chart.js` 均成功。
- PowerShell AST 解析 `build-web.ps1` 成功，脚本文本为 ASCII。
- 检查了 77 个 HTML id 定义及 JavaScript 直接 id 选择器；未发现缺失项。检查未发现用户内容写入 `innerHTML`、`document.write` 或 HTML 行内样式。
- 已完成 PyInstaller 构建，并核对旧 EXE 和两份数据库的 SHA-256 与构建前相同。
- 最新一轮实际启动打包 EXE，在临时数据库副本上通过 32 个流程/截图步骤，含全局滚轮、完整增删改查、四种统计粒度、概览口径、笔记图标间距、真实鼠标悬停和统一头像。`docs/WEB-DESKTOP-VERIFICATION.json` 为 `ok: true`，浏览器错误为空；悬停期间图表重绘为 0。桥接/概览 7 个测试、鸟名日期 11 个测试通过，原有回归脚本 459 项检查无失败；图标帧与打包资产一致性检查通过。最新详细过程见 `docs/UI-REFINEMENTS-2026-10-02.md`，第二轮历史修复见 `docs/SECOND-PASS-FIXES-2026-10-02.md`。
- 项目目录不是 Git 仓库；没有提交或分支信息。

## 重要文件

- 设计与实现计划：`docs/superpowers/specs/2026-10-02-light-desktop-ui-design.md`、`docs/superpowers/plans/2026-10-02-light-desktop-ui.md`
- 实施日志：`.superpowers/sdd/2026-10-02-light-desktop-ui/progress.md`
- 前端：`bird_app/frontend/index.html`、`styles.css`、`app.js`、`editor.js`、`chart.js`
- 后端：`bird_app/web_service.py`、`bird_app/desktop.py`
- 依赖与打包：`requirements-web.txt`、`build-web.ps1`、`BirdRecorderWeb.spec`
- 更早的业务修复说明：`docs/REPAIR-HANDOFF-2026-10-02.md`、`docs/FIXES-2026-10-02.md`

## 字体与高 DPI 设计

CSS 使用 Microsoft YaHei UI、Microsoft YaHei、Segoe UI 等本机字体回退，正文采用正常字重与常规像素字号，不用阴影伪造抗锯齿。桌面入口在导入 WebView 前请求 Windows Per-Monitor V2 DPI 感知，没有写死缩放倍率。系统缺少首选字体、显示驱动或 Windows 缩放配置造成的差异仍需在目标设备上观察。

## 2026-10-02 启动卡在“载入记录”的修复

用户报告新程序打开后停在载入记录。应用日志没有 Python 异常；同一 `BirdService.list_records()` 在临时数据库副本上 0.004 秒返回 58 条，排除了数据库查询瓶颈。WebView2 资源探针发现 `app.js` 响应 HTTP 200 但 MIME 是 `text/plain; charset=UTF-8`，而浏览器拒绝执行此 MIME 的 ES 模块；`editor.js` 和 `chart.js` 因主模块未执行而没有加载，这是本次卡住的直接原因。Windows 的 `mimetypes` 初始映射确实把 `.js` 识别成 `text/plain`。此外，pywebview 6.2.1 的 `webview/js/api.js` 用 `new Function` 创建桥接方法，而原页面 CSP 未允许 eval 类 API，这也会阻止桥接初始化。前端原来的就绪检查还把空 `window.pywebview.api` 对象当作已就绪。

首次修正内容：桌面入口在启动 Bottle 静态服务前调用 `mimetypes.add_type("text/javascript", ".js")`；CSP 在保留脚本来源 `'self'` 且不启用 `'unsafe-inline'` 的情况下增加 pywebview 桥接需要的 `'unsafe-eval'`；前端等待 `api.list_records` 函数真实就绪、避免重复初始化，并在接口读取失败时更新状态文本。首次交付仅验证了源码页面；用户随后要求重新处理，现已完成实际打包 EXE 的完整操作验证。第二轮修复与证据见 `docs/SECOND-PASS-FIXES-2026-10-02.md`，原有数据库未改动。
