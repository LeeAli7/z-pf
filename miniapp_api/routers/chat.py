from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from sqlalchemy import select, desc

from database.session import async_session
from database.models import Message, Provider, User
from miniapp_api.deps import get_current_user
from services.ai_client import send_message
from utils.rate_limiter import get_rate_limiter

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    provider_id: Optional[int] = None
    history: list[dict] = []


def _format_history(h: list[dict]) -> list[dict]:
    return [{"role": m["role"], "content": m["content"]} for m in h if m.get("role") in ("user", "assistant")]


@router.post("")
async def chat(request: ChatRequest, user: User = Depends(get_current_user)):
    if not await get_rate_limiter().check(str(user.id)):
        retry = await get_rate_limiter().retry_after(str(user.id))
        raise HTTPException(429, f"Rate limit exceeded. Retry after {retry}s")

    async with async_session() as db:
        if request.provider_id:
            provider = await db.get(Provider, int(request.provider_id))
        else:
            result = await db.execute(
                select(Provider).where(Provider.user_id == user.id, Provider.is_active == True)
            )
            provider = result.scalar_one_or_none()

        if not provider:
            raise HTTPException(400, "Провайдер не найден. Добавьте провайдера в настройках.")

        user_msg = Message(
            user_id=user.id,
            provider_id=provider.id,
            role="user",
            content=request.message,
            chat_type="dm",
        )
        db.add(user_msg)
        await db.commit()
        await db.refresh(user_msg)

    history = _format_history(request.history)
    response = await send_message(provider, history, request.message)

    async with async_session() as db:
        assistant_msg = Message(
            user_id=user.id,
            provider_id=provider.id,
            role="assistant",
            content=response,
            chat_type="dm",
        )
        db.add(assistant_msg)
        await db.commit()

    return {"response": response, "provider_name": provider.name, "provider_id": provider.id}


@router.get("/history")
async def get_history(user: User = Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(
            select(Message)
            .where(Message.user_id == user.id, Message.chat_type == "dm")
            .order_by(desc(Message.created_at))
            .limit(50)
        )
        messages = result.scalars().all()

        return {
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "provider": m.provider.name if m.provider else None,
                    "provider_id": m.provider_id,
                    "timestamp": m.created_at.isoformat(),
                }
                for m in reversed(messages)
            ]
        }


@router.post("/clear")
async def clear_history(user: User = Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(
            select(Message).where(Message.user_id == user.id, Message.chat_type == "dm")
        )
        messages = result.scalars().all()
        for m in messages:
            await db.delete(m)
        await db.commit()
    return {"status": "cleared"}
