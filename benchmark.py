"""Fixed loopback-only integration benchmark. No user input or production guard exceptions."""
import asyncio
import contextlib
import math
import os
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

import httpx
from shield.engines import Age,Certificate,Reputation,Redirect,PageSignals,registered
from shield.network import Network, bounded, Blocked, TLS
from shield.models import ScanInput
from shield.service import Scanner, isolated
from shield.training import train


async def serve(reader: asyncio.StreamReader,writer: asyncio.StreamWriter) -> None:
    try:
        head=await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"),3)
        path=head.split()[1].split(b"?")[0]
        status,extra,body=200,b"",b"OK"
        if path==b"/slow":
            await asyncio.sleep(1.8)
        elif path==b"/fail":
            status=503
        elif path==b"/redirect":
            status,extra=302,b"Location: http://next.example.com/ok\r\n"
        elif path==b"/large":
            body=bytes(1000001)
        elif path==b"/rdap":
            body=b'{"events":[{"eventAction":"registration","eventDate":"2010-01-01T00:00:00Z"}]}'
        writer.write(f"HTTP/1.1 {status} Test\r\nConnection: close\r\nContent-Length: {len(body)}\r\n".encode()+extra+b"\r\n"+body)
        await writer.drain()
    except (ConnectionError,asyncio.TimeoutError,asyncio.IncompleteReadError):
        pass
    finally:
        writer.close()
        with contextlib.suppress(ConnectionError):
            await writer.wait_closed()


async def fixed(host: str,port: int) -> str:
    if host not in {"bench.example.com","next.example.com","rdap.org"}:
        raise Blocked("Unexpected benchmark host")
    return "127.0.0.1"


class Local(Network):
    def __init__(self,port: int) -> None:
        self.port=port

    async def request(self,url: str,ip: str,payload: dict | None) -> tuple[int,str | None,bytes]:
        u=urlsplit(url)
        path="/rdap" if u.hostname=="rdap.org" else u.path
        if ip!="127.0.0.1" or path not in ("/rdap","/slow","/fail","/redirect","/large","/ok"):
            raise Blocked("Unexpected benchmark path")
        async with httpx.AsyncClient(verify=TLS,trust_env=False,timeout=3) as client:
            async with client.stream("GET",f"http://127.0.0.1:{self.port}{path}") as r:
                data=await bounded(r.aiter_raw(),r.headers.get("content-length"))
                return r.status_code,r.headers.get("location"),data


async def main() -> None:
    local,cal=await train()
    registered("example.com")
    server=await asyncio.start_server(serve,"127.0.0.1",0)
    net=Local(server.sockets[0].getsockname()[1])
    engines=local+[Age(net),Certificate(net),Reputation(net,set()),Redirect(net),PageSignals(net)]
    results={k:[] for k in ("Tier 0","Tier 1","Combined","Cache")}
    async with server:
        with tempfile.TemporaryDirectory() as folder,patch("shield.network.resolve",fixed):
            scanner=Scanner(engines,cal,Path(folder)/"bench.db")
            try:
                for i,kind in enumerate(["ok","redirect","large","fail","slow"]*10):
                    item=ScanInput(url=f"http://bench.example.com/{kind}?sample={i}",text="Synthetic notice")
                    start=time.perf_counter()
                    await asyncio.gather(*(isolated(e,item,.05) for e in local))
                    results["Tier 0"].append(1000*(time.perf_counter()-start))
                    start=time.perf_counter()
                    report=await scanner.scan(item)
                    results["Combined"].append(1000*(time.perf_counter()-start))
                    results["Tier 1"].append(max(e.latency_ms for e in report.engines[3:]))
                    assert report.engines[3].verdict=="CLEAN"
                    redirect=report.engines[6]
                    assert redirect.verdict=={"ok":"CLEAN","redirect":"SUSPICIOUS"}.get(kind,"ABSTAIN")
                    if kind=="slow":
                        assert "Timeout" in redirect.reasons
                    if kind=="large":
                        assert "Blocked by network policy" in redirect.reasons
                    start=time.perf_counter()
                    cached=await scanner.scan(item)
                    results["Cache"].append(1000*(time.perf_counter()-start))
                    assert report==cached
            finally:
                await scanner.close()
    lines=["# Local HTTP timing (ms)","","Stage | N | p50 | p95 | p99 | maximum","---|---|---|---|---|---"]
    failed=[]
    for name,samples in results.items():
        values=sorted(samples)
        median,p95,p99=[values[math.ceil(q*len(values))-1] for q in (.5,.95,.99)]
        lines.append(f"{name} | {len(values)} | {median:.3f} | {p95:.3f} | {p99:.3f} | {max(values):.3f}")
        if (name=="Tier 0" and p95>=50) or (name=="Combined" and p95>=2000) or (name=="Cache" and max(values)>=50):
            failed.append(name)
    print("\n".join(lines))
    Path("TIMING.md").write_text("\n".join(lines)+"\n")
    if failed:
        raise SystemExit("Missed latency gates "+str(failed))


if __name__=="__main__":
    asyncio.run(main())

