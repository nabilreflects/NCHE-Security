from __future__ import annotations

import asyncio
import secrets
from .reports import Index, Indicators
from . import history, check
from .policy import classify
from .family import Family, Payment
from .delivery import Mock, Email
from .routes import router, member, start_case
import os
import time
from pathlib import Path
from collections import deque
from contextlib import asynccontextmanager
from typing import AsyncIterator

from starlette.types import ASGIApp, Message, Receive, Scope, Send
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .engines import Age, Certificate, PageSignals, Redirect, Reputation, registered
from .models import Response, ScanInput, digest
from .network import Network
from .refresh import PATH, schedule
from .service import Scanner
from .training import train


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    local, calibrate = await train()
    registered("example.com")
    net = Network()
    feed = set(PATH.read_text().splitlines()) if PATH.exists() else set()
    source = os.getenv("URLHAUS_TEXT_URL")
    engines = local + [Age(net), Certificate(net), Reputation(net,feed,os.getenv("GSB_KEY","")),
                       Redirect(net), PageSignals(net)]
    scanner = Scanner(engines,calibrate,os.getenv("SCAN_DB","shield.sqlite3"),
                      float(os.getenv("SCAM_PRIOR","0.02")))
    scanner.db.execute("DELETE FROM scans WHERE job IS NOT NULL AND final IS NULL")
    app.state.scanner = scanner
    if os.getenv("SHIELD_KEYS") and any(len(os.getenv(key,""))<32 for key in ("INDICATOR_SECRET","ALERT_SECRET")):
        await scanner.close()
        raise RuntimeError("Configure persistent, independent indicator and alert secrets first")
    provider=Email() if os.getenv("DELIVERY")=="email" else Mock()
    family=Family(scanner.db,provider,os.getenv("ALERT_SECRET",secrets.token_hex(32)).encode())
    app.state.family=family
    index=Index(scanner.db,os.getenv("INDICATOR_SECRET",secrets.token_hex(32)).encode())
    app.state.index=index
    history.initialize(index)
    def update(report: Response,key: str) -> None:
        classify(report,scanner.limit,index.corroboration(key))
        if report.tier2_job_id and not report.shadow:
            for (ref,) in scanner.db.execute("SELECT id FROM cases WHERE job=?",(report.tier2_job_id,)).fetchall():
                family.raise_level(ref,report.scam_scale)
    scanner.on_result=update
    worker=asyncio.create_task(family.worker()) if not scanner.shadow else None
    task = asyncio.create_task(schedule(net,source,feed)) if source else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
        if worker:
            worker.cancel()
            await asyncio.gather(worker,return_exceptions=True)
        await scanner.close()


app = FastAPI(title="NCHE Security", lifespan=lifespan)
WEB = Path(__file__).resolve().parents[1] / "web"
app.include_router(router)
app.include_router(history.router)
app.include_router(check.router)
app.mount("/practice", StaticFiles(directory=WEB.parent/"extension"), name="practice")
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.get("/", include_in_schema=False)
async def homepage() -> FileResponse:
    return FileResponse(WEB / "index.html", headers={
        "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; "
                                   "frame-ancestors 'none'; form-action 'none'",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    })


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail":"Invalid scan request"},status_code=422)


class Limit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.windows: dict[str,deque[float]] = {}
        self.cleanup = 0.0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (scope["path"].startswith("/scan") or scope["method"] in ("POST","DELETE")):
            now = time.monotonic()
            if now >= self.cleanup:
                self.windows = {k:v for k,v in self.windows.items() if v and v[-1]>now-60}
                self.cleanup = now+60
            key = digest((scope.get("client") or ("unknown",))[0])
            window = self.windows.setdefault(key,deque())
            while window and window[0] <= now-60:
                window.popleft()
            if len(window) >= 60:
                await JSONResponse({"detail":"Rate limit"},429)(scope,receive,send)
                return
            window.append(now)
            if scope["method"] == "POST":
                body = bytearray()
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    body.extend(event.get("body",b""))
                    if len(body)>(4000000 if scope["path"]=="/read-screen" else 90000):
                        await JSONResponse({"detail":"Request too large"},413)(scope,receive,send)
                        return
                    if not event.get("more_body"):
                        break
                delivered = False

                async def replay() -> Message:
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {"type":"http.request","body":bytes(body),"more_body":False}
                await self.app(scope,replay,send)
                return
        await self.app(scope,receive,send)


app.add_middleware(Limit)


@app.get("/health")
async def health() -> dict[str,str]:
    return {"status":"ok"}


@app.post("/scan")
async def scan(item: ScanInput, request: Request) -> Response:
    name=member(request) if request.headers.get("authorization") else None
    request.app.state.index.bind(item.key,Indicators(**item.model_dump()))
    report=await request.app.state.scanner.scan(item)
    if name:
        start_case(request,name,Payment(amount_cents=0,kind="unknown",pending=False),report)
    return report


@app.get("/scan/{job_id}",response_model=Response,responses={202:{"description":"Pending"}})
async def poll(job_id: str, request: Request) -> Response | JSONResponse:
    try:
        result = request.app.state.scanner.poll(job_id)
    except KeyError:
        raise HTTPException(404,"Unknown or expired job") from None
    return result or JSONResponse({"status":"pending"},202)


