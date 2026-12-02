"""Collect evidence from English prose. Offsets count Unicode characters in the input.

The six feature families come from Clark, Martin, and Mahowald (arXiv:2610.29162v1).
Link Grammar adds an attachment check. Editors decide which findings matter in context.
"""

from bisect import bisect_right
from contextlib import ExitStack
import re

import spacy
from markdown_it import MarkdownIt

from attachments import attachment_parser
from reference import Reference
from review_model import DEFAULT_GAP, FEATURES, NEWLINE, code_blocks_finding


MODEL = "en_core_web_trf"
NOUN = {"NOUN", "PROPN"}
ADJUNCT_HEADS = {"day", "time", "year", "week", "month", "night", "moment", "reason",
                 "way", "occasion", "place", "morning", "afternoon", "evening"}
# Code spans close at a backtick run of exactly the opening length.
INLINE_CODE = re.compile(r"(?<![\\`])(`+)(?!`)(?:(?!\n[ \t]*\n).)*?(?<!`)\1(?!`)", re.S)
QUOTATION = re.compile(
    r"""“[^”]*”|‘[^‘]*’(?!(?:\w))|"[^"]+"|(?<!\w)'(?=\S)(?:[^']|(?<=\w)'(?=\w)|(?<=[sS])'(?=\s+\w))*?(?:(?<![sS])'(?!\w)|(?<=[sS])'(?!\w|\s+\w))""",
    re.S,
)
AUTOLINK = re.compile(r"<(?:https?://|mailto:)[^<>\s]+>")


def _markdown_link_spans(text, start, end, code_spans):
    """Protect inline link destinations (with arbitrary nested parens), reference link labels, and autolinks."""
    spans = [m.span() for m in AUTOLINK.finditer(text, start, end)]

    def in_code(pos):
        return any(a <= pos < b for a, b in code_spans)

    i = start
    while i < end - 1:
        if text[i] == "\\" and i + 1 < end:
            i += 2
            continue
        if text[i] == "]" and not in_code(i):
            nxt = text[i + 1]
            if nxt == "(":
                j = i + 2
                depth = 1
                while j < end and depth > 0:
                    ch = text[j]
                    if ch == "\\" and j + 1 < end:
                        j += 2
                        continue
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                    j += 1
                if depth == 0:
                    spans.append((i + 1, j))
                    i = j
                    continue
            elif nxt == "[":
                j = i + 2
                while j < end:
                    ch = text[j]
                    if ch == "\\" and j + 1 < end:
                        j += 2
                        continue
                    if ch == "[":
                        break
                    if ch == "]":
                        spans.append((i + 1, j + 1))
                        i = j + 1
                        break
                    j += 1
                else:
                    i += 1
                    continue
                if i > j:
                    continue
        i += 1
    return spans


def prose_ranges(text):
    """Keep Markdown source offsets, block boundaries and protected quotations."""
    starts = [0, *(m.end() for m in NEWLINE.finditer(text))]
    if starts[-1] < len(text):
        starts.append(len(text))
    code, quotations, blocks = [], [], []
    for token in MarkdownIt().parse(text):
        if token.map is None:
            continue
        start, end = (starts[i] for i in token.map)
        if token.type in {"fence", "code_block", "html_block"}:
            code.append((start, end))
        if token.type == "blockquote_open":
            quotations.append((start, end))
        if token.type == "inline":
            blocks.append((start, end))
    for start, end in blocks:
        block_code = [m.span() for m in INLINE_CODE.finditer(text, start, end)]
        code.extend(block_code)
        code.extend(_markdown_link_spans(text, start, end, block_code))
        quotations.extend(m.span() for m in QUOTATION.finditer(text, start, end))
    return blocks, sorted(set(code)), sorted(set(quotations + code))


