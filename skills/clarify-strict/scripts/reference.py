"""Deterministic English corpus and dictionary lookups for the clarity inventory."""
import gzip
import json
from math import log2
from pathlib import Path
from web_pairs import load_web_pairs

INDEX = Path(__file__).resolve().parents[1] / "references" / "english.json.gz"
# Examples from the paper/rubric supplement omissions in the reference lexicons.
DENOMINAL_EXAMPLES = {"calendar", "email", "footnote"}
ANIMATE_EXAMPLES = {"bite", "eat", "swallow"}
TRIGRAM_BITS = 12
UNSEEN_PAIR = "Pair unseen in the general reference."


def flag(kind, first, last, evidence):
    return kind, min(first.idx, last.idx), max(first.idx + len(first), last.idx + len(last)), evidence


class Reference:
    def __init__(self):
        with gzip.open(INDEX, "rt", encoding="utf-8") as file:
            self.data = json.load(file)
        self.web_attested = load_web_pairs()
        self.listed = set(self.data["listed"])
        self.gloss = set(self.data["noun_in_gloss"])
        self.total = sum(self.data["corpus_tokens"].values())
        self.description = {
            "corpus_tokens": self.data["corpus_tokens"],
            "bigram": "All adjacent alphabetic pairs with zero observations, including out-of-vocabulary words.",
            "trigram": f"At least {TRIGRAM_BITS} bits (interpolated counts), "
                       f"at least {self.data['minimum_history']} observed continuations of the two-word history.",
            "technical_attestation": f"Python 3.12.10 docs ({self.data['technical_tokens']:,} alphabetic tokens).",
            "web_attestation": "Norvig frequent web bigrams (pinned)" if self.web_attested else "not installed",
            "pair_priority": "Background if attested in a secondary source or either component is absent from the general sample.",
            "lexicons": "Princeton WordNet 3.0 and Noun2Verb adult English (2020).",
        }

    def pair_background(self, words):
        if len(words) != 2:
            return ""
        words = [w.casefold() for w in words]
        pair = " ".join(words)
        sources = []
        if pair in self.data["technical"]:
            sources.append("Python documentation")
        if pair in self.web_attested:
            sources.append("Norvig’s frequent web bigrams")
        if sources:
            return "Attested in " + " and ".join(sources) + "."
        if any(w not in self.data["uni"] for w in words):
            return "A word is absent from the general reference, so the pair could never have appeared."
        return ""

    def scan(self, sentence):
        history = []
        for token in sentence:
            if token.is_space:
                continue
            if token.is_alpha:
                history.append(token)
                if len(history) >= 2:
                    yield from self.phrases(history)
                history = history[-2:]
            else:
                history.clear()
            if token.pos_ == "VERB":
                lemma = self.verb_lemma(token)
                yield from self.denominal(token, lemma)
                yield from self.animacy(token, lemma)

    def phrases(self, tokens):
        a, b = tokens[-2:]
        x, y = a.text.casefold(), b.text.casefold()
        uni, bi = self.data["uni"], self.data["bi"]
        pair = f"{x} {y}"
        count = bi.get(pair, 0)
        if not count:
            counts = f"Individual counts: {a.text!r} {uni.get(x, 0):,}, {b.text!r} {uni.get(y, 0):,}."
            caveat = " At least one word is absent from the general reference." if x not in uni or y not in uni else ""
            technical = self.data["technical"].get(pair)
            corroboration = f" Python 3.12.10 docs contain this pair {technical:,} time(s)." if technical else ""
            yield flag("phrase", a, b, f"{UNSEEN_PAIR} {counts}{caveat}{corroboration}")
        if len(tokens) < 3 or y not in uni:
            return
        first = tokens[-3]
        prefix = f"{first.text.casefold()} {x}"
        stats = self.data["contexts"].get(prefix)
        if not stats:
            return
        # Witten–Bell interpolation backs an unsupported continuation off to a shorter context.
        pairs, pair_types = self.data["continuations"][x]
        p2 = (count + pair_types * uni[y] / self.total) / (pairs + pair_types)
        n, types = stats
        c = self.data["tri"].get(f"{prefix} {y}", 0)
        probability = (c + types * p2) / (n + types)
        bits = -log2(probability)
        if bits >= TRIGRAM_BITS:
            yield flag("phrase", first, b, f"Low-probability next word in the reference: {b.text!r} "
                       f"followed {prefix!r} {c:,} of {n:,} times; interpolated surprisal {bits:.1f} bits.")

    def verb_lemma(self, token):
        lemma = token.lemma_.casefold()
        if lemma in self.data["verb_frames"] or lemma != token.lower_:
            return lemma
        # A parser can leave an inflected verb unchanged ("sawed").
        for suffix in ("ed", "ing"):
            if lemma.endswith(suffix):
                stem = lemma.removesuffix(suffix)
                choices = {stem, stem + "e"}
                if len(stem) >= 3 and stem[-1] == stem[-2]:
                    choices.add(stem[:-1])
                known = {s for s in choices if s in self.data["noun_types"] or s in self.data["verb_frames"]}
                if len(known) == 1:
                    return known.pop()
        return lemma

    def denominal(self, token, lemma):
        nouns, verbs = self.data["noun_types"], self.data["verb_frames"]
        if lemma in self.listed:
            reason = "Noun2Verb lists this lemma as a candidate noun base. Check its sense here."
        elif lemma in DENOMINAL_EXAMPLES:
            reason = "Conventional or innovative denominal use is documented in the paper or review rubric."
        elif lemma in self.gloss:
            reason = "A WordNet verb definition uses the same noun to explain a sense. Derivation requires review."
        elif lemma in nouns and lemma not in verbs:
            reason = "WordNet lists this lemma as a noun only, while the parser tags it as a verb."
        elif counts := self.data["noun_dominant"].get(lemma):
            reason = f"EWT has {counts[0]} noun and {counts[1]} verb uses. Derivation is uncertain."
        else:
            return
        yield flag("denominal", token, token, f"{lemma!r}: {reason}")

    def animacy(self, verb, lemma):
        frames = self.data["verb_frames"].get(lemma)
        if lemma in ANIMATE_EXAMPLES:
            basis = "The paper uses this verb as an example of a typically animate action."
        elif frames and 3 * frames[0] >= 2 * frames[1]:
            basis = (f"{frames[0]}/{frames[1]} WordNet verb senses have only "
                     "person-subject frames; usage frequencies and sense are unknown.")
        else:
            return
        governing = verb
        while governing.dep_ == "conj" and governing.head.pos_ == "VERB" and not any(
                c.dep_ in {"nsubj", "nsubjpass", "auxpass"} for c in governing.children):
            governing = governing.head
        if any(c.dep_ in {"nsubjpass", "auxpass"} for c in governing.children):
            return
        for subj in governing.children:
            if subj.dep_ != "nsubj":
                continue
            for noun in (subj, *subj.conjuncts):
                subject = noun.lemma_.casefold()
                kind = self.data["noun_types"].get(subject, "")
                if noun.lower_ in {"it", "this", "that"}:
                    basis_noun = "The pronoun may refer to an inanimate subject."
                elif "_" in noun.text or (noun.i + 1 < len(noun.doc) and noun.nbor().text == "("):
                    basis_noun = "The subject looks like a code identifier."
                elif noun.pos_ == "NOUN" and "i" in kind:
                    basis_noun = ("WordNet has both inanimate and potentially animate senses."
                                  if kind != "i" else "WordNet lists an inanimate noun sense.")
                else:
                    continue
                first = noun
                if noun.i > 0 and noun.idx < verb.idx and set(noun.nbor(-1).text) == {"`"}:
                    first = noun.nbor(-1)
                yield flag("animacy", first, verb, f"Subject {noun.text!r}, verb {verb.text!r}. {basis_noun} {basis}")
