"""Small, pure Python TF-IDF / logistic backend for the bundled synthetic corpus."""
from __future__ import annotations

import math
import random
import re
from collections import Counter
from collections.abc import Callable


def tokens(text: str) -> Counter[str]:
    words = re.findall(r"(?u)\b\w\w+\b", text.lower())
    return Counter(words + [a+" "+b for a,b in zip(words, words[1:])])


def fit(rows: list[tuple[str,int]]) -> Callable[[str],float]:
    docs = [tokens(text) for text,_ in rows]
    df = Counter(word for doc in docs for word in doc)
    idf = {w:1+math.log((1+len(rows))/(1+n)) for w,n in df.items()}

    def vector(doc: Counter[str]) -> dict[str,float]:
        raw = {w:n*idf[w] for w,n in doc.items() if w in idf}
        norm = math.sqrt(sum(v*v for v in raw.values())) or 1
        return {w:v/norm for w,v in raw.items()}

    features = [vector(doc) for doc in docs]
    weights = dict.fromkeys(idf,0.0)
    bias = 0.0

    def score(x: dict[str,float]) -> float:
        return bias + sum(weights[w]*v for w,v in x.items())

    # Sparse stochastic gradient with lazy L2 shrinkage and a fixed seed.
    rng = random.Random(761)
    order = list(range(len(rows)))
    scale = 1.0
    for epoch in range(30):
        rng.shuffle(order)
        step = .6/(1+epoch*.16)
        for i in order:
            x = features[i]
            margin = bias + scale*sum(weights[w]*v for w,v in x.items())
            delta = step*(rows[i][1]-1/(1+math.exp(-margin)))
            scale *= 1-step/(4*len(rows))
            bias += .08*delta
            for word,value in x.items():
                weights[word] += delta*value/scale
    for word in weights:
        weights[word] *= scale
    return lambda text: score(vector(tokens(text)))
