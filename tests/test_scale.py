from datetime import UTC,datetime
from shield.models import Report,Response
from shield.policy import classify

def test_levels() -> None:
    r=Response(verdict="UNKNOWN",scam_probability=.95,confidence=.5,engines_total=7,engines_flagged=0,engines=[],tier2_job_id=None,scanned_at=datetime.now(UTC))
    assert classify(r,.5).scam_scale==0
    r.engines.append(Report(name="lexical_url",verdict="SUSPICIOUS",reasons=["Shortened link"],latency_ms=0))
    assert classify(r,.5).scam_scale==1
    r.engines[0].reasons=["Numeric host"]
    assert classify(r,.99).scam_scale==2
    assert classify(r,.5).scam_scale==3
    r.engines.append(Report(name="message_text",verdict="MALICIOUS",reasons=["Code request"],latency_ms=0))
    assert classify(r,.5).scam_scale==4
    assert classify(r,.5,2).scam_scale==5
    r.engines=r.engines[:1]
    r.engines[0].name="reputation_feeds"
    assert classify(r,.99).scam_scale==4
