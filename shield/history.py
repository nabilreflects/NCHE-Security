"""Structured community reviews are advisory only, separate from verified reports."""
from __future__ import annotations

import secrets
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .reports import Index, DAY, date

router = APIRouter()


class HistoryRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    scope: str = Field(pattern=r"^[0-9a-f]{64}$")
    browser: str = Field(pattern=r"^[0-9a-f]{32}$")
    issue: Literal["missing","refund","wrong","size","damage","misleading","payment","code","impersonation"] | None = None
    outcome: Literal["open","resolved"] | None = None


def initialize(index: Index) -> None:
    index.db.executescript("""
        CREATE TABLE IF NOT EXISTS shop_reviews(
            scope TEXT, actor TEXT, issue TEXT, outcome TEXT, created INTEGER,
            PRIMARY KEY(scope,actor,issue));
        CREATE INDEX IF NOT EXISTS shop_time ON shop_reviews(created);
        CREATE TABLE IF NOT EXISTS shop_config(salt TEXT PRIMARY KEY);
    """)
    if not index.db.execute("SELECT 1 FROM shop_config").fetchone():
        index.db.execute("INSERT INTO shop_config VALUES(?)",(secrets.token_hex(32),))


@router.post("/community")
async def history(data: HistoryRequest, request: Request) -> dict:
    if request.headers.get("x-nche") != "reviews":
        raise HTTPException(403,"Use the review panel")
    index: Index = request.app.state.index
    db = index.db
    now = int(index.now())
    db.execute("DELETE FROM shop_reviews WHERE created<=?",(now-30*DAY,))
    salt = db.execute("SELECT salt FROM shop_config").fetchone()[0]
    from hashlib import sha256
    actor = sha256((salt+data.browser).encode()).hexdigest()
    if (data.issue is None) != (data.outcome is None):
        raise HTTPException(422,"Choose an issue and outcome")
    if data.issue:
        if db.execute("SELECT count(*) FROM shop_reviews WHERE actor=? AND created>?",
                      (actor,now-3600)).fetchone()[0]>=10:
            raise HTTPException(429,"Report limit reached")
        db.execute("""INSERT INTO shop_reviews VALUES(?,?,?,?,?)
            ON CONFLICT(scope,actor,issue) DO UPDATE SET outcome=excluded.outcome,
            created=excluded.created WHERE outcome!=excluded.outcome""",
            (data.scope,actor,data.issue,data.outcome,now))
    rows = db.execute("""SELECT issue,outcome,created,actor FROM shop_reviews
        WHERE scope=? ORDER BY created DESC,rowid DESC LIMIT 100""",(data.scope,)).fetchall()
    return {"reviews":[dict(issue=i,outcome=o,day=date(t),mine=a==actor) for i,o,t,a in rows]}
