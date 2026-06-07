import os
import subprocess
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, desc

from database.session import async_session
from database.models import User, Project, VibeSession
from miniapp_api.deps import get_current_user
from config import WORKSPACES_DIR

logger = logging.getLogger(__name__)

router = APIRouter()


class ExecuteRequest(BaseModel):
    command: str


class ProjectCreate(BaseModel):
    name: str
    description: str = ""


class ProjectUpdate(BaseModel):
    name: str
    description: str = ""


def get_user_workspace(user: User) -> str:
    path = os.path.join(WORKSPACES_DIR, str(user.id))
    os.makedirs(path, exist_ok=True)
    return path


def get_project_path(user: User, project: Project) -> str:
    return os.path.join(WORKSPACES_DIR, str(user.id), project.name)


# ─── Project CRUD ────────────────────────────────────────


@router.get("/projects")
async def list_projects(user: User = Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(
            select(Project)
            .where(Project.user_id == user.id)
            .order_by(desc(Project.created_at))
        )
        projects = result.scalars().all()
        return {
            "projects": [
                {
                    "id": p.id,
                    "name": p.name,
                    "description": p.description,
                    "created_at": p.created_at.isoformat(),
                    "file_count": _count_files(get_project_path(user, p)),
                }
                for p in projects
            ]
        }


@router.post("/projects")
async def create_project(data: ProjectCreate, user: User = Depends(get_current_user)):
    async with async_session() as db:
        existing = await db.execute(
            select(Project).where(
                Project.user_id == user.id, Project.name == data.name
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(400, "Проект с таким именем уже существует")

        project = Project(
            user_id=user.id,
            name=data.name,
            description=data.description,
            path=get_user_workspace(user),
        )
        db.add(project)
        await db.commit()
        await db.refresh(project)

    project_dir = os.path.join(get_user_workspace(user), data.name)
    os.makedirs(project_dir, exist_ok=True)

    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "status": "created",
    }


@router.get("/projects/{project_id}")
async def get_project(project_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        project = await db.get(Project, project_id)
    if not project or project.user_id != user.id:
        raise HTTPException(404, "Project not found")

    project_dir = get_project_path(user, project)
    files = _list_files(project_dir)

    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "path": project.path,
        "created_at": project.created_at.isoformat(),
        "files": files,
    }


@router.delete("/projects/{project_id}")
async def delete_project(project_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        project = await db.get(Project, project_id)
        if not project or project.user_id != user.id:
            raise HTTPException(404, "Project not found")

        project_dir = get_project_path(user, project)
        if os.path.exists(project_dir):
            import shutil
            shutil.rmtree(project_dir, ignore_errors=True)

        await db.delete(project)
        await db.commit()

    return {"status": "deleted"}


# ─── Workspace / Execute ─────────────────────────────────


@router.get("/workspace")
async def get_workspace(user: User = Depends(get_current_user)):
    workspace = get_user_workspace(user)
    files = []
    for root, dirs, filenames in os.walk(workspace):
        for f in filenames:
            rel = os.path.relpath(os.path.join(root, f), workspace)
            files.append(rel)

    return {"files": "\n".join(files) if files else "Workspace пуст"}


@router.post("/execute")
async def execute_command(request: ExecuteRequest, user: User = Depends(get_current_user)):
    workspace = get_user_workspace(user)

    result = subprocess.run(
        request.command,
        shell=True,
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=30,
    )

    output = result.stdout
    if result.stderr:
        output += f"\n\n[stderr]\n{result.stderr}"

    files = _list_files(workspace)

    return {
        "output": output or "Команда выполнена (пустой вывод)",
        "exit_code": result.returncode,
        "files": files,
    }


# ─── Helpers ─────────────────────────────────────────────


def _list_files(directory: str) -> list[str]:
    files = []
    if not os.path.exists(directory):
        return files
    for root, dirs, filenames in os.walk(directory):
        for f in filenames:
            rel = os.path.relpath(os.path.join(root, f), directory)
            files.append(rel)
    return files


def _count_files(directory: str) -> int:
    if not os.path.exists(directory):
        return 0
    return sum(len(files) for _, _, files in os.walk(directory))
