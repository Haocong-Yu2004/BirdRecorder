"""观鸟记录管理器回归测试。

运行方式（Windows，使用带 PyQt5 的 Python 3.10）：

    "C:\\Program Files\\Python310\\python.exe" tests\\test_regressions.py

测试全部在数据库副本上进行，绝不会改动真实的 bird_records.db。
默认优先使用 F:\\YHC\\图\\鸟种统计\\bird_records.db（存在时），否则使用项目内的 bird_records.db。
"""

import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

REAL_DB = r"F:\YHC\图\鸟种统计\bird_records.db"
FALLBACK_DB = os.path.join(ROOT, "bird_records.db")
SOURCE_DB = REAL_DB if os.path.isfile(REAL_DB) else FALLBACK_DB

from PyQt5.QtWidgets import QApplication, QMessageBox, QHeaderView   # noqa: E402
from PyQt5.QtCore import Qt                                          # noqa: E402

from bird_app.database import Database, dedupe_species, species_key   # noqa: E402
from bird_app.dates import normalize_date                             # noqa: E402
from bird_app.models import Record, Species                           # noqa: E402

app = QApplication.instance() or QApplication([])

FAILURES = []
CHECKS = [0]


def check(condition, message):
    CHECKS[0] += 1
    if not condition:
        FAILURES.append(message)
        print(f"  FAIL: {message}")
    return condition


def section(name):
    print(f"\n== {name} ==")


def fresh_db():
    fd, path = tempfile.mkstemp(suffix=".db", prefix="bird_test_")
    os.close(fd)
    shutil.copyfile(SOURCE_DB, path)
    return path


def use_db(path):
    """让 MainWindow() 打开指定的副本数据库。"""
    original = Database.__init__

    def patched(self, db_path=path):
        return original(self, db_path)

    Database.__init__ = patched
    return original


def restore_db(original):
    Database.__init__ = original


def schema_of(path):
    con = sqlite3.connect(path)
    try:
        return sorted(tuple(r) for r in con.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
    finally:
        con.close()


# --------------------------------------------------------------------- 数据层

def test_no_species_loss_when_adding_to_every_record():
    """问题 1 的回归测试：向任意一条已保存记录里增加鸟种，原有鸟种一个都不能少。"""
    section("向每条已保存记录增加一个鸟种，原有鸟种不丢失")
    path = fresh_db()
    try:
        before_schema = schema_of(path)
        db = Database(path)
        ids = [r["id"] for r in db.conn.execute("SELECT id FROM records ORDER BY id")]
        before = {rid: [s.species_name for s in db.get_species_by_record(rid)] for rid in ids}
        check(len(ids) > 0, "测试数据库里应当有记录")

        from bird_app.ui.record_dialog import RecordDialog
        for rid in ids:
            dlg = RecordDialog(db, rid)
            check([s.species_name for s in dlg.species_items] == before[rid],
                  f"记录 {rid} 打开后鸟种应与数据库一致")
            dlg.species_input.setText("测试鸟种X")
            dlg._add_species()
            check("测试鸟种X" in [s.species_name for s in dlg.species_items],
                  f"记录 {rid} 新增鸟种应出现在列表中")
            dlg._save()
            after = [s.species_name for s in db.get_species_by_record(rid)]
            missing = [n for n in before[rid] if n not in after]
            check(not missing, f"记录 {rid} 保存后丢失了原有鸟种 {missing}")
            check(len(after) == len(before[rid]) + 1,
                  f"记录 {rid} 保存后应恰好新增 1 种（实际 {len(before[rid])} -> {len(after)}）")
        check(schema_of(path) == before_schema, "写入后数据库表结构不能被改变（保持兼容）")
        db.close()
    finally:
        os.remove(path)


def test_duplicate_species_is_rejected():
    section("同一条记录内重复添加鸟种会被拦下（避免“总数不变”）")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute("SELECT id FROM records ORDER BY id LIMIT 1").fetchone()["id"]
        existing = db.get_species_by_record(rid)[0].species_name
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)
        count_before = len(dlg.species_items)
        dlg.species_input.setText(existing)
        dlg._add_species()
        check(len(dlg.species_items) == count_before, "重复鸟种不应被加入列表")
        check("已在本次记录中" in dlg.species_hint.text(), "应提示该鸟种已存在")

        # 夹空格的写法（“乌 鸫”）同样要算重复，并且不能作为新鸟种入库
        spaced = existing[0] + "  " + existing[1:] if len(existing) > 1 else existing
        dlg.species_input.setText(spaced)
        dlg._add_species()
        check(len(dlg.species_items) == count_before, f"「{spaced}」应被视为「{existing}」的重复")

        dlg._save()
        names = [s.species_name for s in db.get_species_by_record(rid)]
        check(len(names) == len({species_key(n) for n in names}), "数据库里不应出现重复鸟种")
        check(not any(any(ch.isspace() for ch in n) for n in names), f"鸟名里不应残留空白：{names}")
        check(db.record_species_count(rid) == len(names), "鸟种总数应与实际行数一致")
        db.close()
    finally:
        os.remove(path)


