from __future__ import annotations

import asyncio
import math
import os
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

from shield.engines import Age, Certificate, PageSignals, Redirect, Reputation
from shield.network import Network, Page
from shield.service import Scanner, isolated
from shield.training import examples, train


class Fixture(Network):
    async def fetch(self, url: str, **kwargs: Any) -> Page:
        await asyncio.sleep(.03)
        return Page([url],b"")

    async def lookup(self, url: str, payload: dict[str,Any] | None = None) -> dict[str,Any]:
        await asyncio.sleep(.05)
        return {"events":[{"eventAction":"registration","eventDate":"2010-01-01T00:00:00Z"}]}

    async def certificate(self, host: str) -> dict[str,Any]:
        await asyncio.sleep(.02)
        return {"issuer":"Fixture CA","notBefore":"Jan  1 00:00:00 2020 GMT"}
