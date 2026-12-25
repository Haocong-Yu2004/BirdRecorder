# 浅色桌面界面实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将观鸟管理器迁移到浅色本地网页桌面界面，保留数据与功能，并改善文字清晰度。

**Architecture:** HTML/CSS/JavaScript 静态页面通过 pywebview 的受限业务桥接调用 Python。继续复用 SQLite、日期与鸟名规范化、名录和 EXIF 模块；每次业务调用使用独立 SQLite 连接，服务锁保持操作顺序。

**Tech Stack:** Python 3.10、pywebview、Windows Edge WebView2、原生 HTML/CSS/JavaScript、SVG、SQLite、PyInstaller。

**Spec:** [已确认设计](../specs/2026-10-02-light-desktop-ui-design.md)

**用户确认与接手状态（2026-10-02）：** 用户已确认浅色视觉、书面设计及本实施计划，并要求将计划尽量详细，供 Luna 模型实施。已安装 pywebview 6.2.1；Web 前端、Python 桥接与桌面入口正在实施，EXE 尚未生成。静态视觉预览在 docs/ui-preview。下一位实施者从未完成任务继续，不重复请求阶段确认。执行方法：当前项目逐项实施；用户要求使用 Luna，模型应由用户在界面选择，不新建任务、不擅自启动子代理。

## 全局约束

- 保留现有 SQLite 表结构和程序目录中的 bird_records.db；构建不得覆盖数据库。
- 配色：背景 #f7faf7，内容 #ffffff，导航 #edf5ed，主按钮 #397c52，正文 #24382e，辅助文字 #64786b，边线 #dce8dc。
- 正文 15–16 CSS px、辅助文字至少 13 px、行高约 1.6，正文 400 和标题/主要操作 700；字体 Microsoft YaHei UI、Microsoft YaHei、Segoe UI、sans-serif。
- 不使用云服务、在线字体、CDN；用户字段不得直接写入 innerHTML。
- 不强制设备缩放为 1，不用 transform: scale 调整文本，不改变用户系统 ClearType。
- 桌面只使用 Edge WebView2；保留旧 Qt 源码及 BirdRecorder.exe；新产物为 BirdRecorderWeb.exe。
- 没有新增或运行测试的用户要求，本次不添加或运行测试；构建、源码静态审阅、预览观察单独记录，不宣称测试通过。
- 本项目无 Git 仓库，不创建 worktree 或提交。不启动子代理，建议在当前会话自行实施。

## 审阅重点

1. 旧数据含异体字、重复鸟种和无效日期：统计沿用统一键，无效日期可查看但保存要求有效日期。
2. 含引号或 HTML 的地点/备注：按纯文本展示，不执行内容。
3. 连续搜索、重复点击保存和延迟响应：旧候选响应不能覆盖新输入，保存期间禁用按钮。
4. 文件选择取消、照片无 EXIF、名录缺失：不清空表单，显示准确提示，允许鸟名原样记录。
5. 125%/150%/200% 缩放及小窗口：字体随系统缩放、内容可重排或局部滚动；实际未观察的场景标为待确认。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| bird_app/desktop.py | WebView2 桌面启动、DPI 设置、资源路径、启动失败提示 |
| bird_app/web_service.py | SQLite 业务桥接、名录缓存、输入校验、错误与 EXIF |
| bird_app/frontend/index.html | 侧栏、列表、统计、编辑/查看弹层、状态区域 |
| bird_app/frontend/styles.css | 浅色视觉、字体、焦点、响应式、表格与弹层 |
| bird_app/frontend/app.js | API 调用、页面状态、列表/详情、排序与列宽 |
| bird_app/frontend/editor.js | 表单、鸟名候选、照片导入、未保存提示 |
| bird_app/frontend/chart.js | SVG 曲线、标尺、悬停/键盘详情及空状态 |
| requirements-web.txt | 新桌面依赖，可重现的已安装版本 |
| build-web.ps1 | 独立打包 WebView2 前端及资源，保持 ASCII 脚本文本 |
| docs/WEB-UI-HANDOFF-2026-10-02.md | 启动、打包、字体措施、迁移与已知限制 |

## Task 1：业务桥接

**Files:** 创建 bird_app/web_service.py；复用 bird_app/database.py、models.py、checklist.py、exif_reader.py、dates.py、names.py，不修改统计口径。

**Interfaces:** 所有公开方法返回 `{ok: bool, data: object|null, error: string|null}`；`BirdService(db_path: str)` 提供 `list_records()`、`get_record(record_id: int)`、`save_record(payload: dict)`、`delete_record(record_id: int)`、`statistics(granularity: str)`、`suggest_species(query: str)`、`resolve_species(name: str, date: str)`、`import_photo()`、`set_editor_open(opened: bool)`、`set_write_active(active: bool)`；私有 `_window` 在桌面启动后注入，用于原生文件选择。详情见后续接口契约。

