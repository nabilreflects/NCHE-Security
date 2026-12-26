from __future__ import annotations

import asyncio
import ipaddress
from functools import cache
import re
import ssl
import time
import unicodedata
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit

from .models import EngineResult, ScanInput, digest
from .network import Network, Page


def abstain(reason: str = "Not applicable") -> EngineResult:
    return EngineResult(verdict="ABSTAIN", log_odds=0, reasons=[reason])


def result(reasons: list[str], score: float) -> EngineResult:
    return EngineResult(verdict=("MALICIOUS" if score >= 5 else
                                 "SUSPICIOUS" if reasons else "CLEAN"),
                        log_odds=score, reasons=reasons)


class Engine(ABC):
    name: str
    weight: float = 1.0

    @abstractmethod
    async def scan(self, input: ScanInput) -> EngineResult: ...


def is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def belongs(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


class Lexical(Engine):
    name = "lexical_url"
    weight = 0.85

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.url:
            return abstain()
        h = input.host
        tests = [
            (is_ip(h) or bool(re.fullmatch(r"[0-9.]+", h)), "Numeric host", 2.0),
            ("@" in input.url, "At sign in URL", 1.2),
            ("xn--" in h, "Punycode label", 1.5),
            (any(belongs(h, d) for d in ("bit.ly","t.co","tinyurl.com","is.gd")),
             "Shortened link", 0.06),
            (h.count(".") >= 4, "Many subdomains", 0.05),
            ("-" in h, "Hyphenated host", 0.04),
            (h.endswith((".top",".xyz",".click",".zip")), "Higher-risk suffix", 1.0),
            (input.url.startswith("http:"), "Missing HTTPS", 0.8),
        ]
        return result([r for ok,r,_ in tests if ok], sum(w for ok,_,w in tests if ok))


def distance(a: str, b: str) -> int:
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1]+1, row[j]+1, row[j-1]+(x != y)))
        row = nxt
    return row[-1]


class Brand(Engine):
    name = "brand_impersonation"
    domains = ("paypal.com","amazon.com","apple.com","google.com","microsoft.com",
               "venmo.com","chase.com","stripe.com","cash.app","zellepay.com")

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.url:
            return abstain()
        try:
            decoded = input.host.encode("ascii").decode("idna")
        except UnicodeError:
            decoded = input.host
        skeleton = decoded.translate(str.maketrans("аеросухіӏαο","aepocyxi lao".replace(" ","")))
        for domain in self.domains:
            if belongs(input.host, domain):
                continue
            brand = {"cash.app":"cashapp","zellepay.com":"zelle"}.get(domain, domain.split(".")[0])
            for token in re.split("[.-]", skeleton):
                if brand in token or (abs(len(token)-len(brand)) <= 1 and distance(token, brand) <= 1):
                    return result(["Protected brand on unofficial host"], 4.2)
        return result([], 0)


# A threatened loss coupled with an instruction carries more weight than a reminder.
LOSS = r"\b(?:disconnect(?:ed|ion)?|cut[ -]?off|suspension|deactivat(?:e|ed|ion)|block(?:ed|ing)?|freeze|termination|penalt(?:y|ies))\b"
DEMAND = r"\b(?:pay now|pay immediately|click|tap|verify|update|submit|confirm|call now|contact immediately|pay (?:at|via|using)|make payment|follow the link)\b"
RULES = (
    (LOSS + r".{0,110}" + DEMAND + "|" + DEMAND + r".{0,110}" + LOSS, "Demand linked to a threatened loss", 2.2),
    (r"\b(urgent|immediately|today only|right now|within \d+ minutes|act now)\b", "Urgency", 1.2),
    (r"\b(secret|confidential|between us|tell nobody|do not tell|don't tell)\b", "Secrecy", 1.6),
    (r"\b(send|pay|buy|purchase|transfer|need|demand|wire)\b.{0,60}\b(gift cards?|crypto|bitcoin|wire|money|funds)\b|\bwire transfer\b", "Payment demand", 2.6),
    (r"\b(share|send|read|give|forward|confirm|provide|tell)\b.{0,45}\b(code|otp|pin|passcode)\b", "Code request", 3.0),
    (r"\b(arrest|lawsuit|suspended|locked|police|legal action|penalty|closed|freeze)\b", "Threat", 1.6),
    (r"\b(mom|dad|son|daughter|grandson|sister|brother|family)\b.{0,60}\b(emergency|hospital|jail|accident|stranded|bail)\b", "Family emergency", 2.2),
)


class Message(Engine):
    name = "message_text"

    def __init__(self, predict: Callable[[str], float]) -> None:
        self.predict = predict

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.text:
            return abstain()
        original = " ".join(unicodedata.normalize("NFKC",input.text).casefold().split())
        text = re.sub(r"[a-z0-9@]+", lambda m: m[0].translate(str.maketrans("01@","oia"))
                      if re.search("[a-z]",m[0]) else m[0],original)
        text, advice = re.subn(r"\b(never|do not|don't) (share|send|give|tell|provide|forward|click|tap|verify|confirm)\b","",text)
        text = re.sub(r"\bwire transfer (completed|received|posted)\b","transaction completed",text)
        hits = [(r,w) for pattern,r,w in RULES if re.search(pattern,text)]
        reasons = [r for r,_ in hits]
        margin = self.predict(original)
        if re.search(r"\b(manda dinero|env[ií]ame el c[oó]digo|paga con (?:bitcoin|criptomonedas)|pay with btc|(?:pass along|relay).{0,26}(?:passcode|access digits))\b",text):
            hits.append(("Payment or access request",2.8))
            reasons.append(hits[-1][0])
        if margin > 0.12:
            reasons.append("Text classifier flagged wording")
        score = sum(w if w>=2 else w*.18 for _,w in hits)
        if not any(w>=2 for _,w in hits) and (advice or re.search(
                r"\b(no action|official app|number on your card|avoid (?:sharing|sending|giving|disclosing)|outage|delivery app|reschedule)\b",text)):
            score -= 1.5
            # Treat classifier-only hits in explicit safety advice as weak evidence.
            if "Text classifier flagged wording" in reasons:
                reasons.remove("Text classifier flagged wording")
                reasons.append("Cautionary wording")
        return result(reasons, score + max(-3, min(3, margin)))


