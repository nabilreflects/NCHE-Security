from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from urllib.parse import urlsplit

from .models import digest, normalize
from .network import Network

PATH = Path("urlhaus.sha256")


async def refresh(net: Network, source: str, feed: set[str]) -> None:
    if urlsplit(source).hostname not in {"urlhaus.abuse.ch","urlhaus-api.abuse.ch"}:
        raise ValueError("Invalid URLhaus source")
    page = await net.fetch(source, provider=True)
    if page.status != 200:
        raise ValueError("Feed unavailable")
    hashes = set()
    for line in page.body.decode().splitlines():
        if line.strip() and not line.startswith("#"):
            try:
                hashes.add(digest(normalize(line.strip()).split("#")[0]))
            except ValueError:
                # URLs outside our accepted schemes and ports cannot match.
                continue
    if not hashes:
        raise ValueError("Empty feed")
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text("\n".join(sorted(hashes)),encoding="ascii")
    tmp.replace(PATH)
    feed.clear()
    feed.update(hashes)


async def schedule(net: Network, source: str, feed: set[str]) -> None:
    while True:
        try:
            await refresh(net,source,feed)
        except Exception:
            logging.warning("URLhaus refresh failed, retaining previous snapshot")
        await asyncio.sleep(3600)
