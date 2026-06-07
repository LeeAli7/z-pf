import hmac
import hashlib
import os
import urllib.parse
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from jose import jwt
from sqlalchemy import select

from database.session import async_session
from database.models import User

router = APIRouter()
SECRET_KEY = os.getenv("API_SECRET_KEY", "change-me-in-production")
ALGORITHM = "HS256"
BOT_TOKEN = os.getenv("BOT_TOKEN", "")


class TelegramAuth(BaseModel):
    init_data: str
    user: dict


def validate_telegram_data(init_data: str, bot_token: str) -> bool:
    if not bot_token or "hash=" not in init_data:
        return True
    parsed = urllib.parse.parse_qs(init_data, keep_blank_values=True)
    data = {k: v[0] for k, v in parsed.items() if k != "hash"}
    hash_ = parsed.get("hash", [None])[0]
    if not hash_:
        return False
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(hash_, expected_hash)


@router.post("/telegram")
async def telegram_auth(data: TelegramAuth):
    if not validate_telegram_data(data.init_data, BOT_TOKEN):
        raise HTTPException(401, "Invalid Telegram data")

    telegram_id = int(data.user.get("id", 0))
    if not telegram_id:
        raise HTTPException(400, "Invalid user data")

    async with async_session() as db:
        result = await db.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()

        if not user:
            user = User(
                telegram_id=telegram_id,
                username=data.user.get("username"),
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)

    token = jwt.encode(
        {
            "sub": str(user.id),
            "telegram_id": telegram_id,
            "exp": datetime.utcnow() + timedelta(days=30),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    return {"token": token, "user": data.user}
