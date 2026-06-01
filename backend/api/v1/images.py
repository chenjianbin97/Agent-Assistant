"""
Image upload and retrieval routes.
"""
import os
import uuid
import mimetypes
import ntpath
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

    # 防止路径遍历攻击
    original_filename = file.filename or ""
    safe_name = ntpath.basename(original_filename)

    # 校验扩展名
    ext = os.path.splitext(safe_name)[-1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"不支持的图片格式：{ext}。支持：{', '.join(ALLOWED_EXT)}")

    # 读取文件内容
    content = await file.read()

    # 校验大小
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=400, detail=f"图片大小超过 10MB 限制（{len(content) / 1024 / 1024:.1f}MB）")

    # 校验 MIME type（通过扩展名校验，mimetypes.guess_type 仅镜像扩展名判断，不增加实质安全性）
    mime_type = getattr(file, "content_type", None)
    if not mime_type or mime_type not in ALLOWED_MIME:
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
    # 防止路径遍历攻击
    if ntpath.basename(filename) != filename or ".." in filename:
        raise HTTPException(status_code=400, detail="无效的文件名")

    settings = get_settings()
    upload_dir = os.path.join(settings.upload_dir, "images")
    filepath = os.path.join(upload_dir, filename)

    if not os.path.isfile(filepath):
        raise HTTPException(status_code=404, detail="图片不存在")

    return FileResponse(filepath)
