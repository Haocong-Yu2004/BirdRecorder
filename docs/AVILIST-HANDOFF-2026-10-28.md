# AviList 名录支持交接

> 最新交付：`dist/BirdRecorderWeb_v1.2.exe`。2026-11-03 已修复同种字段合并、85 个种的 IUCN 缺项互补及新旧名统一统计；56 项单元测试、65 步实际程序验证通过。见 [最新交接日志](UNIFIED-CATALOGUE-FIXES-2026-11-03.md)。下方为历史快照。

> 2026-11-03 修正：已按用户要求将旧中国名录名称加入候选检索（合并后 11,208 个名称），并统一保护等级卡片与标签计数；黄胸鹀、勺嘴鹬均计入一级。最新文件是 `dist/BirdRecorderWeb_v1.1.exe`，详见 `docs/MERGED-CATALOGUE-FIXES-2026-11-03.md`。下方仅为此前实现的历史快照。

> 随后按用户要求将程序来源显示名统一改为“AviList 2026”，并重新打包。最新指纹及包内编译常量核对见 `docs/AVILIST-LABEL-UPDATE-2026-10-28.json`。本次仅更新显示名称，未重跑完整 UI 流程；下方 54 步报告和 EXE 哈希属于改显示名前的构建快照。

## 当前交付

用户确认以其提供的 `avilist-basic-33698-taxa.csv` 为主要名录，支持中文、英文、学名检索，保留现有历史记录和统计口径，国家保护等级在无歧义时从旧名录补充。

- 程序：`dist/BirdRecorderWeb.exe`，32,294,897 bytes。
- 构建时间：2026-10-28 00:19:22 北京时间。
- EXE SHA-256：`E2556609AA2958B372741FAFD5652EDCBC0BBCEBEAA971287B37F37159C8A105`。
- CSV SHA-256：`601FDD15420E24DBAEA8DA366CAD5AA8CEB57FA58CD91679A9ABF30AAA3C0C71`，与用户下载目录原文件逐字节一致，已打入 EXE。
- 不依赖下载目录中的文件运行。打包程序在临时目录独立启动验证成功。

## 结果与使用

新增/编辑观鸟记录时，可以输入中文、英文或学名。例：`灰颈鸵鸟`、`Somali Ostrich`、`Struthio molybdophanes` 均能检索到同一个 AviList 鸟种；选择候选添加即可。英文/学名直接添加会识别为标准显示名，避免同一行程用不同语言重复添加同一鸟种。

- 文件共有 33,698 个分类单元；候选列表只加载 `RANK=species` 的 **11,172 个种**，排除科、属、目和亚种。
- **28 个种没有中文名**，以学名显示；保存后的记录列表、编辑详情、鸟种表和档案均保留可读学名。原有规范化存储/判重键没有更换。
- 中文字段中的括号内名称作为检索别名；重复简称用学名区分。英文/学名匹配区分具体鸟种，不用模糊猜测自动填写别的鸟的属性。
- **875 个种没有 IUCN 值**，仍可作为物种检索、添加、保存和查看。档案显示“未标注”，不把旧记录中的 LC 当作该 CSV 的新值；数据库中已有旧等级不被批量改写。
- IUCN 的 `CR (PE)` 和 `CR (PEW)` 保留原标记并提供中文说明。
- 新增候选的来源、统计页名录数量及档案资料来源均已更新；保护与 IUCN 标签继续沿用原有 UI 样式。
- CSV 缺失、字段结构错误或数据无效时回退到旧中国名录，并显示回退警告。两份名录都不可用时，仍能保留未匹配名称的手工记录流程。

原始文件未提供独立版本号/发布日期列，界面使用“AviList（用户提供的 CSV）”作为来源，不猜测官方发布版本，不自动联网更新。

## 国家保护等级与历史分类边界

CSV 没有中国国家一级/二级保护列。实现仅对旧中国鸟类名录 v12.0 与 AviList 之间的**唯一学名匹配且无名称指向冲突**补充等级，实际补充 **一级 89 条、二级 297 条，共 386 条**。这些是旧名录资料，不是重新核定的最新国家名录。

`docs/AVILIST-MAPPING-AUDIT-2026-10-28.json` 保存 72 条需核对项目：

| 类型 | 数量 | 含义 |
|---|---:|---|
| `name_changed` | 20 | 同学名但显示中文名变化，已单独列出 |
| `taxonomy_changed` | 36 | 同一旧中文名在新表中指向不同学名，含可能的属名变化、拆分/合并等，未自行判定等价 |
| `legacy_unmatched` | 16 | 旧名录学名无法在新种级列表中直接对应 |

历史名称存在上述学名对应变化时，档案保守采用旧名录资料并标明“分类对应待核对，历史记录未改判”，不把旧国家等级传播给另一个新分类条目。

