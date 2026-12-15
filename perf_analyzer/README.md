# perf_analyzer：不让“平均值还行”掩盖尾延迟和错包的性能对比分析器

[← 返回仓库首页](../README.md)

> **一句话**：做“物理机 vs 虚拟机直通”性能对比时，很多人只看一眼平均吞吐量有 99% 就写结论“无损 PASS”——却没看到小包 **P99 尾延迟暴涨**、网卡统计里悄悄涨了**错包计数器**、**CPU 降频警告**、或者根本没有定义验收阈值。
> 这个工具按真实工程数据算出均值、CV%（波动率）、P50/P95/P99，并用**结论护栏（`claim_guards`）**强制标出限制，不允许夸大结论。

---

## 一、它重点检查哪几件事？

| 检查项 | 为什么不能忽略 |
| --- | --- |
| **CV%（变异系数 = 标准差 / 均值）** | 3 次均值看着不错，但一次抖动 20% 说明环境根本没稳住 |
| **P99 尾延迟对比** | 吞吐均值只差 1%，不代表小包长尾不毛刺；1% 的慢请求就能拖垮上层业务 |
| **硬件/链路错误计数器增量** | 每轮前后对比错包、重传、buffer 溢出计数器，只要增长就必须记录 |
| **CPU 降频警告计数** | 本次采样时 CPU 降频了，均值就不再代表满血状态下的结果 |
| **测试后环境恢复核对** | 比如临时降速到 10Gb/s 做对照测试，跑完必须确认链路速率恢复成 20Gb/s |
| **结论护栏（`claim_guards`）** | 缺验收阈值、有尾延迟退化、有错包增量或降频警告时，状态降级为 `COMPLETED_WITH_LIMITATIONS`，明确禁止宣称“无损”或“PASS” |

---

## 二、三种判定结论

| 状态 | 什么时候触发 |
| --- | --- |
| `INCOMPLETE` | 轮次缺失、命令行非 0 退出、链路未 UP、或测试后硬件配置未恢复 |
| `COMPLETED_WITH_LIMITATIONS` | 数据跑齐且环境已恢复，但缺少正式验收阈值，或存在错包增量 / CPU 降频警告 / 高 CV% / P99 尾延迟退化 |
| `PASS` | 数据跑齐、环境已恢复、有明确验收阈值且全部达标，同时零错包、零降频警告、无高波动或尾延迟退化 |

---

## 三、30 秒跑起来

```bash
# 1. 跑典型反例（吞吐 99.2%，但 64B 尾延迟 P99 涨了 51.73%、有 1 个错包、有 CPU 降频警告、无验收阈值）
python3 -m perf_analyzer.analyzer --input perf_analyzer/samples/synthetic_10g_runs.json

# 2. 跑完全达标样例（带 --strict-pass，状态为 PASS，退出码 0）
python3 -m perf_analyzer.analyzer --input perf_analyzer/samples/clean_pass_runs.json --strict-pass

# 3. 输出 JSON 或 Markdown 报告
python3 -m perf_analyzer.analyzer --input perf_analyzer/samples/synthetic_10g_runs.json --format markdown
```

---

## 四、文件清单

| 文件 | 作用 |
| --- | --- |
| [`analyzer.py`](analyzer.py) | 统计聚合、分位数计算、错包/降频/恢复校验、结论护栏与 CLI |
| [`samples/synthetic_10g_runs.json`](samples/synthetic_10g_runs.json) | 合成 10G 对照样例（平均吞吐近持平但存在 P99 退化与错包 → `COMPLETED_WITH_LIMITATIONS`） |
| [`samples/clean_pass_runs.json`](samples/clean_pass_runs.json) | 合成全达标样例（满足明确阈值且零告警 → `PASS`） |
| [`../tests/test_perf_analyzer.py`](../tests/test_perf_analyzer.py) | 覆盖统计计算、结论降级、未恢复判定和 CLI 退出码的单元测试 |