def syntactic_flags(sentence, min_gap, inline_spans=()):
    positions = {}
    compounds = {}
    word_count = 0
    counted_code = set()
    for token in sentence:
        code = next((span for span in inline_spans if span[0] <= token.idx < span[1]), None)
        if code is not None:
            if code not in counted_code:
                word_count += 1
                counted_code.add(code)
        elif not (token.is_punct or token.is_space):
            positions[token.i] = word_count
            word_count += 1
        if token.dep_ == "compound" and token.pos_ in NOUN and token.head.pos_ in NOUN:
            head = token.head
            while head.dep_ == "compound" and head.head.pos_ in NOUN:
                head = head.head
            compounds.setdefault(head.i, {head.i}).add(token.i)
    for ids in compounds.values():
        if len(ids) >= 3:
            span = sentence.doc[min(ids):max(ids) + 1]
            words = ", ".join(sentence.doc[i].text for i in sorted(ids))
            yield "compound", span.start_char, span.end_char, f"Parsed noun group: {words}."
    for token in sentence:
        head = token.head
        if token.i in positions and head.i in positions:
            gap = abs(positions[head.i] - positions[token.i]) - 1
            if gap >= min_gap:
                span = sentence.doc[min(head.i, token.i):max(head.i, token.i) + 1]
                yield "distance", span.start_char, span.end_char, (
                    f"{token.text!r} depends on {head.text!r} ({token.dep_}); {gap} intervening words."
                )
        if token.dep_ != "relcl" or head.pos_ not in NOUN:
            continue
        children = list(token.children)
        if not any(child.dep_ == "nsubj" for child in children):
            continue
        if any(c.dep_ in {"dobj", "attr", "oprd", "acomp"} for c in children):
            continue
        if any(word.tag_.startswith("W") for child in token.lefts for word in child.subtree):
            continue
        end = token.right_edge.idx + len(token.right_edge)
        caveat = " A time, place, or manner reading is also possible." if head.lemma_ in ADJUNCT_HEADS else ""
        yield "relative", head.idx, end, (
            f"{token.text!r} modifies {head.text!r} and has an explicit subject; "
            "possible object gap without a relative marker." + caveat
        )


def scan(text, min_gap=DEFAULT_GAP, use_links=True):
    nlp = spacy.load(MODEL, exclude=["ner"])
    reference = Reference()
    blocks, code, protected = prose_ranges(text)
    lines = [0, *(m.end() for m in NEWLINE.finditer(text))]
    sentences = []
    flags, diagnostics = [], []

    def record(kind, start, end, evidence, reason=""):
        if start >= end:
            return
        for a, b in code:
            if code_blocks_finding(text, kind, start, end, (a, b)):
                return
            if kind == "animacy" and a <= start < b < end:
                start = a
        quote = text[start:end]
        flags.append(dict(feature=kind, start=start, end=end, line=bisect_right(lines, start),
                          quote=quote, evidence=evidence, priority="background" if reason else "cue",
                          priority_reason=reason))

    with ExitStack() as resources:
        links = None
        link_status = "disabled"
        if use_links:
            try:
                links = resources.enter_context(attachment_parser())
                link_status = f"{links.version}, English dictionary {links.dictionary_version}"
            except OSError as error:
                link_status = f"unavailable: {error}"
        for start, end in blocks:
            block = text[start:end]
            if any(a <= start and end <= b for a, b in code):
                continue
            if len(block) > nlp.max_length:
                raise ValueError(f"Paragraph on line {bisect_right(lines, start)} exceeds the parser limit.")
            inline_spans = [(a - start, b - start) for a, b in code
                            if start <= a and b <= end and text[a:a + 1] == "`"]
            doc = nlp(block)
            for sentence in doc.sents:
                sentences.append((start + sentence.start_char, start + sentence.end_char))
                for detector in (syntactic_flags(sentence, min_gap, inline_spans), reference.scan(sentence)):
                    for kind, a, b, evidence in detector:
                        reason = ""
                        if kind == "phrase":
                            words = [t.lower_ for t in doc.char_span(a, b) if not t.is_space]
                            reason = reference.pair_background(words)
                        record(kind, start + a, start + b, evidence, reason)
                if links is None or not any(t.pos_ == "ADP" for t in sentence):
                    continue
                base = start + sentence.start_char
                candidates, diagnostic = links.analyze(sentence.text)
                if diagnostic:
                    diagnostics.append({"offset": base, **diagnostic})
                for c in candidates:
                    offset = base + c["start"]
                    hosts = [{"word": h["text"], "start": base + h["start"]} for h in c["targets"]]
                    token = doc.char_span(offset - start, offset - start + len(c["prep"]))
                    evidence = {"possible_hosts": hosts}
                    if token is not None and len(token) == 1:
                        evidence["spacy_head"] = {"word": token.root.head.text,
                                                  "start": start + token.root.head.idx}
                    record("attachment", offset, base + c["end"], evidence)
    flags.sort(key=lambda f: (f["start"], f["end"], f["feature"]))
    for i, flag in enumerate(flags, 1):
        flag["id"] = f"F{i}"
    return {
        "passage": text, "features": FEATURES, "flags": flags, "code": code, "protected": protected, "sentences": sentences,
        "method": {"spacy": spacy.__version__, "model": f"{MODEL} {nlp.meta['version']}",
                   "reference": reference.description, "minimum_intervening_words": min_gap,
                   "link_grammar": link_status}, "attachment_limits": diagnostics,
    }