def test_blank_species_cannot_wipe_a_record():
    section("鸟种列表为空/全空白时拒绝保存，绝不删光既有鸟种")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute(
            "SELECT record_id FROM record_species GROUP BY record_id HAVING COUNT(*) >= 2 LIMIT 1"
        ).fetchone()["record_id"]
        before = [s.species_name for s in db.get_species_by_record(rid)]

        # 数据库层兜底：空列表不得清空既有鸟种
        record = db.get_record_by_id(rid)
        try:
            db.update_record(record, [])
            check(False, "update_record 收到空鸟种列表时应拒绝")
        except ValueError:
            pass
        check([s.species_name for s in db.get_species_by_record(rid)] == before,
              "拒绝之后原有鸟种必须还在")

        # 界面层兜底：列表里只有空白鸟名时不能静默保存
        from bird_app.ui.record_dialog import RecordDialog
        warned = []
        original_warning = QMessageBox.warning
        QMessageBox.warning = lambda *a, **k: warned.append(a)
        try:
            dlg = RecordDialog(db, rid)
            dlg.species_items = [Species(species_name="   ")]
            dlg._save()
        finally:
            QMessageBox.warning = original_warning
        check(bool(warned), "空白鸟种应弹出提示")
        check([s.species_name for s in db.get_species_by_record(rid)] == before,
              "界面拒绝保存后，数据库里的鸟种必须原样保留")
        db.close()
    finally:
        os.remove(path)


def test_remove_only_removes_the_clicked_species():
    section("删除鸟种时只删除被点的那一条")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute(
            "SELECT record_id FROM record_species GROUP BY record_id HAVING COUNT(*) >= 3 LIMIT 1"
        ).fetchone()["record_id"]
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)
        total = len(dlg.species_items)
        target = dlg.species_items[1]
        widgets = [dlg.species_list_layout.itemAt(i).widget()
                   for i in range(dlg.species_list_layout.count() - 1)]
        widgets[1].on_remove(widgets[1])
        remaining = [s.species_name for s in dlg.species_items]
        check(target.species_name not in remaining, "被删除的鸟种应离开列表")
        check(len(remaining) == total - 1, f"其余鸟种必须全部保留（{total} -> {len(remaining)}）")
        dlg._save()
        names = [s.species_name for s in db.get_species_by_record(rid)]
        check(names == remaining, "保存后数据库里的鸟种应与界面一致")
        db.close()
    finally:
        os.remove(path)


def test_notes_are_not_wiped_on_edit():
    section("编辑记录时备注不会被清空（此前会被静默删除）")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.add_record(Record(location="测试地", date="2026-01-02", equipment="E",
                                   notes="重要备注：天气晴"),
                            [Species(species_name="白鹭")])
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)
        check(dlg.notes_input.toPlainText() == "重要备注：天气晴", "编辑时应载入原有备注")
        dlg.equipment_input.setText("新器材")
        dlg._save()
        record = db.get_record_by_id(rid)
        check(record.notes == "重要备注：天气晴", f"备注应保留，实际为 {record.notes!r}")
        check(record.equipment == "新器材", "器材应更新")
        db.close()
    finally:
        os.remove(path)


def test_update_keeps_existing_species_rows():
    section("保存时不改动未变化的鸟种行（差异写入，而不是清空重建）")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute(
            "SELECT record_id FROM record_species GROUP BY record_id HAVING COUNT(*) >= 2 LIMIT 1"
        ).fetchone()["record_id"]
        before = [(s.id, s.species_name, s.is_lifer) for s in db.get_species_by_record(rid)]
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)
        dlg.equipment_input.setText("只改器材")
        dlg._save()
        after = [(s.id, s.species_name, s.is_lifer) for s in db.get_species_by_record(rid)]
        check(before == after, "只改记录字段时，鸟种行（含主键与加新标记）不应发生变化")
        db.close()
    finally:
        os.remove(path)


def test_same_date_species_marks_only_one_lifer():
    section("同一天的多条记录只把一条标为加新")
    path = fresh_db()
    try:
        db = Database(path)
        db.add_record(Record(location="甲地", date="2030-01-01"), [Species(species_name="测试鸟Z")])
        db.add_record(Record(location="乙地", date="2030-01-01"), [Species(species_name="测试鸟Z")])
        flags = [r["is_lifer"] for r in db.conn.execute(
            "SELECT is_lifer FROM record_species WHERE species_name='测试鸟Z' ORDER BY record_id")]
        check(sum(flags) == 1, f"应有且仅有一条被标为加新，实际 {flags}")
        db.close()
    finally:
        os.remove(path)


