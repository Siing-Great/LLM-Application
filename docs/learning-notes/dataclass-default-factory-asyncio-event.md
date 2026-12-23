# `field(default_factory=asyncio.Event)` 用法

源码：`backend/src/openclaw/tools/approval.py`

```python
@dataclass
class ApprovalRequest:
    resolved: asyncio.Event = field(default_factory=asyncio.Event)
```

## 1. `default_factory`：每个实例一个新对象

- 传的是**可调用对象**（`asyncio.Event`，不加括号），每次创建实例时调用一次。
- 反例：`resolved: asyncio.Event = asyncio.Event()`
  - 只在定义类时执行一次 → **所有实例共享同一个 Event** → 批准一个，全部放行。
  - **不会报错**：dataclass 只拦截 `list/dict/set` 这类不可哈希的默认值，`Event` 能通过检查。
- 规则：**默认值是有状态的对象，一律用 `default_factory`**。

## 2. `asyncio.Event`：一次性信号灯

| 方法 | 作用 |
| --- | --- |
| `await e.wait()` | 没亮就等（不占 CPU） |
| `e.set()` | 点亮，唤醒所有等待者 |
| `e.is_set()` | 查询是否已亮 |

## 3. 在审批流程中的用法

```
执行方：await wait_for(req.resolved.wait(), timeout=60)  → 停住等待
审批方：req.approved = True; req.resolved.set()          → 唤醒
执行方：return req.approved
```

- **先写数据，再发信号**：先给 `approved` 赋值，再调用 `set()`。
- **Event 传“有结果了”，字段传“结果是什么”**。
- **超时返回 False**：没人批准就当作拒绝（失败时偏向安全）。
- **`finally` 清理**：从 `_pending` 中移除，防止积累。

## 4. 对比：Event 的两种典型用法

| | `abort_signal`（runner） | `resolved`（approval） |
| --- | --- | --- |
| 用法 | 轮询 `is_set()` | 阻塞 `await wait()` |
| 含义 | 该停了（协作式取消） | 结果出来了（等待外部事件） |
