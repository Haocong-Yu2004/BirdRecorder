# 观鸟记录管理器

简体中文 | [English](README.en.md)

一款本地优先的 Windows 观鸟记录桌面程序。它把每次野外观察、鸟种名录、保护等级、时间趋势和“一鸟一档”放在同一个界面里，数据保存在本机 SQLite 数据库中。

当前主界面采用 **Python + pywebview（Edge WebView2）+ HTML/CSS/JavaScript**，已经不再使用 Qt 绘制。仓库中仍保留旧版 PyQt5 实现，仅用于兼容和历史参考。

![观鸟记录主界面](docs/images/web-records-verified.png)

## 当前状态

- `dist/BirdRecorderWeb_v1.3.exe` 是当前发布目录中最新命名的桌面程序。
- 它与 2026-11-03 验证记录中的 v1.2 产物使用相同 SHA-256，属于同一构建结果的不同发布文件名。
- 源码构建脚本默认输出 `dist/BirdRecorderWeb.exe`，不会自动覆盖带版本号的文件。
- 历史交接文档可能仍写作 v1.1 或 v1.2。功能状态以本文、源码和 `docs/UNIFIED-CATALOGUE-FIXES-2026-11-03.md` 为准。

## 主要功能

### 观鸟记录

- 新建、编辑、删除和查看行程，记录地点、日期、摄影器材、观察笔记和鸟种。
- 从照片 EXIF 读取拍摄日期和器材，不复制照片文件。
- 支持按地点、日期、鸟种、器材排序，以及按地点或鸟种搜索。
- 观鸟记录页支持全局鼠标滚轮和整页滚动。
- 顶部三张卡片显示记录鸟种数、最后一次观鸟时间，以及从最早有效记录到今天（含首日）的观鸟总天数。

### 鸟类名录检索

- 支持按中文名、英文名和学名搜索、选择鸟种。
- 合并 AviList 与中国鸟类名录 v12.0，保留两套名录各自补充的中文名、别名、保护等级和 IUCN 分级。
- 已处理同种异名、旧名、异体字和空格差异，统计、加新判断和鸟种档案使用同一身份键。

### 数据统计

- 展示历史鸟种数、行程数、国家一级保护鸟种数和国家二级保护鸟种数。
- 支持按天、月、季度和年查看鸟种发现趋势。
- 累计鸟种使用曲线，本期新发现使用浅色柱状图；鼠标悬停在数据点上方可查看日期、当次加新种数和累计种数。
- 鸟种记录详情支持排序；保护等级和 IUCN 分级以与鸟名同字号、同颜色的圆角标签显示。

### 一鸟一档

- 点击统计页鸟种名或等级标签可打开鸟种档案。
- 档案汇总首次观察、最近观察、记录次数、地点数量、历次相遇和对应行程。
- 国家保护等级和 IUCN 分级附有简短中文解释，并标明资料口径。

### 界面与资源

- 采用浅色界面、低圆角和统一的浅绿配色。
- 软件图标、窗口图标、网页 favicon 和界面头像统一使用像素风仙八色鸫头像。
- 界面资源位于 `bird_app/frontend/`，无需前端构建工具。

## 技术架构

```text
bird_app/frontend/      原生 HTML/CSS/JavaScript 界面与 SVG 图表
        │ pywebview js_api
        ▼
bird_app/web_service.py 本地服务与 JSON 接口
        │
        ├── bird_app/checklist.py       两份鸟类名录的加载与合并
        ├── bird_app/species_profile.py 鸟种档案和等级解释
        ├── bird_app/database.py        SQLite 读写、统计与去重
        └── bird_app/desktop.py         桌面窗口入口
```

核心依赖见 `requirements-web.txt`：

- `pywebview` 与 Edge WebView2：承载桌面界面和 Python 桥接。
- `xlrd`：读取中国鸟类名录 `.xls`。
- `ExifRead` 与 `resources/exiftool.exe`：读取照片元数据。
- `PyInstaller`：构建单文件 Windows 可执行程序。

界面不依赖 React、Vue、Node 构建链或在线服务。Node.js 只用于打包程序的桌面自动化验证。

## 数据与日志

程序使用 SQLite，主要表为 `records` 和 `record_species`。数据库位置随运行方式变化：

| 运行方式 | `bird_records.db` 位置 |
| --- | --- |
| 打包后的 EXE | 与 `BirdRecorderWeb*.exe` 同一目录 |
| 源码运行 | 项目根目录 |

升级或搬动程序前，请先完全退出程序，再备份 `bird_records.db`。照片只用于读取日期和器材，不会写入数据库。

运行日志位于 `%LOCALAPPDATA%\BirdRecorder\logs\desktop.log`，单个日志最大 1 MB，保留 3 个轮转文件。

## 鸟类名录合并规则

名录资源包括：

- `resources/avilist-basic-33698-taxa.csv`
- `中国观鸟年报-中国鸟类名录_v12.0.xls`
- `resources/avilist-provenance.md`

当前合并结果包含 11,172 个 AviList 种级名称和 32 个中国鸟类名录补充名称，共 11,204 个可检索名称。该数字是名称口径，不能当作独立分类单元数量。

重要规则：