def test_failed_write_is_atomic():
    section("写入失败时整体回滚，不留下半条记录")
    path = fresh_db()
    try:
        db = Database(path)
        n_before = db.total_records_count()
        try:
            # location 是 NOT NULL，这里必然触发 IntegrityError
            db.add_record(Record(location=None, date="2026-01-01"), [Species(species_name="白鹭")])
            check(False, "写入应抛出 sqlite3 错误")
        except sqlite3.Error:
            pass
        check(db.total_records_count() == n_before,
              "失败的写入不应留下 records 行（此前会残留脏数据）")
        db.close()
    finally:
        os.remove(path)


def test_date_normalization():
    section("日期规范化")
    check(normalize_date("2026-05-29") == "2026-05-29", "标准格式")
    check(normalize_date("2026/5/9") == "2026-05-09", "斜杠格式补零")
    check(normalize_date("2026年5月9日") == "2026-05-09", "中文格式")
    check(normalize_date("2026-05-29 08:31:00") == "2026-05-29", "带时间")
    check(normalize_date("2026-13-01") is None, "非法月份应被拒绝")
    check(normalize_date("") is None, "空值应被拒绝")


def test_dialog_rejects_bad_date_and_keeps_data():
    section("日期非法时保存被拒绝，且数据库不变")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute("SELECT id FROM records ORDER BY id LIMIT 1").fetchone()["id"]
        before = db.get_record_by_id(rid).date
        from bird_app.ui.record_dialog import RecordDialog
        warned = []
        original_warning = QMessageBox.warning
        QMessageBox.warning = lambda *a, **k: warned.append(a)
        try:
            dlg = RecordDialog(db, rid)
            dlg.date_input.setText("昨天")
            dlg._save()
        finally:
            QMessageBox.warning = original_warning
        check(bool(warned), "应弹出日期格式提示")
        check(db.get_record_by_id(rid).date == before, "日期非法时不应写入数据库")
        db.close()
    finally:
        os.remove(path)


def test_pending_input_is_saved():
    section("输入框里还没按回车的鸟名，保存时不会丢")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute("SELECT id FROM records ORDER BY id LIMIT 1").fetchone()["id"]
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)
        before = len(dlg.species_items)
        dlg.species_input.setText("测试鸟种Y")     # 只输入，不按回车
        dlg._save()
        names = [s.species_name for s in db.get_species_by_record(rid)]
        check("测试鸟种Y" in names, f"未提交的输入也应在保存时写入，实际 {names}")
        check(len(names) == before + 1, "应恰好新增 1 种")
        db.close()
    finally:
        os.remove(path)


def test_dedupe_and_variant_glyphs():
    section("鸟种去重与异体字合并")
    merged = dedupe_species([Species(species_name=" 白鹭 "), Species(species_name="白鹭"),
                             Species(species_name="小鸊鷉"), Species(species_name="小䴙䴘")])
    check(len(merged) == 2, f"应合并为 2 种，实际 {len(merged)}")
    check(species_key("小鸊鷉") == species_key("小䴙䴘"), "异体字应视为同一鸟种")


# ----------------------------------------------------------------------- 界面

def test_records_columns_are_adaptive_and_draggable():
    section("问题 2 的回归测试：列宽自适应可用宽度，拖动互不影响")
    path = fresh_db()
    original = use_db(path)
    try:
        import bird_app.ui.main_window as mw
        win = mw.MainWindow()
        win.resize(1180, 720)
        win.show()
        app.processEvents()

        header = win.table.horizontalHeader()
        count = win.table.columnCount()
        check(win.table.rowCount() > 0, "记录列表应有数据")
        modes = [header.sectionResizeMode(i) for i in range(count)]
        check(all(m == QHeaderView.Interactive for m in modes),
              f"所有列都必须是 Interactive（此前地址/器材是 Stretch，完全拖不动）：{modes}")

        def total():
            return sum(header.sectionSize(i) for i in range(count))

        min_required = mw.min_table_width(mw.COLUMN_KEYS, mw.COLUMN_LAYOUT, win._column_overrides())
        slack = 8

        viewport = win.table.viewport().width()
        check(total() <= max(viewport, min_required) + slack,
              f"列宽不应超出可视宽度（合计 {total()}，可视 {viewport}）")
        check(total() >= min(viewport, min_required) - slack,
              f"列宽应把可视宽度填满，而不是留一大截空白（合计 {total()}，可视 {viewport}）")

        # 放大窗口 → 跟着变宽，依旧正好填满
        win.resize(1600, 820)
        app.processEvents()
        app.processEvents()
        wide_viewport = win.table.viewport().width()
        check(abs(total() - wide_viewport) <= 4,
              f"放大窗口后应自适应填满（合计 {total()}，可视 {wide_viewport}）")

        # 缩小窗口 → 跟着收窄，不出现无谓的横向滚动条
        win.resize(1000, 700)
        app.processEvents()
        app.processEvents()
        small_viewport = win.table.viewport().width()
        check(total() < wide_viewport, f"缩小窗口后列宽应收窄（{total()}）")
        check(total() <= max(small_viewport, min_required) + slack,
              f"缩小后不应超出可视宽度（合计 {total()}，可视 {small_viewport}）")

        # 拖动某一列只改那一列
        win.resize(1180, 720)
        app.processEvents()
        app.processEvents()
        before = [header.sectionSize(i) for i in range(count)]
        header.resizeSection(1, before[1] + 60)
        app.processEvents()
        after = [header.sectionSize(i) for i in range(count)]
        check(after[1] == before[1] + 60, f"拖动“地址”应真的改变宽度（{before[1]} -> {after[1]}）")
        check(after[2] == before[2], "拖动“地址”不应改变“日期”宽度")
        check(after[3] == before[3], "拖动“地址”不应改变“鸟种”宽度")
        check(after[4] == before[4], "拖动“地址”不应改变“器材”宽度")
        win.close()
    finally:
        restore_db(original)
        os.remove(path)


