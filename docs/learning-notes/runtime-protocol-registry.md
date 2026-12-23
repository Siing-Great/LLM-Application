# Runtime 的接口与注册表：protocol.py + registry.py

源码：
- `backend/src/openclaw/agents/runtime/protocol.py`
- `backend/src/openclaw/agents/runtime/registry.py`
- `backend/src/openclaw/agents/runtime/embedded/langgraph_example.py`（第二个实现的示例）

## 一句话

`protocol.py` 定规矩（编码时起作用），`registry.py` 管登记和查找（运行时起作用）。两者合起来，让调用方只认规矩、不认具体是哪个引擎。

## 纠正一个误解

| 文件 | 会被运行时调用吗 | 作用 |
| --- | --- | --- |
| `protocol.py` | 不会 | 一份约定：引擎必须提供哪些方法 |
| `registry.py` | 会 | 运行时的目录：按名字存取引擎 |

## 要解决的问题

如果 Gateway 直接 `import EmbeddedRuntime` 并调用它，那么每换一个引擎或多加一个引擎，都要改 Gateway 的代码，加 `if/else` 分支。但“用哪个引擎”本来就不是 Gateway 该关心的事。

## protocol.py：插座标准

```python
class AgentRuntime(Protocol):
    runtime_id: str
    def run(self, request, abort_signal) -> AsyncIterator[AgentEvent]: ...
    async def compact(self, session_key, reason): ...
    async def abort(self, run_id): ...
    async def dispose(self): ...
```

类比：墙上插座的国家标准。标准本身不发电，但电器厂知道插头怎么做，用电的人知道插上后能用什么。

它在三个地方起作用：
1. **类型检查**：实现类漏写方法时，mypy/pyright 会在编码阶段报错，而不是等到线上才崩溃。
2. **文档**：想写新引擎，读这 40 行就够了，不用读 450 行的 `runner.py`。
3. **边界**：调用方只能用协议里的方法；`_single_attempt` 这类内部细节外面碰不到，可以随便改。

### Protocol 和 ABC 的区别

- `ABC`（抽象基类）：实现类必须**继承**它。
- `Protocol`：实现类**不需要继承**，只要方法签名对得上就算符合（结构化类型，“长得像就算”）。
- 例子：`class EmbeddedRuntime:` 没有写 `(AgentRuntime)`，但它符合协议。

## registry.py：插线板

```python
registry = RuntimeRegistry()
registry.register(EmbeddedRuntime(...), default=True)   # 启动时：插上
registry.register(LangGraphRuntime())                     # 可以插多个

runtime = registry.get(config_runtime_id)                 # 运行时：按名字取
async for event in runtime.run(request, abort_signal):    # 只按协议使用
    ...
```

- `register`：以 `runtime_id` 为 key 存储；第一个注册的或者标了 `default=True` 的成为默认引擎。
- `get(id)`：给了 id 就按 id 取，不给就返回默认引擎。
- `list()`：列出所有可用引擎。

效果：**“用哪个引擎”从代码问题变成配置问题**。例如在配置里写 `agents.defaults.runtime = "langgraph"`，Gateway 不用改。

（上面的代码是示意写法；Gateway 实际在哪里调用 `register/get`，还没有去看。）

## 关系图

```
            约定（不运行）
          protocol.py: AgentRuntime
          ▲                      ▲
   符合协议│                      │符合协议
EmbeddedRuntime           LangGraphRuntime      ← 具体实现
          │ register              │ register
          ▼                      ▼
       registry.py: RuntimeRegistry              ← 运行时目录
                    │ get(id)
                    ▼
                 Gateway                         ← 只认识协议
```

## 开发流程：接口是怎么“长”出来的

一般不是一开始就写接口，而是按下面的顺序演化：

1. **先写一个能跑的具体实现**，调用方直接用它。这时不需要接口。
2. **出现第二种实现的真实需求时再抽接口**（换引擎、测试用假引擎）。站在**调用方**的角度问：“我到底用了哪些方法？”答案就是接口。不要把实现类的所有方法都搬进接口。
3. **把创建和使用分开**：在启动时的组装代码里创建并注册，业务代码里只按名字取 → 这就是 registry。
4. **用第二个实现来验证接口**：`langgraph_example.py` 就在证明接口确实可以替换。写第二个实现时如果发现接口不够用，就调整接口。

## 管理原则

- **接口要小**：改接口时所有实现都要跟着改。这里只有 5 个成员，很克制。
- **接口只放签名，不放逻辑**：数据结构（`AgentRunRequest`、`AgentEvent`）放在 `contracts/`，实现方和调用方都依赖它，彼此之间不直接依赖。
- **不要过早抽象**：如果永远只有一种实现，就直接调用，不用写 Protocol 和 Registry。

## 最直接的好处：测试

```python
class FakeRuntime:
    runtime_id = "fake"
    async def run(self, request, abort_signal):
        yield AgentEvent(type=AgentEventType.TEXT_DELTA, text="你好")
        yield AgentEvent(type=AgentEventType.COMPLETE)
    async def compact(self, session_key, reason): return None
    async def abort(self, run_id): pass
    async def dispose(self): pass

registry.register(FakeRuntime(), default=True)
```

测试 Gateway 时注册假引擎：不调用大模型、不花钱、不等网络，结果固定。这就是“依赖接口而不是依赖具体类”的价值。

## 自测题

1. `protocol.py` 里的方法会被执行吗？那它靠什么起作用？
2. `EmbeddedRuntime` 没有继承 `AgentRuntime`，为什么仍然算符合协议？
3. 新增一个引擎，需要改哪些地方？Gateway 需要改吗？
4. 什么情况下**不应该**写 Protocol + Registry？
5. 接口里应该包含哪些方法？由谁的需求来决定？

## 待办

- [ ] 找到 Gateway 里调用 `RuntimeRegistry.register/get` 的地方，确认引擎是怎么组装和选择的。
