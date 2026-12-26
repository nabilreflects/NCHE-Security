import os
from pathlib import Path
import sqlite3
import subprocess
import time
import unittest
from types import SimpleNamespace

import httpx
from fastapi import FastAPI
from shield.check import router, WEB


class OneCheck(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.app=FastAPI()
        self.app.include_router(router)
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.app.state.scanner=SimpleNamespace(db=self.db)
        self.client=await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),base_url="http://127.0.0.1:8765"))
        self.headers={"origin":"http://127.0.0.1:8765","x-nche":"local-ocr","content-type":"image/png"}

    async def test_privacy(self) -> None:
        ratings={"verdict":"BE CAREFUL","helpful":True,"annoyance":3}
        for _ in range(2):
            assert (await self.client.post("/feedback",json=ratings)).status_code==200
        for key,value in [("annoyance",6),("message","private"),("verdict","other")]:
            assert (await self.client.post("/feedback",json={**ratings,key:value})).status_code==422
        assert self.db.execute("SELECT * FROM check_feedback").fetchall()==[("BE CAREFUL",1,3,2)]
        assert (await self.client.post("/read-screen",content=b"private")).status_code==403
        assert (await self.client.post("/read-screen",headers=self.headers,content=b"bad")).status_code==422
        assert (await self.client.post("/read-screen",headers={**self.headers,"origin":"http://example.invalid"},content=b"bad")).status_code==403

    @unittest.skipUnless(os.name=="nt","Windows OCR integration")
    async def test_windows_reader(self) -> None:
        drill=Path(__file__).with_name("drill.ps1").read_text(encoding="utf-8-sig")
        png=subprocess.check_output(["powershell.exe","-NoProfile","-NonInteractive","-Command",drill])
        t=time.perf_counter()
        result=await self.client.post("/read-screen",content=png,headers=self.headers)
        print(f"Synthetic Windows OCR {1000*(time.perf_counter()-t):.1f} ms")
        assert result.headers["cache-control"]=="no-store"
        assert result.json()=={"text":"Send your code immediately"}
        assert not list(self.db.execute("SELECT name FROM sqlite_master"))

    async def test_disclosure_and_labels(self) -> None:
        html=(WEB/"index.html").read_text(encoding="utf-8-sig")
        assert html.count("<textarea")==1 and 'for="message"' in html
        assert 'aria-live="polite"' in html and 'role="alert"' in html
        assert html.index("Why?")<html.index("Details")<html.index('id="list"')
        assert 'id="large"' in html and 'id="voice"' in html
        response=await self.client.get("/share-worker.js")
        assert response.status_code==200 and "response.redirect" in response.text.lower()
        assert "localStorage" not in response.text
