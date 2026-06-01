# 图片上传与多模态对话 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 前端新增图片上传按钮，后端将图片与用户问题一起发送给 LLM 进行多模态对话，图片持久化存储，历史消息可回看。

**Architecture:** 前端 ChatInput 新增图片选择按钮 → ChatView 先调用 `POST /api/v1/images/upload` 上传图片获得 image_id → 再调用现有 `POST /api/v1/rag/query/stream-events` 发送消息时附带 image_id → 后端从磁盘加载图片构建 AgentMessage(images=[...]) → Provider 转换为 OpenAI/Anthropic vision 格式 → LLM。图片存 `uploads/images/`，元信息随消息写入 JSONL session。

**Tech Stack:** Vue 3 + TypeScript + Element Plus (frontend), Python/FastAPI + Pydantic v2 (backend), Anthropic SDK + OpenAI SDK (LLM providers)

---

### Task 1: 后端 — 新增 ImageContent 和扩展 AgentMessage

**Files:**
- Modify: `backend/schemas/llm.py:56-181`

- [ ] **Step 1: 新增 ImageContent dataclass**

在 `AgentMessage` 之前添加 `ImageContent`:

```python
@dataclass
class ImageContent:
    """图片内容，用于多模态消息。"""
    base64: str          # 纯 base64 数据（不含 data: URL 前缀）
    media_type: str      # "image/jpeg" | "image/png" | "image/gif" | "image/webp"
```

- [ ] **Step 2: AgentMessage 新增 images 字段**

在 `AgentMessage` 的字段中添加 `images`（在 `extra` 之前）:

```python
@dataclass
class AgentMessage:
    """Provider-agnostic message for LLM interactions.

    Business code constructs these directly without knowing about OpenAI/Anthropic.
    """

    role: MessageRole
    content: str = ""
    tool_calls: List[ToolCall] = field(default_factory=list)
    reasoning: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_name: Optional[str] = None
    is_error: bool = False
    images: Optional[List[ImageContent]] = None  # 新增：多模态图片
    # 元数据（不参与 LLM API 调用）
    model: Optional[str] = None
    usage: Optional[Dict[str, Any]] = None
    extra: Dict[str, Any] = field(default_factory=dict)
```

- [ ] **Step 3: user() factory 方法支持 images 参数**

```python
@classmethod
def user(cls, content: str, images: Optional[List[ImageContent]] = None) -> "AgentMessage":
    return cls(role=MessageRole.USER, content=content, images=images)
```

- [ ] **Step 4: to_dict() 序列化 images 字段**

修改 `to_dict()` 方法，将 `ImageContent` 对象转为可 JSON 序列化的 dict:

```python
def to_dict(self) -> Dict[str, Any]:
    """Serialize to plain dict for JSONL persistence."""
    d = asdict(self)
    # Enum 序列化为字符串
    d["role"] = self.role.value
    # ImageContent objects -> plain dicts
    if self.images:
        d["images"] = [{"base64": img.base64, "media_type": img.media_type} for img in self.images]
    return d
```

- [ ] **Step 5: from_dict() 反序列化 images 字段**

修改 `from_dict()` 方法，恢复 `ImageContent` 对象:

```python
@classmethod
def from_dict(cls, data: Dict[str, Any]) -> "AgentMessage":
    """Deserialize from plain dict (JSONL loading).

    Handles both new AgentMessage format and legacy OpenAI dict format.
    """
    role = MessageRole(data.get("role", "user"))
    tool_calls = data.get("tool_calls", [])
    tc_list = []
    for tc in tool_calls:
        if isinstance(tc, dict):
            if "function" in tc:
                # Legacy OpenAI format
                tc_list.append(ToolCall.from_openai_dict(tc))
            else:
                # New AgentMessage format
                tc_list.append(ToolCall(**tc))
        else:
            tc_list.append(tc)
    images = None
    raw_images = data.get("images")
    if raw_images:
        images = [ImageContent(**img) for img in raw_images]
    return cls(
        role=role,
        content=data.get("content", "") or "",
        tool_calls=tc_list,
        reasoning=data.get("reasoning"),
        tool_call_id=data.get("tool_call_id"),
        tool_name=data.get("tool_name"),
        is_error=data.get("is_error", False),
        images=images,
        model=data.get("model"),
        usage=data.get("usage"),
        extra=data.get("extra", {}),
    )
```