- [ ] 每次数据操作在 RLock 内创建当前线程的 Database，finally 关闭连接；读取统计使用一致事务快照。
- [ ] 列表返回原记录字段、去重鸟名及鸟种数；详情返回原记录和完整 Species 字段，不吞掉历史重复条目。
- [ ] 保存校验 ID、地点、规范日期及至少一种鸟；复用 dedupe_species 和原事务。保留旧条目的匹配字段，仅为新鸟名查名录，不采用模糊猜测的异种资料。
- [ ] 统计返回四项计数、物种详情和现有 timeline 原始结构；拒绝未知粒度。
- [ ] 候选至多返回 30 条种级中文名；resolve_species 返回 Species、species_key 和未匹配提示，供前端去重。
- [ ] 原生文件选择只处理所选照片，取消返回 cancelled；无 EXIF 不返回空值覆盖字段。校验错误和数据库异常可读，意外异常写入本地日志。
- [ ] 静态审阅 ID 类型、记录不存在、旧字段保留、线程边界和错误返回形状；记录未进行运行测试。

## Task 2：桌面入口与字体

**Files:** 创建 bird_app/desktop.py、requirements-web.txt、bird_app/frontend/index.html、styles.css。

**Interfaces:** `main() -> int`、`resource_path(relative: str) -> str`；前端 DOM ID 由 index.html 统一定义，`window.pywebview.api` 为 Task 1 的公开方法。

- [ ] 安装 pywebview，核对已安装 Windows 后端的 DPI 设置和 API；将实际依赖版本写入 requirements-web.txt。
- [ ] 用 create_window 创建约 1360×860 的窗口，最小约 900×650；使用本地 index.html 与 edgechromium，不回退 mshtml。数据库沿用 DB_PATH，静态资源读取 PyInstaller _MEIPASS。
- [ ] 初始化前选择与 pywebview 兼容的 DPI 感知设置，不用强制 device scale factor；将异常通过原生提示展示，缺少 WebView2 给出官方获取路径。
- [ ] 写入侧栏、语义标题、列表/统计容器、编辑/查看弹层和 aria-live 消息区；纯本地资源引用。
- [ ] CSS 采用确认的浅色调、字体栈及 16px 正文；焦点可见，表格窄屏局部滚动，弹层最大高度受视口约束。
- [ ] 静态审阅字体大小、文本 transform、窗口 DPI 初始化先后与资源路径；字体视觉效果只报告已实际观察的范围。

## Task 3：列表、查看与编辑

**Files:** 创建 bird_app/frontend/app.js、editor.js；补齐 index.html、styles.css。

**Interfaces:** app.js 导出 `callApi(method: string, ...args) -> Promise<object>`、`notify(message: string, kind: string)`、`refreshAll() -> Promise<void>`；editor.js 导出 `openEditor(recordId: number|null, readOnly: boolean) -> Promise<void>`、`hasUnsavedChanges() -> boolean`。服务 data 字段保持 Task 1 命名。

- [ ] 等待 pywebviewready 后载入真实记录；搜索地点/鸟名，保留默认日期降序，提供列头排序、鼠标调整列宽和恢复默认宽度，序号随结果变化。
- [ ] 使用 createElement/textContent 呈现用户字段；加载错误显示重试，空数据库与搜索无结果分别显示。
- [ ] 查看与编辑共享详情布局；编辑保留 Species id 与旧 metadata，新增条目调用 resolve_species，用 species_key 判重。
- [ ] 实现候选延迟查询及响应序号保护；选中立即添加，回车添加；保存时补入输入框中的鸟名，不静默丢弃。
- [ ] 照片导入只更新返回的有效字段；保存期间禁用相关按钮，成功刷新两页，失败保留填写内容。
- [ ] 删除显示目标地点日期并确认；未保存关闭表单先提示，取消后恢复焦点；Escape 与 Tab 可操作弹层，离开桌面窗口也处理未保存提醒。
- [ ] 静态审阅纯文本输出、请求顺序、失败保持表单、重复点击防护、历史日期与取消路径。

## Task 4：统计与曲线

**Files:** 创建 bird_app/frontend/chart.js；补齐 app.js、index.html、styles.css。

**Interfaces:** `renderChart(container: Element, timeline: object) -> void`；timeline 直接使用 database.species_timeline 的 points、count、cumulative、records、invalid_records 字段。