class Remote(Engine):
    def __init__(self, net: Network) -> None:
        self.net = net


class Age(Remote):
    name = "domain_age_rdap"

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.host or is_ip(input.host) or '.' not in input.host:
            return abstain()
        domain = registered(input.host)
        if not domain:
            return abstain("Registration domain unavailable")
        record = await self.net.lookup("https://rdap.org/domain/" + domain)
        for event in record.get("events", []):
            if event["eventAction"] == "registration":
                days = (datetime.now(UTC)-datetime.fromisoformat(event["eventDate"])).days
                if 0 <= days < 30:
                    return result(["Registered within 30 days"], 2.5 if days < 7 else 1.2)
                if days >= 30:
                    return result([], 0)
        return abstain("No registration date")


@cache
def extractor() -> Callable[[str], object]:
    import tldextract
    return tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


def registered(host: str) -> str:
    return str(getattr(extractor()(host), 'top_domain_under_public_suffix'))


class Certificate(Remote):
    name = "tls_cert"

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.url or not input.url.startswith("https:"):
            return abstain()
        try:
            cert = await self.net.certificate(input.host)
        except ssl.SSLCertVerificationError as exc:
            reason = "Hostname mismatch" if exc.verify_code in (62,64) else "Certificate validation failed"
            return result([reason], 2.0)
        reasons = []
        if time.time() - ssl.cert_time_to_seconds(cert["notBefore"]) < 7*86400:
            reasons.append("Certificate issued within seven days")
        if not cert.get("issuer") or cert["issuer"] == cert.get("subject"):
            reasons.append("Missing or self-issued issuer")
        return result(reasons, len(reasons)*0.6)


class Reputation(Remote):
    name = "reputation_feeds"

    def __init__(self, net: Network, feed: set[str], key: str = "") -> None:
        super().__init__(net)
        self.feed, self.key = feed, key

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.url:
            return abstain()
        url = input.url.split("#")[0]
        if digest(url) in self.feed:
            return result(["URLhaus match"], 10)
        if input.host.endswith(".invalid"):
            return abstain("Reserved example domain")
        if self.key:
            endpoint = "https://safebrowsing.googleapis.com/v4/threatMatches:find?"
            data = await self.net.lookup(endpoint + urlencode({"key":self.key}), {
                "client":{"clientId":"paymentshield","clientVersion":"1.0"},
                "threatInfo":{"threatTypes":["MALWARE","SOCIAL_ENGINEERING","UNWANTED_SOFTWARE"],
                "platformTypes":["ANY_PLATFORM"],"threatEntryTypes":["URL"],
                "threatEntries":[{"url":url}]}})
            if data.get("matches"):
                return result(["Google reputation match"], 10)
        elif not self.feed:
            return abstain("No feeds configured")
        return result([], 0)


class Redirect(Remote):
    name = "redirect_chain"

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.url:
            return abstain()
        page = await self.net.fetch(input.url)
        if len({urlsplit(h).hostname for h in page.hops}) > 1:
            return result(["Redirect changed host"], 1.6)
        return result([], 0) if page.status < 400 else abstain("HTTP error")


class Signals(HTMLParser):
    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = self.base = url
        self.flags: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str,str | None]]) -> None:
        a = {k:(v or "") for k,v in attrs}
        if tag == "base" and a.get("href"):
            self.base = urljoin(self.url, a["href"])
        if tag == "input":
            fields = " ".join(a.get(k,"") for k in ("type","id","name","autocomplete","placeholder")).lower()
            if re.search("password|card|cc-number|cc-csc|cvv|ssn|social.security", fields):
                self.flags.add("Sensitive input field")
        if tag == "iframe" and ("hidden" in a or a.get("width") == "0" or a.get("height") == "0"
                or re.search("display:none|visibility:hidden|opacity:0", "".join(a.get("style","").lower().split()))):
            self.flags.add("Hidden iframe")
        action = a.get("action") if tag == "form" else a.get("formaction")
        if action and urlsplit(urljoin(self.base,action)).hostname != urlsplit(self.url).hostname:
            self.flags.add("External form destination")


def parse(page: Page) -> EngineResult:
    parser = Signals(page.hops[-1])
    parser.feed(page.body.decode("utf-8","replace"))
    parser.close()
    return result(sorted(parser.flags), 2.0*len(parser.flags))


class PageSignals(Remote):
    name = "page_signals"

    async def scan(self, input: ScanInput) -> EngineResult:
        if not input.url:
            return abstain()
        page = await self.net.fetch(input.url)
        if page.status >= 400:
            return abstain("HTTP error")
        return await asyncio.to_thread(parse, page)
