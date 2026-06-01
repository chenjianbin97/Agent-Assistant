# Agentic RAG 记忆系统设计

## 概述

本文档描述一个面向 **Agentic RAG** 的记忆系统架构。它借鉴了 OpenCode 的上下文管理设计（分层记忆、锚定增量摘要、结构化模板），并在其不足的维度上补齐——语义检索、跨会话持久化、实体图谱、反馈驱动排序。

### 与 OpenCode 记忆系统的关键差异

| 维度 | OpenCode | 本设计 |
|---|---|---|
| 存储 | SQLite 消息表 | 向量库 + 关系库 + 图库 |
| 检索 | 顺序扫描 + 简单过滤 | embedding 语义检索 + 图遍历 |
| 生命周期 | 单会话内 | 跨会话持久化 |
| 信息丢失 | 压缩后原文丢弃 | 原文归档，检索时召回 |
| 实体提取 | 无 | 实体 + 关系自动提取 |
| 记忆排序 | 无 | 多信号融合排序 |
| 反馈闭环 | 无 | 使用频次 + 纠正记录驱动排序 |

---

## 1. 记忆分层

```
┌──────────────────────────────────────────────────┐
│              工作记忆 (Working Memory)              │
│  当前上下文窗口：最近 N 轮对话 + 检索到的记忆         │
│  生命周期：当前 session                            │
│  容量：模型 context window                        │
└──────────────────────────────────────────────────┘
                        ▲
        检索注入          │          自动归档
                        ▼
┌──────────────────────────┐ ┌──────────────────────┐
│  情节记忆 (Episodic)      │ │ 语义记忆 (Semantic)   │
│  "发生了什么"             │ │  "知道什么"            │
│  - 对话摘要               │ │  - 实体 (用户/项目/文件)│
│  - 决策记录               │ │  - 事实 (偏好/约束)    │
│  - 错误 & 修复            │ │  - 关系 (属于/依赖/影响)│
│  - 文件变更轨迹           │ │  - 模式 (常见bug/套路) │
│  存储：关系库 + 向量库     │ │  存储：向量库 + 图库    │
└──────────────────────────┘ └──────────────────────┘
                        ▲
                        │ 规则化 / 压缩
                        ▼
┌──────────────────────────────────────────────────┐
│             程序记忆 (Procedural)                   │
│  "怎么做" — 稳定的操作规则和约束                     │
│  - 项目编码规范                                     │
│  - 安全策略                                        │
│  - 已验证的工作流模板                                │
│  存储：关系库 (结构化规则)                           │
│  来源：人工编写 (AGENTS.md) + 从情节记忆自动归纳     │
└──────────────────────────────────────────────────┘
```

### 各层职责

**工作记忆** — 当前正在处理的内容。由模型上下文窗口承载，包含最近对话轮次 + 检索注入的外部记忆。超出容量时触发压缩，压缩产物写入情节记忆。

**情节记忆** — 历史会话中发生的事实：做了什么决策、遇到什么错误、修改了什么文件。每条记忆带有时间戳，支持衰减排序。

**语义记忆** — 跨会话稳定的知识：项目使用什么框架、用户偏好什么风格、哪些模块之间有隐式依赖。以实体为节点、关系为边构建知识图谱。

**程序记忆** — 稳定的规则和约束。大部分由人工编写（AGENTS.md、项目规范），少量从情节记忆中高频模式自动归纳。

---

## 2. 存储架构

```
┌─────────────────────────────────────────────────────┐
│                    存储层                            │
├──────────────┬──────────────┬────────────────────────┤
│  向量库       │  关系库       │  图库                  │
│  (pgvector / │  (SQLite /   │  (neo4j /              │
│   Qdrant)    │   PostgreSQL)│   FalkorDB / 自制)      │
├──────────────┼──────────────┼────────────────────────┤
│ chunk_id     │ memory_id    │ entity_id              │
│ embedding    │ type (episo/ │ entity_type            │
│ chunk_text   │  semantic/   │ properties (json)      │
│ source_id    │  procedural) │ ↓                      │
│ created_at   │ content      │ relation:              │
│ metadata     │ source       │  (entity_a) -[label]-> │
│              │ created_at   │  (entity_b)            │
│              │ updated_at   │  weight                │
│              │ staleness    │  evidence_count        │
│              │ access_count │  created_at            │
│              │ importance   │                        │
│              │ status       │                        │
│              │ entity_refs  │                        │
└──────────────┴──────────────┴────────────────────────┘
         ▲              ▲               ▲
         │              │               │
         └──────────────┼───────────────┘
                        │
               MemoryCoordinator
                        │
              ┌─────────┼─────────┐
              │         │         │
          Ingestion  Retrieval  Maintenance
```