- [ ] 四张统计卡及物种详情表，详情保留鸟名、次数、首次日期、首次地点及排序。
- [ ] 粒度选择 day/month/quarter/year，响应序号防止快速切换出现旧结果。
- [ ] SVG 同时显示时间段鸟种数和累计鸟种数，区分线型和图例；自适应坐标、稀疏刻度，不将文字栅格化。
- [ ] 悬停或键盘选择显示时期、鸟种数、累计数和出行次数；为空/只有一个点/全部日期无效时均有准确展示。
- [ ] 无效日期记录数提醒与数据库 totals 保持一致，提醒不残留旧状态；保存和删除刷新统计。
- [ ] 静态审阅空数组、单点、全零计数、长日期范围及异步粒度切换。

## Task 5：独立打包与交接

**Files:** 创建 build-web.ps1、docs/WEB-UI-HANDOFF-2026-10-02.md；生成 BirdRecorderWeb.spec、dist/BirdRecorderWeb.exe；保留原有构建和 EXE。

- [ ] 构建脚本动态查找项目 XLS，并包含前端目录、exiftool 和需要的依赖；明确排除 Qt，使用独立产物名称。
- [ ] 执行 PyInstaller 构建，将诊断、产物路径和构建结果记录到交接文件。构建不等于程序功能测试。
- [ ] 根据实际资源路径更新启动说明，记录源码启动命令与依赖安装命令。
- [ ] 全部源码静态审阅，检查接口字段一致、错误反馈、旧数据语义与敏感业务接口；不运行用户未要求的测试。
- [ ] 交接文件列出实现范围、字体改进措施、实际观察范围、未验证的缩放与运行场景，给出新 EXE 和旧入口保留说明。

## 自审与执行交接

设计中的功能、线程与数据路径、字体/DPI、本地资源、错误处理、打包和交接已对应上述任务。接口统一返回同一封装；Task 3/4 使用 Task 1 字段。无测试授权时以静态审阅和构建证据报告，不标记任何测试场景通过。

推荐由当前助手在本会话按 Task 1–5 自行实施：任务依赖紧密，接口需要连续协调；不使用子代理。用户已确认本计划并要求详细化；补充的实现契约不改变已确认的功能和技术路线。下一步按本计划实施，不重新启动方案审批。

---

## Luna 接手的执行顺序与接口契约

此部分是实施细节，优先用于消除 Task 1–5 的歧义；不是新增功能。先读本文件，再读设计与此前修复交接日志。每完成一个任务，在对应复选框旁写入真实结果，不能仅因写完代码就将所有项勾选。任务过程中发现框架限制时记录具体差异及替代方式；只有改变用户功能、数据迁移或技术路线才提出新的决定。

### A. 开工前读取清单

| 顺序 | 路径 | 需要理解的内容 |
| --- | --- | --- |
| 1 | docs/superpowers/specs/2026-10-02-light-desktop-ui-design.md | 浅色设计、离线、字体与兼容约束 |
| 2 | docs/REPAIR-HANDOFF-2026-10-02.md | 已修复逻辑及保留限制，避免回退 |
| 3 | bird_app/models.py、names.py、dates.py | JSON 对应的数据结构、同种键、有效日期 |
| 4 | bird_app/database.py | SQLite UDF、窗口函数、动态加新、事务、timeline |
| 5 | bird_app/checklist.py、exif_reader.py | 名录延迟加载、精确与模糊匹配、照片读取 |
| 6 | bird_app/ui/main_window.py、record_dialog.py、view_dialog.py | 旧界面功能，仅作行为参考，不 import |
| 7 | build.ps1、BirdRecorder.spec | 现有资源打包规则，仅作参考，不覆盖 |
| 8 | docs/ui-preview/main-light-preview.png、edit-light-preview.png | 获批准的视觉方向；示例数据不可进入真实产品 |

已读取源码事实：Database.__init__ 会创建表和索引；get_species_by_record 返回动态加新；get_species_stats 返回 species_name/record_count/first_date/first_location；check_is_lifer 的预览排除日期是“只查更早日期”，最终保存后另按原规则计算。同种总数取 species_key。不要为了前端方便重写这些业务规则。

Python 解释器：`C:\Program Files\Python310\python.exe`。源码启动用 `-m bird_app.desktop`，避免文件直跑时相对 import 失败；PyInstaller 的 desktop.py 入口须用绝对包 import，并在直接执行情况下将项目根加入 sys.path。源码资源根从 __file__ 推导，不依赖当前工作目录。

### B. 统一返回格式与 DTO

成功：`{"ok": true, "data": <对象>, "error": null}`。

