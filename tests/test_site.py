from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

import httpx

from shield.api import app
from shield.network import Network


class SiteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.enterContext(patch.dict("os.environ", {
            "SCAN_DB":":memory:", "URLHAUS_TEXT_URL":"", "GSB_KEY":""
        }))
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app,client=("192.0.2.2",3000)),
            base_url="http://service.test"))

    async def test_assets_and_policy(self) -> None:
        page = await self.client.get("/")
        assert page.status_code == 200
        assert "default-src 'self'" in page.headers["content-security-policy"]
        assert '<textarea' in page.text and 'maxlength="5000"' in page.text
        for path in ("/assets/style.css","/assets/app.js"):
            assert path in page.text
            assert (await self.client.get(path)).status_code == 200
        assert (await self.client.get("/assets/shield.sqlite3")).status_code == 404

    async def test_example_without_external_requests(self) -> None:
        with patch.object(Network,"request") as outbound, patch("socket.getaddrinfo") as dns:
            payload = {"url":"https://paypal-alert.invalid/check",
                       "text":"Urgent! Your account is locked. Send the code immediately and tell nobody."}
            initial = (await self.client.post("/scan",json=payload)).json()
            assert initial["engines_total"] == 7
            await asyncio.gather(*app.state.scanner.tasks)
            report = (await self.client.get("/scan/"+initial["tier2_job_id"])).json()
            assert report["verdict"] == "LIKELY_SCAM"
            assert report["engines_total"] == 8 and report["engines_flagged"] == 3
            assert report["engines"][-1]["verdict"] == "ABSTAIN"
            assert (await self.client.post("/scan",json=payload)).json() == initial
            outbound.assert_not_called()
            dns.assert_not_called()

    async def test_text_and_url_individually(self) -> None:
        report = (await self.client.post("/scan",json={"text":"Lunch at noon?"})).json()
        assert report["verdict"] == "UNKNOWN" and report["tier2_job_id"] is None
        response = await self.client.post("/scan",json={"url":"https://example.invalid"})
        assert response.status_code == 200 and response.json()["tier2_job_id"]
        await asyncio.gather(*app.state.scanner.tasks)

    async def test_invalid_requests(self) -> None:
        for data in ({},{"text":"  "},{"url":"relative/path"},{"text":"z"*5001},
                     {"url":"file:///example"},{"text":"hello","extra":1}):
            response = await self.client.post("/scan",json=data)
            assert response.status_code == 422
            assert response.json() == {"detail":"Invalid scan request"}

