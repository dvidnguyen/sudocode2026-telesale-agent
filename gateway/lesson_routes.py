"""`/lessons`: the Reflection lessons (C.5 M2) for a person to approve, refuse or retire, and the rounds with rollback.

No AI logic here: everything is `core/backoffice/improve/reflection.py`. The store is a JSON file in git; a lesson only
reaches the agent when `HARNESS_LESSONS` points at it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from config.env import optional_env
from core.backoffice.improve.reflection import STORE, LessonStore
from gateway.deps import optional_user, supervisor_or_open

router = APIRouter(tags=["lessons"], dependencies=[Depends(optional_user)])


class DecisionBody(BaseModel):
    status: Literal["active", "rejected", "retired"]
    reviewer: str = Field("", max_length=80)
    reason: str = Field("", max_length=300)


def _store(request: Request) -> LessonStore:
    return LessonStore(Path(getattr(request.app.state, "lessons_path", None) or STORE))


@router.get("/lessons")
async def list_lessons(request: Request) -> dict:
    return {**_store(request).load(), "in_prompt": bool(optional_env("HARNESS_LESSONS", ""))}


@router.patch("/lessons/{lesson_id}")
async def decide(lesson_id: str, body: DecisionBody, request: Request, user=Depends(supervisor_or_open)) -> dict:
    reviewer = getattr(user, "display_name", None) or getattr(user, "name", None) or body.reviewer
    try:
        return _store(request).decide(lesson_id, body.status, reviewer or "", body.reason)
    except KeyError as exc:
        raise HTTPException(404, {"code": "not_found", "message": "không có bài học này"}) from exc
    except ValueError as exc:
        raise HTTPException(409, {"code": "invalid_decision", "message": str(exc)}) from exc