失败：`{"ok": false, "data": null, "error": "可直接展示给用户的中文说明"}`。

`callApi` 遇到 ok=false 或桥接 Promise rejection 时抛出 Error；页面处理层 catch 后展示 error.message，不将整个异常对象当字符串显示。数据库错误不得伪装成空列表。

RecordDTO 的字段来自 models.Record：

```json
{"id": 1, "location": "公园", "date": "2026-10-02", "equipment": "相机", "notes": "晴", "created_at": "2026-10-02 10:00:00"}
```

SpeciesDTO 的字段来自 models.Species，附加只读 key 供前端判重；metadata 未提供时用 null 而非字符串 "None"：

```json
{"id": 2, "record_id": 1, "species_name": "白鹭", "matched_name": "白鹭", "english_name": "Little Egret", "iucn_status": "LC", "protection_level": null, "is_lifer": true, "key": "白鹭"}
```

`key`、`is_lifer`、`record_id` 和 `created_at` 不接受前端写入。JSON 仅用基本类型；不要返回 dataclass、sqlite3.Row、Path、锁、窗口、datetime 对象。

ID 校验：`type(value) is int` 且 value>0，不接受 bool、负数、浮点、带 SQL 的字符串；新增使用 id=null。不存在返回“该记录已不存在，请刷新列表”。文本字段仅接受 str；可选空字段转换为 ""。地点去首尾空格、鸟名 clean_display_name、日期 normalize_date，至少一个有效鸟种。

### C. 后端方法的精确数据形状

| 方法 | data 字段 | 行为 |
| --- | --- | --- |
| list_records() | `{records: [RecordDTO + species_names: string[] + species_count: int], total_records: int, total_species: int}` | 使用 get_all_records 和 species_names_by_record；species_count=len(species_names)，不逐行查种数 |
| get_record(id) | `{record: RecordDTO, species: SpeciesDTO[]}` | 完整读回，历史别名或重复行不在读取时改写 |
| save_record(payload) | `{record_id: int}` | payload 为 `{id, location, date, equipment, notes, species: [{id: int|null, species_name: string}]}`；其他字段不作为数据来源 |
| delete_record(id) | `{record_id: int}` | 查存在后调用 delete_record，事务成功才返回 |
| statistics(granularity) | `{totals: {species: int, records: int, level1: int, level2: int}, species_stats: [...], timeline: {...}}` | count_protection_level 的参数分别为“一级”“二级”（对应旧 UI 实际调用），不可传“国家一级”；沿用原统计与 timeline |
| suggest_species(query) | `{names: string[], checklist_loaded: bool, warning: string|null}` | query 空返回 []；species_key 包含匹配，优先完全匹配，最多 30 项 |
| resolve_species(name, date) | `{species: SpeciesDTO, warning: string|null}` | 只给同键精确匹配填 metadata；不相同的模糊结果只能提示候选；日期无效暂不宣称真实加新 |
| import_photo() | `{cancelled: bool, date: string|null, equipment: string|null, warning: string|null}` | 只使用原生对话框获得路径，前端不提供任意文件路径 |
| set_editor_open(opened) | `{opened: bool}` | 仅接受 bool；保存编辑层状态以处理原生窗口关闭，查看层不记为编辑层 |
| set_write_active(active) | `{active: bool}` | 仅接受 bool；UI 写操作开始前先登记保留，写入与刷新状态确定后释放。内部数据库写计数与 UI 预约计数相加，窗口正在写入时关闭回调可取消关闭 |

`statistics.species_stats` 项的字段：species_name、record_count、first_date、first_location。timeline 直接返回数据库定义结构，不改成另一个容易混淆的命名方案。日期无效提醒依据 timeline.invalid_records.length，不依据 totals 与 points 差值。

**保存 metadata 的来源：** 编辑时在同一连接读取目标 record 的旧 Species，建立旧 id 映射。payload 中旧 id 必须属于该记录；名字同键时复用旧 matched_name/english_name/iucn_status/protection_level。没有旧 id 的新条目由后端从名录精确解析。异常外来 id 拒绝保存，不默默转换成其他记录的鸟种。仅前端显示内容不应决定可信 metadata。复用现有 update_record 的同键更新与事务，不自写第二套 SQL 更新。

**名录注意：** 使用现有 species_names 缓存；exact_match 也可能返回科属级条目，不据此自动创建种级候选；候选仅来自 species_names。resolve_species 可调用 search 获取提示，但需 species_key(info.chinese_name)==species_key(name) 才填资料。未知名称仍允许记录。

