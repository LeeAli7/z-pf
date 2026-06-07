import os
from fastapi import Header, HTTPException, Depends
from jose import jwt, JWTError
from sqlalchemy import select
from database.session import async_session
from database.models import User

SECRET_KEY = os.getenv("API_SECRET_KEY", "change-me-in-production")
ALGORITHM = "HS256"


async def get_current_user(authorization: str | None = Header(None)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = authorization.removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")

    async with async_session() as db:
        user = await db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user
