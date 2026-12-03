"""Shared stdlib-only clarity review validation, edit application, and formatting."""

from bisect import bisect_right
import json
import re


FEATURES = {
    "phrase": "Unusual word combinations",
    "distance": "Long dependencies",
    "relative": "Reduced object relative candidates",
    "compound": "Stacked nouns",
    "denominal": "Denominal verb candidates",
    "animacy": "Inanimate subject / animate verb candidates",
    "attachment": "Alternative prepositional phrase attachments (extension)",
}
EDITORIAL_FEATURES = {**FEATURES, "wording": "Other editorial observation"}
DECISIONS = ("Keep", "Revise", "Clarify")
DEFAULT_GAP = 6
NEWLINE = re.compile(r"\r\n|\r|\n")
NUMBERS = re.compile(r"(?<!\w)[+−-]?(?:\d+(?:[.,]\d+)*|\.\d+)(?:[eE][+−-]?\d+)?(?:%|‰)?")


def occurrences(text, fragment):
    if not fragment:
        return
    start = text.find(fragment)
    while start >= 0:
        yield start, start + len(fragment)
        start = text.find(fragment, start + 1)


def overlaps(first, second):
    return first[0] < second[1] and second[0] < first[1]


def touches(first, second):
    return first[0] <= second[1] and second[0] <= first[1]


def _is_word_char(ch):
    return bool(ch) and (ch.isalnum() or ch == "_")


def code_blocks_finding(passage, feature, start, end, code):
    a, b = code
    if not overlaps((start, end), code):
        return False
    if passage[a:a + 1] == "`" and feature in {"distance", "relative", "attachment", "animacy"}:
        if start < a and b < end:
            return False
        if feature == "animacy" and a <= start < b < end:
            return False
    return True


def changed_span(start, before, after):
    # Trim unchanged prefix/suffix on token boundaries so highlights align with whole words
    # while allowing unchanged adjacent protected code or quotations as context.
    common = min(len(before), len(after))
    leading = 0
    while leading < common and before[leading] == after[leading]:
        leading += 1
    if leading > 0 and _is_word_char(before[leading - 1]):
        next_before = before[leading] if leading < len(before) else ""
        next_after = after[leading] if leading < len(after) else ""
        if _is_word_char(next_before) or _is_word_char(next_after):
            while leading > 0 and _is_word_char(before[leading - 1]):
                leading -= 1

    max_trailing = min(len(before) - leading, len(after) - leading)
    trailing = 0
    while trailing < max_trailing and before[-1 - trailing] == after[-1 - trailing]:
        trailing += 1
    if trailing > 0 and _is_word_char(before[len(before) - trailing]):
        prev_before = before[len(before) - trailing - 1] if len(before) - trailing > leading else ""
        prev_after = after[len(after) - trailing - 1] if len(after) - trailing > leading else ""
        if _is_word_char(prev_before) or _is_word_char(prev_after):
            while trailing > 0 and _is_word_char(before[len(before) - trailing]):
                trailing -= 1

    return start + leading, start + len(before) - trailing, after[leading:len(after) - trailing]


def format_evidence(feature, evidence):
    if feature == "attachment" and isinstance(evidence, dict):
        hosts = evidence.get("possible_hosts", [])
        return (
            "The phrase can attach to "
            + " or ".join(f"{h['word']!r} (offset {h['start']})" for h in hosts)
            + "."
        )
    return str(evidence)


def _require_mapping(value, label):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object.")
    return value


