"""Small-corpus retrieval with exact cosine similarity and BM25."""

import json
import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .models import MODELS, verify


@dataclass
class Source:
    id: str
    name: str
    chunks: list
    vectors: np.ndarray


class Encoder:
    def __init__(self):
        verify()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(MODELS / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.ranker = ort.InferenceSession(
            str(MODELS / "ranker.onnx"), options, providers=["CPUExecutionProvider"]
        )
        config = json.loads((MODELS / "tokenizer.json").read_bytes())
        config["padding"] = None
        config["truncation"] = None
        tok = Tokenizer.from_str(json.dumps(config))
        self.tokenizer = tok.compile() if hasattr(tok, "compile") else tok

    def relevance(self, query, texts):
        batch = self.tokenizer.encode_batch([(query[:300], text) for text in texts])
        width = min(512, max(len(item.ids) for item in batch))
        ids = np.zeros((len(batch), width), dtype=np.int64)
        types = np.zeros_like(ids)
        for i, item in enumerate(batch):
            ids[i, : len(item.ids)] = item.ids[:width]
            types[i, : len(item.ids)] = item.type_ids[:width]
        return self.ranker.run(
            None,
            {
                "input_ids": ids,
                "token_type_ids": types,
                "attention_mask": (ids != 0).astype(np.int64),
            },
        )[0].flatten()

    def encode(self, texts: list[str]):
        vectors = []
        for start in range(0, len(texts), 16):
            batch = self.tokenizer.encode_batch(texts[start : start + 16])
            length = min(256, max(len(x.ids) for x in batch))
            ids = np.zeros((len(batch), length), dtype=np.int64)
            for row, encoded in zip(ids, batch, strict=True):
                row[: len(encoded.ids)] = encoded.ids[:length]
                if len(encoded.ids) > length:
                    row[-1] = encoded.ids[-1]
            mask = (ids != 0).astype(np.int64)
            states = self.session.run(
                None,
                {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
            )[0]
            pooled = (states * mask[..., None].astype(np.float32)).sum(axis=1)
            vectors.append(pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9))
        return np.vstack(vectors)


STOP = set(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "have",
        "how",
        "i",
        "in",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "or",
        "please",
        "should",
        "tell",
        "that",
        "the",
        "their",
        "them",
        "there",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "about",
        "document",
        "documents",
        "file",
        "files",
        "our",
        "we",
    ]
)


def terms(text):
    return [word.removesuffix("s") for word in re.findall(r"\w+", text.lower()) if word not in STOP]


def bm25(query, passages):
    counts = [Counter(terms(text)) for text in passages]
    sizes = np.array([c.total() for c in counts])
    scores = np.zeros(len(counts))
    for term in set(terms(query)):
        tf = np.array([c[term] for c in counts])
        df = np.count_nonzero(tf)
        idf = math.log(1 + (len(counts) - df + 0.5) / (df + 0.5))
        scores += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * sizes / max(1, sizes.mean())))
    return scores


FOLLOWUP = re.compile(
    r"\b(it|they|them|that|those|these|its|their|then|he|she)\b|^(and |what about |how about )",
    re.IGNORECASE,
)
COMPARE = re.compile(r"\b(compare|comparison|contrast|differences?|differ|versus|vs)\b", re.I)


def context_for(question, scope, turns):
    """Keep one topical thread and never cross a source-selection change."""
    if not FOLLOWUP.search(question):
        return ""
    recent = []
    for turn in reversed(turns[-2:]):
        if set(turn["scope"]) != set(scope) or not turn["items"]:
            break
        recent.append(turn["question"][:160])
        if not FOLLOWUP.search(turn["question"]):
            break
    return " ".join(reversed(recent))


def compare(encoder, sources, question):
    """Give each source an independent chance to supply evidence."""
    topic = COMPARE.sub(" ", question)
    topic = re.sub(
        r"(?i)\b(the|these|two|selected|all|our|sources?|files?|documents?|across|between|in|on|and|how|do|what|are|of)\b",
        " ",
        topic,
    )
    topic = " ".join(topic.split()).strip(" ?.!")
    hits = []
    missing = []
    for source in sources:
        found = retrieve(encoder, [source], topic or "Summarize")
        if found:
            hits.append(found[0])
        else:
            missing.append(source.name)
    return hits, missing


def retrieve(encoder, sources, question, previous=""):
    rows = [
        dict(id=s.id, name=s.name, index=i, location=loc, text=text)
        for s in sources
        for i, (loc, text) in enumerate(s.chunks)
    ]
    if not rows:
        return []
    broad = re.search(
        r"\b(summarize|summarise|summary|overview|key points|main takeaways)\b",
        question,
        re.IGNORECASE,
    )
    if broad and not terms(
        re.sub(
            r"(?i)\b(summarize|summarise|summary|overview|key points|main takeaways|give|all|these|selected|sources|provide)\b",
            "",
            question,
        )
    ):
        # Round-robin over substantial passages, skipping short heading fragments.
        groups = [[r for r in rows if r["id"] == source.id] for source in sources]
        groups = [[r for r in group if len(r["text"]) >= 60] or group for group in groups]
        return [group[i] for i in range(5) for group in groups if i < len(group)][:5]
    if re.fullmatch(r"what (?:key |important )?dates are mentioned\??", question, re.IGNORECASE):
        date = re.compile(r"\b(?:19|20)\d\d\b|\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b")
        return [r for r in rows if date.search(r["text"])][:5]
    query = f"{question} {previous[:200]}" if previous else question
    vectors = np.vstack([s.vectors for s in sources])
    semantic = vectors @ encoder.encode([query])[0]
    lexical = bm25(query, [r["text"] for r in rows])
    scores = semantic * 0.72 + 0.28 * lexical / max(lexical.max(), 1)
    ranked = np.argsort(-scores)[:8]
    relevance = encoder.relevance(query, [rows[i]["text"] for i in ranked])
    hits = []
    for position in np.argsort(-relevance):
        if relevance[position] < max(-4.5, relevance.max() - 3):
            break
        i = ranked[position]
        if not any(hit["text"] == rows[i]["text"] for hit in hits):
            hits.append(rows[i])
    if hits and re.fullmatch(r"[A-Za-z][A-Za-z &-]{2,43}:?", hits[0]["text"]):
        # A heading alone rarely answers a question. Keep neighboring evidence addressable.
        head = hits[0]
        nearby = [
            r
            for r in rows
            if r["id"] == head["id"] and head["index"] < r["index"] <= head["index"] + 3
        ]
        if nearby:
            return [head, *nearby] + [h for h in hits[1:] if h not in nearby]
    return hits