**加新注意：** 表单里的加新为暂时预览；保存后必须重新读取数据库刷新真实标记。同日期及非标准旧日期的排序局限已存在，本次不扩大修复范围。

### D. 线程、事务、异常与窗口对象

- BirdService 使用私有 `_db_path`、`_lock`、`_checklist`、`_window`、`_editor_open`、`_write_active`、`_write_reservations`、`_database_writes`；辅助方法全部以下划线开头。不得将 window、conn、checklist 等对象作为公开属性，以免桥接递归暴露方法。
- 每个数据库操作在该调用线程创建连接。可使用私有 contextmanager，确保创建失败和返回途中都正确退出；调用现有写方法后不额外重复 commit；exception 时保持旧库事务完整。
- 列表和统计的多次读取放在显式只读快照事务内：创建 Database 后 BEGIN，完成后 rollback 结束快照，再 close；若读失败也 finally 结束。不要跨文件选择和 EXIF 读取持有数据库连接或数据锁。
- import_photo 用独立的私有导入互斥，避免双击开两个选择框。选择完之后才取字段；扩展名过滤包含旧界面 RAW/JPEG/TIFF 类型；取消是成功结果，不弹“读取失败”。
- `_write_active` 在保存/删除执行期间明确记录，finally 清零；关闭窗口时写操作尚在进行则取消关闭并提示稍后重试。
- 保存/删除 API 从 UI 调用边界外层通过 `set_write_active(true)` 预约，结果确定后在 finally 中释放 `set_write_active(false)`；内部 `_database_writes` 是第二层保护。禁止把单个 bool 直接在内外两层覆盖，因为可能先清掉仍在等待界面的预约状态。
- 普通 ValueError/sqlite3.Error 返回中文可读说明。意外异常用 logging.exception 记录，界面显示“操作失败，请重试；详细信息已记录”。日志放 `%LOCALAPPDATA%/BirdRecorder/logs/desktop.log`，使用 UTF-8 和滚动文件，不能假定 EXE 目录可写；不要将整条用户备注/鸟种 payload 写入日志。
- logging 初始化失败时降级 stderr；启动错误用 Windows 原生 MessageBoxW，消息采用中文，不依赖 Qt。缺失 WebView2 仅提示，不静默回退旧引擎。
- 窗口关闭不从原生 UI 主线程同步等待桥接锁或执行长 EXIF。结合当前版本 closing 的取消机制：保存中阻止关闭；编辑层打开时原生询问是否关闭并放弃未保存修改。为避免 dirty 同步竞态，桌面关闭采用“编辑层打开即询问”的保守规则；表单内部取消仍仅在确有修改时询问。
- `set_editor_open(true)` 要在展示可编辑表单之前 await；关闭表单且用户确认取消/保存成功后 await false。失败时保留编辑状态。查看不设置 true。没有编辑层时正常退出，不要求每次退出确认。

### E. 前端组织、DOM 与状态

原生 ES modules：index.html 加载 `<script type="module" src="app.js">`。app.js 导入 editor.js/chart.js；editor.js 不反向 import app.js，提供 `configureEditor({callApi, notify, refreshAll})` 注入函数，避免循环依赖。可新增短小 ui_helpers.js 统一纯文本节点创建，但不得引入前端构建框架。

建议稳定 DOM ID：

- `nav-records`、`nav-stats`、`records-page`、`stats-page`。
- `record-summary`、`record-search`、`new-record`、`records-table`、`records-body`、`records-empty`、`records-error`、`records-retry`。
- `stats-cards`、`granularity`、`timeline-chart`、`timeline-warning`、`stats-table`、`stats-body`、`stats-error`。
- `record-dialog`、`record-form`、`dialog-title`、`location-input`、`date-input`、`equipment-input`、`notes-input`、`photo-import`、`species-input`、`species-candidates`、`species-add`、`species-list`、`species-count`、`form-message`、`cancel-record`、`save-record`。
- `toast-region`、`confirm-dialog`。静态 HTML 可以声明图标 SVG；用户内容不可用模板字符串拼成 HTML。

页面状态：recordsCache、searchQuery、recordsSort、statsSort、page、loadSequence、statsSequence。编辑状态：recordId、readOnly、speciesItems、initialSnapshot、saving、resolving、photoBusy、editorSession、suggestSequence。前端不得在真实模式植入 58 次/75 种或示例记录。

初始化兼容：bridge 已存在则直接 start；否则仅监听一次 pywebviewready。若长时间无 bridge，显示“请通过桌面入口启动”，不要访问示例数据库。载入与重试绑定同一逻辑。

