# test_reviewer：用 AST 抓出 AI 测试脚本里的“真缺陷”

[← 返回仓库首页](../README.md)

> **一句话**：很多代码检查钩子只看“有没有写注释、有没有用 `Session`”这类表面格式——哪怕测试里写了死循环、吞异常、硬编码内网 IP 和密码、只断言 `status_code == 202`，也能一路绿灯。
> `test_reviewer` 用 Python `ast` 解析代码结构，专抓**真正会让 CI 卡死、泄密或假通过的 7 类问题**。

---

## 一、7 条检查规则一览

| 规则 ID | 严重级别 | 抓什么问题 | 为什么危险 |
| --- | --- | --- | --- |
| `UNBOUNDED_LOOP` | `high` | 没有次数上限和超时判断的 `while True:` | 后台任务一卡住，CI 永远挂起直到整条流水线超时 |
| `MISSING_HTTP_TIMEOUT` | `high` | `requests.*` / `Session.*` / `urlopen` 没传 `timeout=` | 网络抖动时脚本一直阻塞不退出 |
| `HARDCODED_SECRET_OR_IP` | `high` | 代码里写死内网 IP（如 `192.168.x.x`）或密码 / Token | 换环境不能跑，推送仓库会泄露凭证 |
| `SWALLOWED_EXCEPTION` | `high` | `except Exception: pass` 或裸 `except:` 吞掉异常 | 清理或校验明明炸了，脚本却当没发生继续通过 |
| `ZERO_ASSERTIONS` | `high` | `test_*` 函数里一条断言都没有 | 跑完不报错就当 PASS，纯粹走过场 |
| `STATUS_CODE_ONLY` | `medium` | 只断言 `resp.status_code == 202`，不查业务状态 | “请求已受理”被当成“机器已跑起来” |
| `MISSING_CLEANUP` | `medium` | 用例里创建了资源，却没有 `try...finally` / `addCleanup` / `tearDown` | 一旦中途断言失败，创建的虚拟机/数据永远留在环境里 |

---

## 二、30 秒跑起来（坏样例 vs 好样例）

```bash
# 1. 审查 AI 写的“表面格式满分但藏了 6 个真坑”的坏样例（--strict 退出码 2）
python3 -m test_reviewer.reviewer test_reviewer/samples/bad_ai_test.py --strict

# 2. 审查符合工程规范的好样例（应输出 Verdict: PASS，退出码 0）
python3 -m test_reviewer.reviewer test_reviewer/samples/good_test.py --strict

# 3. 输出 JSON，方便接进 CI 或 Agent
python3 -m test_reviewer.reviewer test_reviewer/samples/bad_ai_test.py --format json
```

在 `bad_ai_test.py` 上会直接定位到具体行号与修复建议：
- 第 10 行：硬编码内网 IP `192.168.250.10` + 缺少 `timeout=` + 硬编码 `auth=` 密码
- 第 14 行：只检查了 `status_code == 202`（`STATUS_CODE_ONLY`）
- 第 16 行：`while True` 无界轮询（`UNBOUNDED_LOOP`）
- 第 17 行：轮询里的 `session.get` 缺少 `timeout=`
- 第 21–24 行：`except Exception: pass` 吞掉清理异常，且创建资源未包进 `try...finally`

---

## 三、文件清单

| 文件 | 作用 |
| --- | --- |
| [`reviewer.py`](reviewer.py) | AST 访问器、7 条检测规则、表格/Markdown/JSON 输出与 `--strict` CLI |
| [`samples/bad_ai_test.py`](samples/bad_ai_test.py) | 反例：表面格式合规、内部含多种 AI 测试常见缺陷 |
| [`samples/good_test.py`](samples/good_test.py) | 正例：环境变量注入、`timeout`、有界轮询、状态断言、`try...finally` 清理 |
| [`../tests/test_test_reviewer.py`](../tests/test_test_reviewer.py) | 覆盖全部 7 条规则、正反例与 `--strict` 退出码的单元测试 |
