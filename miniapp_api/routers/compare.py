from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import List

from database.session import async_session
from database.models import Provider, User
from miniapp_api.deps import get_current_user
from services.ai_client import send_message

router = APIRouter()


class CompareRequest(BaseModel):
    message: str
    provider_ids: List[int]


@router.post("/compare")
async def compare(request: CompareRequest, user: User = Depends(get_current_user)):
    responses = {}

    async with async_session() as db:
        providers = []
        for pid in request.provider_ids:
            provider = await db.get(Provider, pid)
            if provider and provider.user_id == user.id:
                providers.append(provider)

    for provider in providers:
        try:
            resp = await send_message(provider, [], request.message)
            responses[provider.name] = resp
        except Exception as e:
            responses[provider.name] = f"Ошибка: {str(e)}"

    return {"responses": responses}
