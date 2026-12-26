import asyncio
from shield.service import Scanner
from shield.engines import Lexical, PageSignals
from shield.network import Network
from shield.models import ScanInput

def test_shadow() -> None:
    async def run() -> None:
        scanner=Scanner([Lexical(),PageSignals(Network())],lambda _: .5,":memory:")
        try:
            report=await scanner.scan(ScanInput(text="private synthetic marker"))
            assert report.shadow
            assert scanner.db.execute("SELECT verdict,shadow FROM decisions").fetchone()==("UNKNOWN",1)
            assert "private synthetic marker" not in "".join(scanner.db.iterdump())
        finally:
            await scanner.close()
    asyncio.run(run())