搜索与排序：搜索从 recordsCache 筛地点和鸟名，不每个按键查数据库。地点/鸟种用 Intl.Collator('zh-CN')，计数和序号按数值，日期默认沿用服务端原顺序，手动排序规范 ISO 字符串；无效旧日期保持可见。排序和筛选后可视序号从 1 重编号，操作绑定 record.id 而非行号。默认仅日期降序，不误排序画面后操作错记录。

列宽初值 no 6%、location 19%、date 13%、species 28%、equipment 19%、actions 15%，records-table 最小宽度 960 CSS px；列头拖拽后 no/location/date/species/equipment/actions 的最小像素宽为 56/180/120/240/180/184。使用 colgroup 和 table-layout: fixed。列头拖拽只改列宽，不触发排序。恢复默认清除列宽覆盖；本次列宽只在会话保留，不依赖 private_mode 下的跨次 localStorage。

详情与编辑：日期输入用 text + YYYY-MM-DD 提示以展示旧格式，保存成功后写回规范日期；不可用 date input 导致无效旧日期悄然消失。鸟种条目保留旧 id；未知名称显式显示“名录未匹配”。历史重复显示“X 种（Y 条，含重复）”，保存经过统一 dedupe；不直接篡改历史读取。

dirty 判断基于 JSON.stringify 的稳定 snapshot：仅 id、地点、日期、器材、备注、species 的 id/name 顺序及待添加输入；不将显示状态或异步候选计入修改。编辑初载完后设置 initialSnapshot。候选选择/删除/照片读取影响 snapshot。查看模式不显示保存/添加/删除，备注仍是纯文本。

异步竞态：鸟名候选 debounce 180ms，每次输入递增 suggestSequence，关闭/重开表单也递增 editorSession；返回时两个值均相符才更新。添加鸟种和照片读取也检查 session。保存等待当前 resolve 完成，期间禁用重复操作；用户关表单不能让旧照片结果进入下一个表单。任务完毕 finally 恢复 busy 状态。

键盘：鸟名输入 ArrowUp/Down 选择候选、Enter 选择或原名添加、Escape 关闭候选；候选关闭后 Escape 才取消编辑。Tab 不离开当前弹层。关闭恢复触发按钮焦点。采用原生 dialog.showModal 提供背景 inert；不要让 Enter 在鸟名输入上意外提交整张表单。

保存提交：补入输入框非空名称 -> 后端同键判重 -> 组装最小 payload -> await save_record -> 关闭编辑层 -> refreshAll。刷新失败不得显示“保存失败”，应显示“记录已保存，但列表刷新失败，请重试”，避免用户再次新增同一记录。

### F. 字体、缩放与曲线具体决定

CSS 变量集中定义确认的七个颜色。页面基准 16px、正文 400、按钮/标题 700、辅助 14px；padding 使用整数 CSS px，避免依赖半像素定位文字。不设置 letter-spacing 拉开正文，不添加 text-shadow 去模拟抗锯齿。输入框继承 font，标题最大 28px；统计卡数字可以 32px。所有表格内容保留文本可选中，长内容省略后提供 title 或详情查看。

现有预览虽由 Qt 生成，仅用于视觉设计；新界面必须在 WebView2 中渲染。两倍像素预览不等于 WebView2 字体已验证。安装后阅读实际 site-packages/webview/platforms/winforms.py、edgechromium.py 及 DPI 相关代码，不根据 GitHub master 假设安装版行为。

DPI 默认目标是兼容的 Per-Monitor V2。若当前版本已经配置合适感知方式，不重复调用；否则在 webview 导入和 native handle 创建前设置 Windows API，允许 manifest 已设置时的 access denied 情况。不得“修复”成每显示器倍率写死或让 Windows 位图放大。若需要新增 DPI manifest，创建 resources/BirdRecorderWeb.manifest 并仅在 build-web 中引用，记录实际设置和 WinForms 支持限制。

保持原生标题栏、白色窗口背景、不开透明窗口、不用 GPU 开关或实验 Chromium flags 作为默认字体方案。首选完整真实字体而不是补丁式 text-rendering 设置。

SVG 曲线：容器实际宽度通过 ResizeObserver 获取；逻辑 viewBox 宽度最少 600，高度约 300，左右边距 48/24，上下 24/44。两条线为 count（绿实线）和 cumulative（深绿虚线）。Y 最大值至少 1，采用 1/2/5×10^n 的 nice step，约 5 段；不允许除零。

X 使用各点 end 的日期对应时间距离，单点置中；两个同 end 不应出现在 timeline，但若异常出现不得崩溃。刻度最多 6–8 个，保留首末，避免标签碰撞。每个点的可聚焦目标带完整 aria-label，hover/focus 同步显示文字详情，移动离开恢复。SVG viewBox 不用于缩放正文；图表标签字号保持约 13px，ResizeObserver 重绘尺寸后重新排刻度。

