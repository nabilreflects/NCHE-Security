"""Explicitly opt in to lookup of a fixed documentation domain only."""
import asyncio
import os
from shield.engines import Age, Reputation, Certificate
from shield.models import ScanInput
from shield.network import Network
from shield.refresh import refresh
from shield.service import isolated


async def main() -> None:
    if os.getenv("LIVE_SMOKE")!="1":
        print("Disabled")
        return
    net=Network()
    item=ScanInput(url="https://example.com/")
    feed: set[str]=set()
    if os.getenv("URLHAUS_TEXT_URL"):
        try:
            await refresh(net,os.environ["URLHAUS_TEXT_URL"],feed)
            print("URLhaus snapshot loaded",len(feed))
        except Exception:
            print("URLhaus unavailable")
    tests=[Age(net),Certificate(net),Reputation(net,feed,os.getenv("GSB_KEY",""))]
    for engine in tests:
        result=await isolated(engine,item,3)
        print(engine.name,result.verdict,result.latency_ms)


if __name__=="__main__":
    asyncio.run(main())
