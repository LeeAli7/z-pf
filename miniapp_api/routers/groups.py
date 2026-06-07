from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, desc, func

from database.session import async_session
from database.models import Message, Provider, User
from miniapp_api.deps import get_current_user
from services.ai_client import send_message

router = APIRouter()


class GroupMessageSend(BaseModel):
    text: str
    chat_id: int


class GroupMessageResponse(BaseModel):
    text: str
    chat_id: int


@router.get("/list")
async def get_user_groups(user: User = Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(
            select(Message.chat_id)
            .where(Message.user_id == user.id, Message.chat_type == "group")
            .group_by(Message.chat_id)
            .order_by(func.max(Message.created_at).desc())
        )
        group_ids = [row[0] for row in result.all() if row[0] is not None]
        return {"groups": group_ids}


@router.get("/messages")
async def get_group_messages(chat_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(
            select(Message)
            .where(Message.chat_type == "group", Message.chat_id == chat_id)
            .order_by(desc(Message.created_at))
            .limit(100)
        )
        messages = result.scalars().all()

        return {
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "user_id": m.user_id,
                    "provider_id": m.provider_id,
                    "timestamp": m.created_at.isoformat(),
                }
                for m in reversed(messages)
            ]
        }


@router.post("/messages")
async def send_group_message(data: GroupMessageSend, user: User = Depends(get_current_user)):
    async with async_session() as db:
        provider = await db.execute(
            select(Provider).where(Provider.user_id == user.id, Provider.is_active == True)
        )
        provider = provider.scalar_one_or_none()
    if not provider:
        raise HTTPException(400, "Нет активного провайдера. Добавьте провайдера в настройках.")

    user_msg = Message(
        user_id=user.id,
        role="user",
        content=data.text,
        chat_type="group",
        chat_id=data.chat_id,
        provider_id=provider.id,
    )

    async with async_session() as db:
        db.add(user_msg)
        await db.commit()

    response = await send_message(provider, [], data.text)

    bot_msg = Message(
        user_id=user.id,
        role="assistant",
        content=response,
        chat_type="group",
        chat_id=data.chat_id,
        provider_id=provider.id,
    )
    async with async_session() as db:
        db.add(bot_msg)
        await db.commit()

    return {
        "status": "sent",
        "id": bot_msg.id,
        "response": response,
        "provider_name": provider.name,
    }


@router.post("/respond")
async def respond_to_group(data: GroupMessageResponse, user: User = Depends(get_current_user)):
    async with async_session() as db:
        provider = await db.execute(
            select(Provider).where(Provider.user_id == user.id, Provider.is_active == True)
        )
        provider = provider.scalar_one_or_none()
    if not provider:
        raise HTTPException(400, "Нет активного провайдера.")

    response = await send_message(provider, [], data.text)

    bot_msg = Message(
        user_id=user.id,
        role="assistant",
        content=response,
        chat_type="group",
        chat_id=data.chat_id,
        provider_id=provider.id,
    )
    async with async_session() as db:
        db.add(bot_msg)
        await db.commit()

    return {
        "response": response,
        "provider_name": provider.name,
    }