长时间序列只减少刻度，不静默抽掉业务点。全无效日期 points=[] 时显示“暂无有效日期记录可绘制”，totals 不清零。只有一个点仍有标记和详情；无新鸟也显示 count 与累计量。

### G. 环境与打包步骤

以下为实施阶段要执行的命令，当前未执行依赖安装/打包；以命令退出码和日志判断结果，不提前宣称成功。

```powershell
Set-Location 'F:\YHC\Codex\bird'
& 'C:\Program Files\Python310\python.exe' -m pip install pywebview
```

安装后只把实际用到的包及版本写进 requirements-web.txt：pywebview、Windows 所需 pythonnet/proxy-tools/bottle、xlrd、ExifRead，以及若新后端真的用到才保留的 pypinyin。记录依赖链，不将环境中所有科研包 pip freeze 到此项目。后续通过 requirements 安装复现；不要假造版本号。

build-web.ps1 保持 ASCII 文本，$ErrorActionPreference='Stop'，$python 指向现有解释器，Set-Location $PSScriptRoot，Get-ChildItem 找 XLS；没有或多于一份时给出明确处理，不猜资源。执行后检查 $LASTEXITCODE，失败 throw，不能仍输出 Done。

PyInstaller 参数在确认安装依赖后确定，至少包含：

```text
--noconfirm --clean --onefile --windowed --name BirdRecorderWeb
--exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide2 --exclude-module PySide6
--hidden-import xlrd --hidden-import exifread
--collect-all webview
--add-data <absolute frontend path>;bird_app/frontend
--add-data <absolute xls path>;.
--add-data <absolute resources/exiftool.exe path>;.
bird_app/desktop.py
```

使用结构化 PowerShell 参数数组，不把有中文或空格的路径拼成 Invoke-Expression。WebView2/pythonnet DLL 交给实际版本 hook 收集；若日志指出漏资源才按安装版布局补，不能凭空添加不存在的 DLL。不要整体 collect-all 当前 Python 环境。

源码 resource_path('bird_app/frontend/index.html') 取项目根；frozen 取 sys._MEIPASS。提供绝对本地路径并开启 http_server，让模块脚本通过内部服务器加载；不要 file://。静态服务器根只用于 frontend 资源，确认其目录不暴露项目数据库/修复日志。桌面入口复用 database.DB_PATH，与页面资源分开。

构建后产物 dist/BirdRecorderWeb.exe 与旧 BirdRecorder.exe 同目录，则两者使用同一份 dist/bird_records.db。项目根的库与 dist 的库本来是不同文件；不要为了展示数据自动复制根库到 dist 或读取另一个个人目录。交接必须讲清楚“用 EXE 目录的数据库”，数据库选择 UI 不在本次范围。

### H. 完成标准与交接记录

- Task 1 完成：公开桥接仅白名单业务方法，JSON 字段符合契约，连接/线程/错误静态审阅记录完成。
- Task 2 完成：入口、静态资源、浅色 CSS、字体/DPI 代码与依赖记录齐全；是否实际观察字体另列。
- Task 3 完成：真实列表/详情/编辑/删除/搜索/列宽/照片/候选流程全部有实现，失败不丢表单，取消与未保存行为有代码。
- Task 4 完成：四项统计、详情表和两种曲线量的四种粒度有实现，空/单点/无效日期路径明确。
- Task 5 完成：独立构建真实退出成功、新 EXE 存在、打包日志和启动说明交付；若不能构建则不得标完成，报告具体阻碍。
- 无新增或运行测试授权，不启动 tests/test_regressions.py，也不把开启新 EXE 后“进程还活着”称为功能正确。需要实际运行验证时由用户明确要求，验证数据使用临时库，不向现有库写假记录。
- handoff 包含新增/修改文件列表、框架及 Python 版本、新 EXE 大小与时间、构建警告、旧库路径、字体措施、未验证场景、后续启动命令与修复日志链接。注意以前修复的 459+11 是之前工作的结果，不算本次新 UI 测试。

### I. 官方依据与版本注意