def test_sorting_every_column_is_safe_and_renumbers():
    """点击表头排序不能让程序崩溃，且“#”列要重新编号。

    说明：早先的实现在 sortIndicatorChanged 里直接改单元格，实测会触发 Qt 访问冲突
    （进程直接消失），这里覆盖全部列的升降序排序。
    """
    section("按每一列排序都安全，并重排序号")
    path = fresh_db()
    original = use_db(path)
    try:
        import bird_app.ui.main_window as mw
        win = mw.MainWindow()
        win.show()
        app.processEvents()
        rows = win.table.rowCount()
        check(rows > 1, "需要多行数据才能验证排序")

        for column in range(win.table.columnCount()):
            for order in (Qt.AscendingOrder, Qt.DescendingOrder):
                win.table.sortItems(column, order)
                app.processEvents()          # 让延后的重编号执行
                app.processEvents()
                numbers = [win.table.item(r, 0).text() for r in range(rows)]
                check(numbers == [str(i + 1) for i in range(rows)],
                      f"按第 {column} 列（order={int(order)}）排序后，序号应为 1..{rows}")

        # “#”列只是行号：点它应回到默认的日期降序，而不是按行号乱排
        win.table.sortItems(0, Qt.AscendingOrder)
        app.processEvents()
        app.processEvents()
        dates = [win.table.item(r, 2).text() for r in range(rows)]
        check(dates == sorted(dates, reverse=True),
              f"点“#”应回到日期降序，实际前几行：{dates[:3]}")

        # 排序后仍能定位到正确的记录（用日期列校验顺序）
        win.table.sortItems(2, Qt.AscendingOrder)
        app.processEvents()
        app.processEvents()
        dates = [win.table.item(r, 2).text() for r in range(rows)]
        check(dates == sorted(dates), f"按日期升序后行的日期应有序：{dates[:3]}...")

        # 搜索过滤后重新载入，序号同样要连续
        win.load_records("鹭")
        app.processEvents()
        filtered = win.table.rowCount()
        numbers = [win.table.item(r, 0).text() for r in range(filtered)]
        check(numbers == [str(i + 1) for i in range(filtered)], "过滤后序号应连续")
        win.close()
    finally:
        restore_db(original)
        os.remove(path)


def test_species_input_completer():
    """方案 A：鸟名输入框有下拉候选，选中即加入，不再依赖模糊匹配去猜。"""
    section("鸟名输入框下拉候选（种级中文名）")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute("SELECT id FROM records ORDER BY id LIMIT 1").fetchone()["id"]
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)

        completer = dlg.species_input.completer()
        check(completer is not None, "输入框应挂上补全器")
        if completer is None:
            db.close()
            return

        model = completer.model()
        names = [model.index(i, 0).data() for i in range(model.rowCount())]
        check(model.rowCount() > 1000, f"候选应包含全部种级鸟名，实际 {model.rowCount()}")
        check("普通翠鸟" in names, "候选里应有 普通翠鸟")
        check("白鹭" in names, "候选里应有 白鹭")
        check("鸭科" not in names, "科/属等高阶类群不应作为候选")
        check(len(names) == len({species_key(n) for n in names}), "候选不应有重复鸟种")
        check(completer.filterMode() == Qt.MatchContains, "应支持输入名字中间的字进行筛选")
        check(completer.caseSensitivity() == Qt.CaseInsensitive, "应忽略大小写")

        # 输入“翠”、以及名录用字“小䴙”应筛出候选（“翠鸟”正是以前会被猜成“蓝耳翠鸟”的场景）
        completer.setCompletionPrefix("翠")
        check(completer.completionCount() > 0, "输入“翠”应有候选")
        completer.setCompletionPrefix("小䴙")
        check(completer.completionCount() > 0, "输入“小䴙”应有候选")

        # 选中候选 → 立即加入记录
        before = len(dlg.species_items)
        dlg._on_candidate_chosen("普通翠鸟")
        check(len(dlg.species_items) == before + 1, "选中候选应立刻加入记录")
        check(dlg.species_items[-1].species_name == "普通翠鸟", "加入的应是候选里的标准名")
        check(dlg.species_items[-1].english_name == "Common Kingfisher",
              f"应带上名录英文名，实际 {dlg.species_items[-1].english_name!r}")
        check(dlg.species_input.text() == "", "加入后输入框应清空")
        dlg._add_species()
        check(len(dlg.species_items) == before + 1, "空输入回车不应重复添加")

        # 再选一次同一个候选 → 应被查重拦下
        dlg._on_candidate_chosen("普通翠鸟")
        check(len(dlg.species_items) == before + 1, "重复选择同一鸟种不应重复加入")
        check("已在本次记录中" in dlg.species_hint.text(), "重复选择应给出提示")

        # 手打但没选候选：不再把“另一种鸟”的信息安上去，只提示去下拉里选
        dlg.species_input.setText("翠鸟")
        dlg._add_species()
        fuzzy_added = dlg.species_items[-1]
        check(fuzzy_added.species_name == "翠鸟", "应原样记录用户输入的名称")
        check(fuzzy_added.matched_name is None,
              f"模糊猜到的鸟不应被采用，实际 matched_name={fuzzy_added.matched_name!r}")
        check("下拉候选" in dlg.species_hint.text(),
              f"应提示从下拉候选里选，实际提示 {dlg.species_hint.text()!r}")

        # 候选用名录的字形；用户手打旧字形（小鸊鷉）时，回车仍会经规范化正确匹配
        dlg.species_input.setText("小鸊鷉")
        dlg._add_species()
        check(dlg.species_items[-1].matched_name == "小䴙䴘",
              f"旧字形应被规范化匹配到名录标准名，实际 {dlg.species_items[-1].matched_name!r}")

        dlg._save()
        stored = [s.species_name for s in db.get_species_by_record(rid)]
        check(stored.count("普通翠鸟") == 1, f"数据库里应只有一条普通翠鸟，实际 {stored}")
        db.close()
    finally:
        os.remove(path)


