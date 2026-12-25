# 桌面界面第二轮修复与实际 EXE 验证

本次用户要求重新处理上一轮不满意的结果，并补充要求：观鸟记录页鼠标停在记录表内也应能滚动整个页面。

## 发现和修复

1. **查看、编辑已有记录、删除及添加鸟种失败。** 实际 `desktop.log` 出现 `UnboundLocalError: local variable 'record_id' referenced before assignment`。`get_record()`、`delete_record()` 的内层函数在赋值时读取了同名外层参数；`resolve_species()` 的 `name` 存在同样问题。改用 `validated_id`、`cleaned_name`，同时保留原有校验。新增桥接回归用例在修复前出现 12 个失败，修复后 3 个测试全部通过。
2. **新增保存后再编辑，保存按钮仍禁用。** 启动真正的 EXE 后，自动流程成功保存新记录，但编辑该记录时超时。失败截图显示保存、添加名称、照片按钮仍禁用。成功保存会结束旧编辑会话，使旧会话的 `finally` 无法复位 DOM。现在每次打开编辑窗口都会调用 `setBusy(false)`，结合当前只读状态重新设置按钮。再次运行实际 EXE 的新增→编辑→更新→删除流程成功。
3. **记录表内滚轮不能带动页面。** `.table-wrap` 的 `overscroll-behavior: contain` 阻止垂直滚动向页面传播。现在只在水平方向限制传播，垂直方向使用浏览器默认滚动链。保留表格原生横向滚动和对话框自身滚动，无需全局拦截滚轮。
4. **统计图文字过粗、日期标签重叠。** 截图显示坐标文字继承全局 SVG 图标的描边。图表根节点设置 `stroke: none`，曲线和数据点保留各自明确的描边。横轴标签在 SVG 挂载后按 `getBBox()` 实际宽度检测碰撞，避免按记录序号均匀取样、日期分布不均时相邻标签重叠。四种周期均验证无重叠且文字无描边。
5. 添加本地图标 `favicon.svg`，消除实际桌面页面请求 `/favicon.ico` 产生的 404。

此前 `.js` MIME 修复、pywebview 桥接 CSP 配置及 API 就绪检查均保留。本轮冷启动和页面重载验证均成功，不能将上一轮“只验证源码页面”的范围继续当作当前结果。

## 实际打包程序验证

命令：

```powershell
& 'C:\Program Files\nodejs\node.exe' scripts\verify-web-desktop.mjs
```

该脚本复制最新 `dist/BirdRecorderWeb.exe` 和 `dist/bird_records.db` 到新建临时目录，从那里启动真正的 EXE。仅诊断进程临时启用本机 WebView2 调试端口；交付程序正常启动不启用此端口。通过 Chromium 调试协议检查真实页面和 Python 桥接，并发送真实滚轮输入。操作结束仅终止此诊断进程树。

最终运行时间：2026-10-02 19:50:07–19:50:16（北京时间）；报告 `docs/WEB-DESKTOP-VERIFICATION.json` 的 `ok` 为 `true`，25 个流程/截图步骤，浏览器错误列表为空。

- 冷启动和页面重载后，自动显示 58 条记录，实际表格行数与接口一致。
- 鼠标分别位于记录表正文、表头、页面顶部、侧栏：发送向下滚轮后页面 `scrollY > 100`，表格自身 `scrollTop = 0`。
- 查看已有记录并关闭详情。
- 新建记录、匹配白鹭、添加鸟种、保存并刷新到 59 条。
- 立即编辑新记录，保存/添加鸟种/照片按钮均可用；更新地点成功，总数维持 59，未生成重复记录。
- 统计页以及天、月、季度、年四种粒度正常；坐标文字 `stroke = none`，横轴标签包围框互不重叠。
- 确认删除新增记录，列表回到 58 条，删除后的编号无法再读取。
- `app.js`、`editor.js`、`chart.js` 均已加载。
- 原始两份数据库及旧 Qt EXE 的 SHA-256 前后相同。

截图：`docs/images/web-records-verified.png`、`web-editor-verified.png`、`web-statistics-verified.png`。编辑和统计截图中的验证记录只在临时数据库出现，流程结束已经删除。

## 回归检查

```powershell
& 'C:\Program Files\Python310\python.exe' -m unittest discover -s tests -p test_web_service.py -v
& 'C:\Program Files\Python310\python.exe' -m unittest discover -s tests -p test_data_consistency.py -v
& 'C:\Program Files\Python310\python.exe' tests\test_regressions.py
```

桥接 3 个测试通过；鸟名一致性和日期处理 11 个测试通过；原有回归脚本 459 项检查、0 失败，并运行其 11 个 unittest 用例通过。JavaScript 语法检查通过。所有数据库操作均在临时库或数据库副本上进行。

## 当前交付文件

- 程序：`F:\YHC\Codex\bird\dist\BirdRecorderWeb.exe`
- 大小：31,255,831 bytes。
- 构建时间：2026-10-02 19:49:52 北京时间。
- SHA-256：`2D16ED8DEE5BC020DCE907F1F87BEA4A58BA09EB7049FF8F142DE46C8F10AAAB`。
- 原数据库位置仍为 EXE 旁的 `bird_records.db`。

照片系统文件对话框和真实照片 EXIF 导入未在本轮自动流程中调用；截图代表本机 WebView2 的渲染结果，不代表所有显示器、缩放设置及字体环境。