- [pywebview API](https://pywebview.flowrl.com/api/)：本地窗口参数、原生文件选择、关闭取消事件。
- [pywebview 打包](https://pywebview.flowrl.com/guide/freezing.html)：PyInstaller 与未使用 UI 框架排除。
- [pywebview 桥接源码](https://github.com/r0x0r/pywebview/blob/master/webview/util.py)：线程回调及公开属性遍历；实施时需以实际安装版再次核对。
- [pywebview Windows 源码](https://github.com/r0x0r/pywebview/blob/master/webview/platforms/winforms.py)：窗口尺寸与 DPI；master 可能领先稳定版，不直接复制假定行为。
- Microsoft DPI 资料见设计文档，不保证所有显示器及用户系统字体设置都消除锯齿。

### J. 实际执行结果（2026-10-02）

- Task 1–4 已实现并完成静态自审：后端逐操作创建/关闭连接、统计一致快照、HTML 字段纯文本输出、编辑状态/写入关闭保护、异常日期提示和曲线边界均按上文契约落地。此次不声称运行测试通过。
- Task 5 已完成：`.\build-web.ps1` 使用 Python 3.10.6 和 PyInstaller 6.20.0 退出码 0，生成 `dist/BirdRecorderWeb.exe`（31,254,707 bytes，2026-10-02 11:02:11 UTC）。
- Windows 目标构建提示无法收集可选的 Android pywebview 模块；生成的 warn 文件列有其他非 Windows/可选 import。这些警告没有阻止 Windows 构建。
- Node 解析三份 JavaScript、PowerShell 解析 ASCII 打包脚本、77 个 HTML id 定义与直接选择器静态核对均通过。
- 用户随后报告卡在“载入记录”。浏览器探针确认 Bottle 返回 `app.js` 的 Content-Type 为 `text/plain`，浏览器未执行主模块；另修正 pywebview `Function()` 与 CSP 的兼容及 API 就绪竞态。
- 修正后通过隐藏 WebView2 + 临时空数据库的源码运行探针：列表桥接自动调用成功，前端显示“共 0 条记录”，空状态可见，`app.js`、`editor.js`、`chart.js` 均已加载。该结果不等于已直接启动打包 EXE。
- 修复后的 `dist/BirdRecorderWeb.exe` 已再次构建成功，31,254,962 bytes，UTC 2026-10-02 11:24:30，SHA-256 `F290E509B68C07C033AFC93462B865C736CED50A753E48BA0B4222441DCF861E`。旧 EXE 与两份 DB 哈希仍与构建前相同；冻结 EXE 指向其旁边的 `dist/bird_records.db`。
- 未运行测试套件、未直接启动打包 EXE，因此窗口前台视觉、编辑/删除交互与字体实际抗锯齿仍未验证。详细证据及范围见 `docs/WEB-UI-HANDOFF-2026-10-02.md`。

### K. 第二轮实际交付验证（2026-10-02 19:50）

用户要求重新处理并补充全局滚轮。现已修复桥接三个闭包参数遮蔽错误、保存后编辑按钮禁用、表格垂直滚动传播，以及实际截图发现的统计图文字描边和日期重叠。

最新 EXE：31,255,831 bytes，UTC 11:49:52，SHA-256 `2D16ED8DEE5BC020DCE907F1F87BEA4A58BA09EB7049FF8F142DE46C8F10AAAB`。实际启动该 EXE 并在数据库副本中执行 25 个流程/截图步骤，冷启动/重载、滚轮、查看、新增、连续编辑保存、删除、四种统计粒度均通过；浏览器错误为空。桥接 3 个测试、数据一致性 11 个测试及原有回归脚本 459 项检查通过，旧 EXE 和现有 DB 哈希相同。上一节未运行 EXE/测试的描述仅代表首次交付的历史状态。

详细日志：`docs/SECOND-PASS-FIXES-2026-10-02.md`；机器报告：`docs/WEB-DESKTOP-VERIFICATION.json`；复现脚本：`scripts/verify-web-desktop.mjs`。真实照片选择/EXIF 导入与其他显示器环境不在本轮自动验证范围。

### L. 后续用户明确调整（2026-10-02 20:26）

累计曲线＋浅色加新柱、三字段悬停提示、记录概览三框、笔记图标间距和统一像素仙八色鸫头像已实现。天数口径已由用户确认：最早有效记录到今天、包含首日。保留旧 `count` 语义并新增 `new_species`；修复高 DPI 宽度取整不一致导致重绘循环与悬停消失。

最终 EXE：31,782,896 bytes，SHA-256 `A24AEC245AE3BEC1E28173FF02C7E511DFAD0C07B393EBE11E10A644BE9D7E42`。实际 EXE 验证 32 个步骤通过，7 个图标帧及打包 PNG/ICO 与源文件一致；7 个桥接/概览测试、11 个一致性测试、459 项原有回归检查通过。本轮当前数据库、项目根数据库和旧 EXE 哈希前后相同。详见 `docs/UI-REFINEMENTS-2026-10-02.md`。
