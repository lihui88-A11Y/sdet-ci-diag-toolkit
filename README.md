# SDET CI & Diagnostic Toolkit（测开高频排障与质量防呆工具箱）

[![CI](https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit/actions/workflows/ci.yml)

> **一句话看懂这个项目**：这是一套面向测试开发（SDET）日常工程痛点的**Python 自动化排障与质量校验工具集**——解决“CI 日志报错被掩盖”、“改代码不知道该测啥 / 怕人删断言假绿”、“异步测试挂了不清理资源”、“报告缺证据也敢写 PASS”四大实际问题。

---

## 一、新人秒懂：这 4 个工具分别解决什么麻烦？

| 工具模块 | 日常工作里遇到什么麻烦？ | 这个工具具体怎么帮你？ |
| --- | --- | --- |
| **1. CI 首错日志定位器**<br>`ci_diag/` | 跑完 CI 挂了，日志里既有第 3 行的业务断言失败，又有末尾的“上传 JUnit 报告失败 502”。很多粗暴的脚本只取最后一行报错，害你去查上传服务。 | 按优先级扫描日志，**锁死第一个真正的根因失败**（产品断言 / 环境超时 / 脚本语法错误），绝不被末尾的上传/清理失败掩盖；证据不足时诚实返回 `unknown`。 |
| **2. 变更影响与“假绿”检查**<br>`change_impact/` | 别人只改了两行 `README.md`，却要跑全量数据库回归；或者有人为了“让 CI 变绿”，偷偷在 PR 里删掉 `assert`、加上 `@pytest.mark.skip`。 | 解析 `git diff`：① 按路径映射最小回归集（改文档不触发 DB 回归）；② **抓假绿红线**：只要 diff 里出现删断言、加 skip、空 `except Exception`，立刻报警。 |
| **3. 异步测试必清理示范**<br>`tests/test_async_fixture_cleanup.py` | 异步创建接口返回 `202` 后轮询超时，或者中间断言失败抛异常，结果测试脚本直接退出，在环境里留下一堆删不掉的测试脏数据。 | 在本地轻量 HTTP 靶场（`OrderApp`）上演示**有界轮询（不死等）+ `try...finally` 异常必清理资源**，哪怕订单卡在 `Pending` 也会自动触发 `DELETE` 并验证到达 `Deleted`。 |
| **4. 防假 PASS HTML 缺陷报告 + UI 探针**<br>`ui_reporter/` | 手工或 AI 写的报告，经常出现“只点了按钮、没验证最终状态就写 PASS”，或者界面显示“创建成功”但后端其实还卡在 `Pending`。 | ① 交互页面 `/ui` + `browser_probe.py`（支持 Playwright）：对比界面提示与后端终态；② 只要缺少 `terminal_state`（终态）或 `observations`，强制降级为 `PARTIAL` 或 `UNKNOWN` 并防 XSS。 |
| **5. 约束组合测试矩阵生成器**<br>`matrix_designer/` | 参数一多笛卡尔积爆炸，且总有人写出“停机虚机热迁移”“未开 IOMMU 透传”这类无效用例。 | 实现 2-wise（Pairwise）组合算法 + 业务约束剪枝：自动剔除非法组合、保证 100% 有效两两参数覆盖，同时显著压缩用例数。 |

---

## 二、零基础 3 分钟运行体验（无需第三方库）

**环境要求**：Python 3.10+，零第三方依赖，`git clone` 后直接运行：

### 1. 一键运行全部 9 项自动化测试
```bash
python3 -m unittest discover -s tests -v
```
你会看到 4 个测试文件共 9 条测试全部 `OK`：
- `tests/test_ci_diag.py`：验证上传报错不掩盖前序断言失败、区分环境/脚本失败、日志不全时返回 `unknown`；
- `tests/test_change_impact.py`：验证改文档不触发回归、识别删断言/`@skip` 风险、API+SQL 映射；
- `tests/test_async_fixture_cleanup.py`：验证正常订单与卡死订单在 `finally` 中都会完成清理到达 `Deleted`；
- `tests/test_ui_reporter.py`：验证缺少终态时禁止标 `PASS`，以及 `<script>` 注入被正确转义。

### 2. 亲自试用“CI 首错日志定位器”
看看这份故意把“产品断言失败”和“最后上传报告 502 失败”混在一起的样本日志 [`ci_diag/samples/masked_upload_failure.log`](ci_diag/samples/masked_upload_failure.log)：
```text
[2026-12-10 02:11:15] stage=api-tests running tests/test_orders.py
[2026-12-10 02:11:18] FAILED tests/test_orders.py::test_create_order - AssertionError: Expected Active got Pending
[2026-12-10 02:11:22] stage=publish junit upload error: HTTP 502 Bad Gateway
[2026-12-10 02:11:22] pipeline exit code 1
```
运行命令：
```bash
python3 -m ci_diag.parser ci_diag/samples/masked_upload_failure.log
```
输出会精准指出第 3 行的业务断言失败才是 `first_failure`，第 5 行的 502 只是 `secondary_signals`：
```json
{
  "status": "failed",
  "category": "product_assertion",
  "first_failure": {
    "line": 3,
    "category": "product_assertion",
    "text": "[2026-12-10 02:11:18] FAILED tests/test_orders.py::test_create_order - AssertionError: Expected Active got Pending"
  },
  "secondary_signals": [
    {
      "line": 5,
      "category": "ci_packaging",
      "text": "[2026-12-10 02:11:22] stage=publish junit upload error: HTTP 502 Bad Gateway"
    }
  ],
  "confidence": "high"
}
```

### 3. 亲自试用“Diff 变更风险与假绿检测器”
看看这份故意删掉断言又加上 `@pytest.mark.skip` 的样本 diff [`change_impact/samples/weakened_assertion.diff`](change_impact/samples/weakened_assertion.diff)：
```bash
python3 -m change_impact.mapper --diff change_impact/samples/weakened_assertion.diff --map change_impact/samples/feature_map.json
```
输出会在 `false_green_warnings` 中直接抓出两条作弊风险：
```json
{
  "changed_files": ["tests/test_orders.py"],
  "recommended_suites": [],
  "requires_db_migration": false,
  "false_green_warnings": [
    {
      "file": "tests/test_orders.py",
      "risk": "assertion_removed",
      "line": "-    assert order[\"state\"] == \"Active\""
    },
    {
      "file": "tests/test_orders.py",
      "risk": "test_skipped",
      "line": "+@pytest.mark.skip(reason=\"flaky in ci\")"
    }
  ]
}
```
你也可以换用只改文档的 diff 再试一次，确认它不会误报回归或数据库迁移：
```bash
python3 -m change_impact.mapper --diff change_impact/samples/docs_only.diff --map change_impact/samples/feature_map.json
```

### 4. 亲自试用“约束组合测试矩阵生成器”
以云计算“虚机状态 × IOMMU × 透传模式 × 操作动作”为例（全组合 24 条，其中多条属于非法操作）：
```bash
python3 -m matrix_designer.pairwise --spec matrix_designer/samples/vm_passthrough_constraints.json
```
输出会展示：自动剔除非法组合后（`pruned_invalid_count`），用极少用例达到 `pair_coverage: 1.0`（100% 两两参数覆盖）。

---

## 三、目录与文件说明（新人导览）

```text
sdet-ci-diag-toolkit/
├── .github/workflows/ci.yml              # GitHub Actions：每次 push 在 Python 3.10/3.12 自动跑完 11 项测试与 CLI
├── ci_diag/                              # 【模块 1】CI 首错日志定位器
│   ├── parser.py                         # 核心解析与分类逻辑（diagnose_log + CLI）
│   └── samples/                          # 5 份典型样本日志（掩盖失败、环境超时、脚本错误、未知退出、全绿）
├── change_impact/                        # 【模块 2】Git Diff 变更映射与假绿检测
│   ├── mapper.py                         # diff 解析、回归集合映射、删断言/加 skip 告警（analyze_diff + CLI）
│   └── samples/                          # feature_map.json 与 3 份 diff 样本（纯文档、削弱断言、API+建表）
├── ui_reporter/                          # 【模块 3】本地异步靶场（/ui）、UI 探针与缺陷报告生成器
│   ├── demo_app.py                       # 127.0.0.1 临时 HTTP 订单服务（含 /ui 与 stuck=True 模拟）
│   ├── browser_probe.py                  # Playwright/HTTP UI 探针：核对前端提示与后端终态一致性
│   └── report_html.py                    # 单文件 HTML 报告生成器（缺终态强制降级 Partial/Unknown + 防 XSS）
├── matrix_designer/                      # 【模块 4】Pairwise 约束组合测试矩阵生成器
│   ├── pairwise.py                       # 2-wise 组合算法 + 业务约束剪枝（generate_pairwise_matrix + CLI）
│   └── samples/                          # vm_passthrough_constraints.json 云计算约束示例
├── tests/                                # 【模块 5】自动化测试与异步清理示范
│   ├── test_ci_diag.py                   # CI 日志解析测试
│   ├── test_change_impact.py             # Diff 映射与假绿检测测试
│   ├── test_async_fixture_cleanup.py     # 异步轮询与 finally 异常清理测试
│   ├── test_ui_reporter.py               # 报告状态门禁与 HTML 转义测试
│   ├── test_ui_browser_probe.py          # UI 页面与后端终态不一致探针测试
│   └── test_matrix_designer.py           # 组合矩阵剪枝与 100% 两两覆盖测试
├── pyproject.toml                        # 项目元信息与 pytest 配置
└── README.md                             # 本说明文档
```

---

## 四、说明

本仓库全部使用独立编写的合成服务与脱敏样本数据，不依赖任何内部系统或账号凭据。
