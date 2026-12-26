import sqlite3
from fastapi import FastAPI
import asyncio
import httpx
from shield.history import router,initialize
from shield.reports import Index,DAY


def test_shared_history() -> None:
    asyncio.run(check_history())


async def check_history() -> None:
    now=[1770000000]
    db=sqlite3.connect(":memory:",check_same_thread=False,isolation_level=None)
    app=FastAPI()
    app.include_router(router)
    index=app.state.index=Index(db,b"demo",lambda:now[0])
    initialize(index)
    query={"scope":"a"*64,"browser":"b"*32}
    issue=dict(query,issue="missing",outcome="open")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://service.test") as c:
        assert (await c.post("/community",json=issue)).status_code==403
        c.headers.update({"X-NCHE":"reviews"})
        async def get(data: dict) -> list:
            return (await c.post("/community",json=data)).json()["reviews"]
        assert not (await get(query))
        assert (await get(issue))[0]["mine"]
        assert len((await get(issue)))==1
        assert not (await get(dict(query,browser="f"*32)))[0]["mine"]
        assert not (await get(dict(query,scope="e"*64)))
        assert (await get(dict(issue,outcome="resolved")))[0]["outcome"]=="resolved"
        assert len((await get(dict(issue,browser="f"*32))))==2
        assert (await c.post("/community",json=dict(issue,text="private"))).status_code==422
        assert (await c.post("/community",json=dict(issue,issue="anything"))).status_code==422
        assert "b"*32 not in str(db.execute("select * from shop_reviews").fetchall())
        for i in range(9):
            (await get(dict(issue,scope=str(i)*64)))
        assert (await c.post("/community",json=issue)).status_code==429
        now[0]+=31*DAY
        assert (await get(query))==[]
    db.close()
