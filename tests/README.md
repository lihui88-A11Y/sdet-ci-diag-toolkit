# tests：自动化测试

[← 返回仓库首页](../README.md)

## 运行

```bash
python3 -m unittest discover -s tests -v        # 全部 20 个测试
python3 -m unittest tests.test_ci_diag -v       # 只跑某一个文件
```

## 测试清单

| 文件 | 测试数 | 覆盖内容 |
| --- | --- | --- |
| [`test_ci_diag.py`](test_ci_diag.py) | 2 | 上传失败不掩盖前面的测试失败；环境 / 脚本 / 未知 / 全绿四类日志分类 |
| [`test_change_impact.py`](test_change_impact.py) | 3 | 只改文档不推荐回归；识别删断言和加 skip；接口 + 数据库改动映射 |
| [`test_async_fixture_cleanup.py`](test_async_fixture_cleanup.py) | 2 | 🧹 **异步必清理示范**：正常订单和卡住订单都在 `finally` 中删除并确认 `Deleted` |
| [`test_ui_browser_probe.py`](test_ui_browser_probe.py) | 1 | 页面可打开；后端卡住时探针判定 FAIL 并写入报告 |
| [`test_ui_reporter.py`](test_ui_reporter.py) | 2 | 缺最终状态不能标 PASS；HTML 转义防 XSS |
| [`test_matrix_designer.py`](test_matrix_designer.py) | 1 | 剔除不合法组合；两两覆盖率 100% |
| [`test_test_reviewer.py`](test_test_reviewer.py) | 4 | AST 捕获无界循环/无超时/硬编码 IP 密码/吞异常/只查状态码/缺清理；好样例与异步示范通过；`--strict` 退出码 |
| [`test_perf_analyzer.py`](test_perf_analyzer.py) | 5 | 线性插值百分位；P99 退化与错包触发 `COMPLETED_WITH_LIMITATIONS` 及护栏；全达标 `PASS`；未恢复或链路断判定 `INCOMPLETE` |

## 重点：异步必清理的写法

[`test_async_fixture_cleanup.py`](test_async_fixture_cleanup.py) 是可以直接照抄的模板：

```python
code, created = http_json(base, "/orders", "POST", {"stuck": True})
order_id = created["order_id"]
try:
    # 最多查 3 次，查不到结果就如实返回 TimedOut，不无限等待
    state = poll_until_done(base, created["task_id"], max_polls=3)
    assert state == "TimedOut"
finally:
    # 不管上面成功还是失败，都一定会执行清理
    _, deleted = http_json(base, f"/orders/{order_id}", "DELETE")
    assert poll_until_done(base, deleted["task_id"]) == "Success"
    # 清理完还要再查一次，确认真的删干净了
    _, final = http_json(base, f"/orders/{order_id}")
    assert final["state"] == "Deleted"
```

三个要点：**有界轮询**（不死等）、**finally 清理**（出错也收拾）、**清理后复查**（不信删除接口的一面之词）。

## 约定

- 每个测试都包含反例：不仅验证“正常能过”，更验证“错误一定被发现”。
- 本地服务在 `tearDown` 中关闭，不残留端口。
- CI（[`.github/workflows/ci.yml`](../.github/workflows/ci.yml)）在 Python 3.10 和 3.12 上运行。
