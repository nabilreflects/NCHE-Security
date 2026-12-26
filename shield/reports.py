"""Local private campaign index. Similarity is never proof of identity."""
from __future__ import annotations

import hmac
import re
import secrets
import sqlite3
import time
from collections.abc import Callable
from datetime import UTC,datetime
from typing import Self

from pydantic import BaseModel,ConfigDict,Field,model_validator

from .models import ScanInput,normalize
from .engines import registered

DAY=86400


class Indicators(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    url: str | None=Field(None,max_length=2048)
    text: str | None=Field(None,max_length=5000)
    phone: str | None=Field(None,pattern=r"^\+[1-9][0-9]{7,14}$")
    handle: str | None=Field(None,pattern=r"^[@$]?[a-zA-Z0-9_.-]{2,80}$")
    registrar: str | None=Field(None,min_length=2,max_length=120)

    @model_validator(mode="after")
    def validate_fields(self) -> Self:
        if self.url is not None:
            self.url=normalize(self.url)
        if self.text is not None:
            self.text=ScanInput(text=self.text).text
        if self.registrar:
            self.registrar.encode("utf8")
            if not self.url:
                raise ValueError("URL required")
        if not any([self.url,self.text,self.phone,self.handle]):
            raise ValueError("Indicator required")
        return self


def date(t: int) -> str:
    return datetime.fromtimestamp(t,UTC).date().isoformat()


class Index:
    def __init__(self,db: sqlite3.Connection,key: bytes,now: Callable[[],float]=time.time) -> None:
        self.db,self.key,self.now=db,key,now
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sightings(id TEXT PRIMARY KEY,actor TEXT,day INTEGER,created INTEGER);
        CREATE INDEX IF NOT EXISTS actor_time ON sightings(actor,created);
        CREATE TABLE IF NOT EXISTS features(ref TEXT,kind TEXT,hash TEXT,PRIMARY KEY(ref,kind,hash));
        CREATE INDEX IF NOT EXISTS feature_hash ON features(hash);
        CREATE TABLE IF NOT EXISTS bindings(scan TEXT,hash TEXT,until REAL,PRIMARY KEY(scan,hash));
        CREATE TABLE IF NOT EXISTS appeals(hash TEXT PRIMARY KEY,state TEXT,day INTEGER);
        """)

    def tag(self,k: str,s: str) -> str:
        return hmac.digest(self.key,(k+"\0"+s).encode(),"sha256").hex()

    def features(self,x: Indicators) -> list[tuple[str,str]]:
        pairs=[]
        if x.url:
            host=ScanInput(url=x.url).host
            pairs.extend([("url",x.url.split("#")[0]),("domain",registered(host) or host)])
        if x.text:
            text=" ".join(x.text.casefold().split())
            pairs.append(("message",text))
            words=re.findall(r"\w+",re.sub(r"\d+","#",text))
            pairs.extend(("shingle"," ".join(words[i:i+3])) for i in range(min(len(words)-2,64)))
        for kind in ("phone","handle","registrar"):
            value=getattr(x,kind)
            if value:
                pairs.append((kind,value.lower()))
        return sorted({(k,self.tag(k,s)) for k,s in pairs})

    def exact(self,x: Indicators) -> list[str]:
        return [v for k,v in self.features(x) if k in {"url","message","phone","handle"}]

    def bind(self,scan: str,x: Indicators) -> None:
        self.db.execute("DELETE FROM bindings WHERE until<?",(self.now(),))
        self.db.executemany("INSERT OR REPLACE INTO bindings VALUES(?,?,?)",
                             [(scan,h,self.now()+3700) for h in self.exact(x)])

    def corroboration(self,scan: str) -> int:
        rows=self.db.execute("""SELECT count(DISTINCT s.actor) FROM bindings b
            JOIN features f ON b.hash=f.hash JOIN sightings s ON s.id=f.ref
            WHERE b.scan=? AND b.until>? AND s.created>? AND
            NOT EXISTS(SELECT 1 FROM appeals a WHERE a.hash=b.hash AND state='cleared')
            GROUP BY b.hash""",(scan,self.now(),self.now()-30*DAY))
        return max((r[0] for r in rows),default=0)

    def submit(self,member: str,x: Indicators) -> str:
        actor=self.tag("member",member)
        now=int(self.now())
        if self.db.execute("SELECT count(*) FROM sightings WHERE actor=? AND created>?",
                           (actor,now-3600)).fetchone()[0]>=10:
            raise OverflowError()
        ident=secrets.token_hex(16)
        features=self.features(x)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("INSERT INTO sightings VALUES(?,?,?,?)",(ident,actor,now//DAY*DAY,now))
            self.db.executemany("INSERT INTO features VALUES(?,?,?)",[(ident,k,v) for k,v in features])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return ident

    def packet(self,x: Indicators) -> dict:
        features=self.features(x)
        exact=set(self.exact(x))
        indicators=[]
        clusters: dict[str,set[str]]={}
        timeline: dict[str,set[str]]={}
        shingle_hits: dict[str,int]={}
        terms=sum(k=="shingle" for k,_ in features)
        for kind,h in features:
            rows=self.db.execute("""SELECT s.id,s.actor,s.day,s.created FROM sightings s
                JOIN features f ON s.id=f.ref WHERE f.hash=? AND s.created>? ORDER BY s.created""",
                (h,self.now()-30*DAY)).fetchall()
            if h in exact:
                status=self.db.execute("SELECT state FROM appeals WHERE hash=?",(h,)).fetchone()
                indicators.append(dict(kind=kind,hash=h,seen=len(rows),independent=len({r[1] for r in rows}),
                    first_seen=date(rows[0][2]) if rows else None,last_seen=date(rows[-1][2]) if rows else None,
                    review=status[0] if status else None,
                    decayed_weight=round(sum(2**(-(self.now()-r[3])/(7*DAY)) for r in rows),3)))
                for ref,_,day,_ in rows:
                    timeline.setdefault(date(day),set()).add(ref)
            if kind in ("domain","registrar","handle"):
                clusters[kind]={r[0] for r in rows}
            if kind=="shingle":
                for ref,*_ in rows:
                    shingle_hits[ref]=shingle_hits.get(ref,0)+1
        similar=set()
        for ref,common in shingle_hits.items():
            total=self.db.execute("SELECT count(*) FROM features WHERE ref=? AND kind='shingle'",(ref,)).fetchone()[0]
            if common>=3 and common/(total+terms-common)>=.55:
                similar.add(ref)
        clusters["similar_template"]=similar
        confirmed=max((i["independent"] for i in indicators if i["review"]!="cleared"),default=0)
        return dict(indicators=indicators,timeline={d:len(ids) for d,ids in sorted(timeline.items())},
            clusters={k:len(v) for k,v in clusters.items()},campaign=confirmed>=2,
            destinations={"FTC":"Incident summary and timeline. Add original evidence privately at ReportFraud.ftc.gov.",
            "FBI IC3":"Include transaction identifiers and incident details privately at www.ic3.gov.",
            "Bank":"Use your bank's official fraud channel. Add dates, amounts and transaction references privately."},
            note="Private draft only. No report filed. Hashes are local references. Review before submitting.")

    def appeal(self,x: Indicators) -> None:
        for h in self.exact(x):
            self.db.execute("INSERT OR IGNORE INTO appeals VALUES(?,'pending',?)",
                            (h,int(self.now()//DAY)*DAY))