### 为什么是三个存储而不是一个

- **向量库**解决"语义相似"——"这个问题和之前那个错误很像"
- **关系库**解决"精确查询"——"列出用户关于认证模块的所有偏好"
- **图库**解决"关系遍历"——"这个文件依赖哪些被修改过的模块"

三者互相引用：向量库的 `source_id` 指向关系库的 `memory_id`，关系库的 `entity_refs` 指向图库的 `entity_id`。

---

## 3. 摄入管道 (Ingestion Pipeline)

### 3.1 触发时机

```
Session 结束
    │
    ├── 生成会话摘要 → 写入情节记忆
    │
上下文溢出 (类比 OpenCode 的 compaction)
    │
    ├── 触发压缩摘要 → 写入情节记忆
    │
用户显式操作 ("记住这个")
    │
    ├── 标记 importance=high → 写入语义记忆
    │
Agent 工具调用完成
    │
    ├── 提取决策/错误/偏好 → 检查是否更新已有记忆
    │
程序记忆变更 (AGENTS.md 修改)
    │
    └── 重新索引规则 → 对比旧规则标记变更
```

### 3.2 摄入流程

```
原始内容 (对话片段 / 工具结果 / 错误信息)
    │
    ▼
┌──────────────┐
│ 实体提取       │  ← 轻量 NER: 文件路径、项目名、用户、技术栈...
│ (Entity Extract)│
└──────┬───────┘
       ▼
┌──────────────┐
│ 去重检查       │  ← 向量相似度 > 0.9 且类型相同 → 走更新路径
│ (Dedup)       │
└──────┬───────┘
       ├── 新记忆
       │     ▼
       │   创建 memory record + 生成 embedding + 建立实体关系
       │
       └── 已有记忆
             ▼
           锚定更新 (Anchored Upsert):
           1. 取出已有记忆 full_content
           2. LLM 合并: "保留仍有效的, 删掉过时的, 合并新事实"
           3. 更新 record + 重新 embedding + 版本号 +1
```

### 3.3 记忆内容提取模板

对应 OpenCode 的 `SUMMARY_TEMPLATE`，但设计为可检索的结构化字段：

```yaml
# 情节记忆 Schema
type: episodic
subtype: decision | error | change | preference | discovery
title: "单句摘要"
content: "完整上下文"
entities:                          # 关联实体
  - entity: "src/auth/login.ts"
    role: "subject"
  - entity: "react-hook-form"
    role: "dependency"
context:
  session_id: "ses_xxx"
  task: "当时的任务描述"
  parent_memory: "mem_xxx"        # 增量更新的来源
evidenced_by:                      # 证据链
  - source: "tool_result"
    timestamp: 1234567890
  - source: "user_confirmation"
    timestamp: 1234567900
stability:                         # 0-1, 越高越稳定
  score: 0.3
  confirmed_count: 1
  corrected_count: 0
```

```yaml
# 语义记忆 Schema
type: semantic
subtype: fact | preference | constraint | pattern | relationship
subject: "用户 A"
predicate: "prefers"
object: "functional style over OOP"
confidence: 0.8                   # 模型置信度
source_type: inferred | explicit  # 推断还是用户明确声明
last_validated: 2026-05-20
contradicted_by: []               # 被哪些记忆否定
```

---

## 4. 检索管道 (Retrieval Pipeline)

### 4.1 检索时机

```
用户发送消息
    │
    ├── 查询改写 (Query Rewrite)
    │   将 "帮我修那个bug" 改写为 "修复 src/auth/login.ts 中关于 session 过期的 bug"
    │
    ├── 多路召回
    │   ├── 向量检索 (top-20 semantic)
    │   ├── 实体检索 (图遍历 1-hop)
    │   ├── 关键词检索 (BM25 精确匹配)
    │   └── 时间检索 (最近 N 天的情节记忆)
    │
    ├── 融合排序
    │   score = α·semantic + β·recency + γ·importance + δ·access_frequency - ε·staleness
    │
    └── 注入上下文
        将 top-K 记忆注入 system prompt 或作为检索结果返回给 Agent
```

### 4.2 查询改写策略

