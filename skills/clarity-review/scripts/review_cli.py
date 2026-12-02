import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from review_model import (
    DEFAULT_GAP,
    FEATURES,
    NEWLINE,
    NUMBERS,
    changed_span,
    editorial_packet,
    format_markdown,
    occurrences,
    overlaps,
    render,
    verify_review,
)

ROOT = Path(__file__).resolve().parents[1]


def _load_scan(args):
    if args.scan_json:
        scan_result = json.loads(args.scan_json.read_bytes().decode("utf-8"))
        if args.file:
            text = args.file.read_bytes().decode("utf-8")
            if scan_result.get("passage") != text:
                raise ValueError("Source passage does not match --scan-json passage.")
        elif not sys.stdin.isatty():
            piped = sys.stdin.buffer.read()
            if piped:
                text = piped.decode("utf-8")
                if scan_result.get("passage") != text:
                    raise ValueError("Source passage on stdin does not match --scan-json passage.")
        return scan_result
    data = args.file.read_bytes() if args.file else sys.stdin.buffer.read()
    text = data.decode("utf-8")
    if not text.strip():
        raise ValueError("Supply a passage by file or standard input.")
    from scan import scan

    return scan(text, args.gap, not args.no_attachments)


def rewrite_flags(flags):
    from reference import UNSEEN_PAIR

    groups = {}
    for flag in flags:
        kind = flag["feature"]
        evidence = flag["evidence"]
        row = [flag["start"], flag["quote"]]
        if kind == "phrase" and evidence.startswith(UNSEEN_PAIR) and "priority_reason" in flag:
            group = (UNSEEN_PAIR + " " + flag["priority_reason"]).rstrip()
        else:
            group = FEATURES.get(kind, kind)
            row.append(evidence)
        groups.setdefault(group, []).append(row)
    return groups


def review_request(scan, audience, approach):
    if approach == "sentence":
        directory = ROOT
        schema = ROOT / "scripts" / "judgments.schema.json"
        packet = editorial_packet(scan, audience)
    elif approach == "flags":
        flags = [{k: v for k, v in f.items() if k not in ("priority", "priority_reason")}
                 for f in scan["flags"]]
        directory = ROOT / "references" / "flag-review"
        schema = directory / "judgments.schema.json"
        packet = {"audience": audience, **scan, "flags": flags}
    else:
        directory = ROOT.parent / "clarify-simple"
        schema = None
        packet = {"audience": audience, "passage": scan["passage"], "flags": rewrite_flags(scan["flags"])}
    rubric = (directory / "rubric.md").read_text(encoding="utf-8")
    return rubric, json.dumps(packet, ensure_ascii=False, separators=(",", ":") if approach == "free" else None), schema


def render_decisions(scan, decisions, args):
    flag_first = args.approach == "flags"
    if flag_first and not (isinstance(decisions, dict) and "judgments" in decisions and "sentences" not in decisions):
        raise ValueError("Flag-by-flag review expects flag judgments.")
    verified = verify_review(scan, decisions)
    if flag_first and any(a["feature"] not in FEATURES for a in decisions["additions"]):
        raise ValueError("Flag-by-flag review accepts editorial additions for the original seven feature classes.")
    if args.format == "json":
        return json.dumps(verified, ensure_ascii=False, indent=2) + "\n"
    return format_markdown(verified, flag_first=flag_first)


def main():
    cli = argparse.ArgumentParser(description="Scan English prose locally and optionally review it with Codex.")
    cli.add_argument("--approach", choices=("sentence", "flags", "free"), default="sentence",
                     help="Sentence review, per-flag judgments, or free rewrite")
    cli.add_argument("file", nargs="?", type=Path, help="UTF-8 file (default: stdin)")
    cli.add_argument("--audience", help="Intended readers")
    cli.add_argument("--gap", type=int, default=DEFAULT_GAP, help="Minimum intervening words for a long dependency")
    cli.add_argument("--no-attachments", action="store_true", help="Skip the optional Link Grammar check")
    cli.add_argument("--scan-json", type=Path, help="Reuse previously emitted --scan JSON instead of re-scanning")
    cli.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format for verified reviews (default: markdown)",
    )
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--scan", action="store_true", help="Print local evidence as JSON")
    mode.add_argument("--prompt-only", action="store_true", help="Print the editorial request locally")
    mode.add_argument("--decisions", type=Path, help="Render a review from previously supplied judgment JSON")
    args = cli.parse_args()
    if args.gap <= 0:
        cli.error("--gap must be at least one word.")
    if args.scan and args.scan_json:
        cli.error("--scan cannot be combined with --scan-json.")
    if args.decisions and args.approach == "free":
        cli.error("clarify-simple returns rewritten text directly and accepts no judgment file.")
    result = _load_scan(args)
    if args.scan:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.decisions:
        report = render_decisions(result, json.loads(args.decisions.read_text(encoding="utf-8")), args)
    else:
        rubric, payload, schema = review_request(result, args.audience, args.approach)
        prompt = rubric + "\n\n" + payload
        if args.prompt_only:
            parts = [rubric, payload]
            if schema:
                parts.insert(1, schema.read_text(encoding="utf-8"))
            print(*parts, sep="\n\n")
            return
        with tempfile.TemporaryDirectory() as temp:
            response = Path(temp) / "judgments.json"
            command = [
                "codex",
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                *(["--output-schema", str(schema)] if schema else []),
                "-o",
                str(response),
                "-",
            ]
            for attempt in range(2):
                # Keep provider logs separate from the finished review on stdout.
                run = subprocess.run(
                    command,
                    input=prompt,
                    cwd=temp,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    encoding="utf-8",
                )
                if run.returncode:
                    raise ValueError(
                        "Codex review failed. Use --prompt-only or --scan.\n"
                        + "\n".join(run.stderr.splitlines()[-8:])
                    )
                answer = response.read_text(encoding="utf-8")
                if schema is None:
                    if not answer.strip():
                        raise ValueError("The editor returned an empty rewrite.")
                    report = json.dumps({"rewrite": answer}, ensure_ascii=False) if args.format == "json" else answer
                    break
                try:
                    report = render_decisions(result, json.loads(answer), args)
                    break
                except (ValueError, KeyError, TypeError) as error:
                    if attempt:
                        raise ValueError(f"Could not verify editorial decisions: {error}") from error
                    prompt += f"\n\nPrevious answer:\n{answer}\nRepair this validation error: {error}"
    sys.stdout.buffer.write(report.encode("utf-8"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(str(error))
