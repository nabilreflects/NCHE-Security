"""Device-local screenshot reading and anonymous, aggregate-only feedback."""
import asyncio
import os
from pathlib import Path
import shutil
import struct
import subprocess
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter()
WEB = Path(__file__).resolve().parents[1] / "web"


@router.get("/share-worker.js", include_in_schema=False)
async def worker() -> FileResponse:
    return FileResponse(WEB / "share-worker.js", media_type="text/javascript",
                        headers={"Cache-Control":"no-cache"})


def read_png(data: bytes) -> str:
    if os.name == "nt":
        program = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = Path(__file__).with_name("read_screen.ps1").read_text(encoding="utf-8-sig")
        command = [str(program), "-NoProfile", "-NonInteractive", "-Command", script]
    elif exe := shutil.which("tesseract"):
        command = [exe, "stdin", "stdout", "-l", "eng"]
    else:
        raise RuntimeError("Local OCR unavailable")
    process = subprocess.run(command, input=data, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=12, check=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return process.stdout.decode("utf-8").strip()


@router.post("/read-screen")
async def screenshot(request: Request) -> JSONResponse:
    if (not request.client or request.client.host not in {"127.0.0.1","::1"} or
            request.url.hostname not in {"127.0.0.1","localhost","::1"} or
            request.headers.get("origin") != str(request.base_url).rstrip("/") or
            request.headers.get("content-type") != "image/png" or
            request.headers.get("x-nche") != "local-ocr"):
        raise HTTPException(403,"Device only")
    data = await request.body()
    if (len(data)<33 or data[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" or
            not all(1<=n<=2400 for n in struct.unpack(">II",data[16:24]))):
        raise HTTPException(422,"Invalid screenshot")
    if getattr(request.app.state,"reading",False):
        raise HTTPException(429,"Local reader busy")
    request.app.state.reading=True
    try:
        text=await asyncio.to_thread(read_png,data)
    except (OSError,RuntimeError,subprocess.SubprocessError,UnicodeError):
        raise HTTPException(503,"Local reader unavailable") from None
    finally:
        request.app.state.reading=False
    if not 1<=len(text)<=5000:
        raise HTTPException(422,"Crop the screenshot or paste the text")
    return JSONResponse({"text":text},headers={"Cache-Control":"no-store"})


class Feedback(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    verdict: Literal["LOOKS OK","BE CAREFUL","STOP"]
    helpful: bool
    annoyance: int | None=Field(default=None,ge=1,le=5)


@router.post("/feedback")
async def feedback(data: Feedback,request: Request) -> dict[str,bool]:
    db=request.app.state.scanner.db
    db.execute("""CREATE TABLE IF NOT EXISTS check_feedback(
        verdict TEXT, helpful INTEGER, annoyance INTEGER, total INTEGER,
        PRIMARY KEY(verdict,helpful,annoyance))""")
    db.execute("""INSERT INTO check_feedback VALUES(?,?,?,1)
        ON CONFLICT(verdict,helpful,annoyance) DO UPDATE SET total=total+1""",
        (data.verdict,data.helpful,data.annoyance or 0))
    return {"recorded":True}