- [ ] **Step 6: 重启后端，验证无导入错误**

Run: `curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:8001/docs`
Expected: HTTP 200

---

### Task 2: 后端 — QueryRequest 新增 image_id

**Files:**
- Modify: `backend/schemas/rag.py:25-36`

- [ ] **Step 1: 添加 image_id 字段**

```python
class QueryRequest(BaseModel):
    """Query request schema."""
    question: str = Field(..., min_length=1, max_length=2000)
    kb_ids: Optional[List[str]] = None
    doc_ids: Optional[List[str]] = None
    conversation_id: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    stream: bool = False
    model_id: Optional[str] = None
    image_id: Optional[str] = None  # 新增
```

- [ ] **Step 2: 重启后端，验证 QueryRequest 解析正常**

Run: `curl -X POST http://localhost:8001/api/v1/rag/query/stream-events -H "Authorization: Bearer guest-token" -H "Content-Type: application/json" -d '{"question":"test","image_id":"test-123"}' 2>&1 | head -5`
Expected: 正常返回 SSE 流（即便 image_id 找不到文件，会降级处理）

---

### Task 3: 后端 — 新增图片上传和获取接口

**Files:**
- Create: `backend/api/v1/images.py`
- Modify: `backend/api/v1/__init__.py:1-21`

- [ ] **Step 1: 创建 images.py 路由文件**

```python
"""
Image upload and retrieval routes.
"""
import os
import uuid
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from core.config import get_settings
from core.logging import log

router = APIRouter()

ALLOWED_MIME = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_SIZE = 10 * 1024 * 1024  # 10MB


@router.post("/upload")
async def upload_image(file: UploadFile = File(...)):
    """上传单张图片，返回 image_id 和访问 URL。

    Content-Type: multipart/form-data
    Body: file (binary)

    校验：格式（jpg/png/gif/webp）+ 大小（≤10MB）
    """
    settings = get_settings()

    # 校验扩展名
    ext = os.path.splitext(file.filename or "")[-1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"不支持的图片格式：{ext}。支持：{', '.join(ALLOWED_EXT)}")

    # 读取文件内容
    content = await file.read()

    # 校验大小
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=400, detail=f"图片大小超过 10MB 限制（{len(content) / 1024 / 1024:.1f}MB）")

    # 校验 MIME type
    import mimetypes
    mime_type, _ = mimetypes.guess_type(file.filename or "")
    if mime_type not in ALLOWED_MIME:
        mime_type = getattr(file, "content_type", None)
    if mime_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail=f"不支持的 MIME 类型：{mime_type}")

    # 保存文件
    image_id = uuid.uuid4().hex[:12]
    ext = ALLOWED_MIME[mime_type]
    filename = f"{image_id}.{ext}"

    upload_dir = os.path.join(settings.upload_dir, "images")
    os.makedirs(upload_dir, exist_ok=True)
    filepath = os.path.join(upload_dir, filename)

    with open(filepath, "wb") as f:
        f.write(content)

    log.info(f"[Images] 上传成功: {filename}, size={len(content)}, type={mime_type}")

    return {
        "success": True,
        "data": {
            "image_id": image_id,
            "url": f"/api/v1/images/{filename}",
            "media_type": mime_type,
        },
    }


@router.get("/{filename}")
async def get_image(filename: str):
    """获取图片文件，用于前端渲染历史消息中的图片。"""
    settings = get_settings()
    upload_dir = os.path.join(settings.upload_dir, "images")
    filepath = os.path.join(upload_dir, filename)

    if not os.path.isfile(filepath):
        raise HTTPException(status_code=404, detail="图片不存在")

    return FileResponse(filepath)
```

- [ ] **Step 2: 注册 images 路由**

在 `backend/api/v1/__init__.py` 中注册:

```python
"""API v1 routes."""
from fastapi import APIRouter
from .auth import router as auth_router
from .knowledge_base import router as kb_router
from .document import router as doc_router
from .conversation import router as conv_router
from .rag import router as rag_router
from .images import router as images_router  # 新增
from .admin import router as admin_router
from .web_page import router as web_page_router

router = APIRouter(prefix="/api/v1")

router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
router.include_router(kb_router, prefix="/knowledge-bases", tags=["Knowledge Base"])
router.include_router(doc_router, prefix="/documents", tags=["Document"])
router.include_router(conv_router, prefix="/conversations", tags=["Conversation"])
router.include_router(rag_router, prefix="/rag", tags=["RAG"])
router.include_router(images_router, prefix="/images", tags=["Images"])  # 新增
router.include_router(admin_router, prefix="/admin", tags=["Admin"])
router.include_router(web_page_router, prefix="/web_pages", tags=["Web Page"])
```

- [ ] **Step 3: 重启后端，测试上传接口**

Run: `curl -X POST http://localhost:8001/api/v1/images/upload -F "file=@/path/to/some_image.jpg" -H "Authorization: Bearer guest-token"`
Expected: `{"success":true,"data":{"image_id":"abc123...","url":"/api/v1/images/abc123....jpg","media_type":"image/jpeg"}}`

---

### Task 4: 后端 — rag.py 加载图片并注入 AgentMessage

**Files:**
- Modify: `backend/api/v1/rag.py:1-53`

- [ ] **Step 1: 在 generate() 中加载图片**

修改 `generate()` 内联函数，在构造 AgentMessage 前加载图片：

```python
@router.post("/query/stream-events")
async def stream_events(
    request: QueryRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Stream agent process events (plan, tool_call, tool_result, content, done, error)."""
    import json

    trace_id = str(uuid4())

    # 加载图片（如有）
    images = None
    if request.image_id:
        images = _load_images(request.image_id)
        if images:
            log.info(f"Stream-events: trace_id={trace_id} image_count={len(images)}")
        else:
            log.warning(f"Stream-events: image_id={request.image_id} not found, continuing as text-only")

    log.info(f"Stream-events API: trace_id={trace_id} question={request.question[:50]}...")

    async def generate():
        ctx = new_trace(trace_id=trace_id, user_id=current_user.id)
        token = trace_ctx.set(ctx)
        try:
            async for event in orchestrator.chat_stream(
                db, request, current_user.id, trace_id=trace_id, images=images  # 传入 images
            ):
                yield f"data: {event.model_dump_json()}\n\n"
        except Exception as e:
            log.error(f"Stream-events error: {trace_id} {e}")
            import traceback
            log.error(traceback.format_exc())
            from schemas.rag import ErrorEvent
            err = ErrorEvent(message=str(e))
            yield f"data: {err.model_dump_json()}\n\n"
        finally:
            trace_ctx.reset(token)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
    )
```

- [ ] **Step 2: 添加 _load_images() 辅助函数**

在 `router` 定义之后、路由之前添加:

```python
import os
import base64
from schemas.llm import ImageContent
from core.config import get_settings

ALLOWED_MIME_EXT = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}

def _load_images(image_id: str) -> Optional[List[ImageContent]]:
    """根据 image_id 从磁盘加载图片为 ImageContent 列表。

    目前每次只加载单张。返回 None 表示图片未找到。
    """
    settings = get_settings()
    upload_dir = os.path.join(settings.upload_dir, "images")

    # 遍历可能的扩展名查找文件
    for ext, media_type in ALLOWED_MIME_EXT.items():
        filepath = os.path.join(upload_dir, f"{image_id}.{ext}")
        if os.path.isfile(filepath):
            with open(filepath, "rb") as f:
                data = base64.b64encode(f.read()).decode("utf-8")
            return [ImageContent(base64=data, media_type=media_type)]

    return None
```

- [ ] **Step 3: 重启后端**

---

### Task 5: 后端 — Orchestrator 传 images 到 AgentSession

