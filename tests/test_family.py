import asyncio
import sqlite3
import unittest
from unittest.mock import AsyncMock
from shield.family import Family, Payment, WARNING
from shield.delivery import Mock


class AlertTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.clock=100000.
        self.db=sqlite3.connect(":memory:",isolation_level=None)
        self.addCleanup(self.db.close)
        self.m=Mock()
        self.f=Family(self.db,self.m,b"x"*32,lambda:self.clock)
        self.payment=Payment(amount_cents=5000,kind="wire")
        self.cid=await self.add("a")

    async def add(self,name: str) -> str:
        cid=await self.f.invite("Member",name+"@example.invalid")
        token=self.m.inbox.pop()[1].split()[-1]
        assert self.f.confirm(token,True) and not self.f.confirm(token,True)
        return cid

    def code(self) -> tuple[str,str]:
        msg=self.m.inbox[-1][1]
        assert WARNING in msg and "http" not in msg and "USD 50.00" in msg
        return msg.split()[-3],msg.split()[-1]

    async def test_trigger_consent_and_stop(self) -> None:
        for kind in ("wire","gift card","crypto ATM"):
            assert Payment(kind=kind,amount_cents=1).high()
        assert Payment(kind="card",amount_cents=100000).high()
        assert Payment(kind="card",amount_cents=1,first_time=True).high()
        self.f.open("Member",Payment(amount_cents=1,kind="bank"),3,None)
        self.f.open("Member",self.payment,2,None)
        await self.f.tick()
        assert not self.m.inbox
        self.f.open("Member",self.payment,3,None)
        await self.f.tick()
        ident,code=self.code()
        self.f.stop("a@example.invalid")
        assert not self.f.decide(ident,code,"approve")
        await self.f.invite("Member","b@example.invalid")
        self.m.inbox.clear()
        self.f.open("Member",self.payment,4,None)
        await self.f.tick()
        assert not self.m.inbox

    async def test_expiry_and_escalation(self) -> None:
        await self.add("b")
        self.f.open("Member",self.payment,4,None)
        await self.f.tick()
        ident,code=self.code()
        self.clock+=600
        assert not self.f.decide(ident,code,"approve")
        await self.f.tick()
        assert self.m.inbox[-1][0]=="b@example.invalid"
        assert self.f.decide(*self.code(),"deny")
        assert self.db.execute("SELECT status FROM cases").fetchone()[0]=="HELD"

    async def test_attempts_replay_hold(self) -> None:
        for lock in (False,True):
            self.f.open("Member",self.payment,4,None)
            await self.f.tick()
            ident,code=self.code()
            assert len(code)==6 and code.isdigit()
            assert self.db.execute("SELECT mac FROM notices WHERE id=?",(ident,)).fetchone()[0]!=code
            if lock:
                for _ in range(5):
                    assert not self.f.decide(ident,str((int(code)+1)%1000000).zfill(6),"approve")
            assert self.f.decide(ident,code,"approve") != lock
            assert not self.f.decide(ident,code,"deny")
        assert all(r[0]=="HELD" for r in self.db.execute("SELECT status FROM cases"))

    async def test_cooldown(self) -> None:
        for level in [4,4,4,4,5]:
            self.f.open("Member",self.payment,level,None)
        await self.f.tick()
        assert len(self.m.inbox)==4 and "5/5" in self.m.inbox[-1][1]
        self.clock+=3600
        await self.f.tick()
        assert len(self.m.inbox)==5

    async def test_failure_and_removal(self) -> None:
        self.m.send=AsyncMock(side_effect=OSError())
        self.f.open("Member",self.payment,4,None)
        await self.f.tick()
        assert self.db.execute("SELECT state FROM notices").fetchone()[0]=="failed"
        self.f.remove("Member",self.cid)
        assert self.db.execute("SELECT status FROM cases").fetchone()[0]=="HELD"
