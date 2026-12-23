# EmbeddedRuntime 学习笔记

源码：`backend/src/openclaw/agents/runtime/embedded/runner.py`

## 一句话

接收 Gateway 组装好的请求 → 循环“调模型 / 执行工具” → 以事件流（`AgentEvent`）吐给 Gateway。

## 调用链

```
Gateway.run_agent_for_session
 → EmbeddedRuntime.run          登记 abort_signal，finally 清理
 → run_with_retry               决定重试 / 压缩后重试 / 换模型
 → _single_attempt              一次完整的 agent 循环
   → provider.create_stream     各厂商流式输出统一成 4 种 chunk
   → run_tool_loop              执行工具，产出 tool 消息 + 事件
```

## Agent 循环（核心，背下来）

```
for turn in range(MAX_TOOL_TURNS):      # 上限 25，防止无限调用工具
    已取消？         → yield COMPLETE(aborted) 并返回
    上下文超长？     → 逐级治理
    流式调用模型     → 文本立即 yield TEXT_DELTA；tool_call 先收集
    没有 tool_calls  → break（模型已给出最终回答）
    追加 assistant 消息（带 tool_calls）
    执行工具，追加 role=tool 结果消息
yield USAGE（所有轮次汇总）
yield COMPLETE
```

## 学到的设计模式

| 模式 | 位置 | 作用 |
| --- | --- | --- |
| 异步生成器事件流 | `run` / `_single_attempt` | 流式输出；调用方只消费统一事件 |
| 适配器 | `provider.create_stream` | 屏蔽厂商差异，只剩 text_delta/tool_call/usage/error |
| 分层 + 策略注入 | `run_with_retry` 的参数 | 单次尝试只管干活，重试策略外置，扩展不改核心 |
| 协作式取消 | `asyncio.Event` + `is_set()` | 在安全点自己退出，不强杀 |
| 逐级降级 | 截断工具结果 → LLM 压缩 → 硬截断 20 条 | 成本由低到高，最后有兜底 |
| 可见性与执行分离 | `tool_policy` 过滤 `tool_defs` + `run_tool_loop` 再检查 | 模型看不到不该用的工具 |
| 上下文对象 | `ToolContext` | 工具所需环境显式传入，不翻全局状态 |
| 备份 + 质量校验 + 回滚 | `_compact_for_session` | 宁可不压缩，也不污染 transcript |
| 依赖可选、降级运行 | 构造函数全部默认 `None` | 无 provider 走 mock，方便本地联调和测试 |

## 易错点

- 消息顺序是协议要求：必须先有 `assistant`（带 `tool_calls`）消息，再跟 `role=tool` 结果，否则 OpenAI 兼容接口报错。
- 工具结果必须追加回 `messages`，下一轮模型才能看到。
- 工具调用在模型流结束后统一执行，不在流中途执行。
- system prompt 不放在 `messages` 里，单独通过 `create_stream(system=...)` 传。
- `run()` 的 `finally` 一定要清理 `_active_runs`，否则内存泄漏。

## 疑问 / 可改进点（待验证）

- [ ] 回滚不彻底：压缩写回时先 `clear()` transcript 再逐条 `append`，中途异常只恢复了内存中的 `messages`，磁盘上的 transcript 可能是半截的。更稳的做法：写临时文件，成功后原子替换。
- [ ] `ERROR` 和 abort 分支直接 `return`，已累计的 token 用量不会发出 `USAGE`。
- [ ] 跑满 `MAX_TOOL_TURNS` 时照常发 `COMPLETE`，调用方分不清“正常结束”还是“被截断”。
- [ ] `summarize` 写死 `model="qwen-max"`，但 provider 可能是回退选出的非 DashScope 供应商。
- [ ] provider 缺失时静默走 mock，生产环境会掩盖配置错误，至少应打 warning。
- [ ] `compact()` 目前是占位实现，返回假数据。

## 自测题

1. 没有 provider 时会发生什么？
2. abort 在哪几个位置生效？
3. 上下文超长时的三级处理分别是什么？
4. 为什么工具结果之前必须有一条带 `tool_calls` 的 assistant 消息？
5. `_single_attempt` 出错后，谁决定要不要重试？

## 下一步阅读

- `retry_loop.py`：`ERROR` 事件之后到底发生什么
- `tool_loop.py`：工具如何被检查、执行、转成消息
- `compaction.py`：压缩怎么做、`quality_score` 怎么算
