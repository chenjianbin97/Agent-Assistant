# LLM Service 多模型路由与智能选择 — 设计文档

日期: 2026-05-22
状态: 待评审

---

## 目标

改进 LLM 服务层，实现可靠性驱动的多模型线性链 fallback，达成大模型服务无关性。

## 需求摘要

| 维度 | 决定 |
|------|------|
| 触发条件 | 硬失效（超时/连接/5xx/限流）+ 延迟阈值（每个 step 独立 timeout） |
| 拓扑结构 | 线性链 A→B→C，依次尝试，首个成功即返回 |
| 模型池来源 | 静态配置（.env / Settings） |
| 链选择 | 全局单一链，所有请求走同一条；可显式传 `model` 参数跳过链直连 |

---

## 架构

### 文件结构

```
backend/services/llm/
├── __init__.py
├── providers/
│   ├── __init__.py              # provider 注册表 + 工厂函数
│   ├── base.py                  # BaseLLMProvider 抽象类
│   ├── openai_compat.py         # OpenAICompatProvider
│   └── anthropic.py             # AnthropicProvider
├── chain.py                     # ChainStep, ChainRunner
├── llm_service.py               # 薄门面，组合 chain runner
├── embedding_service.py         # 不改
└── rerank_service.py            # 不改
```

### 核心组件

#### BaseLLMProvider（抽象）

```python
class BaseLLMProvider(ABC):
    @abstractmethod
    async def chat_completion(
        self, model: str, messages: List[AgentMessage],
        temperature: float, max_tokens: int | None,
        tools: List[Dict] | None, timeout_ms: int,
    ) -> LLMResponse: ...

    @abstractmethod
    def is_available(self) -> bool: ...
```

输入统一为 `List[AgentMessage]`，输出统一为 `LLMResponse`。
格式转换（AgentMessage ↔ 厂商 API 格式）在 provider 内部完成。

#### ChainStep（数据结构）

```python
@dataclass
class ChainStep:
    provider_name: str       # "anthropic" | "openai_compat"
    model: str               # "claude-sonnet-4-6"
    timeout_ms: int          # 30000
    config: Dict[str, Any]   # api_key, base_url, max_tokens, ...
```

#### ChainRunner（编排）

```python
class ChainRunner:
    def __init__(self, steps: List[ChainStep], providers: Dict[str, BaseLLMProvider]): ...

    async def run(self, messages, temperature, max_tokens, tools) -> LLMResponse:
        errors = []
        for i, step in enumerate(self.steps):
            provider = self.providers[step.provider_name]
            try:
                async with asyncio.timeout(step.timeout_ms / 1000):
                    result = await provider.chat_completion(
                        model=step.model, messages=messages,
                        temperature=temperature, max_tokens=max_tokens,
                        tools=tools, timeout_ms=step.timeout_ms,
                    )
                    if i > 0:
                        log.warning(f"Fallback to {step.model} succeeded")
                    return result
            except asyncio.TimeoutError:
                errors.append(f"{step.model}: timeout")
            except FatalProviderError:
                errors.append(f"{step.model}: fatal (4xx)")
                break  # 客户端错误不重试
            except (ProviderError, Exception) as e:
                errors.append(f"{step.model}: {e}")
        raise LLMError(f"All {len(self.steps)} models failed: {'; '.join(errors)}")
```

#### LLMService（薄门面）

```python
class LLMService:
    def __init__(self):
        settings = get_settings()
        self._providers = build_providers(settings)
        self._chain_runner = build_chain(settings, self._providers)
        self.default_model = self._chain_runner.steps[0].model

    async def chat_completion(self, messages, temperature=0.1,
                               max_tokens=None, stream=False,
                               tools=None, model=None) -> LLMResponse:
        if model:
            return await self._direct_call(model, messages, temperature,
                                           max_tokens, tools)
        return await self._chain_runner.run(messages, temperature,
                                            max_tokens, tools)
```

### 数据流

```
chat_completion(messages, temperature=0.1)
  → LLMService.chat_completion()
    → ChainRunner.run()
      → AnthropicProvider(step0)  ✗ timeout (30.2s)
      → OpenAICompatProvider(step1)  ✗ HTTP 503 (0.8s)
      → OpenAICompatProvider(step2)  ✓ OK (2.1s, tokens: 1240/380)
```

---

## 配置

### .env 格式