```python
# 伪代码
def rewrite_query(user_message, working_memory):
    """
    使用小模型将模糊查询改写为精确检索查询
    """
    context = {
        "current_file": working_memory.open_files,
        "recent_entities": working_memory.recent_entities,
        "current_task": working_memory.current_task,
    }
    prompt = f"""
    Rewrite the user query to be more specific for memory retrieval.
    Replace vague references with concrete entities from context.
    
    User: "{user_message}"
    Context: {context}
    
    Rewritten query:
    """
    return llm(prompt)
```

### 4.3 多信号融合排序

```
最终分数 = 
    α * semantic_similarity(q_embedding, m_embedding)   # 语义相关 (0.4)
  + β * recency_boost(m.created_at)                     # 时间衰减 (0.2)
  + γ * m.importance                                    # 重要性 (0.15)
  + δ * log(1 + m.access_count)                         # 使用频次 (0.15)
  - ε * m.staleness                                     # 过时惩罚 (0.1)

recency_boost(t) = e^(-λ * days_since(t))
staleness = 1 - e^(-μ * days_since_last_validated)
```

### 4.4 检索注入格式

```xml
<retrieved-memories>
  <memory type="semantic" subtype="preference" confidence="0.8">
    User prefers error handling via Result<T, E> pattern, not try/catch.
    Source: explicitly stated in session ses_abc (2026-05-15)
  </memory>
  
  <memory type="episodic" subtype="error" stability="0.7">
    Session ses_xyz: auth middleware threw "TokenExpired" because 
    refresh token wasn't being sent on 401 retry. Fixed by adding 
    interceptor in src/api/client.ts:42.
    Affected files: src/api/client.ts, src/auth/middleware.ts
  </memory>
  
  <memory type="semantic" subtype="constraint" confidence="0.9">
    src/auth/ directory is security-critical. All changes must 
    ensure session tokens comply with SOC2 requirements.
    Source: AGENTS.md, last validated 2026-05-20
  </memory>
</retrieved-memories>
```

---

## 5. 记忆维护

### 5.1 锚定增量更新 (Anchored Upsert)

借鉴 OpenCode 的 compaction 增量更新机制，但作用于跨会话的持久记忆：

```
已有记忆 (v3):
  "src/auth/ uses JWT with 15min expiry. Refresh tokens stored in Redis."
  
新事实:
  "JWT expiry changed to 5min for security compliance."

锚定更新输出:
  "src/auth/ uses JWT with 5min expiry. Refresh tokens stored in Redis."
  
版本: v4, updated_at: now, stability_score += 0.1
```

每次更新保留版本历史，允许回滚。

### 5.2 记忆过期与清理

```
staleness 自动提升条件:
  - 代码文件被修改 ≥ 3 次 (记忆可能过时)
  - 提到已删除的文件
  - 30 天未被检索过

过期处理:
  - staleness > 0.7: 检索排序中大幅降权
  - staleness > 0.9: 归档到冷存储，不参与检索
  - staleness > 0.95 + 无实体引用: 删除
```

### 5.3 矛盾检测

```
新记忆意图写入: "auth module uses OAuth2"
已有记忆: "auth module uses JWT" (confidence: 0.9)

冲突处理:
  1. 不直接覆盖，两条都保留
  2. 标记 conflict: {older: mem_123, newer: mem_456}
  3. 下次检索时返回两条 + "there is conflicting information"
  4. 用户确认后标记 winner，另一条 confidence → 0
```

### 5.4 记忆巩固 (Consolidation)

定期（每 N 个 session 或每天）执行：

```
1. 找出语义上属于同一主题、但分散在不同情节记忆中的片段
2. LLM 将它们合并为一条语义记忆
3. 原始情节记忆保留（作为证据链），但标记为 consolidated
4. 新的语义记忆 confidence = avg(源记忆 stability)
```

---

## 6. Agent 集成

### 6.1 Agent Loop 中的记忆交互

```
Agent Loop 每次迭代:
  
  1. 接收 user message / 上一步结果
  2. 检查工作记忆是否溢出
     ├── 溢出 → 触发 compaction → 摘要写入情节记忆
     └── 正常
  3. 查询改写 → 多路检索 → 融合排序
  4. 注入 top-K 记忆到 system prompt
  5. LLM 推理 → 工具调用
  6. 工具调用返回
     ├── 错误? → 提取为情节记忆 (subtype=error)
     ├── 决策? → 提取为情节记忆 (subtype=decision)
     └── 新信息? → 检查实体提取 → 去重 → 可能触发语义记忆更新
  7. 回到步骤 2
```

