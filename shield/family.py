from __future__ import annotations

import asyncio
import hmac
import os
import secrets
import sqlite3
import time
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .delivery import Provider
from .models import digest

WARNING="Never read this code to anyone who calls you."


class Payment(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    amount_cents: int=Field(ge=0,le=10**11)
    kind: Literal["gift card","crypto ATM","wire","bank","card","unknown"]
    first_time: bool=False
    pending: bool=True

    def high(self) -> bool:
        usual=int(os.getenv("USUAL_CENTS","10000"))
        return self.pending and (self.first_time or self.kind in ("gift card","crypto ATM","wire")
            or self.amount_cents>usual*float(os.getenv("AMOUNT_MULTIPLE","3")))


class Family:
    def __init__(self,db: sqlite3.Connection,provider: Provider,secret: bytes,
                 now: Callable[[],float]=time.time) -> None:
        self.db,self.provider,self.secret,self.now=db,provider,secret,now
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS contacts(id TEXT UNIQUE,member TEXT,address TEXT,
            invite TEXT,until REAL,state TEXT,UNIQUE(member,address));
        CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,member TEXT,job TEXT,
            cents INTEGER,kind TEXT,high INTEGER,level INTEGER,status TEXT,decision TEXT,due REAL);
        CREATE TABLE IF NOT EXISTS notices(id TEXT PRIMARY KEY,ref TEXT,member TEXT,
            contact TEXT,started REAL,expires REAL,mac TEXT,tries INTEGER,state TEXT);
        CREATE INDEX IF NOT EXISTS recent ON notices(member,started);
        """)

    async def invite(self,member: str,address: str) -> str:
        address=address.strip().lower()
        cid=secrets.token_hex(12)
        token=secrets.token_urlsafe(32)
        self.db.execute("INSERT INTO contacts VALUES(?,?,?,?,?,?)",
                        (cid,member,address,digest(token),self.now()+86400,"pending"))
        try:
            await self.provider.send(address,"NCHE Security contact invitation. Enter this token on the "
                "trusted contact page to confirm or decline. Reply STOP to opt out. Token "+token)
        except Exception:
            self.remove(member,cid)
            raise ValueError("Delivery failed") from None
        return cid

    def confirm(self,token: str,accept: bool) -> bool:
        return bool(self.db.execute("""UPDATE contacts SET state=?, invite=NULL
            WHERE invite=? AND until>? AND state='pending'""",
            ("confirmed" if accept else "stopped",digest(token),self.now())).rowcount)

    def remove(self,member: str,cid: str) -> None:
        self.db.execute("DELETE FROM contacts WHERE id=? AND member=?",(cid,member))
        self.db.execute("UPDATE notices SET state='revoked',mac=NULL WHERE member=? AND contact=?",
                        (member,cid))

    def stop(self,address: str) -> None:
        for cid,member in self.db.execute("SELECT id,member FROM contacts WHERE address=?",
                                           (address.strip().lower(),)).fetchall():
            self.remove(member,cid)

    def open(self,member: str,payment: Payment,level: int,job: str | None) -> str:
        ref=secrets.token_hex(16)
        self.db.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,0,'REVIEW',NULL,NULL)",
                        (ref,member,job,payment.amount_cents,payment.kind,int(payment.high())))
        self.raise_level(ref,level)
        return ref

    def raise_level(self,ref: str,level: int) -> None:
        row=self.db.execute("SELECT level,high,decision FROM cases WHERE id=?",(ref,)).fetchone()
        if not row or row[0]>=level:
            return
        status="BLOCKED" if level>=5 else "HELD" if level>=3 else "REVIEW"
        notify=level>=4 or (level==3 and row[1])
        due=self.now() if notify and not row[2] else None
        self.db.execute("UPDATE cases SET level=?,status=?,due=coalesce(due,?) WHERE id=?",
                        (level,status,due,ref))

    def mac(self,ident: str,code: str) -> str:
        return hmac.digest(self.secret,(ident+":"+code).encode(),"sha256").hex()

    async def tick(self) -> None:
        now=self.now()
        self.db.execute("UPDATE notices SET state='expired',mac=NULL WHERE expires<=? AND state='sent'",(now,))
        self.db.execute("DELETE FROM contacts WHERE state!='confirmed' AND until<=?",(now,))
        for ref,member,cents,kind,level in self.db.execute(
                "SELECT id,member,cents,kind,level FROM cases WHERE due<=? AND decision IS NULL",(now,)).fetchall():
            recent=self.db.execute("SELECT count(*) FROM notices WHERE member=? AND started>?",
                                   (member,now-3600)).fetchone()[0]
            if level<5 and recent>=3:
                continue
            contact=self.db.execute("""SELECT id,address FROM contacts WHERE member=? AND state='confirmed'
                AND id NOT IN (SELECT contact FROM notices WHERE ref=?) ORDER BY rowid LIMIT 1""",
                (member,ref)).fetchone()
            if not contact:
                continue
            cid,address=contact
            ident=secrets.token_urlsafe(18)
            code=f"{secrets.randbelow(1000000):06d}"
            # Claim the deadline before any await. A process crash cannot release the hold.
            if not self.db.execute("UPDATE cases SET due=? WHERE id=? AND due<=? AND decision IS NULL",
                                   (now+600,ref,now)).rowcount:
                continue
            self.db.execute("INSERT INTO notices VALUES(?,?,?,?,?,?,?,0,'sent')",
                            (ident,ref,member,cid,now,now+600,self.mac(ident,code)))
            body=(f"{member} may be targeted. USD {cents/100:.2f}, {kind}. Scam scale {level}/5. "
                  f"Call them now. {WARNING} After speaking, use the trusted contact page within 10 minutes. "
                  f"Reply STOP to opt out. Reference {ident} Code {code}")
            try:
                await self.provider.send(address,body)
            except Exception:
                self.db.execute("UPDATE notices SET state='failed',mac=NULL WHERE id=?",(ident,))

    def decide(self,ident: str,code: str,choice: str) -> bool:
        if choice not in ("approve","deny","STOP"):
            return False
        d=self.db
        d.execute("BEGIN IMMEDIATE")
        try:
            row=d.execute("""SELECT n.ref,n.mac,n.contact,n.member FROM notices n
                JOIN contacts c ON n.contact=c.id JOIN cases p ON p.id=n.ref
                WHERE n.id=? AND n.expires>? AND n.state='sent' AND n.tries<5
                AND c.state='confirmed' AND p.decision IS NULL""",(ident,self.now())).fetchone()
            if not row:
                return False
            ref,mac,cid,member=row
            if not hmac.compare_digest(mac,self.mac(ident,code)):
                d.execute("UPDATE notices SET tries=tries+1 WHERE id=?",(ident,))
                return False
            if choice=="STOP":
                self.remove(member,cid)
            else:
                d.execute("UPDATE cases SET decision=?,due=NULL WHERE id=?",(choice,ref))
                d.execute("UPDATE notices SET state='used',mac=NULL WHERE ref=?",(ref,))
            return True
        except Exception:
            d.rollback()
            raise
        finally:
            if d.in_transaction:
                d.commit()

    async def worker(self) -> None:
        while True:
            try:
                await self.tick()
            except sqlite3.OperationalError:
                # Never advance a case on a database outage.
                pass
            await asyncio.sleep(2)
