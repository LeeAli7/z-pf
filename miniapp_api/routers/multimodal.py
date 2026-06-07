import os
import shutil
import base64
import httpx
import logging

from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException

from database.session import async_session
from database.models import User, Provider
from miniapp_api.deps import get_current_user
from sqlalchemy import select
from services.ai_client import AIProvider

logger = logging.getLogger(__name__)

router = APIRouter()
UPLOAD_DIR = "uploads"

TEXT_EXTENSIONS = {
    '.py', '.js', '.ts', '.html', '.css', '.json', '.md', '.txt',
    '.yaml', '.yml', '.toml', '.sh', '.go', '.rs', '.java', '.c',
    '.cpp', '.h', '.sql', '.xml', '.php', '.rb', '.swift', '.kt',
}

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}


async def get_active_provider(user: User) -> Provider:
    async with async_session() as db:
        result = await db.execute(
            select(Provider).where(Provider.user_id == user.id, Provider.is_active == True)
        )
        provider = result.scalar_one_or_none()
        if not provider:
            raise HTTPException(400, "Нет активного провайдера")
        return provider


def get_image_media_type(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    return {
        '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
        '.png': 'image/png', '.gif': 'image/gif',
        '.webp': 'image/webp',
    }.get(ext, 'image/jpeg')


@router.post("")
async def process_multimodal(
    file: UploadFile = File(...),
    mode: str = Form(...),
    prompt: str = Form(""),
    user: User = Depends(get_current_user),
):
    provider = await get_active_provider(user)
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    file_ext = os.path.splitext(file.filename or "file")[1].lower()
    file_path = f"{UPLOAD_DIR}/{user.id}_{file.filename}"
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        if mode == "vision":
            result = await _process_vision(file_path, prompt, provider)
        elif mode == "voice":
            result = await _process_voice(file_path, provider)
        elif mode == "document":
            result = await _process_document(file_path, prompt, provider)
        else:
            result = "Неизвестный режим"

        return {"result": result}
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


async def _process_vision(file_path: str, prompt: str, provider: Provider) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        return "⚠️ Файл не является изображением. Поддерживаются: JPG, PNG, GIF, WebP."

    with open(file_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")

    media_type = get_image_media_type(file_path)
    ai = AIProvider(
        base_url=provider.base_url,
        api_key=provider.get_api_key(),
        model=provider.model,
        system_prompt=provider.system_prompt or "You are a helpful AI assistant.",
        temperature=provider.temperature,
    )

    messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
            {"type": "text", "text": prompt or "Опиши это изображение."},
        ]
    }]

    from services.multimodal import send_vision_request
    return await send_vision_request(
        provider_base_url=ai.base_url,
        provider_api_key=ai.api_key,
        model=ai.model,
        system_prompt=ai.system_prompt,
        messages=messages[0:1] if not ai.system_prompt else messages,
        temperature=ai.temperature,
    )


async def _process_voice(file_path: str, provider: Provider) -> str:
    url = f"{provider.base_url.rstrip('/')}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {provider.get_api_key()}"}

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            with open(file_path, "rb") as f:
                response = await client.post(
                    url, headers=headers,
                    files={"file": ("voice.ogg", f, "audio/ogg")},
                    data={"model": "whisper-1", "language": "ru"},
                )
        if response.status_code == 200:
            text = response.json().get("text", "").strip()
            if text:
                ai = AIProvider(
                    base_url=provider.base_url,
                    api_key=provider.get_api_key(),
                    model=provider.model,
                    system_prompt=provider.system_prompt or "You are a helpful AI assistant.",
                    temperature=provider.temperature,
                )
                reply = await ai.generate_response(f"Ответь на это: {text}")
                return f"🎤 Распознано: {text}\n\n---\n{reply}"
            return "⚠️ Пустой результат распознавания"
        return f"⚠️ Ошибка {response.status_code}: {response.text[:200]}"
    except httpx.ConnectError:
        return f"⚠️ Не удалось подключиться к Whisper API ({provider.base_url})"
    except Exception as e:
        return f"⚠️ Ошибка транскрипции: {e}"


async def _process_document(file_path: str, prompt: str, provider: Provider) -> str:
    ext = os.path.splitext(file_path)[1].lower()

    if ext in TEXT_EXTENSIONS:
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()[:12000]
            ai = AIProvider(
                base_url=provider.base_url,
                api_key=provider.get_api_key(),
                model=provider.model,
                system_prompt=provider.system_prompt or "You are a helpful AI assistant.",
                temperature=provider.temperature,
            )
            user_prompt = f"Содержимое файла:\n```\n{text}\n```\n\n{prompt or 'Проанализируй этот файл.'}"
            return await ai.generate_response(user_prompt)
        except Exception as e:
            return f"⚠️ Ошибка чтения файла: {e}"

    elif ext in IMAGE_EXTENSIONS:
        return await _process_vision(file_path, prompt, provider)

    else:
        return f"⚠️ Неподдерживаемый тип файла ({ext}). Поддерживаются: текстовые файлы и изображения."