**Files:**
- Modify: `backend/services/agent/orchestrator.py:93-140`

- [ ] **Step 1: chat_stream() 接受 images 参数并注入 session**

```python
async def chat_stream(
    self,
    db: AsyncSession,
    request: QueryRequest,
    user_id: str,
    trace_id: str = None,
    images: Optional[List[ImageContent]] = None,  # 新增
):
    """处理单轮对话，yield 过程事件"""
    import time as _time

    start_time = _time.time()
    original_question = request.question

    try:
        session = AgentSession(request.conversation_id)

        if request.conversation_id:
            compressed = await session.maybe_compress(self.llm)
            if compressed:
                log.info(f"[Orchestrator] Session 已压缩，当前消息数: {session.message_count}")

        # 保存用户消息到 session（带 images + image_id 用于历史回显 URL）
        if request.conversation_id:
            session.add_user(original_question, images=images, image_id=request.image_id)

        mcp_manager = await self._ensure_mcp_manager()
        tools = mcp_manager.get_all_tools()

        async for event in self.executor.run_stream(session, tools):
            yield event

        duration = int((_time.time() - start_time) * 1000)
        last_msg = session.last_assistant_message
        yield DoneEvent(
            model_used=last_msg.model or self.llm.primary_model if last_msg else self.llm.primary_model,
            token_usage=last_msg.usage or {} if last_msg else {},
            duration_ms=duration,
            trace_id=trace_id,
        )

    except Exception as e:
        log.exception("[Orchestrator] chat_stream 出错")
        yield ErrorEvent(message=str(e))
        raise
```

- [ ] **Step 2: 在 orchestrator.py 顶部添加 ImageContent import**

```python
from schemas.llm import AgentMessage, ImageContent, MessageRole  # 加上 ImageContent
```

- [ ] **Step 3: AgentSession.add_user() 接受 images 参数和 image_id**

修改 `backend/services/agent/session.py:104-105`:

```python
def add_user(self, content: str, images: Optional[List] = None, image_id: Optional[str] = None):
    msg = AgentMessage.user(content, images=images)
    # 在 extra 中保存图片 URL 供前端渲染
    if images:
        ALLOWED_MIME_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
        msg.extra["images"] = [
            {
                "url": f"/api/v1/images/{image_id}.{ALLOWED_MIME_EXT.get(img.media_type, 'jpg')}" if image_id else None,
                "media_type": img.media_type,
            }
            for img in images
        ]
    self.append(msg)
```

- [ ] **Step 4: get_messages_for_frontend() 返回图片信息**

修改 `session.py:178-195` 中的 `get_messages_for_frontend()`:

```python
def get_messages_for_frontend(self) -> List[Dict[str, Any]]:
    """返回给前端展示的消息列表（过滤 tool 和 tool_calls）"""
    result = []
    for msg in self.messages:
        if msg.role == MessageRole.TOOL:
            continue
        if msg.role == MessageRole.ASSISTANT and msg.tool_calls:
            continue
        if msg.role == MessageRole.SYSTEM:
            continue
        item = {
            "id": f"{self.conversation_id}_{len(result)}",
            "role": msg.role.value,
            "content": msg.content or "",
            "created_at": msg.extra.get("timestamp", datetime.utcnow().isoformat()),
            "references": msg.extra.get("references"),
        }
        # 新增：包含图片信息供前端渲染
        if msg.images:
            item["images"] = [
                {"media_type": img.media_type} for img in msg.images
            ]
        elif msg.extra.get("images"):
            item["images"] = msg.extra["images"]
        result.append(item)
    return result
```

- [ ] **Step 5: 重启后端，验证流程**

---

### Task 6: 后端 — Anthropic Provider vision 格式

**Files:**
- Modify: `backend/services/llm/providers/anthropic.py:152-177`

- [ ] **Step 1: 修改 _single_message_to_anthropic() 支持图片**

修改 `_single_message_to_anthropic()` 中 `MessageRole.USER` 的处理逻辑：