```
# 模型链：provider:model:timeout_seconds（逗号分隔）
LLM_CHAIN=anthropic:claude-sonnet-4-6:30,silicomflow:Qwen/Qwen2.5-7B-Instruct:15,deepseek:deepseek-chat:15

# 各 provider 凭证
LLM_PROVIDER_ANTHROPIC_API_KEY=sk-ant-xxx
LLM_PROVIDER_ANTHROPIC_BASE_URL=https://api.anthropic.com
LLM_PROVIDER_ANTHROPIC_MAX_TOKENS=4096

LLM_PROVIDER_SILICONFLOW_API_KEY=sk-xxx
LLM_PROVIDER_SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1

LLM_PROVIDER_DEEPSEEK_API_KEY=sk-xxx
LLM_PROVIDER_DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
```

### 规则

- `LLM_CHAIN` 为空时，从旧配置字段自动构造（兼容过渡期）
- `LLM_PROVIDER_<NAME>_*` 前缀的变量由 Settings 的 `extra="allow"` 自动捕获
- `api_key` 缺失的 step 在启动时跳过（日志 warning），不加入链

---

## 错误处理

### 错误分类

| 类型 | 异常 | ChainRunner 行为 |
|------|------|-----------------|
| 超时 | `asyncio.TimeoutError` | → 下一环 |
| 服务端错误 | `ProviderError` (5xx, 429, connection) | → 下一环 |
| 客户端错误 | `FatalProviderError` (4xx 非 429) | **中断链，直接抛出** |

### 错误封装

```python
class ProviderError(Exception):
    """可重试的 provider 错误（超时、5xx、429、连接失败）"""

class FatalProviderError(Exception):
    """不可重试（401、403、参数错误等）"""
```

各 provider 内部将 HTTP 响应映射为上述异常。

### 日志

成功/失败均记录 step 序号、模型名、耗时：

```
[LLM Chain] Step 0: anthropic/claude-sonnet-4-6 → timeout (30.2s)
[LLM Chain] Step 1: silicomflow/Qwen/Qwen2.5-7B-Instruct → 503 (0.8s)
[LLM Chain] Step 2: deepseek/deepseek-chat → OK (2.1s, 1240/380 tokens)
```

现有的 `core.tracing.span` 逻辑保留，每个 step 尝试作为一个子 span。

---

## 迁移兼容

### 调用方影响

| 组件 | 改动 |
|------|------|
| `ChatOrchestrator` | 零改动 |
| `Executor` | 零改动 |
| `Planner` | 零改动 |
| `ConversationService` | 零改动 |
| `GameServer` | 零改动 |
| `BufferService.summarize_conversation()` | 小改：去掉直接获取 client，改用 `chat_completion()` |

`chat_completion()` 签名完全不变，所有消费者无需感知链的存在。

### 从旧 LLMService 移除的内容

| 方法 | 去处 |
|------|------|
| `_is_anthropic_model()` | 删除（链配置取代模型名匹配） |
| `_openai_completion()` | → `OpenAICompatProvider.chat_completion()` |
| `_anthropic_completion()` | → `AnthropicProvider.chat_completion()` |
| `_create_openai_completion()` | → `OpenAICompatProvider` |
| `_convert_messages_to_anthropic()` | → `AnthropicProvider`（私有静态方法） |
| `_convert_tools_to_anthropic()` | → `AnthropicProvider`（私有静态方法） |
| `_parse_tool_args()` | → `OpenAICompatProvider`（私有静态方法） |
| `_parse_deepseek_dsml()` | → `OpenAICompatProvider`（私有静态方法） |
| `_get_effective_client()` | 删除，链机制取代 |

### schemas/llm.py 清理

`AgentMessage.to_openai_dict()` / `to_anthropic_dict()` 搬进对应 provider，`AgentMessage` 退化为纯数据结构。
`LLMResponse.from_openai_dict()` / `from_anthropic_response()` 同样搬进 provider。

### 旧配置过渡

没有 `LLM_CHAIN` 但有旧字段时，`build_chain()` 自动从旧字段构造单步链并打 deprecation warning：

```python
# 自动转换: SILICONFLOW_MODEL + SILICONFLOW_FALLBACK_MODEL
# → LLM_CHAIN=openai_compat:<primary>:30,openai_compat:<fallback>:30
```

---

## 后续扩展（不在本次范围）

- 流式 chain fallback（当前流式不支持 chain，如传 `stream=True` 仅在第一步生效）
- 并行竞速模式
- 多链按任务场景切换
- 运行时 provider 健康检测
- Gemini、Azure 等新 provider 实现

## 测试策略

- `ChainRunner` 单元测试：mock provider，验证 fallback 逻辑、错误分类、4xx 中断
- `OpenAICompatProvider` 单元测试：验证格式转换、DSML 解析
- `AnthropicProvider` 单元测试：验证消息转换、tool 格式转换
- 集成测试：配置一条包含 mock server 的链，验证端到端 fallback
