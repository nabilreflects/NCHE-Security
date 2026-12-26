import asyncio
from hypothesis import given, settings, strategies as st
from pydantic import ValidationError
from shield.models import ScanInput, normalize
from shield.engines import Brand,Lexical,Message

@given(st.text(max_size=2100),st.sampled_from(["","http://","https://"]))
@settings(max_examples=500,deadline=300)
def test_url(raw: str,prefix: str) -> None:
    try:
        item=ScanInput(url=prefix+raw)
    except ValidationError:
        return
    assert item.url and normalize(item.url)==item.url
    assert asyncio.run(Lexical().scan(item)).verdict != "ABSTAIN"
    assert asyncio.run(Brand().scan(item)).verdict != "ABSTAIN"

@given(st.one_of(st.text(max_size=5001),st.binary().map(lambda b:b.decode("utf8","replace"))))
@settings(max_examples=300,deadline=300)
def test_text(raw: str) -> None:
    try:
        item=ScanInput(text=raw)
    except ValidationError:
        return
    assert asyncio.run(Message(lambda _:0.).scan(item)).verdict != "ABSTAIN"

def test_malformed_and_long() -> None:
    for raw in ["\ud800","a"*5001,"\x00"," \n\t"]:
        try:
            ScanInput(text=raw)
        except ValidationError:
            continue
        raise AssertionError()
    for host in ["pаypal.invalid","PAYPAL.invalid","xn--pypal-4ve.invalid"]:
        assert asyncio.run(Brand().scan(ScanInput(url="https://"+host))).reasons
    for host in ["a@b.invalid","example..invalid","%70aypal.invalid"]:
        try:
            ScanInput(url="https://"+host)
        except ValidationError:
            continue
        raise AssertionError()
