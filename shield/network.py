from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
import ssl
from dataclasses import dataclass
from typing import Any, AsyncIterator
from urllib.parse import urljoin, urlsplit

from .models import normalize

LIMIT = 1_000_000
DENY = tuple(map(ipaddress.ip_network, (
    "168.63.129.16/32", "100.64.0.0/10", "192.0.0.0/24", "64:ff9b::/96",
    "64:ff9b:1::/48", "2001::/23", "2002::/16", "::ffff:0:0/96",
)))
TLS = ssl.create_default_context()


class Blocked(ValueError):
    pass


def check(address: str) -> str:
    ip = ipaddress.ip_address(address)
    if ((ip.version == 6 and ip not in ipaddress.ip_network("2000::/3"))
            or not ip.is_global or ip.is_multicast or ip.is_reserved or "%" in address
            or any(ip in net for net in DENY)):
        raise Blocked("Destination prohibited")
    return str(ip)


async def resolve(host: str, port: int) -> str:
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".invalid")):
        raise Blocked("Local name")
    records = await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    )
    addresses = [check(str(record[4][0])) for record in records]
    if not addresses:
        raise Blocked("No address")
    return addresses[0]


@dataclass
class Page:
    hops: list[str]
    body: bytes
    status: int = 200


async def bounded(chunks: AsyncIterator[bytes], length: str | None) -> bytes:
    if length and int(length) > LIMIT:
        raise Blocked("Oversized")
    data = bytearray()
    async for chunk in chunks:
        if len(data) + len(chunk) > LIMIT:
            raise Blocked("Oversized")
        data.extend(chunk)
    return bytes(data)


class Network:
    async def request(self, url: str, ip: str, payload: dict[str, Any] | None
                      ) -> tuple[int, str | None, bytes]:
        import httpx

        u = urlsplit(url)
        literal = f"[{ip}]" if ":" in ip else ip
        target = u._replace(netloc=literal, fragment="").geturl()
        headers = {"Host": u.netloc, "User-Agent": "NCHESecurity/1.0",
                   "Accept-Encoding": "identity"}
        # A single transport call has no redirect, credential, proxy or cookie policy.
        req = httpx.Request("POST" if payload else "GET", target, headers=headers,
                            json=payload, extensions={"sni_hostname": u.hostname,
                            "timeout": dict.fromkeys(("connect","read","write","pool"), 3.0)})
        async with httpx.AsyncHTTPTransport(verify=TLS, trust_env=False) as transport:
            response = await transport.handle_async_request(req)
            try:
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise Blocked("Encoding refused")
                body = await bounded(response.aiter_raw(), response.headers.get("content-length"))
                return response.status_code, response.headers.get("location"), body
            finally:
                await response.aclose()

    async def fetch(self, url: str, *, payload: dict[str, Any] | None = None,
                    provider: bool = False) -> Page:
        async with asyncio.timeout(3):
            hops: list[str] = []
            remaining = LIMIT
            for _ in range(6):
                url = normalize(url)
                u = urlsplit(url)
                if provider and u.scheme != "https":
                    raise Blocked("Insecure provider")
                ip = await resolve(u.hostname or "", 443 if u.scheme == "https" else 80)
                hops.append(url)
                status, location, body = await self.request(url, ip, payload)
                remaining -= len(body)
                if remaining < 0:
                    raise Blocked("Chain too large")
                if status not in (301, 302, 303, 307, 308):
                    return Page(hops, body, status)
                if payload or not location or (provider and 'urlhaus' in u.netloc):
                    raise Blocked("Unexpected redirect")
                url = urljoin(url, location)
            raise Blocked("Redirect limit")

    async def lookup(self, url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        page = await self.fetch(url, payload=payload, provider=True)
        if page.status != 200:
            raise ValueError("Provider unavailable")
        result = json.loads(page.body)
        if not isinstance(result, dict):
            raise ValueError("Invalid response")
        return result

    async def certificate(self, host: str) -> dict[str, Any]:
        async with asyncio.timeout(3):
            ip = await resolve(host, 443)
            _, writer = await asyncio.open_connection(ip, 443, ssl=TLS, server_hostname=host)
            try:
                return writer.get_extra_info("peercert")
            finally:
                writer.close()
