# QA Skills：带可执行校验的测试开发工作流规范

[← 返回仓库首页](../README.md)

> **为什么这里放的 Skill 不只是几段提示词（Prompt）？**
> 只有文字规范的 Skill 很容易变成“AI 读过就忘的作文”。这里把一线工程实践脱敏、通用化并升级后，给每个 Skill 配上了**本地可运行的自检脚本 `verify.sh` 或检查工具**——能代码自动检查的交给代码，需要架构思考的用清单约束并标出 `【待人工确认】`。

---

## 一、Skill 一览

| Skill 目录 | 解决什么问题 | 配套自动检查 |
| --- | --- | --- |
| [`review-automation-cases/`](review-automation-cases/) | **自动化用例 Code Review**：先用 AST 机审常见漏洞，再审业务断言、异常吞没、资源清理、与共享套件边界 | `verify.sh` 调 `test_reviewer` 对坏/好样例自动判错放行 |
| [`write-reliable-tests/`](write-reliable-tests/) | **高可靠异步测试编写规范**：最小范围改动、安全复用公共方法、有界轮询、`finally` 清理并复查、不偷偷改全局套件清单 | `verify.sh` 用 AST 检查 + 真跑异步清理示范用例 |
| [`review-test-plan/`](review-test-plan/) | **三视角测试计划评审**：从“QA 方法论 / 云平台领域 / 分布式异步架构”三个视角并行找测试盲区，并防 AI 脑补 | `check_plan.py` 自动检查计划是否漏掉风险分析、边界、清理、自动化可行性等必选章节 |

---

## 二、一键运行全部 Skill 自检

```bash
bash skills/review-automation-cases/verify.sh
bash skills/write-reliable-tests/verify.sh
bash skills/review-test-plan/verify.sh
```