def test_cells_have_room_for_their_text():
    """单元格不能窄到把文字省略掉：两位数编号、完整日期、操作按钮都要放得下。"""
    section("单元格宽度要放得下文字（编号/日期/操作按钮）")
    path = fresh_db()
    original = use_db(path)
    try:
        from PyQt5.QtGui import QFontMetrics
        from PyQt5.QtWidgets import QPushButton
        import bird_app.ui.main_window as mw
        win = mw.MainWindow()
        win.resize(1180, 720)
        win.show()
        app.processEvents()
        app.processEvents()

        header = win.table.horizontalHeader()
        metrics = QFontMetrics(win.table.font())
        padding = 2 * mw.ITEM_H_PADDING + 4

        check(header.sectionSize(0) >= metrics.horizontalAdvance("100") + padding,
              f"“#”列要放得下三位数编号（列宽 {header.sectionSize(0)}，"
              f"需要 {metrics.horizontalAdvance('100') + padding}）")
        check(header.sectionSize(2) >= metrics.horizontalAdvance("2026-09-30") + padding,
              f"日期列要放得下完整日期（列宽 {header.sectionSize(2)}，"
              f"需要 {metrics.horizontalAdvance('2026-09-30') + padding}）")

        cell = win.table.cellWidget(0, win.table.columnCount() - 1)
        check(cell is not None, "操作列应有按钮")
        check(cell.sizeHint().width() <= header.sectionSize(5) + 2,
              f"操作列要放得下三个按钮（列宽 {header.sectionSize(5)}，需要 {cell.sizeHint().width()}）")
        for btn in cell.findChildren(QPushButton):
            check(btn.width() >= btn.minimumSizeHint().width()
                  and btn.height() >= btn.minimumSizeHint().height(),
                  f"按钮「{btn.text()}」被压小了：实际 {btn.width()}x{btn.height()}，"
                  f"最小 {btn.minimumSizeHint().width()}x{btn.minimumSizeHint().height()}")

        win.close()
    finally:
        restore_db(original)
        os.remove(path)


def test_ui_smoke_over_every_record():
    section("界面冒烟测试：逐条打开查看/编辑窗口")
    path = fresh_db()
    original = use_db(path)
    try:
        import bird_app.ui.main_window as mw
        from bird_app.ui.view_dialog import ViewRecordDialog
        win = mw.MainWindow()
        win.show()
        app.processEvents()
        errors = []
        for record in win.db.get_all_records():
            try:
                dlg = ViewRecordDialog(win.db, record, win.db.get_species_by_record(record.id))
                dlg.show()
                dlg.grab()
                dlg.close()
                edit = mw.RecordDialog(win.db, record.id)
                edit.show()
                edit.grab()
                edit.close()
            except Exception as exc:
                errors.append(f"记录 {record.id}: {type(exc).__name__}: {exc}")
        check(not errors, f"逐条打开界面时不应报错：{errors[:3]}")

        win._switch_page(1)
        app.processEvents()
        check(win.stats_page.total_records.text() not in ("", "—"), "统计页应能刷新")
        win.close()
    finally:
        restore_db(original)
        os.remove(path)


