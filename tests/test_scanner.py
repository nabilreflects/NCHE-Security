from __future__ import annotations

import asyncio
import socket
import unittest
from datetime import UTC, datetime
from typing import AsyncIterator
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from tests.fixtures import Fixture
from shield.engines import (Age, Brand, Certificate, Lexical, Message, PageSignals,
                            Redirect, Reputation)
from shield.models import ScanInput, digest
from shield.network import Blocked, Network, Page, bounded, check, resolve
from shield.service import Scanner, isolated
from shield.training import train, examples

ITEM = ScanInput(url="https://paypal-alert.test/path", text="Urgent send gift cards immediately")


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_validation(self) -> None:
        for kwargs in ({},{"url":"file:///tmp/a"},{"url":"https://a@b.test"},
                       {"url":"https://a.test/"+"x"*2048},{"text":"a"*5001},
                       {"text":12},{"text":" "},{"url":"https://a.test:8080"},{"url":"https://[::1]extra"}):
            with self.assertRaises(ValidationError):
                ScanInput(**kwargs)

    def test_ips(self) -> None:
        for ip in ("10.1.2.3","172.16.0.1","192.168.0.1","127.0.0.1","::1","fc00::1",
                   "169.254.169.254","fe80::1","::ffff:127.0.0.1","100.100.100.200",
                   "168.63.129.16","224.0.0.1","0.0.0.0","64:ff9b::7f00:1"):
            with self.assertRaises(Blocked):
                check(ip)
        self.assertEqual(check("8.8.8.8"),"8.8.8.8")

    async def test_mixed_dns(self) -> None:
        records = [(socket.AF_INET,1,6,"",(ip,443)) for ip in ("8.8.8.8","10.0.0.1")]
        with patch.object(asyncio.get_running_loop(),"getaddrinfo",AsyncMock(return_value=records)):
            with self.assertRaises(Blocked):
                await resolve("example.test",443)

    async def test_local_redirect(self) -> None:
        net = Network()
        records = [(socket.AF_INET,1,6,"",("8.8.8.8",443))]
        with patch.object(asyncio.get_running_loop(),"getaddrinfo",AsyncMock(return_value=records)), \
             patch.object(net,"request",AsyncMock(return_value=(302,"http://localhost/",b""))) as call:
            with self.assertRaises(Blocked):
                await net.fetch("https://example.test")
            self.assertEqual(call.await_count,1)
            self.assertEqual(call.await_args.args[1],"8.8.8.8")

    async def test_limit(self) -> None:
        net = Network()
        with patch("shield.network.resolve",AsyncMock(return_value="8.8.8.8")), \
             patch.object(net,"request",AsyncMock(return_value=(302,"/next",b""))) as call:
            with self.assertRaises(Blocked):
                await net.fetch("https://example.test")
            self.assertEqual(call.await_count,6)

    async def test_size(self) -> None:
        async def stream() -> AsyncIterator[bytes]:
            yield bytes(1_000_000)
            yield b"x"
        for size in (None,"1000001"):
            with self.assertRaises(Blocked):
                await bounded(stream(),size)

    async def test_local(self) -> None:
        self.assertTrue((await Lexical().scan(ScanInput(url="http://127.0.0.1/@"))).reasons)
        self.assertTrue((await Brand().scan(ScanInput(url="https://paypa1.test"))).reasons)
        self.assertFalse((await Brand().scan(ScanInput(url="https://www.paypal.com"))).reasons)
        self.assertIn("Payment demand",(await Message(lambda _:0).scan(ITEM)).reasons)

    async def test_network_engines(self) -> None:
        net = Fixture()
        events = [{"eventAction":"registration","eventDate":datetime.now(UTC).isoformat()}]
        with patch("shield.engines.registered",return_value="example.test"), \
             patch.object(net,"lookup",AsyncMock(return_value={"events":events})):
            self.assertTrue((await Age(net).scan(ITEM)).reasons)
        self.assertEqual((await Certificate(net).scan(ITEM)).verdict,"CLEAN")
        self.assertEqual((await Reputation(net,{digest(ITEM.url)}).scan(ITEM)).verdict,"MALICIOUS")
        self.assertEqual((await Reputation(net,set()).scan(ITEM)).verdict,"ABSTAIN")
        with patch.object(net,"lookup",AsyncMock(return_value={"matches":[{}]})):
            self.assertEqual((await Reputation(net,set(),"test").scan(ITEM)).verdict,"MALICIOUS")
        page = Page([ITEM.url,"https://other.test"],b"")
        with patch.object(net,"fetch",AsyncMock(return_value=page)):
            self.assertTrue((await Redirect(net).scan(ITEM)).reasons)
            page.body = b'<iframe hidden></iframe>'
            self.assertIn("Hidden iframe",(await PageSignals(net).scan(ITEM)).reasons)
            page.body = b'<input name="ssn">'
            self.assertIn("Sensitive input field",(await PageSignals(net).scan(ITEM)).reasons)
            page.body = b'<form action="https://example.test"></form>'
            self.assertIn("External form destination",(await PageSignals(net).scan(ITEM)).reasons)

    async def test_isolation(self) -> None:
        engine = Lexical()
        async def slow(item: ScanInput) -> None:
            await asyncio.sleep(10)
        for failure in (slow,RuntimeError("error")):
            with patch.object(engine,"scan",AsyncMock(side_effect=failure)):
                out = await isolated(engine,ITEM,.01)
                self.assertEqual((out.verdict,out.log_odds),("ABSTAIN",0))

    async def test_cache_poll_and_privacy(self) -> None:
        local,cal = await train(True)
        scanner = Scanner(local+[PageSignals(Fixture())],cal,":memory:")
        try:
            first = await scanner.scan(ITEM)
            self.assertEqual(first,await scanner.scan(ITEM))
            self.assertEqual(scanner.db.execute("SELECT sum(cache_hit) FROM logs").fetchone()[0],1)
            self.assertIsNone(scanner.poll(first.tier2_job_id))
            await asyncio.gather(*scanner.tasks)
            self.assertEqual(scanner.poll(first.tier2_job_id).engines_total,4)
            dump = "\n".join(scanner.db.iterdump())
            self.assertNotIn(ITEM.url,dump)
            self.assertNotIn(ITEM.text,dump)
            self.assertEqual((await scanner.scan(ScanInput(text="hello"))).verdict,"UNKNOWN")
            scanner.db.execute("UPDATE scans SET expires=0")
            with self.assertRaises(KeyError):
                scanner.poll(first.tier2_job_id)
        finally:
            await scanner.close()

    async def test_model(self) -> None:
        local,cal = await train()
        self.assertTrue(cal(1)>cal(0))
        self.assertEqual(len(examples("test")),20)
        self.assertNotEqual((await local[2].scan(ITEM)).verdict,"ABSTAIN")


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_api(self) -> None:
        import httpx
        from shield.api import app
        from shield.models import Response
        with patch.dict("os.environ",{"SCAN_DB":":memory:","URLHAUS_TEXT_URL":"","GSB_KEY":""}), \
             patch("shield.api.Network",Fixture):
            async with app.router.lifespan_context(app), httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),base_url="http://service.test") as client:
                assert (await client.get("/health")).json() == {"status":"ok"}
                invalid = await client.post("/scan",json={"secret":"synthetic"})
                assert invalid.status_code == 422 and "synthetic" not in invalid.text
                assert (await client.post("/scan",content=b"x"*90001)).status_code == 413
                response = await client.post("/scan",json=ITEM.model_dump())
                assert response.status_code == 200
                report = Response.model_validate(response.json())
                assert report.engines_total == 7
                assert report.tier2_job_id
                path = "/scan/"+report.tier2_job_id
                assert (await client.get(path)).status_code in (200,202)
                await asyncio.gather(*app.state.scanner.tasks)
                final = Response.model_validate((await client.get(path)).json())
                assert final.engines_total == 8
                assert (await client.get("/scan/bad")).status_code == 404
                for _ in range(60):
                    last = await client.get("/scan/bad")
                assert last.status_code == 429
