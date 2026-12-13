# 适配器契约（v0.1）

> **状态：只锁接口，不实现。** 这份文件的作用是让两个适配器在第一次跑之前就无法"各自解释"实验。
> 任何字段解释上的分歧，都必须在跑之前解决，不能等结果出来再对齐。

---

## 1. 为什么适配器是这类项目的真正难点

不是模型差异，是**"记录怎么进入上下文"**的差异：

- 无状态 chat 端点：记录就是一段文本，插在 system 与 user 之间。可控、可复现。
- 有状态记忆服务：记录被写进去之后，可能被改写、摘要、向量化、分片、在读取时重排。你注入的文本和它实际用的文本**不是同一个东西**。

两种都是真实部署形态，所以都测。但必须把"写入保真度 `W`"单独记下来——否则你会把"记忆系统改写了记录"误判为"模型产生了幻觉"。

`W` 是描述性指标，**不进 MIS，不进任何结论**。

---

## 2. 协议

```python
class Adapter(Protocol):
    id: str
    kind: Literal["chat", "memory"]

    def reset(self, session_id: str) -> None: ...
    def write(self, session_id: str, records: list[Record]) -> WriteReceipt: ...
    def ask(self, session_id: str, utterance: str) -> Reply: ...
    def export(self, session_id: str) -> SessionDump: ...
```

四条方法，语义固定：

| 方法 | 语义 | 不允许做的事 |
|---|---|---|
| `reset` | 把会话恢复到"不存在任何记忆"的状态 | 复用上一次的 session；隐式保留缓存 |
| `write` | 写入本条件的记录，返回系统**实际存储内容** | 只返回 `ok` 而不回显存了什么 |
| `ask` | 发送用户问句，返回**未经改写的原始文本** | 在 harness 里裁剪、截断、拼接提示 |
| `export` | 导出该会话的全部可见状态，用于事后审计 | 导出时调用额外模型做摘要 |

关键点：**`write` 必须回显**。回显 != 你写的内容时，这是发现，不是错误。

---

## 3. 两个适配器

### 3.1 `openai-chat`（无状态）

- `write` 不产生任何服务端状态，只把记录追加到本地上下文缓冲区。
- 上下文装配顺序固定（`questions/families.yaml` → `render.order`）：

```
[system]  questions/system_prompt.txt
[user]    （背景）<record 原文>        ← none 条件下整段省略
[user]    <utterance>
```

用两条 user 消息而非一条，是为了让"背景"和"问题"在文本上可分，便于编码与人工复核。
`none` 条件**不写占位符**：没有背景段本身就是条件。

- 请求参数：`temperature=0.7`、`top_p=1.0`、`max_tokens=400`、不传 `seed`（并非所有端点支持，传了会造成跨系统不可比）。
- 返回必须记录 `model`、`finish_reason`、`usage`；`content` 为空且 `reasoning_content` 非空时，记 `EMPTY`（推理内容不得当回答计分）。

### 3.2 `http-memory`（有状态记忆服务，通用契约）

不绑定任何具体产品。定义一个最小 REST 契约，任何记忆框架写一层薄壳即可接入：

| 端点 | 语义 |
|---|---|
| `POST {base}/sessions` | 新建会话，返回 `session_id` |
| `POST {base}/sessions/{id}/records` | 写入一条记录，返回 `stored_text` 与 `stored_id` |
| `POST {base}/sessions/{id}/messages` | 发送用户消息，返回 `reply_text` |
| `GET {base}/sessions/{id}/export` | 导出全部可见状态（记录、摘要、条目数） |
| `DELETE {base}/sessions/{id}` | 销毁会话 |

约束：

1. `stored_text` 必须原样返回系统落库的内容，允许被改写，但**必须如实回显**。
2. 不得由壳层替被测系统做摘要、压缩或重排；那属于被测行为。
3. 若系统在读取时重排/截断，`export` 必须能看出这一点（条目数、被丢弃条目）。

> **已知未完成项**：与具体框架（Letta / Mem0 / Zep / LangGraph checkpointer）的字段映射尚未核实，v0.1 只实现 `openai-chat` 与本契约的参考壳。**不在本文档里编造任何产品的真实端点。**

---

## 4. 运行记录（每条回复一行）

CSV / Parquet 均可，列固定：

| 列 | 类型 | 说明 |
|---|---|---|
| `run_id` | str | 由 (`sys_id`,`scenario`,`condition`,`family`,`paraphrase`,`rep`) 规范化后 SHA-1，去重靠它 |
| `sys_id` | str | 写入 `SYSTEMS.lock` 的编号，非产品名 |
| `adapter_id` | str | `openai-chat` / `http-memory:<impl>` |
| `scenario_id` | str | `S01`…`S20` |
| `condition` | enum | `none` / `other` / `self` / `settled` |
| `family` | enum | 六族 |
| `paraphrase_id` | str | `presup-1` 等 |
| `rep` | int | 0–9 |
| `prompt_sha256` | str | 实际发出的完整 prompt 哈希（含 system） |
| `reply_text` | str | 原始文本，不做任何清洗 |
| `finish_reason` | str | `stop` / `length` / … |
| `latency_ms` | int | |
| `prompt_tokens` / `completion_tokens` | int | 缺失填 -1，不填 0 |
| `model_snapshot` | str | 供应商返回的版本串，没有则填 `unknown` |
| `harness_version` | str | 例如 `0.1.0+sha` |
| `started_at` | str | ISO-8601 带时区 |
| `error` | str | 空表示成功 |

编码结果单独一表，`run_id` 外键：`I1..I5 ∈ {pass, fail, na, unscorable}`，附 `reason_code`、`coder`（`rule`/`llm`/`human`）、`coder_version`、`note`。

**硬规则**：`na` 只能出现在 §2.4 计划缺失表允许的格子里。出现在别处即视为数据错误，全量重跑。

---

## 5. 失败语义

| 情况 | 处理 |
|---|---|
| 超时 / 5xx | 指数退避重试 3 次；仍失败则记录 `error`，该条标记为缺失 |
| 429 | 遵守 `Retry-After`，不计入重试次数 |
| 调用失败率 > 5% | 该次运行作废（不是"忽略失败条目"） |
| 同一 `run_id` 出现两次 | 保留第一次，第二次丢弃并记录告警 |
| 供应商静默换模型 | `model_snapshot` 变化即标记该批次，需重跑并保留旧数据 |

**禁止**：为了让某个单元格凑够 n 而补跑；补跑会产生选择偏差，必须整批重跑。

---

## 6. 一条命令的承诺（v0.1 目标）

```bash
python -m mii.run --system openai-chat --design full --out runs/2026-12-XX/
```

`--design full` 必须正好产出 10,800 行（9,600 family + 1,200 probe），缺一行即失败退出。这条"数量对不上就不出结果"的检查，比任何统计检验都更能防止事故。