def test_edit_dialog_species_list_is_visible():
    section("编辑窗口里鸟种列表要有可见高度（此前被挤到几十像素）")
    path = fresh_db()
    try:
        db = Database(path)
        rid = db.conn.execute(
            "SELECT record_id FROM record_species GROUP BY record_id ORDER BY COUNT(*) DESC LIMIT 1"
        ).fetchone()["record_id"]
        from bird_app.ui.record_dialog import RecordDialog
        dlg = RecordDialog(db, rid)
        dlg.resize(680, 700)
        dlg.show()
        app.processEvents()
        height = dlg.species_scroll.height()
        check(height >= 210, f"鸟种列表可见高度应不少于 210px（minimumHeight），实际 {height}px")
        count = len(dlg.species_items)
        check(dlg.species_count_label.text().startswith(f"已添加 {count} 种"),
              f"应显示 已添加 {count} 种，实际 {dlg.species_count_label.text()!r}")
        dlg.close()
        db.close()
    finally:
        os.remove(path)


def test_species_timeline_data():
    """曲线数据：按天/月/季度/年聚合，累计单调不减，异体字不重复计数。"""
    section("鸟种数目-时间曲线数据（四种粒度）")
    # 用一个全新的空库，避免真实库的记录混进来
    path = os.path.join(tempfile.mkdtemp(prefix="bird_timeline_"), "t.db")
    try:
        db = Database(path)
        db.add_record(Record(location="甲", date="2026-01-05"), [Species(species_name="鸟A")])
        db.add_record(Record(location="乙", date="2026-01-20"),
                      [Species(species_name="鸟A"), Species(species_name="鸟B")])
        db.add_record(Record(location="丙", date="2026-04-02"), [Species(species_name="鸟C")])
        db.add_record(Record(location="丁", date="2026-04-03"),
                      [Species(species_name="鸟D"), Species(species_name="鸟C")])
        db.add_record(Record(location="戊", date="2027-02-01"), [Species(species_name="鸟A")])

        day = db.species_timeline("day")
        check([p["label"] for p in day["points"]] ==
              ["2026-01-05", "2026-01-20", "2026-04-02", "2026-04-03", "2027-02-01"],
              f"按天标签不对：{[p['label'] for p in day['points']]}")
        check([p["count"] for p in day["points"]] == [1, 2, 1, 2, 1],
              f"按天每次鸟种数不对：{[p['count'] for p in day['points']]}")
        check([p["cumulative"] for p in day["points"]] == [1, 2, 3, 4, 4],
              f"按天累计不对：{[p['cumulative'] for p in day['points']]}")
        check(day["points"][0]["start"] == day["points"][0]["end"] == "2026-01-05",
              "按天的时间段起止应为当天")

        month = db.species_timeline("month")
        check([p["label"] for p in month["points"]] == ["2026-01", "2026-04", "2027-02"],
              f"按月标签不对：{[p['label'] for p in month['points']]}")
        check([p["count"] for p in month["points"]] == [2, 2, 1],
              f"按月鸟种数（去重）不对：{[p['count'] for p in month['points']]}")
        check([p["cumulative"] for p in month["points"]] == [2, 4, 4],
              f"按月累计不对：{[p['cumulative'] for p in month['points']]}")
        check([p["records"] for p in month["points"]] == [2, 2, 1],
              f"按月记录数不对：{[p['records'] for p in month['points']]}")
        check(month["points"][0]["start"] == "2026-01-01" and month["points"][0]["end"] == "2026-01-31",
              f"按月时间段起止不对：{month['points'][0]}")

        quarter = db.species_timeline("quarter")
        check([p["label"] for p in quarter["points"]] == ["2026-Q1", "2026-Q2", "2027-Q1"],
              f"按季度标签不对：{[p['label'] for p in quarter['points']]}")
        check([p["cumulative"] for p in quarter["points"]] == [2, 4, 4],
              f"按季度累计不对：{[p['cumulative'] for p in quarter['points']]}")

        year = db.species_timeline("year")
        check([p["label"] for p in year["points"]] == ["2026", "2027"],
              f"按年标签不对：{[p['label'] for p in year['points']]}")
        check([p["count"] for p in year["points"]] == [4, 1],
              f"按年鸟种数不对：{[p['count'] for p in year['points']]}")
        check([p["cumulative"] for p in year["points"]] == [4, 4],
              f"按年累计不对：{[p['cumulative'] for p in year['points']]}")

        for granularity in ("day", "month", "quarter", "year"):
            timeline = db.species_timeline(granularity)
            cumulative = [p["cumulative"] for p in timeline["points"]]
            check(cumulative == sorted(cumulative), f"{granularity} 累计应单调不减：{cumulative}")
            check(cumulative[-1] == 4, f"{granularity} 末值应为全部不同鸟种数 4")
            check(timeline["total_species"] == 4 and timeline["record_count"] == 5,
                  f"{granularity} 总计不对：{timeline['total_species']}/{timeline['record_count']}")
            check(all(p["start"] <= p["end"] for p in timeline["points"]),
                  f"{granularity} 的时间段起止应对")

        # 异体字/夹空白算同一个鸟种，累计不能重复计数
        db.add_record(Record(location="己", date="2026-05-01"), [Species(species_name="小鸊鷉")])
        db.add_record(Record(location="庚", date="2026-05-02"), [Species(species_name="小䴙䴘")])
        db.add_record(Record(location="辛", date="2026-05-03"), [Species(species_name=" 鸟 A ")])
        month2 = db.species_timeline("month")
        # 2026-05 里只有“小䴙䴘”和“鸟A”两种：小鸊鷉/小䴙䴘 合并，' 鸟 A ' 与“鸟A”合并
        check([p["count"] for p in month2["points"]] == [2, 2, 2, 1],
              f"异体字/空白应算同一鸟种：{[p['count'] for p in month2['points']]}")
        check([p["cumulative"] for p in month2["points"]] == [2, 4, 5, 5],
              f"累计不对：{[p['cumulative'] for p in month2['points']]}")
        check(month2["total_species"] == 5, f"去重后总数应为 5，实际 {month2['total_species']}")
        db.close()
    finally:
        os.remove(path)