```python
@staticmethod
def _single_message_to_anthropic(msg: AgentMessage) -> Optional[Dict[str, Any]]:
    if msg.role == MessageRole.SYSTEM:
        return None
    if msg.role == MessageRole.TOOL:
        result: Dict[str, Any] = {
            "type": "tool_result",
            "tool_use_id": msg.tool_call_id or "",
            "content": msg.content or "",
        }
        if msg.is_error:
            result["is_error"] = True
        return {"role": "user", "content": [result]}
    if msg.role == MessageRole.ASSISTANT:
        content_blocks: List[Dict[str, Any]] = []
        if msg.content:
            content_blocks.append({"type": "text", "text": msg.content})
        for tc in msg.tool_calls:
            content_blocks.append({
                "type": "tool_use",
                "id": tc.id,
                "name": tc.name,
                "input": tc.arguments,
            })
        return {"role": "assistant", "content": content_blocks}
    # USER role — support images (vision)
    if msg.role == MessageRole.USER and msg.images:
        content_blocks = []
        for img in msg.images:
            content_blocks.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": img.media_type,
                    "data": img.base64,
                },
            })
        if msg.content:
            content_blocks.append({"type": "text", "text": msg.content})
        return {"role": "user", "content": content_blocks}
    return {"role": "user", "content": msg.content or ""}
```

---

### Task 7: 后端 — OpenAI Compat Provider vision 格式

**Files:**
- Modify: `backend/services/llm/providers/openai_compat.py:120-134`

- [ ] **Step 1: 修改 _agent_messages_to_openai() 支持图片**

```python
@staticmethod
def _agent_messages_to_openai(messages: List[AgentMessage]) -> List[Dict[str, Any]]:
    from schemas.llm import MessageRole
    result: List[Dict[str, Any]] = []
    for msg in messages:
        d: Dict[str, Any] = {"role": msg.role.value}

        # USER message with images -> vision content array
        if msg.role.value == "user" and msg.images:
            content_blocks: List[Dict[str, Any]] = []
            for img in msg.images:
                content_blocks.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{img.media_type};base64,{img.base64}",
                    },
                })
            if msg.content:
                content_blocks.append({"type": "text", "text": msg.content})
            d["content"] = content_blocks
        else:
            d["content"] = msg.content or ""

        if msg.role.value == "assistant":
            if msg.tool_calls:
                d["tool_calls"] = [tc.to_openai_dict() for tc in msg.tool_calls]
            if msg.reasoning:
                d["reasoning_content"] = msg.reasoning
        elif msg.role.value == "tool":
            d["tool_call_id"] = msg.tool_call_id or ""
        result.append(d)
    return result
```

---

### Task 8: 前端 — ChatInput 新增图片选择按钮

**Files:**
- Modify: `frontend/src/components/ChatInput.vue`

- [ ] **Step 1: 模板添加图片按钮和预览**

在 `<button class="attach-btn">` 之前插入图片按钮:

```vue
<input
  ref="imageInput"
  type="file"
  accept=".jpg,.jpeg,.png,.gif,.webp"
  style="display: none"
  @change="handleImageSelect"
/>
<button v-if="!props.selectedImage" class="attach-btn" :disabled="loading" @click="imageInput?.click()">
  <el-icon size="18"><Picture /></el-icon>
</button>
```

在 `.file-list` 之后（如果有图片）显示图片预览:

```vue
<!-- Image preview -->
<div v-if="props.selectedImage" class="image-preview">
  <img :src="imagePreviewUrl" alt="预览" />
  <button class="remove-image" @click="removeImage">
    <el-icon size="12"><Close /></el-icon>
  </button>
</div>
```

- [ ] **Step 2: script 添加图片相关逻辑**

修改 Props、emit、逻辑:

```typescript
import { Picture } from '@element-plus/icons-vue'  // 新增导入

interface Props {
  modelValue: string
  loading?: boolean
  placeholder?: string
  attachedFiles?: File[]
  selectedImage?: File | null  // 新增
}

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'update:attachedFiles': [files: File[]]
  'update:selectedImage': [file: File | null]  // 新增
  send: []
}>()

const imageInput = ref<HTMLInputElement>()  // 新增
const imagePreviewUrl = ref<string>('')  // 新增

function handleImageSelect(e: Event) {
  const files = (e.target as HTMLInputElement).files
  if (files && files.length > 0) {
    const file = files[0]
    // Check size (10MB)
    if (file.size > 10 * 1024 * 1024) {
      ElMessage.error('图片大小不能超过 10MB')
      return
    }
    emit('update:selectedImage', file)
    // Generate preview URL
    const reader = new FileReader()
    reader.onload = (ev) => {
      imagePreviewUrl.value = ev.target?.result as string
    }
    reader.readAsDataURL(file)
  }
  if (imageInput.value) {
    imageInput.value.value = ''
  }
}

function removeImage() {
  emit('update:selectedImage', null)
  imagePreviewUrl.value = ''
}
```

- [ ] **Step 3: 模板添加 image-preview 样式**

```scss
.image-preview {
  position: relative;
  display: inline-block;
  margin-bottom: 8px;

  img {
    max-height: 120px;
    max-width: 200px;
    border-radius: 8px;
    border: 1px solid var(--color-border);
    object-fit: cover;
  }

  .remove-image {
    position: absolute;
    top: -6px;
    right: -6px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    border: none;
    background: var(--color-danger);
    color: #fff;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0;
  }
}
```

---

### Task 9: 前端 — ChatView.sendMessage() 集成图片上传

**Files:**
- Modify: `frontend/src/views/chat/ChatView.vue`

- [ ] **Step 1: 模板传递 selectedImage prop**

```vue
<ChatInput
  v-model="inputMessage"
  v-model:attachedFiles="attachedFiles"
  v-model:selectedImage="selectedImage"
  :loading="isSending || chatStore.loading"
  placeholder="输入消息..."
  @send="sendMessage"
/>
```

- [ ] **Step 2: sendMessage() 先上传图片再发消息**

```typescript
const selectedImage = ref<File | null>(null)  // 新增

const sendMessage = async () => {
  const content = inputMessage.value.trim()
  const files = attachedFiles.value
  const image = selectedImage.value
  if ((!content && files.length === 0 && !image) || isSending.value) return

  // 清空 UI
  inputMessage.value = ''
  attachedFiles.value = []
  selectedImage.value = null
  isSending.value = true

  let imageId: string | undefined
  let imageUrl: string | undefined

  // 上传图片
  if (image) {
    try {
      const result = await chatStore.uploadImage(image)
      imageId = result.image_id
      imageUrl = result.url
    } catch (e: any) {
      console.error('Image upload failed:', e)
      ElMessage.error(`图片上传失败：${e.message || '请检查后端服务状态'}`)
      isSending.value = false
      return
    }
  }

  // 上传文档附件（原有逻辑）
  let docIds: string[] = []
  if (files.length > 0) {
    try {
      for (const file of files) {
        const result = await chatStore.uploadAttachment(
          file,
          chatStore.currentConversation?.id
        )
        if (result?.doc_id) {
          docIds.push(result.doc_id)
        }
      }
    } catch (e: any) {
      console.error('Upload failed:', e)
      ElMessage.error(`文件上传失败：${e.message || '请检查后端服务状态'}`)
      isSending.value = false
      return
    }
  }

  await chatStore.sendMessage(content, docIds, imageId, imageUrl)
  isSending.value = false
}
```

---

### Task 10: 前端 — chatStore 新增 uploadImage() 和 sendMessage 加 image_id

**Files:**
- Modify: `frontend/src/stores/chat.ts`

- [ ] **Step 1: sendMessage() 接受 image_id 和 imageUrl 参数**

修改 `sendMessage` 函数签名和 body:

```typescript
const sendMessage = async (content: string, docIds?: string[], imageId?: string, imageUrl?: string) => {
  // ... 前面创建 conversation 的逻辑不变 ...

  // Add user message locally
  const userMessage: Message = {
    id: Date.now().toString(),
    role: 'user',
    content: content || (imageId ? '[图片]' : '[文件]'),
    images: imageUrl ? [{ url: imageUrl }] : undefined,  // 新增：即时预览用
    created_at: new Date().toISOString(),
  }
  messages.value.push(userMessage)

  // ... assistant placeholder 不变 ...

  // 请求 body 加 image_id
  try {
    const token = getAuthToken()
    const response = await fetch(`${API_URL}/rag/query/stream-events`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        question: content || '请描述这张图片',
        doc_ids: docIds,
        image_id: imageId || undefined,  // 新增
        conversation_id: currentConversation.value?.id,
      }),
    })

    // ... SSE 解析逻辑不变 ...
```

- [ ] **Step 2: 新增 uploadImage() action**

```typescript
const uploadImage = async (file: File) => {
  const formData = new FormData()
  formData.append('file', file)

  const token = getAuthToken()
  const response = await axios.post(
    `${API_URL}/images/upload`,
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    }
  )

  if (!response.data.success) {
    throw new Error(response.data.detail || '上传失败')
  }

  return response.data.data  // { image_id, url, media_type }
}
```

- [ ] **Step 3: export uploadImage**

在 `return` 对象中添加:

```typescript
return {
  conversations,
  currentConversation,
  messages,
  loading,
  fetchConversations,
  createConversation,
  selectConversation,
  sendMessage,
  deleteConversation,
  generateTitle,
  uploadAttachment,
  uploadImage,         // 新增
  pollDocumentStatus,
}
```

---

### Task 11: 前端 — ChatMessage 渲染图片

**Files:**
- Modify: `frontend/src/components/ChatMessage.vue`

- [ ] **Step 1: Message 接口加 images 字段**

```typescript
interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  references?: Reference[]
  created_at: string
  thinking?: ThinkingProcess
  isStreaming?: boolean
  images?: Array<{ media_type: string; url?: string }>  // 新增
}
```

- [ ] **Step 2: 模板渲染图片**

在 user bubble 的 `.content-text` 之后加:

```vue
<div v-if="message.images?.length" class="image-attachment">
  <img
    v-for="(img, idx) in message.images"
    :key="idx"
    :src="img.url || ''"
    alt="用户上传的图片"
    class="message-image"
    @click="previewImage(img.url || '')"
  />
</div>
```

- [ ] **Step 3: 样式**

```scss
.image-attachment {
  margin-top: 8px;

  .message-image {
    max-width: 240px;
    max-height: 200px;
    border-radius: 8px;
    cursor: pointer;
    object-fit: cover;
    border: 1px solid var(--color-border);

    &:hover {
      opacity: 0.9;
    }
  }
}
```

- [ ] **Step 4: 图片预览点击（可选，简单用 window.open）**

在 script 中添加:

```typescript
function previewImage(url: string) {
  window.open(url, '_blank')
}
```

---

### Task 12: 集成验证

- [ ] **Step 1: 确认所有服务运行**

```bash
docker ps | grep assistant   # postgres, redis, tika, adminer
curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:8001/docs  # 后端
curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:3000       # 前端
```

- [ ] **Step 2: 上传一张图片**

```bash
# 随便找一张 jpg 测试
curl -X POST http://localhost:8001/api/v1/images/upload \
  -H "Authorization: Bearer guest-token" \
  -F "file=@test_image.jpg"
```

Expected: 返回 `{"success":true,"data":{"image_id":"...","url":"...","media_type":"image/jpeg"}}`

- [ ] **Step 3: 发送带图片的消息**

```bash
curl -X POST http://localhost:8001/api/v1/rag/query/stream-events \
  -H "Authorization: Bearer guest-token" \
  -H "Content-Type: application/json" \
  -d '{"question":"描述这张图片","image_id":"<上一步的image_id>","stream":true}'
```

Expected: SSE 流返回，模型能描述图片内容。

- [ ] **Step 4: 前端浏览器测试**

打开 http://localhost:3000 → 点击图片按钮 → 选择图片 → 发送 → 验证：
- 图片出现在用户消息气泡中
- 助手回复能描述图片内容
- 刷新页面后历史消息中图片仍可见
