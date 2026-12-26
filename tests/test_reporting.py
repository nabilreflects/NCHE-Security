import asyncio
import json
import logging
import sqlite3
from unittest.mock import patch
import httpx
import pytest
from shield.api import app
from shield.reports import DAY, Index, Indicators


def test_clusters_expiry_and_abuse() -> None:
    db=sqlite3.connect(":memory:",isolation_level=None)
    now=100000000.
    index=Index(db,b"a"*32,lambda:now)
    x=Indicators(url="https://a.test.invalid/t",handle="@marker",phone="+12025550191",
                 text="this is a unique synthetic sample marker 412",registrar="Example")
    try:
        index.bind("k",x)
        for _ in range(10):
            index.submit("alice",x)
        with pytest.raises(OverflowError):
            index.submit("alice",x)
        assert index.corroboration("k")==1
        index.submit("bob",x)
        packet=index.packet(x)
        assert packet["campaign"] and index.corroboration("k")==2
        assert all(v==11 for v in packet["clusters"].values())
        assert index.packet(Indicators(text="this is a unique synthetic sample marker 790"))["clusters"]["similar_template"]==11
        assert all(i["seen"]==11 and i["independent"]==2 for i in packet["indicators"])
        dump="".join(db.iterdump())+json.dumps(packet)
        for value in ("@marker","12025550191","unique synthetic","a.test.invalid","alice"):
            assert value not in dump
        index.appeal(x)
        db.execute("UPDATE appeals SET state='cleared'")
        assert index.corroboration("k")==0
        now+=31*DAY
        assert not index.packet(x)["campaign"]
        assert not index.packet(x)["timeline"]
    finally:
        db.close()


def test_authenticated_workflow(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        keys={"a"*32:"Alice","b"*32:"Bob"}
        data={"text":"private_synthetic_marker","handle":"@synthetic_person"}
        with patch.dict("os.environ",{"SCAN_DB":":memory:","SHIELD_KEYS":json.dumps(keys),
             "SHIELD_SHADOW":"0","ALERT_SECRET":"z"*32,"INDICATOR_SECRET":"y"*32,"URLHAUS_TEXT_URL":"","DELIVERY":"mock","GSB_KEY":""}):
            async with app.router.lifespan_context(app),httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app,client=("192.0.2.23",9000)),base_url="http://test") as c:
                assert (await c.post("/reports",json=data)).status_code==401
                c.headers["authorization"]="Bearer "+"a"*32
                assert (await c.post("/contacts",json={"email":"test@example.invalid"})).status_code==200
                inbox=app.state.family.provider.inbox
                token=inbox.pop()[1].split()[-1]
                assert (await c.post("/consent",json={"token":token,"accept":True})).json()["recorded"]
                await c.post("/reports",json=data)
                assert (await c.post("/scan",json=data)).json()["scam_scale"]<5
                c.headers["authorization"]="Bearer "+"b"*32
                await c.post("/reports",json=data)
                c.headers["authorization"]="Bearer "+"a"*32
                out=(await c.post("/payments",json={"item":data,"payment":{"kind":"wire","amount_cents":300}})).json()
                assert out["state"]["status"]=="BLOCKED"
                await app.state.family.tick()
                msg=inbox[-1][1]
                assert data["text"] not in msg and data["handle"] not in msg
                ref,code=msg.split()[-3],msg.split()[-1]
                assert (await c.post("/decision",json={"reference":ref,"code":code,"decision":"approve","spoke":True})).json()["recorded"]
                assert (await c.get("/payments/"+out["case_id"])).json()["status"]=="BLOCKED"
                for secret in (data["text"],data["handle"],token,code,"test@example.invalid","a"*32):
                    assert secret not in caplog.text
    with caplog.at_level(logging.INFO):
        asyncio.run(run())
