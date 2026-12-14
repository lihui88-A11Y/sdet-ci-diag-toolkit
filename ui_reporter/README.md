# ui_reporter：界面与后端一致性探针 + 防假通过报告

[← 返回仓库首页](../README.md)

## 1. 要解决的问题

1. **界面骗人**：页面弹出“创建成功”，但后端数据其实还卡在“处理中”。只看界面做 UI 测试就会误判。
2. **报告骗人**：测试报告里只写了“点了按钮”，没有记录最终状态，却标成 PASS。

## 2. 三个组成部分

### 2.1 本机演示服务 `demo_app.py`

在 `127.0.0.1` 随机端口启动一个订单服务：

| 地址 | 作用 |
| --- | --- |
| `GET /ui` | 一个带“Create Order”按钮的页面；可勾选“Simulate stuck task”模拟后端卡住 |
| `POST /orders` | 创建订单，返回 202 |
| `GET /tasks/{id}` | 查询任务进度（查两次后完成；卡住模式下永远不完成） |
| `GET /orders/{id}` | 查询订单真实状态 |
| `DELETE /orders/{id}` | 删除订单 |

页面的“坑”：只要后端返回 202，页面就显示 `Created:订单号`，不管后端是否真的完成。

### 2.2 一致性探针 `browser_probe.py`

`verify_ui_vs_backend(base_url, simulate_stuck)`：

1. 打开 `/ui`，点击按钮，读取页面提示
2. 去后端查询这个订单的真实状态
3. 页面说“成功”但后端不是 `Active`，或者出现浏览器控制台报错、HTTP 5xx → 判定 `FAIL`

| 运行模式 | 条件 | 说明 |
| --- | --- | --- |
| `playwright` | 已安装 Playwright | 用真实浏览器点击，并可截图 |
| `http-contract` | 未安装 Playwright（默认） | 直接调用页面背后的接口，验证同样的一致性逻辑 |

想启用真实浏览器：

```bash
pip install playwright && playwright install chromium
```

### 2.3 报告生成器 `report_html.py`

`render_html_report(findings)` 生成一个单文件 HTML 报告：

| 规则 | 说明 |
| --- | --- |
| 缺少最终状态 `terminal_state` 或观察记录 `observations` | 即使写了 PASS，也强制降级为 `PARTIAL`；什么都没写则为 `UNKNOWN` |
| 所有内容做 HTML 转义 | 防止报告里的 `<script>` 被执行（XSS） |

## 3. 文件与测试

| 文件 | 作用 |
| --- | --- |
| [`demo_app.py`](demo_app.py) | 本机订单服务（`OrderApp`），含 `/ui` 页面 |
| [`browser_probe.py`](browser_probe.py) | 界面 vs 后端一致性探针 |
| [`report_html.py`](report_html.py) | `determine_verdict` 判定降级、`render_html_report` 生成报告 |

测试：
- [`tests/test_ui_browser_probe.py`](../tests/test_ui_browser_probe.py)：页面能打开；后端卡住时探针判定 `FAIL`，并能写入报告
- [`tests/test_ui_reporter.py`](../tests/test_ui_reporter.py)：缺最终状态不能标 PASS；`<script>` 被转义
- [`tests/test_async_fixture_cleanup.py`](../tests/test_async_fixture_cleanup.py)：复用本服务演示异步必清理