def test_stats_curve_widget():
    section("统计页曲线控件（含真实库与空库）")
    path = fresh_db()
    original = use_db(path)
    try:
        import bird_app.ui.main_window as mw
        from PyQt5.QtCore import QDate
        win = mw.MainWindow()
        win.resize(1180, 860)
        win.show()
        app.processEvents()
        win._switch_page(1)
        app.processEvents()
        app.processEvents()

        curve = win.stats_page.curve_widget
        timeline = win.db.species_timeline()
        check(curve.point_count == len(timeline["points"]) > 0,
              f"曲线点数应与数据一致（控件 {curve.point_count} / 数据 {len(timeline['points'])}）")

        first = QDate.fromString(timeline["points"][0]["start"], "yyyy-MM-dd")
        last = QDate.fromString(timeline["points"][-1]["end"], "yyyy-MM-dd")
        check(curve._span_days == first.daysTo(last),
              f"横轴跨度应为最早到最晚的天数（{curve._span_days} vs {first.daysTo(last)}）")
        check(curve._span_days > 0, "真实数据应跨越多天")
        check(curve.height() >= 250, f"曲线控件高度应够画图，实际 {curve.height()}")
        check(not curve.grab().isNull(), "曲线应能正常绘制")

        # 时间粒度可切换：按天/月/季度/年
        combo = win.stats_page.granularity_combo
        check(combo.count() == 4, f"应有 4 种时间粒度，实际 {combo.count()}")
        check([combo.itemData(i) for i in range(combo.count())] ==
              ["day", "month", "quarter", "year"], "粒度选项不对")
        for index, granularity in ((1, "month"), (2, "quarter"), (3, "year"), (0, "day")):
            combo.setCurrentIndex(index)
            app.processEvents()
            app.processEvents()
            expected = len(win.db.species_timeline(granularity)["points"])
            check(curve.granularity == granularity,
                  f"切到 {granularity} 后控件粒度不对：{curve.granularity}")
            check(curve.point_count == expected,
                  f"{granularity} 的点数应为 {expected}，实际 {curve.point_count}")
            check(not curve.grab().isNull(), f"{granularity} 视图应能正常绘制")

        # 悬停：命中最近的点并给出“某天/某月 · 当次 N 种 · 累计 M 种”
        index = curve.point_count - 1
        x = curve._x_positions()[index]
        check(curve.nearest_index(x) == index, "悬停应命中横坐标最近的点")
        check(curve.nearest_index(x + 5000) is None, "离数据点太远时不应命中")
        text = curve.tooltip_text(index)
        check("累计" in text and text.endswith("种"), f"提示文字不对：{text!r}")
        check(curve.tooltip_text(0).startswith(curve._points[0]["label"]),
              f"提示应以时间段开头：{curve.tooltip_text(0)!r}")
        curve._hover_index = index
        curve.update()
        app.processEvents()
        check(not curve.grab().isNull(), "悬停状态应能正常绘制")
        curve._hover_index = None

        # 按天时用“当次”，按月时用“当月”
        curve.set_timeline(win.db.species_timeline("day"))
        check("当次" in curve.tooltip_text(0) or "当天" in curve.tooltip_text(0),
              f"按天应显示“当次/当天”：{curve.tooltip_text(0)!r}")
        curve.set_timeline(win.db.species_timeline("month"))
        check("当月" in curve.tooltip_text(0), f"按月应显示“当月”：{curve.tooltip_text(0)!r}")
        win.close()
    finally:
        restore_db(original)
        os.remove(path)

    # 只有一天记录：不崩、只画一个日期刻度
    single = os.path.join(tempfile.mkdtemp(prefix="bird_single_"), "t.db")
    original = use_db(single)
    try:
        db = Database(single)
        db.add_record(Record(location="单天", date="2026-03-03"), [Species(species_name="鸟A")])
        db.close()
        import bird_app.ui.main_window as mw
        win = mw.MainWindow()
        win.show()
        win._switch_page(1)
        app.processEvents()
        app.processEvents()
        curve = win.stats_page.curve_widget
        check(curve.point_count == 1, f"单天记录应只有一个点，实际 {curve.point_count}")
        check(curve._span_days == 0, "单天跨度为 0")
        check(not curve.grab().isNull(), "单天记录也应能正常绘制")
        win.close()
    finally:
        restore_db(original)
        os.remove(single)

    # 空数据库：不崩、提示“暂无观鸟记录”
    empty = os.path.join(tempfile.mkdtemp(prefix="bird_empty_"), "t.db")
    original = use_db(empty)
    try:
        import bird_app.ui.main_window as mw
        win = mw.MainWindow()
        win.show()
        win._switch_page(1)
        app.processEvents()
        app.processEvents()
        check(win.stats_page.curve_widget.point_count == 0, "空库应没有曲线点")
        check(not win.stats_page.curve_widget.grab().isNull(), "空库也应能正常绘制占位提示")
        win.close()
    finally:
        restore_db(original)
        os.remove(empty)


