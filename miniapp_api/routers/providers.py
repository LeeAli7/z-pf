from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from database.session import async_session
from database.models import Provider, User
from miniapp_api.deps import get_current_user

router = APIRouter()


class ProviderCreate(BaseModel):
    name: str
    base_url: str
    api_key: str
    model: str


class ProviderUpdate(BaseModel):
    name: str
    base_url: str
    api_key: str
    model: str


def mask_api_key(key: str | None) -> str:
    if key and len(key) > 4:
        return f"••••{key[-4:]}"
    return "••••none"


@router.get("")
async def list_providers(user: User = Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(
            select(Provider).where(Provider.user_id == user.id).order_by(Provider.id)
        )
        providers = result.scalars().all()
        return [
            {
                "id": p.id,
                "name": p.name,
                "base_url": p.base_url,
                "api_key": mask_api_key(p.get_api_key()),
                "model": p.model,
                "system_prompt": p.system_prompt,
                "temperature": p.temperature,
                "context_length": p.context_length,
                "is_active": p.is_active,
            }
            for p in providers
        ]


@router.post("")
async def create_provider(data: ProviderCreate, user: User = Depends(get_current_user)):
    async with async_session() as db:
        active_exists = await db.execute(
            select(Provider).where(Provider.user_id == user.id, Provider.is_active == True)
        )
        is_active = active_exists.scalar_one_or_none() is None

        provider = Provider(
            user_id=user.id,
            name=data.name,
            base_url=data.base_url,
            model=data.model,
            is_active=is_active,
        )
        provider.set_api_key(data.api_key)
        db.add(provider)
        await db.commit()
        await db.refresh(provider)
        return {
            "id": provider.id,
            "name": provider.name,
            "base_url": provider.base_url,
            "api_key": mask_api_key(provider.get_api_key()),
            "model": provider.model,
            "is_active": provider.is_active,
        }


@router.put("/{provider_id}")
async def update_provider(provider_id: int, data: ProviderUpdate, user: User = Depends(get_current_user)):
    async with async_session() as db:
        provider = await db.get(Provider, provider_id)
        if not provider or provider.user_id != user.id:
            raise HTTPException(404, "Not found")

        provider.name = data.name
        provider.base_url = data.base_url
        provider.model = data.model
        provider.set_api_key(data.api_key)
        await db.commit()
        return {"status": "updated"}


@router.delete("/{provider_id}")
async def delete_provider(provider_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        provider = await db.get(Provider, provider_id)
        if not provider or provider.user_id != user.id:
            raise HTTPException(404, "Not found")

        await db.delete(provider)
        await db.commit()

        remaining = await db.execute(
            select(Provider).where(Provider.user_id == user.id).limit(1)
        )
        if remaining.scalar_one_or_none() and not any(
            p.is_active for p in remaining.scalars().all()
        ):
            first = remaining.scalar_one_or_none()
            if first:
                first.is_active = True
                await db.commit()

        return {"status": "deleted"}