### 6.2 Agent 可用的记忆工具

```typescript
// Agent 可直接调用
const memoryTools = {
  remember: {
    description: "将信息显式存入记忆",
    parameters: {
      content: string,        // 要记住的内容
      importance: 0..1,       // 重要性
      type: "episodic" | "semantic" | "procedural",
    }
  },
  
  recall: {
    description: "搜索记忆",
    parameters: {
      query: string,          // 自然语言查询
      type: string,           // 可选过滤
      limit: number,          // 返回条数
    }
  },
  
  forget: {
    description: "删除或降级记忆",
    parameters: {
      memory_id: string,
      reason: string,         // 为什么需要删除
    }
  },
  
  validate: {
    description: "确认某条记忆仍然有效或已过时",
    parameters: {
      memory_id: string,
      status: "valid" | "outdated" | "wrong",
    }
  }
}
```

### 6.3 Session 边界处理

```
Session 启动:
  ├── 加载程序记忆 (AGENTS.md + 高频模式)
  ├── 加载当前工作目录相关的语义记忆 (实体图 1-hop)
  └── 注入为初始 system prompt 的一部分

Session 进行中:
  ├── 每轮对话检索相关记忆
  └── 重要事件实时摄入

Session 结束:
  ├── 生成完整会话摘要
  ├── 提取新实体和关系 → 更新语义层
  ├── 更新所有被引用记忆的 access_count
  └── 触发记忆巩固检查 (如果距上次巩固已超阈值)
```

---

## 7. 实现路线图

### Phase 1: 基础检索 (最简可行)

- [ ] 向量库集成 (pgvector 或 Chroma)
- [ ] 情节记忆 CRUD + embedding
- [ ] 基础检索: query embedding → top-K → 注入 system prompt
- [ ] 手动 save/recall 工具

**不做:** 实体图、自动摄入、增量更新、矛盾检测

### Phase 2: 自动化摄入

- [ ] 自动触发: session 结束生成摘要、溢出压缩、错误检测
- [ ] 实体提取管线
- [ ] 去重 + 锚定更新
- [ ] recency 衰减排序

**不做:** 图库、语义记忆层、记忆巩固

### Phase 3: 语义层 + 图库

- [ ] 图库集成 (实体 + 关系)
- [ ] 图遍历检索 (1-hop)
- [ ] 矛盾检测
- [ ] 记忆巩固 (合并 → 语义记忆)

**不做:** 程序记忆归纳、多租户

### Phase 4: 高级特性

- [ ] 高频模式 → 程序记忆自动归纳
- [ ] 反馈驱动排序 (从纠正记录学习)
- [ ] 冷存储归档
- [ ] 跨项目记忆共享 (全局实体图)

---

## 8. 关键设计决策

### 决策 1: 摘要 vs 原文保留

**选择**: 两者都保留。情节记忆存储 LLM 生成的摘要 (便于快速理解和注入)，同时保留原文引用 (source_id 指向原始对话/文件)。检索时返回摘要，Agent 需要详情时可以展开原文。

**理由**: OpenCode 只保留摘要、丢弃原文是一种被迫优化（单会话、SQLite 存储）。Agentic RAG 有持久化存储，不需要做这种取舍。

### 决策 2: 实体提取用模型还是规则

**选择**: 规则优先，模型兜底。文件路径、项目名、技术栈名称用正则 + 路径解析提取。语义层面的实体（"偏好"、"约束"）用 LLM 提取。

**理由**: 确定性规则零延迟、零成本、100% 准确。LLM 只在需要语义理解的场景使用。

### 决策 3: 同步摄入还是异步摄入

**选择**: 低延迟操作（去重检查、简单实体提取）同步执行。高延迟操作（摘要生成、embedding、LLM 实体提取）异步队列执行，不阻塞 Agent 主循环。

**理由**: Agent 不应等待记忆系统。但检索必须在 Agent 推理前完成，所以检索是同步的。

### 决策 4: 全局记忆 vs 项目隔离

**选择**: 默认项目隔离。用户偏好、全局约束存储在用户级记忆空间（跨项目共享）。技术细节、项目事实存储在项目级记忆空间（项目间隔离）。

**理由**: "用户喜欢函数式风格" 是跨项目有效的；"auth 模块用 JWT" 只在特定项目成立。
