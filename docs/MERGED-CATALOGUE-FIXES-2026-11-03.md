# 保护等级计数及两份名录合并修复

> 后续修正：本文是早先构建的历史记录。现已进一步实现同种字段合并、IUCN 缺项互补、新旧名统一统计及候选去重。当前程序为 `dist/BirdRecorderWeb_v1.2.exe`；最新交接见 [统一名录修复日志](UNIFIED-CATALOGUE-FIXES-2026-11-03.md)，以下数字和哈希不代表最新产物。

## 当前交付

已更新用户指定的 `F:\YHC\Codex\bird\dist\BirdRecorderWeb_v1.1.exe`。

- 大小：32,294,629 bytes；构建于 2026-11-03 17:12:18 北京时间。
- SHA-256：`7C3D3E9B50E1DE7C011645EA9EBA0534D69A9C0957BBEB30FE5CDA4F709A5300`。
- 原 v1.1 EXE SHA-256：`C3F6666EF38B745FD108CC12CF9416B2C65344FF72A54A8502D1753F24C302A6`。
- 先验证候选 EXE，再替换到 v1.1 路径；替换后再次确认字节哈希与已验证产物一致。

## 问题一：一级保护显示 1，标签显示两种

针对用户指定 `dist/bird_records.db` 做只读查询，并在数据库快照中复现：

| 鸟种 | 数据库存储的保护等级 | 档案/标签解析结果 |
|---|---|---|
| 黄胸鹀 | 空字符串 | 国家一级保护 |
| 勺嘴鹬 | 一级 | 国家一级保护 |

旧统计接口的概览卡片调用 `db.count_protection_level("一级")`，只统计数据库缓存字段；鸟种标签和档案则通过 `resolve_species_metadata()` 结合名录与历史资料解析。黄胸鹀存在旧新学名对应变化，历史资料仍能确定为一级，但空的缓存字段使其没有进入卡片计数。

修复位于 `bird_app/web_service.py`：概览一级/二级卡片现在从同一次读取中已经生成的保护标签统计，并按 `species_key()` 集合去重。卡片、标签和档案采用同一条等级解析链路；不再用修改用户数据库来掩盖口径差异。

实际库修复后的结果：**一级 2 种（黄胸鹀、勺嘴鹬），二级 19 种**。数据库中的旧保护字段没有被批量重写。

## 问题二：旧中国名录中的鸟不在候选框中

此前实现只将 AviList 的物种放入 `species_names()` 和搜索索引，旧中国名录主要用于等级补充及部分精确匹配。因此“黑喉石䳭”虽然能被旧名录精确识别，却不在输入框的候选检索索引中，候选框只显示 AviList 的其他名称。这不符合用户要求的两份名录合并。

已修复 `bird_app/checklist.py`：

- AviList 2026 的 **11,172 个种级名称**继续保留。
- 中国鸟类名录 v12.0 中未被相同规范化名称覆盖的 **36 个名称**补入候选及中英文/学名搜索索引，共 **11,208 个可检索鸟种名称**。
- 同名候选不重复添加；科、属等高阶条目不作为鸟种候选。
- 对保留的中国名录旧名提供精确匹配，中文名称优先于其他条目的别名，避免选中旧名后落到另一个显示名称。
- 不把学名相近但分类范围不同的条目自动合并；历史观察记录、加新和累计统计不迁移。11,208 是可检索名称数量，不能解释为 11,208 个互不重叠的 AviList 物种。

`suggest_species()` 现在为每个候选返回自己的来源，前端 `editor.js` 分别显示“AviList 2026”或“中国鸟类名录 v12.0”，不再给所有候选统一贴 AviList 来源。统计页页脚也显示合并来源及补充名称数。

“黑喉石䳭”现已通过中文、`Siberian Stonechat`、`Saxicola maurus` 搜索和选择验证，来源为中国鸟类名录 v12.0。

## 验证与数据保护

- 新增/扩展回归先在旧代码上复现一级计数错误和候选缺失，再实现修复。
- `python -m unittest discover -s tests -v`：**50 个测试全部通过**，包括国家等级从空缓存补充、过期等级被解析资料替代、一级/二级变体和旧重复行去重、旧名录候选及来源。
- 原 `tests/test_regressions.py`：**504 项检查、0 失败**，其 11 个 unittest 用例通过。
- 主界面、编辑器、桌面验证脚本的 JS 语法检查通过；PyInstaller 构建成功。
- `scripts/verify-web-desktop.mjs --merged` 启动真正打包 EXE，在用户数据库临时副本上通过 **60 个流程/截图步骤**。运行报告 `MERGED-CATALOGUE-VERIFICATION-2026-11-03.json` 为 `ok: true`，浏览器错误 0。
- 实际 UI 断言一级卡片为 2，且标签包含黄胸鹀和勺嘴鹬；二级卡片与对应标签数量均为 19；黑喉石䳭可在候选中查找和选中，来源文字正确。原有记录增删改查、图表、滚轮、档案、键盘和小窗口流程也通过。
- 临时库起始/结束均为 **67 条记录**。正式库仍为 **127 个鸟种、67 条记录**，没有写入验证行程。
- 用户正式库 SHA-256 始终为 `085E3E0BDC9DF5FC7D90AD844F4920B37C2E323354C53D5CD8792AE3C819B6AE`。
- 根目录当前没有 `bird_records.db`，本轮没有创建该文件。验证脚本兼容可选数据库缺失，并检查“原本不存在的文件继续不存在”。勿用默认根目录数据路径代替本次用户指定的 dist 数据库。
- 旧 Qt EXE 的哈希保持不变。

截图：`docs/images/merged-protection-cards-verified.png`、`docs/images/merged-stonechat-search-verified.png`。截图摄于临时库流程中，卡片截图中的 68 条行程和 128 个鸟种包含尚未删除的测试行程；正式库没有这些额外记录。

## 接手入口

- 程序及替换后指纹：`MERGED-CATALOGUE-PACKAGE-2026-11-03.json`。
- 构建前文件基线：`MERGED-CATALOGUE-BASELINE-2026-11-03.json`。
- 当前 EXE 验证：`MERGED-CATALOGUE-VERIFICATION-2026-11-03.json`。
- 主要源码：`bird_app/checklist.py`、`web_service.py`、`frontend/editor.js`、`frontend/app.js`。
- 测试：`tests/test_avilist.py`、`tests/test_species_profile.py`。
- 重建仍使用 `build-web.ps1`，默认生成 `dist/BirdRecorderWeb.exe`。用户当前使用的发布文件名是 `BirdRecorderWeb_v1.1.exe`；如沿用此发布名，应先验证构建产物再替换，并核对哈希。

之前“只提供 AviList 候选，旧表只作补充”的说明已被本次修正取代。后续修改须保留两份名录候选和逐项来源，以及概览卡片与标签的统一口径。
