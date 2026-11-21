"""`/knowledge/*`: the Tri thức page (docs/specs/knowledge-page.md). Policy chunks with their metadata, "what would
the agent retrieve", the playbook and the catalog as read-only views. No AI logic; the BTC package is never written."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.btc.mock_tools import btc_dir
from core.knowledge.chunk_meta import KbStore
from core.knowledge.chunk_meta.db import STATUSES
from core.knowledge.chunk_meta.search import explain
from core.agent.prompts import PLAYBOOK_PATH, load_playbook_meta
from core.knowledge.versions import changes
from gateway.deps import optional_user, supervisor_or_open

router = APIRouter(prefix="/knowledge", tags=["knowledge"], dependencies=[Depends(optional_user)])
SECTION_RX = re.compile(r"^## (.+)$", re.M)


class MetaPatch(BaseModel):
    status: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    rewrite_text: str | None = Field(None, max_length=2000)
    note: str | None = Field(None, max_length=500)
    clear: list[str] = Field(default_factory=list, description="fields to set back to NULL")


def kb(request: Request) -> KbStore:
    return request.app.state.kb


@router.get("/docs")
async def list_docs(request: Request) -> dict:
    docs = await kb(request).docs()
    by_status: dict[str, int] = {s: 0 for s in STATUSES}
    by_file: dict[str, int] = {}
    for d in docs:
        by_status[d["status"]] = by_status.get(d["status"], 0) + 1
        by_file[d["source_file"]] = by_file.get(d["source_file"], 0) + 1
    return {"docs": docs, "summary": {"total": len(docs), "by_status": by_status, "by_file": by_file,
                                      "edited": sum(1 for d in docs if d["source"] == "manual")}}


@router.patch("/docs/{chunk_id}", dependencies=[Depends(supervisor_or_open)])
async def patch_doc(chunk_id: str, body: MetaPatch, request: Request, user=Depends(optional_user)) -> dict:
    known = {d["chunk_id"] for d in await kb(request).docs()}
    if chunk_id not in known:
        raise HTTPException(404, {"code": "not_found", "message": "không có chunk này"})
    fields = body.model_dump(exclude_none=True, exclude={"clear"})
    for k in body.clear:
        if k in ("effective_from", "effective_to", "rewrite_text", "note"):
            fields[k] = None
    if "status" in fields and fields["status"] not in STATUSES:
        raise HTTPException(400, {"code": "invalid_value", "message": f"status phải là {' | '.join(STATUSES)}"})
    if not fields:
        raise HTTPException(400, {"code": "invalid_value", "message": "không có gì để sửa"})
    row = await kb(request).upsert(chunk_id, by=getattr(user, "display_name", None), **fields)
    request.app.state.kb_meta = await kb(request).list_meta()
    return row


@router.get("/search")
async def search(request: Request, q: str = Query(min_length=2, max_length=300)) -> dict:
    retriever = getattr(request.app.state, "retriever", None)
    if retriever is None:
        raise HTTPException(503, {"code": "rag_off", "message": "RAG đang tắt hoặc chưa sẵn sàng"})
    return await explain(retriever, q, await kb(request).list_meta())


@router.get("/playbook")
async def playbook() -> dict:
    """The rules the agent runs on, by section, with the front matter (version, effective, handoff cues)."""
    raw = Path(PLAYBOOK_PATH).read_text(encoding="utf-8")
    body = raw[3:].partition("\n---\n")[2] if raw.startswith("---") else raw
    parts = SECTION_RX.split(body)
    intro = parts[0].strip()
    sections = [{"heading": parts[i].strip(), "text": parts[i + 1].strip()} for i in range(1, len(parts) - 1, 2)]
    return {"meta": load_playbook_meta(), "intro": intro, "sections": sections, "path": str(PLAYBOOK_PATH)}


@router.get("/changelog")
async def changelog() -> dict:
    return {"entries": [{"chunk_id": c.chunk_id, "effective": c.effective.isoformat(), "title": c.title,
                         "pairs": [{"field": f, "old": o, "new": n} for f, o, n in c.pairs]} for c in changes()]}


@router.get("/catalog")
async def catalog() -> dict:
    """Products and promotions as the mock tools read them (BTC catalog/, read-only)."""
    cat = btc_dir() / "catalog"
    products = json.loads((cat / "products.json").read_text(encoding="utf-8"))["products"]
    promos = json.loads((cat / "promotions.json").read_text(encoding="utf-8"))["promotions"]
    inv = json.loads((cat / "inventory_timeline.json").read_text(encoding="utf-8"))
    return {"products": products, "promotions": promos, "inventory": {"reference_date": inv.get("reference_date"), "rule": inv.get("rule"),
                                                                        "events": inv.get("events", [])}}