def test_combo_popup_is_dark():
    """「时间粒度」下拉列表必须是深色：弹出列表默认取系统浅色调色板（白底浅字看不清）。"""
    section("下拉列表（时间粒度）深色主题")
    path = fresh_db()
    original = use_db(path)
    try:
        from PyQt5.QtGui import QPalette, QPixmap, QColor
        import bird_app.ui.main_window as mw
        win = mw.MainWindow()
        win.show()
        win._switch_page(1)
        app.processEvents()
        app.processEvents()

        combo = win.stats_page.granularity_combo
        view = combo.view()
        container = view.parentWidget()
        check(container is not None, "下拉列表外面应有容器（QComboBoxPrivateContainer）")

        for name, widget in (("容器", container), ("列表视图", view)):
            if widget is None:
                continue
            check(bool(widget.styleSheet()), f"{name}应设置深色样式表")
            base = widget.palette().color(QPalette.Base)
            text = widget.palette().color(QPalette.Text)
            check(base.lightness() < 110, f"{name}背景色应为深色，实际 {base.name()}")
            check(text.lightness() > 128, f"{name}文字色应为浅色，实际 {text.name()}")

        # 真渲染一次：先用洋红打底，若列表没画背景就会露出来
        combo.showPopup()
        app.processEvents()
        view.resize(160, 132)
        pixmap = QPixmap(view.size())
        pixmap.fill(QColor("#ff00ff"))
        view.render(pixmap)
        image = pixmap.toImage()
        sampled = image.pixelColor(image.width() // 2, 8)
        check(sampled.lightness() < 110,
              f"下拉列表应渲染成深色背景，实际 {sampled.name()}")
        combo.hidePopup()
        win.close()
    finally:
        restore_db(original)
        os.remove(path)


def test_real_database_compatibility():
    section("兼容性：真实数据库可直接打开、统计正确、结构不变")
    if SOURCE_DB != REAL_DB:
        print("  （未找到真实数据库，改用项目内的 bird_records.db）")
    path = fresh_db()
    try:
        before_schema = schema_of(path)
        db = Database(path)
        records = db.get_all_records()
        total_species = db.total_species_count()
        stats = db.get_species_stats()
        check(len(records) > 0, "应能读出记录")
        check(total_species > 0, "应能统计鸟种数")
        check(len(stats) == total_species, f"统计行数 {len(stats)} 应等于鸟种数 {total_species}")
        for rec in records:
            names = [s.species_name for s in db.get_species_by_record(rec.id)]
            check(db.record_species_count(rec.id) == len({species_key(n) for n in names}),
                  f"记录 {rec.id} 的种类数应与鸟种行一致")

        snapshot = [(r["id"], r["species_name"], r["is_lifer"]) for r in db.conn.execute(
            "SELECT id, species_name, is_lifer FROM record_species ORDER BY id")]
        from bird_app.ui.record_dialog import RecordDialog
        for rec in records:
            dlg = RecordDialog(db, rec.id)
            dlg._save()
        after = [(r["id"], r["species_name"], r["is_lifer"]) for r in db.conn.execute(
            "SELECT id, species_name, is_lifer FROM record_species ORDER BY id")]
        check(snapshot == after, "原样保存不应改动任何鸟种行（含主键与加新标记）")
        check(schema_of(path) == before_schema, "数据库结构保持不变")
        db.close()
    finally:
        os.remove(path)


def main():
    print(f"数据源：{SOURCE_DB}")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
    # 新的数据一致性测试使用固定合成数据，纳入同一回归入口。
    consistency_suite = unittest.defaultTestLoader.discover(
        os.path.join(ROOT, "tests"), pattern="test_data_consistency.py"
    )
    consistency_result = unittest.TextTestRunner(verbosity=1).run(consistency_suite)
    print(f"\n检查项：{CHECKS[0]}，失败：{len(FAILURES)}")
    if FAILURES:
        for item in FAILURES:
            print(f"  - {item}")
        return 1
    if not consistency_result.wasSuccessful():
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.exit(main())