def _require_list(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a JSON array.")
    return value


def _require_str(value, label):
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string.")
    return value


def _require_int(value, label):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer.")
    return value


def _map_span_to_rewrite(start, end, edits, own_edit=None):
    """Map a source character span [start, end] to its corresponding span in the rewrite."""
    delta_start = 0
    mapped_start = None
    for edit in edits:
        es, ee = edit["source_start"], edit["source_end"]
        delta = len(edit["replacement"]) - (ee - es)
        if ee <= start:
            delta_start += delta
        elif es < start < ee:
            mapped_start = edit["rewrite_start"]
            break
        else:
            break
    if mapped_start is None:
        mapped_start = start + delta_start

    delta_end = 0
    mapped_end = None
    for edit in edits:
        es, ee = edit["source_start"], edit["source_end"]
        delta = len(edit["replacement"]) - (ee - es)
        if ee < end or (es < ee and ee == end):
            delta_end += delta
        elif es < end < ee:
            mapped_end = edit["rewrite_end"]
            break
        else:
            break
    if mapped_end is None:
        mapped_end = end + delta_end

    if own_edit is not None:
        mapped_start = min(mapped_start, own_edit["rewrite_start"])
        mapped_end = max(mapped_end, own_edit["rewrite_end"])

    if mapped_end < mapped_start:
        mapped_end = mapped_start
    return mapped_start, mapped_end


def sentence_cards(scan):
    passage = scan["passage"]
    cards = []
    for a, b in scan["sentences"]:
        if not passage[a:b].strip():
            continue
        cards.append({"id": f"S{len(cards) + 1}", "start": a, "end": b, "reason": "",
                      "flag_ids": [], "cue_ids": [], "background_ids": [], "judgment_indices": []})
    return cards


def index_flags(cards, flags):
    ends = [card["end"] for card in cards]
    owners = {}
    for f in flags:
        i = bisect_right(ends, f["start"])
        if i == len(cards) or f["start"] < cards[i]["start"] or f["end"] > cards[i]["end"]:
            raise ValueError(f"Finding {f['id']} must fall inside one sentence.")
        card = cards[i]
        owners[f["id"]] = card["id"]
        card["flag_ids"].append(f["id"])
        bucket = "background_ids" if f.get("priority") == "background" else "cue_ids"
        card[bucket].append(f["id"])
    return owners


def editorial_packet(scan, audience=None):
    cards = sentence_cards(scan)
    flags = {f["id"]: f for f in scan["flags"]}
    index_flags(cards, flags.values())
    packets = []
    for card in cards:
        cues = sorted((flags[i] for i in card["cue_ids"]),
                      key=lambda f: (f["feature"] == "phrase", f["start"], f["end"]))
        signals = []
        phrase_end = -1
        for f in cues:
            cue = {k: f[k] for k in ("id", "feature", "quote", "evidence")}
            if f["feature"] == "phrase":
                if f["start"] < phrase_end:
                    signals[-1].setdefault("overlapping", []).append(cue)
                    phrase_end = max(phrase_end, f["end"])
                    continue
                phrase_end = f["end"]
            signals.append(cue)
        packets.append({"id": card["id"], "text": scan["passage"][card["start"]:card["end"]].strip(),
                        "cues": signals, "background_count": len(card["background_ids"])})
    return {"audience": audience, "passage": scan["passage"], "sentences": packets}


def sentence_judgments(cards, owners, responses, background_aliases):
    responses = _require_list(responses, "review.sentences")
    expected = {c["id"] for c in cards}
    by_sentence = {}
    for item in responses:
        _require_mapping(item, "Sentence review")
        sid = _require_str(item.get("id"), "Sentence ID")
        if sid not in expected or sid in by_sentence:
            raise ValueError(f"Unknown or repeated sentence {sid}.")
        by_sentence[sid] = item
    if missing := expected - by_sentence.keys():
        raise ValueError("Missing sentence reviews: " + ", ".join(sorted(missing)))
    judgments = []
    for card in cards:
        sid = card["id"]
        response = by_sentence[sid]
        reason = _require_str(response.get("reason"), f"{sid}.reason").strip()
        if not reason:
            raise ValueError(f"{sid} needs a reader-specific reason.")
        card["reason"] = reason
        cited = set()
        for issue in _require_list(response.get("issues"), f"{sid}.issues"):
            _require_mapping(issue, f"Issue in {sid}")
            ids = _require_list(issue.get("ids"), f"{sid}.ids")
            ids = [background_aliases.get(i, i) if isinstance(i, str) else i for i in ids]
            if not ids or any(not isinstance(i, str) or owners.get(i) != sid for i in ids):
                raise ValueError(f"{sid} issue needs findings from that sentence.")
            kind = issue.get("kind")
            if kind not in ("clarity", "copyedit", "question"):
                raise ValueError(f"Unknown issue kind in {sid}: {kind!r}")
            judgments.append({**issue, "ids": ids, "decision": "Clarify" if kind == "question" else "Revise"})
            cited.update(ids)
        remaining = [i for i in card["flag_ids"] if i not in cited]
        if remaining:
            judgments.append({"ids": remaining, "decision": "Keep", "kind": "keep",
                              "reason": reason, "before": "", "after": ""})
    return judgments


def verify_review(scan_result, review):
    """Validate editorial additions and judgments against scan evidence and apply edits."""
    _require_mapping(scan_result, "Scan result")
    _require_mapping(review, "Review")
    passage = _require_str(scan_result.get("passage"), "scan.passage")
    raw_flags = _require_list(scan_result.get("flags"), "scan.flags")
    raw_code = _require_list(scan_result.get("code", []), "scan.code")
    raw_protected = _require_list(scan_result.get("protected", []), "scan.protected")
    raw_sentences = _require_list(scan_result.get("sentences", []), "scan.sentences")
    additions = _require_list(review.get("additions"), "review.additions")
    if "sentences" in review and "judgments" in review:
        raise ValueError("Provide one editorial response format.")
    cards = sentence_cards(scan_result)

    code_spans = [(int(a), int(b)) for a, b in raw_code]
    code_set = set(code_spans)
    protected_spans = [
        (int(a), int(b), "code" if (int(a), int(b)) in code_set else "quotation")
        for a, b in raw_protected
    ]
    sentences = [(int(a), int(b)) for a, b in raw_sentences]
    line_starts = [0, *(m.end() for m in NEWLINE.finditer(passage))]

    flags_by_id = {}
    ordered_ids = []
    for raw in raw_flags:
        _require_mapping(raw, "Scan flag")
        flag_id = _require_str(raw.get("id"), "flag.id")
        feature = _require_str(raw.get("feature"), f"{flag_id}.feature")
        if feature not in FEATURES:
            raise ValueError(f"Unknown feature {feature!r} on {flag_id}.")
        start = _require_int(raw.get("start"), f"{flag_id}.start")
        end = _require_int(raw.get("end"), f"{flag_id}.end")
        quote = _require_str(raw.get("quote"), f"{flag_id}.quote")
        if not (0 <= start < end <= len(passage)) or passage[start:end] != quote:
            raise ValueError(f"{flag_id} offsets ({start}..{end}) do not match passage text.")
        if flag_id in flags_by_id:
            raise ValueError(f"Duplicate scan finding ID {flag_id}.")
        line = raw.get("line")
        if isinstance(line, bool) or not isinstance(line, int):
            line = bisect_right(line_starts, start)
        evidence = raw.get("evidence")
        if raw.get("priority", "cue") not in ("cue", "background"):
            raise ValueError(f"Unknown evidence priority on {flag_id}.")
        flags_by_id[flag_id] = {
            "id": flag_id,
            "origin": "machine",
            "priority": raw.get("priority", "cue"),
            "priority_reason": raw.get("priority_reason", ""),
            "evidence_kind": "link_grammar" if feature == "attachment" else "measured",
            "feature": feature,
            "feature_label": FEATURES[feature],
            "start": start,
            "end": end,
            "line": line,
            "quote": quote,
            "evidence": evidence,
            "evidence_text": format_evidence(feature, evidence),
            "occurrence": None,
        }
        ordered_ids.append(flag_id)

    background_aliases = {}
    for i, extra in enumerate(additions, 1):
        _require_mapping(extra, f"Editorial addition E{i}")
        quote = extra.get("quote")
        kind = extra.get("feature")
        evidence = extra.get("evidence")
        occurrence = extra.get("occurrence")
        if (
            not isinstance(quote, str)
            or not quote
            or kind not in EDITORIAL_FEATURES
            or not isinstance(evidence, str)
            or not evidence.strip()
        ):
            raise ValueError("An editorial addition needs a feature, an exact quote and evidence.")
        occurrence = _require_int(occurrence, f"E{i}.occurrence")
        matches = list(occurrences(passage, quote))
        index = occurrence - 1
        if not 0 <= index < len(matches):
            raise ValueError(
                f"Could not locate editorial addition E{i} (occurrence {occurrence} of {len(matches)})."
            )
        a, b = matches[index]
        if not any(start <= a and b <= end for start, end in sentences):
            raise ValueError(f"E{i} must be within a single sentence.")
        if any(
            code_blocks_finding(passage, kind, a, b, code)
            for code in code_spans
        ):
            raise ValueError(f"E{i} points into code.")
        duplicate = next((f for f in flags_by_id.values()
                          if (kind, a, b) == (f["feature"], f["start"], f["end"])), None)
        if duplicate:
            if "sentences" in review and duplicate["priority"] == "background":
                background_aliases[f"E{i}"] = duplicate["id"]
                continue
            raise ValueError(f"E{i} duplicates existing finding {duplicate['id']}.")
        flag_id = f"E{i}"
        flags_by_id[flag_id] = {
            "id": flag_id,
            "origin": "editorial",
            "priority": "cue",
            "priority_reason": "",
            "evidence_kind": "editorial_qualitative",
            "feature": kind,
            "feature_label": EDITORIAL_FEATURES[kind],
            "start": a,
            "end": b,
            "line": bisect_right(line_starts, a),
            "quote": quote,
            "evidence": evidence,
            "evidence_text": evidence,
            "occurrence": occurrence,
        }
        ordered_ids.append(flag_id)

    owners = index_flags(cards, flags_by_id.values())
    if "sentences" in review:
        raw_judgments = sentence_judgments(cards, owners, review["sentences"], background_aliases)
    else:
        raw_judgments = _require_list(review.get("judgments"), "review.judgments")

    verified_judgments = []
    pending_edits = []
    seen = set()

    for j_index, judgment in enumerate(raw_judgments):
        _require_mapping(judgment, f"Judgment {j_index + 1}")
        ids = _require_list(judgment.get("ids"), f"Judgment {j_index + 1}.ids")
        if not ids or any(not isinstance(item, str) for item in ids):
            raise ValueError(f"Unknown or repeated finding in {ids}.")
        if len(set(ids)) != len(ids):
            raise ValueError(f"Unknown or repeated finding in {ids}.")
        unknown = [i for i in ids if i not in flags_by_id]
        if unknown:
            raise ValueError(f"Unknown or repeated finding in {ids} (unknown: {', '.join(unknown)}).")
        repeated = [i for i in ids if i in seen]
        if repeated:
            raise ValueError(f"Unknown or repeated finding in {ids} (already judged: {', '.join(repeated)}).")
        seen.update(ids)

        verdict = judgment.get("decision")
        reason = judgment.get("reason")
        before = judgment.get("before")
        after = judgment.get("after")
        if (
            verdict not in DECISIONS
            or not isinstance(reason, str)
            or not reason.strip()
            or not isinstance(before, str)
            or not isinstance(after, str)
        ):
            raise ValueError(f"Missing decision or rationale for {ids}.")

        group = [flags_by_id[i] for i in ids]
        entry = {
            "index": j_index,
            "ids": list(ids),
            "decision": verdict,
            "kind": judgment.get("kind", {"Revise": "clarity", "Clarify": "question", "Keep": "keep"}[verdict]),
            "reason": reason,
            "before": before,
            "after": after,
            "edit_index": None,
            "protected_spans": [],
        }

        if verdict == "Revise":
            if not before or not after.strip() or after == before:
                raise ValueError(f"{ids} needs an exact source fragment and a changed replacement.")
            matches = [
                span
                for span in occurrences(passage, before)
                if all(overlaps(span, (f["start"], f["end"])) for f in group)
            ]
            if len(matches) != 1:
                detail = (
                    "no occurrence overlaps all cited findings"
                    if not matches
                    else f"{len(matches)} occurrences overlap all cited findings; include more context"
                )
                raise ValueError(f"{ids} must locate one edit touching each cited finding ({detail}).")
            before_start, before_end = matches[0]
            sentence_index = next(
                (idx for idx, (a, b) in enumerate(sentences) if a <= before_start and before_end <= b),
                None,
            )
            if sentence_index is None:
                raise ValueError(f"{ids} replacement must stay within its source sentence.")
            if NUMBERS.findall(before) != NUMBERS.findall(after):
                raise ValueError(f"{ids} changed or reordered a numeric literal.")
            src_start, src_end, replacement = changed_span(before_start, before, after)
            if not any(touches((src_start, src_end), (f["start"], f["end"])) for f in group):
                raise ValueError(
                    f"{ids} effective edit (chars {src_start}–{src_end}) does not touch any cited finding."
                )
            edit_record = {
                "judgment_index": j_index,
                "kind": entry["kind"],
                "ids": list(ids),
                "before": before,
                "after": after,
                "before_start": before_start,
                "before_end": before_end,
                "source_start": src_start,
                "source_end": src_end,
                "removed": passage[src_start:src_end],
                "replacement": replacement,
                "sentence_index": sentence_index,
            }
            pending_edits.append(edit_record)
        elif before or after:
            raise ValueError(f"Only Revise may supply replacement text ({ids}).")

        if verdict == "Clarify":
            label = f"unresolved reading ({', '.join(ids)})"
            for f in group:
                p_start = f["start"]
                p_end = f["end"]
                if f["feature"] == "attachment" and isinstance(f["evidence"], dict):
                    hosts = f["evidence"].get("possible_hosts", [])
                    if hosts:
                        p_start = min(p_start, *(h["start"] for h in hosts))
                        p_end = max(p_end, *(h["start"] + len(h["word"]) for h in hosts))
                protected_spans.append((p_start, p_end, label))
                entry["protected_spans"].append([p_start, p_end])

        verified_judgments.append(entry)

    if missing := flags_by_id.keys() - seen:
        raise ValueError(f"Missing decisions for {', '.join(sorted(missing))}.")

    # Validate non-overlapping edits, compatible before->after context, and protection boundaries.
    sorted_edits = sorted(pending_edits, key=lambda e: (e["source_start"], e["source_end"]))
    protected_spans.sort()
    prev = None
    for edit in sorted_edits:
        es, ee = edit["source_start"], edit["source_end"]
        if prev is not None:
            ps, pe = prev["source_start"], prev["source_end"]
            if es < pe or (es == pe and (ps == pe or es == ee)):
                raise ValueError(
                    f"An edit ({', '.join(edit['ids'])}) overlaps another edit ({', '.join(prev['ids'])})."
                )
        quote_cursor = 0
        for p_start, p_end, kind in protected_spans:
            if not overlaps((es, ee), (p_start, p_end)):
                continue
            if kind == "quotation" and es <= p_start and p_end <= ee:
                quote = passage[p_start:p_end]
                before, after = edit["removed"], edit["replacement"]
                offset = after.find(quote)
                if offset >= quote_cursor and before.count(quote) == after.count(quote) == 1:
                    quote_cursor = offset + len(quote)
                    continue
            raise ValueError(
                f"An edit ({', '.join(edit['ids'])}) overlaps {kind} at chars {p_start}–{p_end}."
            )
        prev = edit

    for idx_a, edit_a in enumerate(sorted_edits):
        span_a = (edit_a["source_start"], edit_a["source_end"])
        for idx_b, edit_b in enumerate(sorted_edits):
            if idx_a == idx_b:
                continue
            before_b = (edit_b["before_start"], edit_b["before_end"])
            if overlaps(span_a, before_b):
                raise ValueError(
                    f"An edit ({', '.join(edit_a['ids'])}) modifies context quoted by another edit "
                    f"({', '.join(edit_b['ids'])})."
                )

    # Apply edits left-to-right to compute exact rewrite and rewrite offsets.
    parts = []
    cursor = 0
    rewrite_len = 0
    edits_by_judgment = {}
    for edit_idx, edit in enumerate(sorted_edits):
        es, ee = edit["source_start"], edit["source_end"]
        unchanged = passage[cursor:es]
        parts.append(unchanged)
        rewrite_len += len(unchanged)
        edit["rewrite_start"] = rewrite_len
        rep = edit["replacement"]
        parts.append(rep)
        rewrite_len += len(rep)
        edit["rewrite_end"] = rewrite_len
        cursor = ee
        verified_judgments[edit["judgment_index"]]["edit_index"] = edit_idx
        edits_by_judgment[edit["judgment_index"]] = edit
    parts.append(passage[cursor:])
    rewrite = "".join(parts)

    # Enrich flags with decision link, rewrite offsets, distinct flagged repetitions, and overlap links.
    flag_to_judgment = {}
    for entry in verified_judgments:
        for fid in entry["ids"]:
            flag_to_judgment[fid] = entry

    ordered_flags = [flags_by_id[fid] for fid in ordered_ids]
    flagged_spans_by_quote = {}
    for f in ordered_flags:
        flagged_spans_by_quote.setdefault(f["quote"], set()).add((f["start"], f["end"]))
    flagged_spans_by_quote = {q: sorted(spans) for q, spans in flagged_spans_by_quote.items()}

    flags_by_decision = {d: 0 for d in DECISIONS}
    feature_labels = dict(FEATURES)
    if any(f["feature"] == "wording" for f in ordered_flags):
        feature_labels["wording"] = EDITORIAL_FEATURES["wording"]
    flags_by_feature = dict.fromkeys(feature_labels, 0)

    enriched_flags = []
    for f in ordered_flags:
        judgment = flag_to_judgment[f["id"]]
        own_edit = edits_by_judgment.get(judgment["index"])
        rw_start, rw_end = _map_span_to_rewrite(f["start"], f["end"], sorted_edits, own_edit=own_edit)
        distinct_spans = flagged_spans_by_quote[f["quote"]]
        occ_idx = distinct_spans.index((f["start"], f["end"])) + 1
        overlapping_ids = [
            other["id"]
            for other in ordered_flags
            if other["id"] != f["id"] and overlaps((f["start"], f["end"]), (other["start"], other["end"]))
        ]
        enriched = {
            **f,
            "decision": judgment["decision"],
            "judgment_index": judgment["index"],
            "rewrite_start": rw_start,
            "rewrite_end": rw_end,
            "quote_occurrence_index": occ_idx,
            "quote_occurrences": len(distinct_spans),
            "overlapping_flag_ids": overlapping_ids,
        }
        enriched_flags.append(enriched)
        flags_by_decision[judgment["decision"]] += 1
        flags_by_feature[f["feature"]] += 1

    decision_counts = {d: sum(j["decision"] == d for j in verified_judgments) for d in DECISIONS}
    absent_features = [name for key, name in FEATURES.items() if flags_by_feature[key] == 0]

    for card in cards:
        actions = {flag_to_judgment[i]["index"] for i in card["flag_ids"]
                   if flag_to_judgment[i]["decision"] != "Keep"}
        card["judgment_indices"] = sorted(actions)
        if not card["reason"]:
            card["reason"] = " ".join(dict.fromkeys(flag_to_judgment[i]["reason"] for i in card["flag_ids"]
                                                    if flag_to_judgment[i]["decision"] == "Keep"))
    background = sum(f.get("priority") == "background" for f in raw_flags)
    return {
        "schema_version": 2,
        "sentence_reviews": cards,
        "passage": passage,
        "rewrite": rewrite,
        "features": feature_labels,
        "method": scan_result.get("method", {}),
        "attachment_limits": scan_result.get("attachment_limits", []),
        "code": [[a, b] for a, b in code_spans],
        "protected": [[int(a), int(b)] for a, b in raw_protected],
        "sentences": [[a, b] for a, b in sentences],
        "flags": enriched_flags,
        "judgments": verified_judgments,
        "edits": sorted_edits,
        "summary": {
            "total_flags": len(enriched_flags),
            "sentences_reviewed": len(cards) if "sentences" in review else len({owners[f] for f in seen}),
            "changed_sentences": len({e["sentence_index"] for e in sorted_edits}),
            "clarity_edits": sum(e["kind"] == "clarity" for e in sorted_edits),
            "copyedits": sum(e["kind"] == "copyedit" for e in sorted_edits),
            "questions": decision_counts["Clarify"],
            "primary_flags": len(raw_flags) - background,
            "background_flags": background,
            "machine_flags": sum(f["origin"] == "machine" for f in enriched_flags),
            "editorial_flags": sum(f["origin"] == "editorial" for f in enriched_flags),
            "decisions": decision_counts,
            "flags_by_decision": flags_by_decision,
            "flags_by_feature": flags_by_feature,
            "absent_features": absent_features,
            "overlapping_flag_count": sum(bool(f["overlapping_flag_ids"]) for f in enriched_flags),
            "repeated_quote_groups": sum(1 for spans in flagged_spans_by_quote.values() if len(spans) > 1),
        },
    }


def format_markdown(verified, *, flag_first=False):
    """Render a verified review object into the standard Markdown report."""
    flags = verified["flags"]
    judgments = verified["judgments"]
    inventory = []
    for f in flags:
        quote = json.dumps(f["quote"], ensure_ascii=False)
        origin = " · editorial candidate" if f["origin"] == "editorial" else ""
        rank = f" Background evidence. {f['priority_reason']}" if f["priority"] == "background" and not flag_first else ""
        inventory.append(
            f"- {f['id']} · line {f['line']}, chars {f['start']}–{f['end']} · "
            f"{f['feature_label']}{origin} · {quote} — {f['evidence_text']}{rank}"
        )
    absent = verified["summary"]["absent_features"]
    if absent:
        inventory.append("No candidates listed for " + ", ".join(absent) + ".")
    method = verified.get("method") or {}
    link_grammar = method.get("link_grammar", "")
    if link_grammar == "disabled" or str(link_grammar).startswith("unavailable"):
        inventory.append(f"Attachment check {link_grammar}.")
    if limits := verified.get("attachment_limits"):
        inventory.append(
            "Partial attachment coverage at source offsets "
            + ", ".join(f"{d['offset']} ({d['reason']})" for d in limits)
            + "."
        )
    if flag_first:
        rows = []
        for judgment in judgments:
            rows.append(f"- {', '.join(judgment['ids'])} · **{judgment['decision']}** · {judgment['reason']}")
            if judgment["decision"] == "Revise":
                rows.append(f"  {judgment['before']} → {judgment['after']}")
        return ("## Feature inventory\n\n" + "\n".join(inventory) + "\n\n## Flag judgments\n\n"
                + "\n".join(rows) + "\n\n## Proposed rewrite\n\n" + verified["rewrite"])
    decisions = []
    for card in verified["sentence_reviews"]:
        sentence = verified["passage"][card["start"]:card["end"]].strip()
        decisions.append(f"### {card['id']} · {sentence}\n\n{card['reason']}")
        for idx in card["judgment_indices"]:
            j = judgments[idx]
            decisions.append(f"**{j['kind'].title()}** ({', '.join(j['ids'])}) · {j['reason']}")
            if j["decision"] == "Revise":
                decisions.append(f"{j['before']} → {j['after']}")
    t = verified["summary"]
    summary = (f"{t['sentences_reviewed']} sentences reviewed · {t['clarity_edits']} clarity edits · "
               f"{t['copyedits']} copyedits · {t['questions']} questions")
    return (summary + "\n\n## Clarity judgments\n\n" + "\n\n".join(decisions)
            + "\n\n<details><summary>Feature inventory</summary>\n\n" + "\n".join(inventory)
            + "\n\n</details>\n\n## Proposed rewrite\n\n" + verified["rewrite"])


def render(scan_result, review):
    """Validate and format a review as Markdown (backwards-compatible entry point)."""
    return format_markdown(verify_review(scan_result, review))
