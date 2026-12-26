from __future__ import annotations

import asyncio
import sqlite3
import os
from collections.abc import Callable
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from .engines import Engine, abstain
from .models import EngineResult, Report, Response, ScanInput
from .network import Blocked
from .policy import threshold, classify
from .training import Calibration, evidence, logit


async def isolated(engine: Engine, item: ScanInput, timeout: float) -> EngineResult:
    start = time.perf_counter()
    try:
        async with asyncio.timeout(timeout):
            out = await engine.scan(item)
    except TimeoutError:
        out = abstain("Timeout")
    except Blocked:
        out = abstain("Blocked by network policy")
    except Exception:
        out = abstain("Engine unavailable")
    elapsed = time.perf_counter()-start
    if elapsed > timeout:
        out = abstain("Timeout")
    out.latency_ms = round(elapsed*1000)
    return out


class Scanner:
    def __init__(self, engines: list[Engine], calibrate: Calibration,
                 path: str | Path, prior: float = 0.02) -> None:
        self.engines = engines
        self.limit = threshold()
        self.shadow = os.getenv("SHIELD_SHADOW","1") != "0"
        self.on_result: Callable[[Response,str],None] | None = None
        self.calibrate = calibrate
        self.prior = logit(prior)
        self.tasks: set[asyncio.Task[None]] = set()
        self.db = sqlite3.connect(path, timeout=0.05, isolation_level=None)
        old=self.db.execute("PRAGMA user_version").fetchone()[0]
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS decisions(hash TEXT, timestamp REAL, verdict TEXT,
                probability REAL, level INTEGER, shadow INTEGER);
            PRAGMA user_version=2;
            CREATE TABLE IF NOT EXISTS scans(
                hash TEXT PRIMARY KEY, expires REAL, initial TEXT, job TEXT UNIQUE, final TEXT);
            CREATE INDEX IF NOT EXISTS expiry ON scans(expires);
            CREATE TABLE IF NOT EXISTS logs(hash TEXT, timestamp REAL, cache_hit INTEGER);
            CREATE INDEX IF NOT EXISTS logged ON logs(timestamp);
        """)

        if old!=2:
            self.db.execute("DELETE FROM scans")

    def aggregate(self, results: list[EngineResult], job: str | None) -> Response:
        count = len(results)
        engines = self.engines[:count]
        answered = sum(r.verdict != "ABSTAIN" for r in results)
        probability = self.calibrate(self.prior + evidence(engines,results))
        verdict = ("UNKNOWN" if answered < 3 else "LIKELY_SCAM" if probability >= .7
                   else "SUSPICIOUS" if probability >= .3 else "NO_RED_FLAGS")
        return classify(Response(verdict=verdict, scam_probability=probability,
                        confidence=answered/len(self.engines),
                        engines_flagged=sum(r.verdict in ("SUSPICIOUS","MALICIOUS") for r in results),
                        engines_total=count, tier2_job_id=job, scanned_at=datetime.now(UTC),
                        engines=[Report(name=e.name, **r.model_dump(exclude={"log_odds"}))
                                 for e,r in zip(engines,results,strict=True)]),self.limit)

    def record(self, report: Response, key: str) -> Response:
        classify(report,self.limit)
        report.shadow=self.shadow
        if self.on_result:
            self.on_result(report,key)
        self.db.execute("INSERT INTO decisions VALUES(?,?,?,?,?,?)",
            (key,time.time(),report.verdict,report.scam_probability,report.scam_scale,int(self.shadow)))
        return report

    async def scan(self, item: ScanInput) -> Response:
        key, now = item.key, time.time()
        row = self.db.execute("SELECT initial FROM scans WHERE hash=? AND expires>?",
                              (key,now)).fetchone()
        self.db.execute("INSERT INTO logs VALUES(?,?,?)",(key,now,int(bool(row))))
        if row:
            return self.record(Response.model_validate_json(row[0]),key)
        results = list(await asyncio.gather(*(
            isolated(e,item,0.05 if i < 3 else 1.5)
            for i,e in enumerate(self.engines[:-1])
        )))
        job = uuid.uuid4().hex if item.url else None
        report = self.aggregate(results,job)
        # Preserve the first job if two requests for the same input raced.
        self.db.execute("DELETE FROM scans WHERE expires<=?",(now,))
        self.db.execute("DELETE FROM decisions WHERE timestamp<?",(now-86400*7,))
        self.db.execute("DELETE FROM logs WHERE timestamp<?",(now-86400*7,))
        inserted = self.db.execute("INSERT OR IGNORE INTO scans VALUES(?,?,?,?,NULL)",
                                   (key,now+3600,report.model_dump_json(),job))
        if not inserted.rowcount:
            return self.record(Response.model_validate_json(self.db.execute(
                "SELECT initial FROM scans WHERE hash=?",(key,)).fetchone()[0]),key)
        self.record(report,key)
        if job:
            task = asyncio.create_task(self.finish(ScanInput(url=item.url), results, job,key))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return report

    async def finish(self, item: ScanInput, results: list[EngineResult], job: str,key: str) -> None:
        last = await isolated(self.engines[-1],item,3.2)
        final = self.aggregate(results+[last],job)
        self.record(final,key)
        self.db.execute("UPDATE scans SET final=? WHERE job=?",(final.model_dump_json(),job))

    def poll(self, job: str) -> Response | None:
        row = self.db.execute("SELECT final,hash FROM scans WHERE job=? AND expires>?",
                              (job,time.time())).fetchone()
        if not row:
            raise KeyError(job)
        if not row[0]:
            return None
        report=Response.model_validate_json(row[0])
        report.shadow=self.shadow
        if self.on_result:
            self.on_result(report,row[1])
        return report

    async def close(self) -> None:
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True)
        self.db.close()
