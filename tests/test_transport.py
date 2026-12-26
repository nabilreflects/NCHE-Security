from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from shield.engines import Lexical, PageSignals, abstain, result
from shield.models import ScanInput, digest
from shield.network import Blocked, Network, Page
from shield.refresh import refresh
from shield.service import Scanner


class Stream(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"synthetic"


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_pinned_transport(self) -> None:
        calls: list[httpx.Request] = []

        async def handle(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            if len(calls) == 1:
                return httpx.Response(302, headers={"Location":"https://second.test/next",
                    "Set-Cookie":"id=synthetic"}, stream=Stream())
            return httpx.Response(200, stream=Stream())

        with patch("shield.network.resolve", AsyncMock(side_effect=["8.8.8.8","2606:4700:4700::1111"])), \
             patch.object(httpx.AsyncHTTPTransport,"handle_async_request",AsyncMock(side_effect=handle)):
            page = await Network().fetch("https://first.test/")
        self.assertEqual(page.body,b"synthetic")
        self.assertEqual([r.url.host for r in calls],["8.8.8.8","2606:4700:4700::1111"])
        for req,host in zip(calls,["first.test","second.test"],strict=True):
            self.assertEqual(req.headers["host"],host)
            self.assertEqual(req.extensions["sni_hostname"],host)
            self.assertEqual(req.headers["user-agent"],"NCHESecurity/1.0")
            self.assertNotIn("cookie",req.headers)
            self.assertNotIn("authorization",req.headers)

    async def test_chain_size(self) -> None:
        net = Network()
        with patch("shield.network.resolve",AsyncMock(return_value="8.8.8.8")), \
             patch.object(net,"request",AsyncMock(side_effect=[
                 (302,"/next",bytes(500001)),(200,None,bytes(500000))])):
            with self.assertRaises(Blocked):
                await net.fetch("https://first.test")

    async def test_feed_snapshot(self) -> None:
        net, feed = Network(), set()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"hashes"
            with patch("shield.refresh.PATH",path), patch.object(net,"fetch",AsyncMock(
                    return_value=Page([],b"# synthetic\nhttps://example.test/sample\n"))):
                await refresh(net,"https://urlhaus.abuse.ch/synthetic",feed)
                self.assertEqual(feed,{digest("https://example.test/sample")})
                self.assertNotIn("example",path.read_text())

    async def test_thresholds_and_coverage(self) -> None:
        scanner = Scanner([Lexical() for _ in range(4)],lambda x: x,":memory:",.5)
        try:
            for p,label in ((.299,"NO_RED_FLAGS"),(.3,"SUSPICIOUS"),(.699,"SUSPICIOUS"),(.7,"LIKELY_SCAM")):
                values = [result([],p/.85),result([],0),result([],0)]
                report = scanner.aggregate(values,None)
                self.assertEqual(report.verdict,label)
                self.assertEqual(report.confidence,.75)
                values[0] = abstain()
                report = scanner.aggregate(values,None)
                self.assertEqual(report.verdict,"UNKNOWN")
                self.assertEqual(report.scam_probability,0)
                self.assertEqual(report.confidence,.5)
        finally:
            await scanner.close()

    async def test_background_is_independent(self) -> None:
        event = asyncio.Event()
        net = Network()

        async def held(url: str) -> Page:
            await event.wait()
            return Page([url],b"")

        with patch.object(net,"fetch",held):
            scanner = Scanner([Lexical(),PageSignals(net)],lambda x:.1,":memory:")
            try:
                initial = await asyncio.wait_for(scanner.scan(ScanInput(url="https://unit.test")),1)
                job = initial.tier2_job_id
                assert job is not None
                self.assertIsNone(scanner.poll(job))
                event.set()
                await asyncio.gather(*scanner.tasks)
                final = scanner.poll(job)
                assert final is not None
                self.assertEqual(final.engines[-1].verdict,"CLEAN")
            finally:
                await scanner.close()
