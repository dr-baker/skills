"""Reproduce the long-link comparison on the English Web Treebank CoNLL-U test split."""

import argparse
from collections import Counter
from pathlib import Path
import sys

import spacy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from parser_runtime import MODEL, load_parser


def sentences(path):
    for block in path.read_text().strip().split("\n\n"):
        lines = block.splitlines()
        text = next(line[9:] for line in lines if line.startswith("# text = "))
        rows = [line.split("\t") for line in lines if line.split("\t", 1)[0].isdigit()]
        words = []
        cursor = 0
        for row in rows:
            while cursor < len(text) and text[cursor].isspace():
                cursor += 1
            word = row[1]
            if not text.startswith(word, cursor):
                raise ValueError(f"Cannot align {word!r} in {text!r}")
            words.append(((cursor, cursor + len(word)), row[3], row[7], int(row[6]) - 1))
            cursor += len(word)
        if text[cursor:].strip():
            raise ValueError(f"Unaligned text in {text!r}")
        yield text, words


def links(words):
    """Compare independently thresholded spans with matching grammatical roles."""
    found = set()
    for i, (span, _, relation, head) in enumerate(words):
        if relation not in {"nsubj", "dobj", "obj"} or head < 0 or words[head][1] != "VERB":
            continue
        lower, upper = sorted((i, head))
        gap = sum(tag not in {"SPACE", "PUNCT"} for _, tag, _, _ in words[lower + 1:upper])
        if gap >= 6:
            found.add((span, words[head][0], "obj" if relation == "dobj" else relation))
    return found


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("test_conllu", type=Path)
    cli.add_argument("--model", default=MODEL)
    args = cli.parse_args()
    nlp = load_parser() if args.model == MODEL else spacy.load(args.model, exclude=["ner"])
    totals = Counter()
    for doc, gold_words in nlp.pipe(sentences(args.test_conllu), as_tuples=True, batch_size=16):
        gold = links(gold_words)
        predicted = links([((t.idx, t.idx + len(t)), "PUNCT" if t.is_punct else t.pos_,
                            t.dep_, t.head.i) for t in doc])
        for name, sample in [("exact", predicted & gold), ("predicted", predicted), ("annotated", gold)]:
            totals.update((role, name) for _, _, role in sample)
    for role in ("nsubj", "obj"):
        print(role, {name: totals[role, name] for name in ("exact", "predicted", "annotated")})
