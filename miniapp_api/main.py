from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from miniapp_api.routers import auth, providers, chat, compare, multimodal, groups, vibe

app = FastAPI(title="Z-Isxod MiniApp API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(providers.router, prefix="/api/providers", tags=["providers"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(compare.router, prefix="/api/chat", tags=["compare"])
app.include_router(multimodal.router, prefix="/api/multimodal", tags=["multimodal"])
app.include_router(groups.router, prefix="/api/groups", tags=["groups"])
app.include_router(vibe.router, prefix="/api/vibe", tags=["vibe"])


@app.get("/health")
async def health():
    return {"status": "ok"}


frontend_dir = Path(__file__).resolve().parent.parent / "mini-app"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
