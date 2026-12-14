# ci_diag：CI 首错定位

[← 返回仓库首页](../README.md)

## 1. 要解决的问题

一次 CI 失败，日志里常常有好几处报错。比如测试先失败了，然后“上传测试报告”也失败了，最后整条流水线退出码是 1。

如果只看最后几行，会以为是上传服务出了问题，白白浪费排查时间。**真正要修的是第一个测试失败。**

## 2. 使用

```bash
python3 -m ci_diag.parser ci_diag/samples/masked_upload_failure.log
```

## 3. 判断逻辑

1. 逐行扫描日志，按下表规则给每个报错打分类：

| 分类 | 含义 | 识别关键字（示例） |
| --- | --- | --- |
| `product_assertion` | 产品行为不符合预期 | `AssertionError`、`FAILED tests/`、`Expected ... got ...`、`HTTP 500` |
| `test_script` | 测试脚本本身写错了 | `SyntaxError`、`ModuleNotFoundError`、`NameError` |
| `environment_infra` | 环境或基础设施问题 | `ConnectionRefusedError`、`ReadTimeout`、`No space left on device`、`OOMKilled` |
| `ci_packaging` | 流水线收尾步骤失败 | `artifact upload failed`、`junit upload error`、`docker push failed`、`exit code 1` |

2. **优先取最早出现的非 `ci_packaging` 报错**作为根因；收尾步骤的报错放进 `secondary_signals`。
3. 一个报错都没识别到时：
   - 日志里有 `0 failed` / `build succeeded` → `passed`
   - 否则 → `unknown`，置信度 `low`（**不瞎猜**）

## 4. 输出字段

| 字段 | 说明 |
| --- | --- |
| `status` | `failed` / `passed` / `unknown` |
| `category` | 根因分类 |
| `first_failure` | 根因所在行号、分类、原文 |
| `secondary_signals` | 其他报错（最多 5 条） |
| `confidence` | `high`：找到非收尾类报错；`medium`：只有收尾类报错；`low`：什么都没识别到 |

## 5. 样例日志

| 文件 | 内容 | 预期结果 |
| --- | --- | --- |
| [`masked_upload_failure.log`](samples/masked_upload_failure.log) | 测试断言失败 + 后面上传报告 502 | 根因是第 3 行的断言失败 |
| [`env_timeout.log`](samples/env_timeout.log) | 连接被拒绝 | `environment_infra` |
| [`script_syntax_error.log`](samples/script_syntax_error.log) | 导入模块失败 | `test_script` |
| [`insufficient_unknown.log`](samples/insufficient_unknown.log) | 只有“任务意外终止” | `unknown` |
| [`green_build.log`](samples/green_build.log) | 全部通过 | `passed` |

## 6. 文件与测试

| 文件 | 作用 |
| --- | --- |
| [`parser.py`](parser.py) | `diagnose_log(text)` 核心逻辑 + 命令行 |

测试：[`tests/test_ci_diag.py`](../tests/test_ci_diag.py)