1. 只在学名唯一对应等严格条件下确认为同种，不按相似名称模糊传播等级。
2. 有效的 AviList IUCN 分级优先；AviList 缺失时才使用确认同种的旧名录有效分级，两份资料都缺失时不会编造 `LC`。
3. 中国国家一级、二级保护等级来自中国鸟类名录。
4. “AviList 2026”是程序显示标签。随附 CSV 本身没有独立版本日期列，程序不会联网自动更新名录或等级。
5. 历史记录保留原始鸟名，不批量改名或迁移；查询、累计、加新和档案通过统一身份键归并。

更完整的来源、覆盖范围和验证证据见 `resources/avilist-provenance.md` 与 `docs/UNIFIED-CATALOGUE-FIXES-2026-11-03.md`。

## 从源码运行

### 环境要求

- Windows 10 或 Windows 11
- Python 3.10（构建脚本优先使用 `C:\Program Files\Python310\python.exe`）
- Microsoft Edge WebView2 Runtime

安装依赖：

```powershell
python -m pip install -r requirements-web.txt
```

启动程序：

```powershell
python bird_app\desktop.py
```

源码运行时，数据库为项目根目录的 `bird_records.db`。首次运行且文件不存在时，程序会创建空数据库。

## 构建发布程序

```powershell
powershell -ExecutionPolicy Bypass -File .\build-web.ps1
```

构建结果：

```text
dist\BirdRecorderWeb.exe
```

构建脚本会嵌入前端资源、两份鸟类名录、`exiftool.exe` 和像素风图标。`build-web.ps1` 与 `build.ps1` 需要保持 ASCII-only，以兼容 Windows PowerShell 5.1 的脚本编码。

发布时请先复制到临时目录验证，再决定是否改名并替换正式文件：

```powershell
Copy-Item .\dist\BirdRecorderWeb.exe .\dist\BirdRecorderWeb_v1.x.exe
```

验证 EXE 时使用数据库副本，避免临时测试记录进入正式数据库。

旧版 Qt 程序可由 `build.ps1` 生成 `dist\BirdRecorder.exe`，它不是当前主要开发入口。

## 测试与验证

### Python 回归测试

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

重点测试文件：

- `tests/test_regressions.py`：历史回归、统计口径、界面边界和旧数据兼容。
- `tests/test_avilist.py`：AviList 解析、旧名录合并、IUCN 补齐、别名和候选检索。
- `tests/test_species_profile.py`：一鸟一档、保护等级解释和标签。
- `tests/test_data_consistency.py`：日期、去重与统计一致性。
- `tests/test_web_service.py`：本地服务接口与概览天数口径。

### 打包程序端到端验证

验证脚本要求 Node.js 22+，会启动真实的打包 EXE，在临时目录使用数据库副本，并通过 WebView2 调试协议检查界面。默认验证 `dist/BirdRecorderWeb.exe`：

```powershell
node scripts\verify-web-desktop.mjs --unified
```

指定已经改名的发布文件：

```powershell
node scripts\verify-web-desktop.mjs --unified --exe=dist\BirdRecorderWeb_v1.3.exe
```

该命令会更新 `docs/UNIFIED-CATALOGUE-VERIFICATION-2026-11-03.json` 和 `docs/images/` 中的对应截图。它不会修改复制出来的正式数据库。

## 目录结构

```text
bird_app/
  desktop.py              pywebview 桌面入口
  web_service.py          本地数据与业务接口
  database.py             SQLite 表结构、查询、统计、加新
  checklist.py            名录加载、合并与搜索索引
  species_profile.py      一鸟一档和等级解释
  names.py                鸟名规范化与身份键
  dates.py                日期规范化
  exif_reader.py          照片元数据读取
  frontend/               浅色网页界面、图表与像素头像
  ui/                     旧版 PyQt5 实现（非主界面）
resources/                名录、图标、EXIF 工具及来源说明
tests/                    单元与回归测试
scripts/                  构建图标和桌面端到端验证脚本
docs/                     交接、修复日志、验证报告与截图
dist/                     发布 EXE 与用户数据库
```

## 开发注意事项

- 所有鸟种统计、加新判断和档案聚合必须复用 `checklist.identity_key`、`names.species_key` 及 `Database(..., identity_key=...)`，不要在界面层另写一套鸟名判等。
- 修改名录合并规则时，同时补充字段来源、冲突约束和缺项处理测试，不能把缺失值默认成 `LC` 或无危。
- 手动修改历史记录前先备份数据库。程序读取时会补充元数据，但不会因打开记录就批量改写历史鸟名和缓存字段。
- 界面继续使用现有原生模块结构；新增交互后运行 Python 回归测试和真实 EXE 端到端验证。
- `docs/` 中较早的修复日志、截图和数字属于历史快照，不能替代当前源码、最新交接文档和验证结果。

## 交接文档

- `docs/UNIFIED-CATALOGUE-FIXES-2026-11-03.md`：当前名录合并、IUCN 补齐、保护等级计数和统一身份的详细交接。
- `docs/UNIFIED-CATALOGUE-VERIFICATION-2026-11-03.json`：真实 EXE 端到端验证报告。
- `docs/MERGED-CATALOGUE-FIXES-2026-11-03.md`：较早的保护等级计数与旧名录候选修复记录。
- `docs/LUNA-UI-HANDOFF-2026-10-02.md`：浅色重写阶段的界面交接。
- `docs/CODE-REVIEW-2026-10-01.md`：早期代码审阅记录。
