# 图片上传与多模态对话 — 设计文档

**日期**: 2026-05-31
**状态**: 待实现

## 概述

前端增加图片上传按钮，用户发送消息时可附带一张图片。后端将图片和问题一起发送给 LLM 进行多模态对话。图片持久化到服务器，对话历史中可回看。

## 需求摘要

| 维度 | 决策 |
|------|------|
| 用途 | 多模态对话 — 上传图片，模型基于图片内容回答 |
| 模型 | 复用现有模型链（MiniMax-M2.7 → DeepSeek V4 → Qwen3-32B） |
| 存储 | 持久化到 `uploads/images/`，历史消息可回看 |
| 格式 | jpg / png / gif / webp |
| 大小 | 单张 ≤ 10MB |
| 数量 | 每次 1 张 |

## 架构

```
用户选择图片 → ChatInput（新增图片按钮）
     │
     ▼
ChatView.sendMessage()
     │
     ├─ 1. POST /api/v1/images/upload (multipart) → image_id + url
     │
     └─ 2. POST /api/v1/rag/query  { question, image_id, ... }
          后端加载图片 → AgentMessage(images=[...]) → Provider vision → LLM
          SSE 流返回（无额外改动）
```

## 改动清单

### 前端

| 文件 | 改动 |
|------|------|
| `ChatInput.vue` | 新增图片选择按钮（Picture 图标），`selectedImage` 状态，允许的 accept 类型 |
| `ChatView.vue` | `sendMessage()`：先 uploadImage() 再 sendMessage()，附带 image_id |
| `ChatMessage.vue` | 消息包含 image_id 时渲染 `<img>` 标签 |
| `stores/chat.ts` | 新增 `uploadImage(file)` action，`sendMessage` 加 `image_id` 参数 |

### 后端

| 文件 | 改动 |
|------|------|
| `schemas/llm.py` | 新增 `ImageContent` dataclass（base64 + media_type），`AgentMessage` 加 `images: Optional[List[ImageContent]]` |
| `schemas/rag.py` | `QueryRequest` 加 `image_id: Optional[str]` |
| `api/v1/images.py` | **新文件** — 上传和获取图片的路由 |
| `api/v1/__init__.py` | 注册 images router |
| `api/v1/rag.py` | `generate()`：加载图片 → 构造带 images 的 AgentMessage |
| `services/llm/providers/anthropic.py` | `_agent_messages_to_anthropic()`：user 消息含 images 时输出 vision content 数组 |
| `services/llm/providers/openai_compat.py` | `_agent_messages_to_openai()`：同上，输出 OpenAI vision 格式 |
| `core/config.py` | 新增 `IMAGE_MAX_SIZE_MB: int = 10`，`IMAGE_ALLOWED_TYPES: list` |

### 不新增 DB 表

图片元信息（image_id、url、media_type）随消息写入 JSONL session 文件，不引入新 ORM 模型或数据库迁移。文件直接存储到 `uploads/images/{uuid}.{ext}`。

## 数据模型

### ImageContent (schemas/llm.py)

```python
@dataclass
class ImageContent:
    base64: str      # 纯 base64 字符串
    media_type: str  # "image/jpeg" | "image/png" | "image/gif" | "image/webp"
```

### AgentMessage 扩展

```python
@dataclass
class AgentMessage:
    # ... 现有字段不变 ...
    images: Optional[List[ImageContent]] = None  # 新增
```

### QueryRequest 扩展

```python
class QueryRequest(BaseModel):
    # ... 现有字段不变 ...
    image_id: Optional[str] = None  # 新增
```

## API 设计

### POST /api/v1/images/upload

```
Content-Type: multipart/form-data
Body: file (binary)

Response 200:
{
  "success": true,
  "data": {
    "image_id": "a1b2c3d4",
    "url": "/api/v1/images/a1b2c3d4.jpg",
    "media_type": "image/jpeg"
  }
}

Response 400 (格式不支持 / 超过大小):
{ "success": false, "message": "..." }
```

校验逻辑：
- 扩展名 + MIME type 双重校验，仅允许 jpg/png/gif/webp
- 文件大小 ≤ 10MB

### GET /api/v1/images/{filename}

直接返回图片文件（`FileResponse`），用于历史消息渲染和前端预览。

## Provider Vision 格式

两张方式，在 `_agent_messages_to_*` 方法中按条件转换：

### Anthropic (MiniMax / DeepSeek)

```python
# user 消息带图片时
content = [
    {"type": "text", "text": "用户的问题"},
    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "<base64>"}},
]
```

### OpenAI (SiliconFlow / Qwen)

```python
# user 消息带图片时
content = [
    {"type": "text", "text": "用户的问题"},
    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,<base64>"}},
]
```

### 规则

- **仅 role=USER** 的消息带图片（API 限制）
- images 为 None 或 [] 时走现有纯文本逻辑
- System / Assistant / Tool 消息的 content 始终为字符串

## 数据流

### 发送（带图片）

```
1. 用户点击图片按钮，选择图片文件
2. ChatInput emit → ChatView 拿到 File 对象
3. ChatView.sendMessage():
   a. POST /api/v1/images/upload  →  { image_id, url, media_type }
   b. POST /api/v1/rag/query  { question, image_id, conversation_id, ... }
4. 后端 rag.py:generate():
   a. 从 uploads/images/{image_id}.{ext} 读取文件 → base64
   b. 构造 AgentMessage.user(content, images=[ImageContent(...)])
   c. 走现有 Orchestrator → Executor → LLMService → Provider 链路
   d. SSE 流返回给前端
5. 会话消息写入 JSONL 时附带 image_id（历史回显用）
```

### 历史加载（含图片）

```
1. 从 JSONL 加载消息，检测 image_id 字段
2. ChatMessage 组件检测 image_id → <img src="{url}">
3. 浏览器请求 GET /api/v1/images/{filename}
```

### 无图片消息

`image_id` 为 null → 不走加载逻辑 → `AgentMessage.images` 为 None → Provider 输出纯文本 content，与现在行为完全一致。

## 错误处理

| 场景 | 处理 |
|------|------|
| 图片格式不支持 | 前端 accept 限制 + 后端校验，返回 400 |
| 图片超过 10MB | 前端限制 + 后端校验，返回 400 |
| image_id 对应的文件不存在 | 降级为纯文本消息，记录 WARNING 日志 |
| LLM 不支持图片（某 Provider 报错） | 现有链式 fallback 处理，错误由 Provider layer 捕获 |
| 上传时磁盘满 | 返回 500，前端提示"上传失败" |

## 不需要改动的部分

- Agent 循环（ReAct / execute_with_strategy）
- SSE 事件类型（AgentStreamEvent）
- 工具调用（MCPManager / game_server）
- 会话管理（AgentSession / JSONL 读写）
- 知识库检索（RetrievalService）
- arq Worker

## 待确认

- 无
