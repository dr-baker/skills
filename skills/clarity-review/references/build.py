"""Rebuild the bundled English reference using Python's standard library."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SOURCES = {
    "py": ("https://www.python.org/ftp/python/doc/3.12.10/python-3.12.10-docs-text.zip",
           "582025f7afe178e9f3321b47f754db215893c96ec29bb9bc521da4917161a578"),
    "wiki": ("https://raw.githubusercontent.com/pytorch/examples/acc295dc7b90714f1bf47f06004fc19a7fe235c4/word_language_model/data/wikitext-2/train.txt",
             "9e9fa1ad55b1c2c95b08e37dd8e653f638fac2c6de904b79e813611eefbc985f"),
    "ewt": ("https://raw.githubusercontent.com/UniversalDependencies/UD_English-EWT/r2.16/en_ewt-ud-train.conllu",
            "3fb78e2b55482c8ee00caa653af436c88c9e5bc9a73ce26e4ae3ddc79d2b7e7b"),
    "nv": ("https://raw.githubusercontent.com/jadeleiyu/noun2verb/1c51203b1031746465b8ef9c6691314a72db1f3b/data/eng_adult.csv",
           "5d5d7271eced4ef6bf30ac3c77d737502e8a89cb29d1658167c6f3846d66aaf8"),
    "wn": ("https://raw.githubusercontent.com/nltk/nltk_data/550b6625bcef1f2abff2ff770a5a0d272c9c6b2a/packages/corpora/wordnet.zip",
           "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59"),
}
# Princeton's numbered verb frames with "Somebody" as the subject.
PERSON = {2, 7, 8, 9, *range(13, 23), *range(24, 34)}
MIN_HISTORY = 16


def cached(directory, name):
    address, digest = SOURCES[name]
    path = directory / name
    if not path.exists():
        with urlopen(address, timeout=120) as response:
            path.write_bytes(response.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {path}; check the source before rebuilding")
    return path


def wordnet(path):
    noun_types = defaultdict(set)
    verb_frames = defaultdict(list)
    noun_in_gloss = set()
    with ZipFile(path) as z:
        for pos in ("noun", "verb"):
            with z.open(f"wordnet/data.{pos}") as rows:
                for row in rows:
                    if not row[:1].isdigit():
                        continue
                    fields, gloss = row.decode("utf-8").split("|", 1)
                    fields = fields.split()
                    size = int(fields[3], 16)
                    words = fields[4:4 + size * 2:2]
                    if pos == "noun":
                        # Human/animal, potentially animate collective or ambiguous top concept,
                        # and other noun categories are distinct to keep ambiguity visible.
                        category = int(fields[1])
                        kind = "a" if category in {5, 18} else "g" if category in {3, 14} else "i"
                        for word in words:
                            if word.isalpha():
                                noun_types[word.casefold()].add(kind)
                        continue
                    ptr = 4 + size * 2
                    first = ptr + 1 + 4 * int(fields[ptr]) + 1
                    triples = fields[first:]
                    frames = [(int(frame), int(index, 16)) for frame, index
                              in zip(triples[1::3], triples[2::3])]
                    for index, word in enumerate(words, 1):
                        if word.isalpha():
                            word = word.casefold()
                            if word in noun_types and re.search(
                                    rf"\b(?:with|in|into|on|as|using|use) (?:a |an |the ){word}\b",
                                    gloss.split(";")[0].lower()):
                                noun_in_gloss.add(word)
                            eligible = {frame for frame, i in frames if i in {0, index}}
                            verb_frames[word.casefold()].append(bool(eligible) and eligible <= PERSON)
        (HERE / "WORDNET-LICENSE").write_bytes(z.read("wordnet/LICENSE"))
    return ({w: "".join(sorted(types)) for w, types in noun_types.items()},
            {w: [sum(frames), len(frames)] for w, frames in verb_frames.items()}, sorted(noun_in_gloss))


def build(cache):
    cache.mkdir(parents=True, exist_ok=True)
    files = {name: cached(cache, name) for name in SOURCES}
    uni, bi, tri = Counter(), Counter(), Counter()
    parts = defaultdict(Counter)

    def count(words):
        a = b = ""
        for word in words:
            if not word.isalpha():
                a = b = ""
                continue
            c = word.casefold()
            uni[c] += 1
            if b:
                bi[b + " " + c] += 1
            if a:
                tri[a + " " + b + " " + c] += 1
            a, b = b, c

    with files["wiki"].open(encoding="utf-8") as rows:
        for line in rows:
            if not line.lstrip().startswith("="):
                count(line.split())
    wiki_words = uni.total()
    with files["ewt"].open(encoding="utf-8") as rows:
        sentence = []
        for line in rows:
            fields = line.rstrip().split("\t")
            if fields[0].isdigit():
                sentence.append(fields[1])
                if fields[3] in {"NOUN", "VERB"}:
                    parts[fields[2].casefold()][fields[3]] += 1
            elif not line.strip():
                count(sentence)
                sentence = []
        count(sentence)
    contexts = defaultdict(lambda: [0, 0])
    continuations = defaultdict(lambda: [0, 0])
    for pair, n in bi.items():
        total = continuations[pair.split(" ", 1)[0]]
        total[0] += n
        total[1] += 1
    for triple, n in tri.items():
        context, _ = triple.rsplit(" ", 1)
        total = contexts[context]
        total[0] += n
        total[1] += 1
    contexts = {h: stats for h, stats in contexts.items() if stats[0] >= MIN_HISTORY}
    technical = Counter()
    technical_tokens = 0
    with ZipFile(files["py"]) as archive:
        for name in archive.namelist():
            parts_of_path = name.split("/")
            if len(parts_of_path) != 3 or parts_of_path[1] not in {"tutorial", "reference", "library"} or not name.endswith(".txt"):
                continue
            for paragraph in archive.read(name).decode("utf-8").split("\n\n"):
                left = ""
                for token in re.findall(r"\w+|[^\w\s]", paragraph):
                    right = token.casefold() if token.isalpha() else ""
                    if right:
                        technical_tokens += 1
                        if left:
                            pair = f"{left} {right}"
                            if pair not in bi:
                                technical[pair] += 1
                    left = right
        (HERE / "PYTHON-LICENSE").write_bytes(archive.read("python-3.12.10-docs-text/license.txt"))
    nouns, verbs, gloss = wordnet(files["wn"])
    with files["nv"].open(encoding="utf-8") as table:
        candidates = {r["target"].casefold() for r in csv.DictReader(table)
                      if r["target"].isalpha() and r["target"].casefold() != r["predicate"].casefold()}
        # The extracted table also contains spurious verbal targets, e.g. "see".
        listed = sorted(w for w in candidates if (w in nouns or parts[w]["NOUN"])
                        and parts[w]["VERB"] < max(5, 5 * parts[w]["NOUN"]))
    data = {
        "corpus_tokens": {"WikiText-2 train": wiki_words, "EWT r2.16 train": uni.total() - wiki_words},
        "uni": uni, "bi": bi, "tri": {k: n for k, n in tri.items() if k.rsplit(" ", 1)[0] in contexts},
        "contexts": contexts, "continuations": continuations, "minimum_history": MIN_HISTORY,
        "noun_types": nouns, "verb_frames": verbs, "listed": listed, "noun_in_gloss": gloss,
        "technical_tokens": technical_tokens, "technical": technical,
        "noun_dominant": {w: [counts["NOUN"], counts["VERB"]] for w, counts in parts.items()
                          if counts["NOUN"] >= 5 and counts["NOUN"] >= 5 * counts["VERB"]},
    }
    with TemporaryDirectory(dir=HERE) as staging:
        temporary = Path(staging) / "english.json.gz"
        with temporary.open("wb") as file, gzip.GzipFile(
                fileobj=file, filename="", mode="wb", mtime=0) as compressed:
            compressed.write(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                        separators=(",", ":")).encode("utf-8"))
        temporary.replace(HERE / "english.json.gz")
    print(data["corpus_tokens"], {k: len(data[k]) for k in ("uni", "bi", "tri", "contexts", "noun_types", "verb_frames", "listed")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="Directory for the pinned input files")
    build(parser.parse_args().cache)
