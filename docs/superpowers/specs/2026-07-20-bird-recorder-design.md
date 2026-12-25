# 鸟类观察记录与统计系统 — 设计文档

## 概述

一款 Windows 桌面应用，用于鸟类摄影爱好者记录每次观鸟活动（地址、日期、器材、鸟种），自动从 RAW 照片 EXIF 提取日期与器材信息，匹配中国鸟类名录（v12.0）获取鸟种详情，自动判定"加新"鸟种，并统计种类总数。

## 技术栈

| 层 | 选型 |
|---|---|
| GUI 框架 | PyQt5 |
| 数据持久化 | SQLite（Python 自带 `sqlite3`） |
| EXIF 读取 | `exifread`（主），`exiftool` 回退（位于 `D:\Timelapse Toolbox\...\exiftool.exe`） |
| XLS 解析 | `xlrd` |
| UI 风格 | 深色主题，金色强调色（鸟类主题） |
| 打包 | PyInstaller → 单 exe |

## 项目结构

```
F:\YHC\opencode\projects\bird\
├── bird_app/
│   ├── main.py                # 入口，启动 PyQt5 应用
│   ├── database.py            # SQLite 建表、CRUD、统计查询
│   ├── checklist.py           # 读取 XLS 鸟类名录索引，提供匹配/查询
│   ├── exif_reader.py         # EXIF 读取（exifread + exiftool 回退）
│   ├── models.py              # dataclass 数据模型
│   └── ui/
│       ├── main_window.py     # 主窗口（侧栏 + 记录列表 + 统计）
│       ├── record_dialog.py   # 新建/编辑记录弹窗
│       └── styles.py          # QSS 样式表
├── resources/                 # 图标、资源文件
├── ui_mockup.html             # UI mockup（设计参考）
├── 中国观鸟年报-中国鸟类名录_v12.0.xls  # 鸟类名录（只读）
└── bird_records.db            # SQLite 数据库（运行时生成，已 gitignore）
```

## 数据库设计

### 表结构

```sql
CREATE TABLE records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    location TEXT NOT NULL,
    date TEXT NOT NULL,              -- YYYY-MM-DD
    equipment TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE record_species (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER NOT NULL,
    species_name TEXT NOT NULL,      -- 用户输入的中文名
    matched_name TEXT,               -- 名录匹配标准名
    english_name TEXT,
    iucn_status TEXT,                -- LC / NT / VU / EN / CR / DD
    protection_level TEXT,           -- 国家一级 / 国家二级 / —
    is_lifer INTEGER DEFAULT 0,      -- 0=非加新, 1=加新
    FOREIGN KEY (record_id) REFERENCES records(id) ON DELETE CASCADE
);
```

### 索引

- `record_species(record_id)` — 按记录 ID 查询鸟种
- `record_species(species_name)` — 全局查重（加新判定）

### 关键查询

- **历史鸟种总数**：`SELECT COUNT(DISTINCT species_name) FROM record_species`
- **单次记录鸟种数**：`SELECT COUNT(DISTINCT species_name) FROM record_species WHERE record_id = ?`
- **是否加新**：检查该鸟种在比当前记录更早的记录中是否从未出现
- **按鸟种搜索记录**：`SELECT DISTINCT r.* FROM records r JOIN record_species rs ON r.id=rs.record_id WHERE rs.species_name LIKE ?`

## 鸟类名录索引

从 XLS 的 `Checklist_12.0` 工作表中读取（行 9~1659），构建内存字典：

- `{中文名: {english_name, iucn_status, protection_level, scientific_name}}`
- 附录 1~5 中的物种也合并进索引
- 用户输入中文名时，优先精确匹配，无匹配时尝试模糊匹配（`difflib.get_close_matches`）

## 核心功能流程

### 新建记录

1. 用户点击"新建记录"
2. 弹出 Modal 对话框
3. 填写地址（必填）
4. 点击"从照片读取日期" → 文件选择器 → 读取 RAW 的 EXIF `DateTimeOriginal` → 填入日期字段
5. 点击"从照片读取器材" → 文件选择器 → 读取 RAW 的 EXIF `Make`/`Model`/`LensModel` → 填入器材字段
6. 也可手动修改日期/器材
7. 输入鸟种中文名 → 实时匹配名录 → 显示英文名、IUCN 等级、保护等级 → 标记"加新"（如首次出现）
8. 可继续添加多个鸟种，也可删除已添加的
9. 保存 → 写入 SQLite

### 编辑记录

- 加载已有数据到对话框
- 可增删鸟种（重新计算加新状态）
- 保存时更新

### 统计面板

- 侧栏显示：历史鸟种总数、总记录数
- 每条记录行显示该次记录的鸟种数

## UI 布局

```
┌──────────────────────────────────────────────────┐
│  🦅 BIRD RECORDER                                │
├──────────┬───────────────────────────────────────┤
│ 侧栏     │  工具栏: [搜索框] [新建记录]           │
│          ├───────────────────────────────────────┤
│ 📋 记录   │  记录列表表格                         │
│ 📊 统计   │  # │ 地址 │ 日期 │ 鸟种 │ 器材 │ 操作 │
│ 📖 名录   │  ─────────────────────────────────── │
│ ⚙️ 设置   │  1 │ 北京.. │ 7/15│ 4种 │ Sony..│ ✏️🗑️│
│ ──────── │  2 │ 云南.. │ 6/28│ 6种 │ Nikon│ ✏️🗑️│
│ 鸟种: 47  │  ...                                  │
│ 记录: 12  │                                       │
└──────────┴───────────────────────────────────────┘
```

### 配色方案

- 背景：深蓝灰色 `#1a1a2e`, `#16213e`, `#0f3460`
- 强调色（金色）：`#e8d5b7`, `#d4a857`
- 文字：`#e0e0e0`, `#ccc`, `#888`
- 危险色：`#e07070`
- IUCN 状态色：LC `#6c6`, NT `#c0a030`, VU `#e8a020`, EN `#e06040`, CR `#d04030`

## 错误处理

- EXIF 读取失败 → 显示错误提示，允许手动输入
- 名录匹配不到 → 仍允许添加该鸟种，标记为"未匹配"
- 数据库操作异常 → 弹窗提示，不崩溃
- 文件不存在 → 文件选择器限制，提示用户

## 未包含的功能（YAGNI）

- 图片缩略图/管理
- 导出/导入数据
- 地图显示
- 多用户
- 联网功能

## 打包

使用 PyInstaller 打包为单个 exe：
```bash
pyinstaller --onefile --windowed --icon=resources/icon.ico bird_app/main.py
```
