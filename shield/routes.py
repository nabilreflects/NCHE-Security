from __future__ import annotations

import os
import json
import re
import secrets
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .reports import Indicators
from .family import Payment
from .models import ScanInput, Response

router=APIRouter()


def member(request: Request) -> str:
    supplied=request.headers.get("authorization","").encode()
    for key,name in json.loads(os.getenv("SHIELD_KEYS","{}")).items():
        if len(key)>=32 and secrets.compare_digest(supplied,("Bearer "+key).encode()):
            if re.fullmatch(r"[A-Za-z0-9 _-]{1,30}",name):
                return name
    raise HTTPException(401,"Member authentication required")


class Strict(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")


class Address(Strict):
    email: str=Field(max_length=254,pattern=r"^[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


class Consent(Strict):
    token: str=Field(min_length=30,max_length=80)
    accept: bool


class Decision(Strict):
    reference: str=Field(max_length=64)
    code: str=Field(pattern=r"^[0-9]{6}$")
    decision: Literal["approve","deny","STOP"]
    spoke: bool=False


class Review(Strict):
    item: ScanInput
    payment: Payment


@router.post("/contacts")
async def invite(data: Address,request: Request) -> dict[str,str]:
    name=member(request)
    family=request.app.state.family
    if family.db.execute("SELECT count(*) FROM contacts WHERE member=?",(name,)).fetchone()[0]>=5:
        raise HTTPException(429,"Contact limit")
    try:
        return {"contact_id":await family.invite(name,data.email)}
    except (ValueError,sqlite3.IntegrityError):
        raise HTTPException(409,"Invitation unavailable") from None


@router.delete("/contacts/{contact_id}")
async def remove(contact_id: str,request: Request) -> dict[str,bool]:
    request.app.state.family.remove(member(request),contact_id)
    return {"removed":True}


@router.post("/consent")
async def confirm(data: Consent,request: Request) -> dict[str,bool]:
    return {"recorded":request.app.state.family.confirm(data.token,data.accept)}


@router.post("/decision")
async def decide(data: Decision,request: Request) -> dict[str,bool]:
    if data.decision!="STOP" and not data.spoke:
        raise HTTPException(422,"Speak with the member first")
    return {"recorded":request.app.state.family.decide(data.reference,data.code,data.decision)}


class Reply(Address):
    body: Literal["STOP"]


@router.post("/inbound")
async def reply(data: Reply,request: Request) -> dict[str,bool]:
    secret=os.getenv("INBOUND_SECRET","")
    if len(secret)<32 or not secrets.compare_digest(request.headers.get("authorization","").encode(),
                                                     ("Bearer "+secret).encode()):
        raise HTTPException(403,"Authenticated provider required")
    request.app.state.family.stop(data.email)
    return {"received":True}


def start_case(request: Request,name: str,payment: Payment,report: Response) -> str | None:
    if report.shadow:
        return None
    state=request.app.state
    ref=state.family.open(name,payment,report.scam_scale,report.tier2_job_id)
    if report.tier2_job_id:
        final=state.scanner.poll(report.tier2_job_id)
        if final:
            state.family.raise_level(ref,final.scam_scale)
    return ref


@router.post("/payments")
async def review(data: Review,request: Request) -> dict:
    name=member(request)
    request.app.state.index.bind(data.item.key,Indicators(**data.item.model_dump()))
    report=await request.app.state.scanner.scan(data.item)
    ref=start_case(request,name,data.payment,report)
    packet=None
    if report.scam_scale==5:
        packet=request.app.state.index.packet(Indicators(**data.item.model_dump()))
    return {"scan":report,"case_id":ref,"state":status(ref,request) if ref else "SHADOW","packet":packet}


@router.get("/payments/{ref}")
async def case(ref: str,request: Request) -> dict:
    return status(ref,request)


def status(ref: str,request: Request) -> dict:
    row=request.app.state.family.db.execute(
        "SELECT status,level,decision FROM cases WHERE id=? AND member=?",(ref,member(request))).fetchone()
    if not row:
        raise HTTPException(404,"Case unavailable")
    return dict(status=row[0],scale=row[1],contact_decision=row[2])

@router.post("/reports")
async def report(data: Indicators,request: Request) -> dict:
    name=member(request)
    index=request.app.state.index
    try:
        ident=index.submit(name,data)
    except OverflowError:
        raise HTTPException(429,"Reporter cooldown") from None
    return dict(report_id=ident,**index.packet(data))


@router.post("/packet")
async def packet(data: Indicators,request: Request) -> dict:
    member(request)
    return request.app.state.index.packet(data)


@router.post("/appeals")
async def appeal(data: Indicators,request: Request) -> dict:
    member(request)
    request.app.state.index.appeal(data)
    return {"review":"requested"}


class Resolution(Strict):
    indicator_hash: str=Field(pattern="^[0-9a-f]{64}$")
    decision: Literal["cleared","upheld"]


@router.post("/review")
async def resolve(data: Resolution,request: Request) -> dict:
    secret=os.getenv("REVIEW_SECRET","")
    if len(secret)<32 or not secrets.compare_digest(("Bearer "+secret).encode(),
            request.headers.get("authorization","").encode()):
        raise HTTPException(403,"Reviewer required")
    changed=request.app.state.index.db.execute(
        "UPDATE appeals SET state=? WHERE hash=? AND state='pending'",
        (data.decision,data.indicator_hash)).rowcount
    return {"updated":bool(changed)}
