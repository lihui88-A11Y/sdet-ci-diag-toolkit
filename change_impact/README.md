# change_impact：改动影响与假绿检测

[← 返回仓库首页](../README.md)

## 1. 要解决的两个问题

1. **测多了或测少了**：只改了文档却跑了全量回归，浪费几个小时；改了数据库却没跑数据库相关测试。
2. **假绿**：为了让 CI 变绿，有人删掉断言、给失败的测试加上 `skip`，或者用 `except Exception:` 把所有错误吞掉。

## 2. 使用

```bash
# 假绿检测
python3 -m change_impact.mapper --diff change_impact/samples/weakened_assertion.diff --map change_impact/samples/feature_map.json

# 只改文档：不推荐任何回归、不需要数据库迁移
python3 -m change_impact.mapper --diff change_impact/samples/docs_only.diff --map change_impact/samples/feature_map.json

# 改了接口和数据库：推荐接口测试 + 数据库测试，并提示需要迁移
python3 -m change_impact.mapper --diff change_impact/samples/api_and_schema.diff --map change_impact/samples/feature_map.json
```

想在自己的项目里试：`git diff main > my.diff`，然后用 `--diff my.diff`。

## 3. 路径映射表怎么写

[`samples/feature_map.json`](samples/feature_map.json)：

```json
{
  "rules": [
    {"prefixes": ["api/", "orders/"], "suites": ["tests/api/test_orders.py"], "db_migration": false},
    {"prefixes": ["migrations/", "db/"], "suites": ["tests/db/test_schema_sync.py"], "db_migration": true},
    {"prefixes": ["ui/"], "suites": ["tests/ui/test_checkout.py"], "db_migration": false}
  ]
}
```

意思是：改动文件路径以 `prefixes` 中任意一个开头，就推荐运行对应的 `suites`；命中 `db_migration: true` 的规则就提示需要数据库迁移。

## 4. 假绿规则

| 风险类型 | 触发条件（diff 行） | 为什么危险 |
| --- | --- | --- |
| `assertion_removed` | 删除了以 `assert`、`self.assertXxx(`、`expect(` 开头的行 | 检查点没了，测试永远不会失败 |
| `test_skipped` | 新增了 `@pytest.mark.skip`、`unittest.skip`、`skipIf` | 测试被直接跳过 |
| `broad_exception_handler` | 新增了 `except Exception:` | 所有错误被吞掉，问题被隐藏 |

## 5. 输出字段

| 字段 | 说明 |
| --- | --- |
| `changed_files` | 改动了哪些文件 |
| `recommended_suites` | 建议运行的测试 |
| `requires_db_migration` | 是否涉及数据库迁移 |
| `false_green_warnings` | 假绿风险列表（文件、风险类型、原始行） |

## 6. 文件与测试

| 文件 | 作用 |
| --- | --- |
| [`mapper.py`](mapper.py) | `analyze_diff(diff_text, feature_map)` 核心逻辑 + 命令行 |
| [`samples/`](samples/) | 路径映射表 + 3 份样例 diff |

测试：[`tests/test_change_impact.py`](../tests/test_change_impact.py)