**没有执行历史名称迁移，也没有把旧观察记录绑定到新的分类概念 ID。** 旧名称、日期、主键、加新缓存和表结构保持原样；原有累计统计不自动改算。将来用新的中文名称新增记录时，旧名和新名仍可能按既有名称键分别统计。涉及改名/拆分/合并的全面去重，应先核对本清单，再单独设计迁移，不能只按同名或相似学名批量合并。

## 修改文件

| 文件 | 用途 |
|---|---|
| `resources/avilist-basic-33698-taxa.csv`、`avilist-provenance.md` | 原始 CSV 及来源、计数和指纹 |
| `bird_app/checklist.py` | CSV/旧 XLS 加载、种级判定、多语及别名索引、保守保护等级补充、异常回退和核对清单 |
| `bird_app/models.py` | BirdInfo 增加兼容默认值的 rank、aliases、source、protection_source；不修改 SQLite 表 |
| `bird_app/web_service.py` | 移除以 IUCN 非空判断物种的逻辑，接入多语候选、同语种归一和学名显示 |
| `bird_app/species_profile.py` | 来源说明、IUCN 空缺语义、历史分类冲突保护、CR 附加标记 |
| `bird_app/frontend/index.html`、`app.js`、`editor.js` | 多语搜索提示、实际名录来源和计数、档案及记录名称显示 |
| `bird_app/ui/record_dialog.py` | 旧 Qt 源码精确物种判定兼容；原 Qt EXE 未重建 |
| `build-web.ps1`、`build.ps1`、`BirdRecorderWeb.spec` | 打包 CSV；两个 PowerShell 脚本保持 ASCII，Web spec 由构建生成 |
| `tests/test_avilist.py` | 16 个集成/回归用例 |
| `scripts/verify-web-desktop.mjs` | `--avilist` 验证打包资源、多语检索、全球新种、空缺 IUCN 和实际 UI 流程 |

后续替换名录：将兼容字段的 CSV 放到 `resources/avilist-basic-33698-taxa.csv`，重启源码程序或运行 `build-web.ps1` 重建 EXE。当前没有新增运行时文件导入界面；替换源码目录的 CSV 不会自动改写已打包 EXE 内的资源。

## 验证证据

1. 首轮测试在原实现上出现 9 个预期失败；确认旧实现不能加载新 CSV、识别空 IUCN 物种或多语检索，再完成修改。后续发现无中文名条目的学名空格显示问题，也先复现失败再修复。
2. `python -m unittest discover -s tests -v`：**46 个测试通过**，含 AviList 16 个、数据一致性 11 个、档案/标签 12 个、桥接 7 个。
3. `tests/test_regressions.py`：**499 项检查、0 失败**，其 11 个 unittest 用例通过。Qt 旧界面和历史数据兼容仍通过。
4. JavaScript 语法检查通过；构建脚本为 ASCII，Web 构建脚本 AST 解析通过；PyInstaller 构建成功。可选 Android 模块缺失警告仍是 Windows 环境的原有警告。
5. **最终 EXE 的 54 个流程/截图步骤通过**，`docs/AVILIST-VERIFICATION-2026-10-28.json` 为 `ok: true`，控制台错误 0，起始/结束均为 58 条记录。操作仅在临时数据库副本中发生。
6. 实际 EXE 验证包含中文/英文/学名候选、来源显示、IUCN 为空的白鹭、全球新种灰颈鸵鸟的新增/保存/编辑/档案、保护及 IUCN 标签，以及原有滚轮、图表、键盘、小窗口和删除流程。
7. 包内 CSV 与源码中的原始 CSV 逐字节一致，6 个前端文件亦与源码一致。指纹和资源检查见 `docs/AVILIST-PACKAGE-2026-10-28.json`。

截图：`docs/images/avilist-search-verified.png`、`docs/images/avilist-profile-verified.png`。图中的全球鸟种验证行程和测试笔记仅在临时库出现，不是新增的真实观鸟记录。

## 数据保护

`docs/AVILIST-BASELINE-2026-10-28.json` 为本轮构建前基线；最终 EXE 以外的以下文件哈希均未变化：

- 根目录库：`13FCA5E59AF36CA5770A164FA64CDFD241A8D32BBD4D2FC45AA91E63FE0AB5EE`。
- dist 库：`DFB72B1FCB9EDF4EA32F974FD564BE6E4E5550D405652ADA655019AA194A5ADA`。此值为本轮开始时的用户数据，不回退到 10 月 3 日快照。
- 旧 Qt EXE：`49C36D41FBA008B6F49ABC48B6AFB9FAA1006354C602210FA0D8FBDF96A199AB`。
- 用户下载目录中的原 CSV：与上文 CSV SHA-256 相同。

新 EXE 继续使用自身目录旁的 `bird_records.db`。本次没有替换用户其他安装目录中的程序或数据库，也没有新增附件存储或修改照片功能。

此前 10 月 2–3 日交接文件的版本哈希均为历史快照；后续模型应以本日志和本轮 JSON 报告为准。其他显示器、真实照片系统对话框及 EXIF 导入未新增验证，不应将其列为本轮覆盖范围。
