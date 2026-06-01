# Anthropic SDK API 参考文档

> Python / TypeScript SDK 完整接口指南
> 2026年4月

---

## 目录

- [一、概述](#一概述)
- [二、安装与初始化](#二安装与初始化)
- [三、认证方式](#三认证方式)
- [四、Messages API](#四messages-api)
  - [4.1 创建消息](#41-创建消息)
  - [4.2 流式响应](#42-流式响应)
  - [4.3 系统提示](#43-系统提示)
  - [4.4 工具使用 (Tool Use)](#44-工具使用-tool-use)
  - [4.5 多模态输入](#45-多模态输入)
  - [4.6 Token 计数](#46-token-计数)
- [五、模型管理](#五模型管理)
- [六、批处理 API](#六批处理-api)
- [七、错误处理与重试](#七错误处理与重试)
- [八、异步客户端](#八异步客户端)
- [九、高级功能](#九高级功能)

---

## 一、概述

Anthropic SDK 是访问 Claude AI 模型的官方开发工具包，提供 Python 和 TypeScript 两种主流语言支持。SDK 封装了 Anthropic Messages API 的全部功能，包括消息发送、流式响应、工具调用、多模态输入、提示缓存等高级特性。

本文档系统整理 Anthropic SDK 的核心 API 接口，涵盖安装配置、认证方式、消息处理、错误处理等完整开发流程，帮助开发者快速集成 Claude 模型能力。

### 支持模型

| 模型系列 | 模型 ID | 适用场景 |
|---------|--------|---------|
| Opus 4 | `claude-opus-4-0` | 复杂推理、架构设计、研究 |
| Sonnet 4 | `claude-sonnet-4-0` | 平衡编码、大多数开发任务 |
| Haiku 3.5 | `claude-3-5-haiku-latest` | 快速响应、高吞吐、成本敏感 |

---

## 二、安装与初始化

### Python SDK

```bash
pip install anthropic
```

### TypeScript SDK

```bash
npm install @anthropic-ai/sdk
```

### 基础初始化

SDK 客户端支持从环境变量自动读取配置，也可在代码中显式初始化。

#### Python 同步客户端

```python
import anthropic

# 从环境变量 ANTHROPIC_API_KEY 读取
client = anthropic.Anthropic()

# 显式配置
client = anthropic.Anthropic(
    api_key="sk-ant-...",
    base_url="https://api.anthropic.com",
    timeout=60.0,
    max_retries=3,
)
```

#### Python 异步客户端

```python
client = anthropic.AsyncAnthropic()

# 单次调用覆盖选项
response = await client.with_options(timeout=120).messages.create(...)
```

#### TypeScript 客户端

```typescript
import Anthropic from '@anthropic-ai/sdk';

const client = new Anthropic({
  apiKey: process.env['ANTHROPIC_API_KEY'],
});
```

### 客户端参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `api_key` | str | API 密钥，默认读取 `ANTHROPIC_API_KEY` 环境变量 |
| `base_url` | str | API 基础地址，默认 `https://api.anthropic.com` |
| `timeout` | float | 请求超时时间（秒），默认 60 |
| `max_retries` | int | 最大重试次数，默认 2 |
| `default_headers` | dict | 默认请求头 |

---

## 三、认证方式

Anthropic SDK 支持以下认证方式：

### 1. API Key 认证

最常用的认证方式，在 Anthropic Console 生成 API Key：

```bash
# 环境变量方式（推荐）
export ANTHROPIC_API_KEY=sk-ant-...

# 代码中传递
client = anthropic.Anthropic(api_key="sk-ant-...")
```

### 2. Base URL 配置

支持自定义 API 端点，适用于代理网关或私有化部署场景：

```python
client = anthropic.Anthropic(
    base_url="https://ai-gateway.example.com",
    api_key="your-key"
)
```

---

## 四、Messages API

Messages API 是 Anthropic SDK 的核心接口，用于与 Claude 模型进行对话交互。

### 4.1 创建消息

通过 `messages.create` 方法发送对话请求，获取模型生成的响应。

#### 基础调用

```python
message = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    messages=[
        {"role": "user", "content": "Hello, Claude"}
    ]
)
print(message.content[0].text)
```

#### 完整参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `model` (必填) | str | 模型标识符，如 `claude-sonnet-4-0` |
| `max_tokens` (必填) | int | 生成内容的最大 Token 数 |
| `messages` (必填) | list | 消息列表，每个消息包含 `role` 和 `content` |
| `system` | str / list | 系统提示词，可设置模型行为 |
| `tools` | list | 可用工具定义列表 |
| `tool_choice` | dict | 工具选择策略：`auto` / `any` / `none` / `tool` |
| `stream` | bool | 是否启用流式响应 |
| `temperature` | float | 采样温度 (0-1)，默认 1.0 |
| `top_p` | float | 核采样参数 (0-1) |
| `top_k` | int | Top-k 采样参数 |
| `stop_sequences` | list | 停止序列列表 |
| `thinking` | dict | 扩展思考配置 |
| `metadata` | dict | 请求元数据，包含 `user_id` |

#### 返回对象

```python
Message {
    id: str,              # 消息唯一标识
    type: str,            # "message"
    role: str,            # "assistant"
    model: str,           # 使用的模型
    content: list,        # 内容块列表（文本/工具调用）
    stop_reason: str,     # 停止原因：end_turn / max_tokens / stop_sequence
    usage: Usage {        # Token 使用统计
        input_tokens: int,
        output_tokens: int,
        cache_creation_input_tokens: int,
        cache_read_input_tokens: int
    }
}
```

### 4.2 流式响应

流式传输通过 Server-Sent Events (SSE) 实现实时返回生成的内容片段。

#### Python 流式调用

```python
with client.messages.stream(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    messages=[{"role": "user", "content": "讲一个故事"}]
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)
```

#### TypeScript 流式调用

```typescript
const stream = await client.messages.create({
  model: 'claude-sonnet-4-0',
  max_tokens: 1024,
  messages: [{ role: 'user', content: 'Hello' }],
  stream: true,
});

for await (const event of stream) {
  if (event.type === 'content_block_delta'
      && event.delta.type === 'text_delta') {
    process.stdout.write(event.delta.text);
  }
}
```

#### 流式事件类型

| 事件类型 | 说明 |
|----------|------|
| `message_start` | 消息开始，包含消息元数据 |
| `content_block_start` | 内容块开始 |
| `content_block_delta` | 内容增量更新（`text_delta` / `thinking_delta`） |
| `content_block_stop` | 内容块结束 |
| `message_delta` | 消息增量（`stop_reason` 更新） |
| `message_stop` | 消息流结束 |

### 4.3 系统提示

系统提示（System Prompt）用于设定模型的行为角色和全局指令。

```python
message = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    system="你是一位专业的Python开发专家，回答简洁明了。",
    messages=[{"role": "user", "content": "解释装饰器模式"}]
)
```

支持多段系统提示（用于提示缓存）：

```python
system=[
    {"type": "text", "text": "你是代码审查专家。"},
    {"type": "text", "text": "<长篇代码规范文档>",
     "cache_control": {"type": "ephemeral"}}
]
```

### 4.4 工具使用 (Tool Use)

Claude 支持函数调用（Function Calling），允许模型根据用户请求调用预定义的函数工具。

#### 定义工具

```python
tools = [{
    "name": "get_weather",
    "description": "获取指定城市的天气信息",
    "input_schema": {
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "城市名称"},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]}
        },
        "required": ["city"]
    }
}]
```

#### 工具调用流程

```python
# 第一步：发送工具定义
response = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    tools=tools,
    tool_choice={"type": "auto"},  # auto/any/none/tool
    messages=[{"role": "user", "content": "北京今天天气如何？"}]
)

# 第二步：处理工具调用
if response.stop_reason == "tool_use":
    tool_call = response.content[-1]  # ToolUseBlock
    result = execute_tool(tool_call.name, tool_call.input)

    # 第三步：发送工具结果
    messages = [
        {"role": "user", "content": "北京今天天气如何？"},
        {"role": "assistant", "content": response.content},
        {
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": tool_call.id,
                "content": str(result)
            }]
        }
    ]
```

#### Tool Choice 选项

| 选项 | 说明 |
|------|------|
| `auto` (默认) | 模型自行决定是否使用工具 |
| `any` | 模型必须使用至少一个工具 |
| `none` | 禁止模型使用工具 |
| `{"type": "tool", "name": "xxx"}` | 强制使用指定工具 |

### 4.5 多模态输入

Claude 支持在对话中处理图片和 PDF 文档。

#### 图片输入

```python
import base64

with open("image.png", "rb") as f:
    image_data = base64.b64encode(f.read()).decode()

message = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    messages=[{
        "role": "user",
        "content": [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": image_data
                }
            },
            {"type": "text", "text": "描述这张图片"}
        ]
    }]
)
```

#### PDF 文档输入

```python
with open("document.pdf", "rb") as f:
    pdf_data = base64.b64encode(f.read()).decode()

message = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=4096,
    messages=[{
        "role": "user",
        "content": [
            {
                "type": "document",
                "source": {
                    "type": "base64",
                    "media_type": "application/pdf",
                    "data": pdf_data
                }
            },
            {"type": "text", "text": "总结这份文档的主要内容"}
        ]
    }]
)
```

### 4.6 Token 计数

在发送请求前预估 Token 使用量，帮助管理上下文窗口和成本。

```python
result = client.messages.count_tokens(
    model="claude-sonnet-4-0",
    messages=[{"role": "user", "content": "Hello, Claude"}],
    system="You are helpful.",
    tools=tools
)
print(f"Input tokens: {result.input_tokens}")
```

---

## 五、模型管理

SDK 提供模型列表查询和详情获取接口。

```python
# 列出所有可用模型
models = client.models.list()
for model in models:
    print(f"{model.id}: {model.display_name}")

# 获取模型详情
model_info = client.models.retrieve("claude-sonnet-4-0")
print(model_info.capabilities)
```

---

## 六、批处理 API

批处理 API 支持异步提交大量请求，适用于离线处理场景。

```python
# 创建批处理
batch = client.messages.batches.create(
    requests=[
        {
            "custom_id": "req-001",
            "params": {
                "model": "claude-sonnet-4-0",
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": "问题1"}]
            }
        },
        # ... 更多请求
    ]
)

# 查询批处理状态
batch = client.messages.batches.retrieve(batch.id)
print(f"Status: {batch.processing_status}")

# 获取结果
for result in client.messages.batches.results(batch.id):
    print(result)
```

### 批处理方法列表

| 方法 | 说明 |
|------|------|
| `client.messages.batches.create()` | 创建批处理任务 |
| `client.messages.batches.retrieve(id)` | 查询批处理状态 |
| `client.messages.batches.list()` | 列出所有批处理任务 |
| `client.messages.batches.delete(id)` | 删除批处理任务 |
| `client.messages.batches.cancel(id)` | 取消批处理任务 |
| `client.messages.batches.results(id)` | 获取批处理结果 |

---

## 七、错误处理与重试

SDK 内置了完善的错误处理和自动重试机制。

### 自动重试策略

SDK 默认对以下错误自动重试，采用指数退避策略。

| 状态码 | 错误类型 | 处理方式 |
|--------|---------|---------|
| 408 | Request Timeout | 自动重试 |
| 409 | Conflict | 自动重试 |
| 429 | Rate Limit | 自动重试（读取 `retry-after` 头） |
| 500+ | Server Error | 自动重试 |
| 529 | Overloaded | 需手动指数退避重试 |

### 异常类型

```python
try:
    message = client.messages.create(...)
except anthropic.RateLimitError as e:
    # 429 限流错误
    retry_after = e.headers.get("retry-after", 60)
    print(f"Rate limited, retry after {retry_after}s")
except anthropic.APIStatusError as e:
    if e.status_code == 529:
        # 服务器过载，需指数退避重试
        print("Server overloaded, backing off...")
    elif e.status_code >= 500:
        print(f"Server error: {e.status_code}")
except anthropic.APIError as e:
    # 其他 API 错误
    print(f"API error: {e.message}")
```

### 手动重试示例

```python
import time
import random

def call_with_backoff(messages, max_retries=5):
    for attempt in range(max_retries):
        try:
            return client.messages.create(
                model="claude-sonnet-4-0",
                max_tokens=4096,
                messages=messages
            )
        except anthropic.RateLimitError as e:
            raw_retry = e.headers.get("retry-after") if e.headers else None
            retry_after = float(raw_retry) if raw_retry else 0.0
            base_delay = max(retry_after, float(2 ** attempt))
            jitter = random.uniform(0, base_delay * 0.5)
            time.sleep(base_delay + jitter)
        except anthropic.APIStatusError as e:
            if e.status_code == 529:
                time.sleep(random.uniform(1, 5))
                continue
            raise
    raise RuntimeError("Max retries exceeded")
```

---

## 八、异步客户端

`AsyncAnthropic` 基于 `httpx.AsyncClient` 构建，支持异步 I/O 操作。

```python
import anthropic
import asyncio

client = anthropic.AsyncAnthropic()

async def main():
    # 单条消息
    message = await client.messages.create(
        model="claude-sonnet-4-0",
        max_tokens=1024,
        messages=[{"role": "user", "content": "Hello"}]
    )

    # 流式响应
    async with client.messages.stream(
        model="claude-sonnet-4-0",
        max_tokens=1024,
        messages=[{"role": "user", "content": "讲个故事"}]
    ) as stream:
        async for text in stream.text_stream:
            print(text, end="", flush=True)

asyncio.run(main())
```

---

## 九、高级功能

### 提示缓存 (Prompt Caching)

提示缓存通过在 `system` 消息或工具定义上添加 `cache_control` 标记，实现大上下文复用时的成本优化，可降低高达 90% 的重复调用成本。

```python
system_messages = [
    {"type": "text", "text": "你是专业分析师。"},
    {
        "type": "text",
        "text": "<100页参考资料全文>",
        "cache_control": {"type": "ephemeral"}  # 缓存标记
    }
]

# 首次调用：创建缓存
res1 = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    system=system_messages,
    messages=[{"role": "user", "content": "问题1"}]
)
print(f"缓存创建: {res1.usage.cache_creation_input_tokens}")

# 后续调用：命中缓存
res2 = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    system=system_messages,
    messages=[{"role": "user", "content": "问题2"}]
)
print(f"缓存命中: {res2.usage.cache_read_input_tokens}")
```

### 扩展思考 (Extended Thinking)

为 Claude Opus 和 Sonnet 模型启用扩展思考模式，增强复杂推理能力。

```python
message = client.messages.create(
    model="claude-opus-4-0",
    max_tokens=8192,
    thinking={
        "type": "enabled",
        "budget_tokens": 4096  # 思考 Token 预算
    },
    messages=[{"role": "user", "content": "解决这道数学竞赛题"}]
)

# 提取思考过程和内容
for block in message.content:
    if block.type == "thinking":
        print(f"思考过程: {block.thinking}")
    elif block.type == "text":
        print(f"最终答案: {block.text}")
```

### 结构化输出

通过 `output_format` 参数约束模型输出为指定 JSON Schema 格式。

```python
message = client.messages.create(
    model="claude-sonnet-4-0",
    max_tokens=1024,
    messages=[{"role": "user", "content": "提取以下文本中的关键信息"}],
    output_config={
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "age": {"type": "integer"},
                "skills": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["name", "age"]
        }
    }
)
```
