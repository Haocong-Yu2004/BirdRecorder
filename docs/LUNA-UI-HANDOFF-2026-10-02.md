# Luna 接手：观鸟记录管理器浅色界面

> 2026-11-03 最新状态见 `docs/MERGED-CATALOGUE-FIXES-2026-11-03.md`：旧名录名称已加入候选框，保护等级卡片与标签统一，v1.1 发布文件已更新并通过 60 步验证。旧交接中的“旧名录仅作补充”及过往产物哈希不代表当前状态。

> 2026-10-28 最新状态：AviList 名录接入已完成，最新交接为 `docs/AVILIST-HANDOFF-2026-10-28.md`。新的 EXE 已打包并通过 54 步验证；以下 10 月 2–3 日内容是实施历史，不应将其哈希当作当前版本。

> 2026-10-03 最新状态：纯文字“一鸟一档”及鸟名后的保护/IUCN 标签已完成并打包，UI 沿用主页面。最新交接见 `docs/SPECIES-BADGES-HANDOFF-2026-10-03.md`；实际 EXE 的 48 步验证通过。档案功能详情见 `docs/SPECIES-PROFILE-HANDOFF-2026-10-03.md`。请以最新交接的程序哈希为准；下文包含 2026-10-02 实施历史。

## 已获用户确认

用户要现代美观的浅色界面，允许不使用 Qt5，确认暖白底色与浅绿色预览，要求尽量改善字体锯齿。用户已审阅并确认书面方案与实施计划，最新要求是“确认，写的实际计划尽量详细，我要用luna模型”。无需重复询问配色、技术路线或计划批准。

采用 Python + SQLite + 本地 HTML/CSS/JavaScript + pywebview/WebView2。由接手模型在本项目顺序实施，保留旧程序；不需要新任务或子代理。用户在 Codex 界面选择 Luna 后，继续本会话即可。

## 首先读取

1. `docs/superpowers/plans/2026-10-02-light-desktop-ui.md`，尤其 A–I 实现契约。
2. `docs/superpowers/specs/2026-10-02-light-desktop-ui-design.md`。
3. `docs/REPAIR-HANDOFF-2026-10-02.md`。
4. `docs/ui-preview/main-light-preview.png` 和 `edit-light-preview.png`。

目录：`F:\YHC\Codex\bird`。Python：`C:\Program Files\Python310\python.exe`。默认中文交流，Windows PowerShell。

## 当前状态：实现和独立构建已完成

- 前序业务修复、浅色 UI 设计与详细实施计划均已保留。
- 已实现 Python 服务桥接、HTML/CSS/JavaScript 前端和 pywebview/WebView2 桌面入口。
- 已生成 `dist/BirdRecorderWeb.exe`；构建和静态检查证据、准确的未验证范围写在 `docs/WEB-UI-HANDOFF-2026-10-02.md`。
- 本次构建前后，`dist/BirdRecorder.exe`、`dist/bird_records.db` 与项目根 `bird_records.db` 的 SHA-256 均一致。根目录库和 dist 库本来就是不同文件；冻结程序使用 EXE 目录旁的 `dist/bird_records.db`。
- 最新用户调整已完成：累计曲线＋浅色加新柱、悬停日期/加新/累计数；三个记录概览框；笔记图标间距；EXE/窗口/页面共用像素仙八色鸫头像。天数已确认从最早有效记录算到今天、包含首日。还修复了高 DPI 分数宽度导致不断重绘、悬停消失的问题。实际 EXE 的 32 个流程/截图步骤及图标资源一致性检查通过。最新说明见 `docs/UI-REFINEMENTS-2026-10-02.md`、`docs/WEB-DESKTOP-VERIFICATION.json`、`docs/WEB-ICON-VERIFICATION.json`；历史修复见 `docs/SECOND-PASS-FIXES-2026-10-02.md`。
- 本轮由当前会话完成；如果换 Luna 或其他模型继续，应先读取本文件和 `docs/WEB-UI-HANDOFF-2026-10-02.md`，只做用户明确要求的后续评估，不要重新实施已完成的迁移。
- 项目不是 Git 仓库。pywebview 及实际依赖版本均写在 `requirements-web.txt`。

## 必须保留

此前修复的 species_key 统计、动态加新、无效日期跳过曲线和严格日期解析；原数据库结构、日期排序的已知限制、名录未匹配可原名保存。统计保护等级 SQL 参数是“一级”“二级”，不是“国家一级”“国家二级”。数据库位置继续采用源码根或 EXE 目录；前端资源放打包资源目录。勿复制/覆盖真实库或写入演示数据。

计划明确每个 JSON 字段及前端状态。桥接只公开业务方法，窗口与连接等必须私有；SQLite 不跨线程共用。保存后刷新失败须准确说“已保存，刷新失败”，避免重复创建记录。

字体使用微软雅黑、正常正文大小、实际文本和适当 DPI；不能承诺换引擎就完全消除所有锯齿。实际安装版 pywebview 的 DPI 行为须核对；GitHub master 仅供参考。

## 交付与后续阅读

本轮产出 `dist/BirdRecorderWeb.exe`、新源码、`BirdRecorderWeb.spec`、`build-web.ps1`、固定依赖版本以及 `docs/WEB-UI-HANDOFF-2026-10-02.md`。保留旧 `dist/BirdRecorder.exe`、旧 Qt 入口和两份数据库。后续若用户要求运行验证，应先使用临时数据库并明确不写演示数据到现有库；不要把上一轮业务回归测试结果当成本次 UI 验证。

## 可直接发给 Luna 的提示词

> 请接手观鸟记录管理器浅色 UI 的后续审阅。在 F:\YHC\Codex\bird 中先读 docs/LUNA-UI-HANDOFF-2026-10-02.md、docs/SECOND-PASS-FIXES-2026-10-02.md、docs/WEB-UI-HANDOFF-2026-10-02.md，以及其中链接的计划、设计和修复日志。Task 1–5 已实现，最新独立 EXE 已构建且实际启动验证通过；不要重做迁移或重复方案审批。先核对交接记录、当前文件哈希和运行报告。后续修复与验证使用临时数据库副本，保护现有数据库及旧 EXE，并准确记录验证范围。
