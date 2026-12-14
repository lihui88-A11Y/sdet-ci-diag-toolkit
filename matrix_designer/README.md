# matrix_designer：组合用例生成（Pairwise + 约束剪枝）

[← 返回仓库首页](../README.md)

## 1. 要解决的问题

假设要测“虚拟机 + 设备直通”，有 4 个参数：

| 参数 | 取值 |
| --- | --- |
| 虚拟机状态 `vm_state` | Stopped / Running |
| IOMMU 开关 `iommu` | enabled / disabled |
| 设备模式 `device_mode` | none / passthrough |
| 操作 `action` | start / attach_device / live_migrate |

全部组合是 2 × 2 × 2 × 3 = **24 条**。参数再多几个就会变成几百上千条，测不完。而且其中很多组合**根本不可能执行**，比如“没开 IOMMU 却要直通”。

## 2. 做法

1. **剔除不合法组合**：按约束规则过滤掉不可能执行的组合
2. **两两覆盖（Pairwise）**：保证任意两个参数的所有合法取值搭配都至少出现一次，用贪心算法挑出尽量少的用例

> 为什么两两覆盖就够了？业界经验表明，大部分缺陷由单个参数或两个参数的组合触发，两两覆盖能用很少的用例抓住大多数问题。

## 3. 使用

```bash
python3 -m matrix_designer.pairwise --spec matrix_designer/samples/vm_passthrough_constraints.json
```

结果：

| 指标 | 数值 |
| --- | --- |
| `full_cartesian_count` 全部组合 | 24 |
| `pruned_invalid_count` 剔除的不合法组合 | 13 |
| `valid_cartesian_count` 合法组合 | 11 |
| `pairwise_count` **最终用例数** | **7** |
| `pair_coverage` 两两覆盖率 | 1.0（100%） |

## 4. 参数文件怎么写

[`samples/vm_passthrough_constraints.json`](samples/vm_passthrough_constraints.json)：

```json
{
  "parameters": {
    "vm_state": ["Stopped", "Running"],
    "iommu": ["enabled", "disabled"],
    "device_mode": ["none", "passthrough"],
    "action": ["start", "attach_device", "live_migrate"]
  },
  "forbidden": [
    {"iommu": "disabled", "device_mode": "passthrough"},
    {"vm_state": "Stopped", "action": "live_migrate"},
    {"vm_state": "Running", "action": "start"},
    {"device_mode": "passthrough", "action": "live_migrate"}
  ]
}
```

`forbidden` 里每一条表示“这几个取值同时出现就不合法”：

| 约束 | 业务含义 |
| --- | --- |
| IOMMU 关闭 + 直通 | 没有 IOMMU 无法做设备直通 |
| 关机 + 热迁移 | 关机的虚拟机不存在“热”迁移 |
| 运行中 + 启动 | 已经在运行，无需启动 |
| 直通 + 热迁移 | 带直通设备的虚拟机通常不支持热迁移 |

## 5. 文件与测试

| 文件 | 作用 |
| --- | --- |
| [`pairwise.py`](pairwise.py) | `generate_pairwise_matrix(parameters, forbidden)` + `is_valid_combo` + 命令行 |
| [`samples/`](samples/) | 示例参数与约束 |

测试：[`tests/test_matrix_designer.py`](../tests/test_matrix_designer.py) 验证不合法组合全部被剔除、用例数少于合法组合数、两两覆盖率 100%。

## 6. 局限性

- 贪心算法不保证用例数绝对最少，但结果确定、易于理解。
- 只支持两两覆盖，不支持三三覆盖或更高强度。
