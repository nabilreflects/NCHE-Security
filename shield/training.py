from __future__ import annotations

import csv
import math
import os
from collections.abc import Callable
from pathlib import Path

from .engines import Brand, Engine, Lexical, Message
from .models import EngineResult, ScanInput

Row = tuple[ScanInput, int]
Calibration = Callable[[float], float]


def examples(split: str) -> list[Row]:
    with (Path(__file__).resolve().parents[1]/"data"/"labeled.csv").open(encoding="utf8") as f:
        return [(ScanInput(url=r["url"], text=r["text"]), int(r["label"]))
                for r in csv.DictReader(f) if r["split"] == split and r["source"] == "synthetic"]


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-max(-500, min(500, x))))


def logit(p: float) -> float:
    if not 0 < p < 1:
        raise ValueError("Base rate must lie strictly between zero and one")
    return math.log(p/(1-p))


def evidence(engines: list[Engine], results: list[EngineResult]) -> float:
    return sum(e.weight*r.log_odds for e,r in zip(engines, results, strict=True)
               if r.verdict != "ABSTAIN")


def dataset(name: str = "development") -> list[Row]:
    with (Path(__file__).resolve().parents[1]/"data"/(name+".csv")).open(encoding="utf8") as f:
        return [(ScanInput(url=r["url"] or None, text=r["text"]),int(r["label"])) for r in csv.DictReader(f)]


def classifier(rows: list[Row]) -> Callable[[str], float]:
    backend = os.getenv("SHIELD_MODEL","portable")
    if backend == "portable":
        from .portable import fit
        return fit([(x.text or "",y) for x,y in rows])
    if backend != "sklearn":
        raise ValueError("Invalid model backend")
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    model = make_pipeline(TfidfVectorizer(ngram_range=(1,2)), LogisticRegression(C=4))
    model.fit([x.text for x,_ in rows], [y for _,y in rows])
    return lambda text: float(model.decision_function([text])[0])


def platt(scores: list[tuple[float,int]]) -> Calibration:
    # Regularized binary logistic fit by Newton's method, intercept unpenalized.
    slope, intercept = 0.0, 0.0
    for _ in range(50):
        g, h, aa, ab, bb = slope, 0.0, 1.0, 0.0, 1e-9
        for x,y in scores:
            p = sigmoid(slope*x + intercept)
            v = p*(1-p)
            g += x*(p-y)
            h += p-y
            aa += x*x*v
            ab += x*v
            bb += v
        det = aa*bb-ab*ab
        slope -= (bb*g-ab*h)/det
        intercept -= (aa*h-ab*g)/det
        if abs(g)+abs(h) < 1e-8:
            break
    if slope <= 0:
        raise ValueError("Non-increasing calibration")
    return lambda x: sigmoid(slope*x+intercept)


async def train(rules_only: bool = False, rows: list[Row] | None = None) -> tuple[list[Engine], Calibration]:
    rows = rows if rows is not None else dataset()
    fit_rows = examples("train")+[r for i,r in enumerate(rows) if i%5]
    calibration = examples("calibration")+rows[::5]
    local: list[Engine] = [Lexical(), Brand(), Message((lambda _: 0.0) if rules_only else classifier(fit_rows))]
    scores = []
    for item,label in calibration:
        results = [await engine.scan(item) for engine in local]
        scores.append((logit(0.02)+evidence(local,results), label))
    return local, platt(scores)
