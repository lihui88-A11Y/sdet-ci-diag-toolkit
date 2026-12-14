# SDET CI & Diagnostic Toolkit：测试开发日常排障与防假绿工具箱

[![CI](https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

> **一句话**：测试开发每天都会遇到的 5 个麻烦——CI 报错被掩盖、不知道改了代码该测什么、有人偷偷删断言让 CI 变绿、测试挂了不清理、用例组合爆炸——这里各用一个小工具解决。
> 全部只用 Python 标准库，`git clone` 后不用安装任何东西就能跑。

---

## 目录

1. [5 个工具一览](#一5-个工具一览)
2. [30 秒跑起来](#二30-秒跑起来)
3. [每个工具的效果演示](#三每个工具的效果演示)
4. [我该从哪里开始看](#四我该从哪里开始看)
5. [完整目录结构](#五完整目录结构)
6. [术语小词典](#六术语小词典给新人)
7. [说明](#七说明)

---

## 一、5 个工具一览

| # | 工具 | 你遇到的麻烦 | 工具怎么帮你 | 详细说明 |
| --- | --- | --- | --- | --- |
| 1 | 🔍 **CI 首错定位**<br>[`ci_diag/`](ci_diag/) | CI 挂了，日志里第 3 行是真正的测试失败，最后一行是“上传报告失败 502”。只看最后一行就会查错方向 | 找出**第一个真正的失败**并分类（产品问题 / 环境问题 / 脚本问题），后面的上传、打包失败只作为次要信息；证据不够时老实说 `unknown` | [ci_diag/README.md](ci_diag/README.md) |
| 2 | 🧭 **改动影响与假绿检测**<br>[`change_impact/`](change_impact/) | 只改了 README 却跑了全量数据库回归；或者有人在 PR 里删掉断言、加上 `skip`，让 CI 假装变绿 | 根据 `git diff` 推荐该跑哪些测试；发现删断言、加 `skip`、吞掉所有异常时立刻报警 | [change_impact/README.md](change_impact/README.md) |
| 3 | 🧹 **异步测试必清理**<br>[`tests/test_async_fixture_cleanup.py`](tests/test_async_fixture_cleanup.py) | 接口返回 202 后一直等不到结果，或者中途断言失败，测试直接退出，环境里留下一堆垃圾数据 | 示范“最多查 N 次就停”+“不管成功失败都在 `finally` 里清理并确认删干净” | [tests/README.md](tests/README.md) |
| 4 | 🖥️ **界面与后端一致性 + 防假通过报告**<br>[`ui_reporter/`](ui_reporter/) | 页面显示“创建成功”，后端其实还卡着；报告里没有最终状态也敢写 PASS | 探针对比页面提示和后端真实状态；报告生成器缺少最终状态时强制降级成 `PARTIAL` / `UNKNOWN` | [ui_reporter/README.md](ui_reporter/README.md) |
| 5 | 🧮 **组合用例生成**<br>[`matrix_designer/`](matrix_designer/) | 参数一多，组合数爆炸；还经常写出“关机的虚拟机做热迁移”这类不可能执行的用例 | 自动剔除不合法组合，用最少用例覆盖所有“两两参数组合”（Pairwise） | [matrix_designer/README.md](matrix_designer/README.md) |

---

## 二、30 秒跑起来

要求：Python 3.10 或更高版本。

```bash
git clone https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit.git
cd sdet-ci-diag-toolkit

# 跑全部 11 个自动化测试（应看到 Ran 11 tests ... OK）
python3 -m unittest discover -s tests -v

# 逐个试用工具
python3 -m ci_diag.parser ci_diag/samples/masked_upload_failure.log
python3 -m change_impact.mapper --diff change_impact/samples/weakened_assertion.diff --map change_impact/samples/feature_map.json
python3 -m matrix_designer.pairwise --spec matrix_designer/samples/vm_passthrough_constraints.json
```

---

## 三、每个工具的效果演示

### 3.1 CI 首错定位：不被最后一行误导

输入日志（[`ci_diag/samples/masked_upload_failure.log`](ci_diag/samples/masked_upload_failure.log)）：

```text
[02:11:15] stage=api-tests running tests/test_orders.py
[02:11:18] FAILED tests/test_orders.py::test_create_order - AssertionError: Expected Active got Pending   ← 真正的问题
[02:11:22] stage=publish junit upload error: HTTP 502 Bad Gateway                                           ← 只是后果
[02:11:22] pipeline exit code 1
```

工具输出（节选）：

```json
{
  "status": "failed",
  "category": "product_assertion",
  "first_failure": {"line": 3, "text": "... AssertionError: Expected Active got Pending"},
  "secondary_signals": [{"line": 5, "category": "ci_packaging", "text": "... junit upload error: HTTP 502 ..."}],
  "confidence": "high"
}
```

### 3.2 假绿检测：抓住“为了变绿删断言”

输入 diff（[`change_impact/samples/weakened_assertion.diff`](change_impact/samples/weakened_assertion.diff)）把 `assert order["state"] == "Active"` 删了，还加了 `@pytest.mark.skip`。工具输出：

```json
"false_green_warnings": [
  {"risk": "assertion_removed", "line": "-    assert order[\"state\"] == \"Active\""},
  {"risk": "test_skipped",      "line": "+@pytest.mark.skip(reason=\"flaky in ci\")"}
]
```

### 3.3 组合用例：24 种组合压缩到 7 条

以“虚拟机状态 × IOMMU 开关 × 设备直通 × 操作”为例：

| 指标 | 数值 | 含义 |
| --- | --- | --- |
| 全部组合 | 24 | 2 × 2 × 2 × 3 |
| 不合法组合（自动剔除） | 13 | 例如“没开 IOMMU 却要直通”“关机状态做热迁移” |
| 合法组合 | 11 | |
| **最终生成用例** | **7** | |
| 两两组合覆盖率 | 100% | 任意两个参数的所有合法取值搭配都至少出现一次 |

### 3.4 界面与后端一致性

本地起一个带按钮的页面 `/ui`，点“创建订单”后页面显示 `Created:xxx`，但后端订单其实卡在 `Pending`。探针会判定 `FAIL`，并生成 HTML 报告。安装了 Playwright 时用真浏览器操作，没装时自动退回 HTTP 方式验证同样的逻辑。

---

## 四、我该从哪里开始看

| 你是谁 | 建议路线 | 预计时间 |
| --- | --- | --- |
| **只想快速了解** | 看“5 个工具一览”→ 跑一遍“30 秒跑起来” | 5 分钟 |
| **面试官** | [`ci_diag/parser.py`](ci_diag/parser.py)（首错优先级逻辑）→ [`change_impact/mapper.py`](change_impact/mapper.py)（假绿规则）→ [`tests/test_async_fixture_cleanup.py`](tests/test_async_fixture_cleanup.py)（清理写法） | 15 分钟 |
| **想用到自己项目** | 替换各工具 `samples/` 里的样例为你的真实日志、diff、参数表 | 30 分钟 |

---

## 五、完整目录结构

```text
sdet-ci-diag-toolkit/
├── ci_diag/                          # 🔍 CI 首错定位
│   ├── parser.py                     #    识别规则 + 优先级 + 命令行
│   └── samples/                      #    5 份样例日志
├── change_impact/                    # 🧭 改动影响与假绿检测
│   ├── mapper.py                     #    diff 解析 + 回归推荐 + 假绿规则 + 命令行
│   └── samples/                      #    路径映射表 + 3 份样例 diff
├── ui_reporter/                      # 🖥️ 界面一致性探针 + 报告生成
│   ├── demo_app.py                   #    本机订单服务（含 /ui 页面，可模拟卡住）
│   ├── browser_probe.py              #    界面 vs 后端一致性探针（Playwright 可选）
│   └── report_html.py                #    防假通过的 HTML 报告生成器
├── matrix_designer/                  # 🧮 组合用例生成
│   ├── pairwise.py                   #    Pairwise 算法 + 约束剪枝 + 命令行
│   └── samples/                      #    虚拟机直通场景参数与约束
├── tests/                            # ✅ 11 个自动化测试（含 🧹 异步必清理示范）
├── .github/workflows/ci.yml          # 每次提交自动在 Python 3.10 / 3.12 上运行
└── pyproject.toml
```

---

## 六、术语小词典（给新人）

| 术语 | 大白话解释 |
| --- | --- |
| **CI** | 持续集成。每次提交代码，机器自动编译、跑测试，告诉你有没有改坏 |
| **首错 / 根因** | 第一个真正出问题的地方。后面的报错往往只是连锁反应 |
| **假绿** | CI 显示通过，但其实是因为检查被删掉或跳过了，不是真的没问题 |
| **断言（assert）** | 测试里的检查点，比如“订单状态必须是 Active”。删掉断言，测试就永远不会失败 |
| **git diff** | 代码改动对比，`-` 开头是删掉的行，`+` 开头是新增的行 |
| **HTTP 202** | 服务器说“收到了，正在处理”，不代表已经处理完 |
| **有界轮询** | 隔一会儿查一次结果，但最多查 N 次，避免无限等待 |
| **finally** | Python 里“无论成功还是出错都一定会执行”的代码块，适合放清理逻辑 |
| **Pairwise（两两组合）** | 不测所有组合，只保证任意两个参数的取值搭配都被测到。研究表明大多数缺陷由一两个参数的组合触发 |
| **XSS** | 把恶意脚本塞进网页。生成 HTML 报告时要转义，防止报告本身被注入 |
| **Playwright** | 用代码控制浏览器自动点击、输入、截图的工具 |

---

## 七、说明

- 全部使用独立编写的合成服务与脱敏样例数据，不依赖任何内部系统或账号。
- 规则是演示级的（正则匹配、路径前缀映射），用到真实项目时需要按自己的日志格式和代码结构扩充规则。
