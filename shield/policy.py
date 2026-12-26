import json
from functools import cache
from pathlib import Path

POLICY = Path(__file__).resolve().parents[1]/"data"/"policy.json"


@cache
def threshold() -> float:
    return float(json.loads(POLICY.read_text())["threshold"])


def hold(p: float, flags: int, limit: float) -> bool:
    return flags > 0 and p >= limit

from .models import Response

WEAK={"Cautionary wording","Urgency","Threat","Hyphenated host","Many subdomains","Shortened link",
      "Missing HTTPS","Certificate issued within seven days","Higher-risk suffix"}


def strong(reasons: list[str]) -> bool:
    return bool(set(reasons)-WEAK)


def classify(r: Response,limit: float,reports: int=0) -> Response:
    hits=[e for e in r.engines if e.verdict in ("MALICIOUS","SUSPICIOUS")]
    signals=[e.name for e in hits if strong(e.reasons)]
    feed="reputation_feeds" in signals
    p=r.scam_probability
    level=0
    why=["No signals from responding engines"]
    if hits or reports:
        level=1
        why=[f"{len(hits)} engines flagged, {len(signals)} substantive"]
        if signals or len(hits)>1 or reports:
            level=2
        if hold(p,len(signals),limit):
            level=3
            why.append(f"Estimate meets hold threshold {limit:.0%}")
        if feed or (level==3 and len(signals)>=2 and p>=.7):
            level=4
            why.append("Known indicator" if feed else "Multiple substantive engine signals")
        if reports:
            why.append(f"{reports} distinct recent reporters")
        if reports>=2:
            level=5
    r.scam_scale=level
    r.scale_reasons=why
    r.action=("BLOCK" if level==5 else "HOLD" if level>=3 else "VERIFY" if level==2 else "NONE")
    return r
