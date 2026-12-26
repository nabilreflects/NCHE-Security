from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from datetime import datetime
from typing import Literal, Self
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalize(url: str) -> str:
    url.encode("utf8")
    if len(url) > 2048 or re.search(r"[\s\x00-\x1f\x7f\\]", url):
        raise ValueError("Invalid URL")
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None:
        raise ValueError("Invalid authority")
    host = u.hostname.removesuffix(".").encode("idna").decode().lower()
    if "%" in host or u.port not in (None, 443 if u.scheme == "https" else 80):
        raise ValueError("Invalid port or zone")
    if u.netloc.startswith("[") and not re.fullmatch(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", u.netloc):
        raise ValueError("Invalid bracketed host")
    if ":" in host:
        host = f"[{ipaddress.IPv6Address(host)}]"
    elif len(host) > 253 or any(
        not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x)
        for x in host.split(".")
    ):
        raise ValueError("Invalid host")
    result = urlunsplit((u.scheme, host, u.path or "/", u.query, u.fragment))
    if len(result) > 2048:
        raise ValueError("URL too long")
    return result


class ScanInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str | None = Field(None, max_length=2048)
    text: str | None = Field(None, max_length=5000)
    phone: str | None = Field(None,pattern=r"^\+[1-9][0-9]{7,14}$")
    handle: str | None = Field(None,pattern=r"^[@$]?[a-zA-Z0-9_.-]{2,80}$")

    @model_validator(mode="after")
    def validate_input(self) -> Self:
        if self.url is not None:
            self.url = normalize(self.url)
        if self.text is not None:
            self.text = self.text.strip()
            self.text.encode("utf8")
            if not self.text or "\x00" in self.text:
                raise ValueError("Invalid message")
        if not any((self.url,self.text,self.phone,self.handle)):
            raise ValueError("Missing input")
        return self

    @property
    def host(self) -> str:
        return urlsplit(self.url or "").hostname or ""

    @property
    def key(self) -> str:
        return digest(json.dumps([self.url, self.text, self.phone, self.handle]))


class EngineResult(BaseModel):
    verdict: Literal["CLEAN", "SUSPICIOUS", "MALICIOUS", "ABSTAIN"]
    log_odds: float = Field(allow_inf_nan=False)
    reasons: list[str]
    latency_ms: int = 0


class Report(BaseModel):
    name: str
    verdict: Literal["CLEAN", "SUSPICIOUS", "MALICIOUS", "ABSTAIN"]
    reasons: list[str]
    latency_ms: int


class Response(BaseModel):
    verdict: Literal["UNKNOWN", "LIKELY_SCAM", "SUSPICIOUS", "NO_RED_FLAGS"]
    scam_probability: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    engines_flagged: int
    engines_total: int
    engines: list[Report]
    tier2_job_id: str | None
    scanned_at: datetime
    shadow: bool = True
    scam_scale: int = Field(0,ge=0,le=5)
    scale_reasons: list[str] = Field(default_factory=list)
    action: str = 'NONE'
