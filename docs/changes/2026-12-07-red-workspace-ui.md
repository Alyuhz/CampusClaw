# 红色工作区 UI 改版验证

日期：2026-12-07。变更：2026-12-07-red-workspace-ui。仅本地工作，未提交、未推送、未调整远端设置。

## 结果

桌面左侧导航、手机抽屉、账号操作、对话会话列表及底部输入区已经接入。登录、资料、教师配置、成绩、学习建议和错题使用统一的红色视觉与表单样式。应用内下拉的触发区和展开面板均为定制设计，保留原字段作为数据源及无增强时的回退。Swagger仍使用其原有试调界面。

API、数据库结构、角色权限和模型策略未改；README已补充新版导航和键盘操作说明。运行中的5051容器未重建，仍为此前版本；测试临时服务器及浏览器均在finally内关闭。

## 可复跑检查

使用项目已有Python 3.12虚拟环境运行make命令（PYTHON指向该解释器）；未安装外部组件、字体或图标包。

- `make check PYTHON=python`：格式、编译、单元/接口/浏览器测试、布局、密钥扫描和规约检查。最终175条全量测试及42条接口测试通过，退出码0；包含新增滚动回归。手机表格最后补上最小宽度，避免汉字被挤成竖排，随后独立重跑工作区和成绩浏览器用例，10条全部通过，退出码0。
- `make check-security PYTHON=python`：secret-scan通过，dependency-audit通过（unhandled=0，exceptions=0），50条安全检查及36条安全接口测试通过，退出码0。
- `openspec validate 2026-12-07-red-workspace-ui --strict`：valid。
- `git diff --check`：通过。
- 关键浏览器组合：`python -m pytest tests/test_red_workspace.py tests/test_learning_support.py::test_learning_student_browser_flow tests/test_grades.py tests/test_mcp_browser.py -q`。各项均使用模型替身或本机服务，不访问真实模型。

## 规格与验证对应

| 场景 | 手段与判据 | 实际结果 |
| --- | --- | --- |
| 桌面导航、角色及历史 | test_red_workspace_navigation_and_layout，教师/学生×1440/390，深链接、前进后退、可见性、无整体溢出 | 通过 |
| 手机抽屉 | 同用例检查打开、Escape、焦点恢复、遮罩关闭、退出 | 通过 |
| 各页视觉与入口 | 桌面/手机截图核对深红选中态、留白与层级；建议位于长成绩表之前 | 通过 |
| 空成绩与失败 | test_empty_student_and_failed_request_are_visible，空成绩禁用说明，错误显示模拟503 | 通过 |
| 加载与教师配置 | test_swagger_try_it_out_and_guided_ui，用受控延迟验证加载时字段禁用、加载后保存成功 | 通过 |
| 定制选择交互 | test_custom_select_keyboard_dynamic_validation及ui_support.choose_option，真实点击可见面板 | 通过 |
| 键盘与校验 | 同用例：方向键、Home/End、字符定位、Enter、Escape、Tab、必填、焦点及change次数 | 通过 |
| 动态/边界选项 | 同用例：替换选项、禁用、空列表、100个长选项、面板高度及视口边界 | 通过 |
| 对话完整路径 | guided UI用例：新建、切换、持久化、流式发送、停止；会话列表真实点击；既有接口回归覆盖分页、删除和引用 | 通过 |
| 阅读旧消息 | test_stream_does_not_pull_reader_from_older_content，使用事件控制两段输出，滚到顶部后继续输出，结束后scrollTop<40 | 通过 |
| 成绩与图表 | test_grades中的整班预览/确认、科目筛选、悬停、单次成绩和学生隔离 | 通过 |
| 错题及练习 | test_learning_student_browser_flow中的保存、生成、反馈、显式解析、状态及删除 | 通过 |
| 减少动画 | 4种角色/视口组合检查reduced-motion时过渡为0s | 通过 |

## 视觉自查与截图

截图仅含种子账号和合成成绩；目录 `docs/changes/red-workspace-ui/`。包含assistant、grades、library、menu各两种视口，以及student/teacher两种视口，共12份PNG。
已打开检查桌面对话、教师配置、错题表单、手机教师配置和手机展开菜单：红色主题保留，菜单有选中勾标、统一间距和轻阴影；未发现覆盖正文的输入区或整体横向溢出。主操作与菜单选项最小高度40px。正文与背景对比度13.49:1，次要文字与侧栏4.92:1，选中红字与背景7.45:1，主按钮白字与红底10.02:1，均超过4.5:1；禁用态与图表辅助线不作为正文计算。

人工待做：由组员独立账号复核视觉偏好，以及使用真实屏幕阅读器检查朗读体验。已验证键盘操作和ARIA属性，不将其冒充完整屏幕阅读器测试。

## 返工记录

首轮完整回归暴露旧测试对“表单第一个按钮”的假设：增强下拉后会同时命中提交按钮和combobox。修复为模板显式声明submit类型，保存/新建脚本只选择提交按钮，测试使用实际可见菜单和命名按钮。保留原业务断言，未删用例或放宽门禁。
截图还暴露sticky输入区在长教师配置页上的定位问题，改用同一对话容器的flex底部布局，正文独立滚动；七天建议和表单数据不受影响。手机截图关闭动画后采集，避免误把关闭抽屉的中间帧当成最终布局。
