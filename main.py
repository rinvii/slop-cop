#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


RULES: Dict[str, Dict[str, Any]] = {
    "overused-intensifiers": {"name": "Overused Intensifier", "requiresLLM": False},
    "elevated-register": {"name": "Elevated Register", "requiresLLM": False},
    "filler-adverbs": {"name": "Filler Adverb", "requiresLLM": False},
    "metaphor-crutch": {"name": "Metaphor Crutch", "requiresLLM": False},
    "em-dash-pivot": {"name": "Em-Dash Overuse", "requiresLLM": False},
    "negation-pivot": {"name": "Negation Pivot", "requiresLLM": False},
    "colon-elaboration": {"name": "Colon Elaboration", "requiresLLM": False},
    "question-then-answer": {"name": "Question-Then-Answer", "requiresLLM": False},
    "staccato-burst": {"name": "Staccato Burst", "requiresLLM": False},
    "hedge-stack": {"name": "Hedge Stack", "requiresLLM": False},
    "parenthetical-qualifier": {"name": "Parenthetical Qualifier", "requiresLLM": False},
    "unnecessary-contrast": {"name": "Unnecessary Contrast", "requiresLLM": False},
    "false-conclusion": {"name": "False Conclusion", "requiresLLM": False},
    "connector-addiction": {"name": "Connector Addiction", "requiresLLM": False},
    "listicle-instinct": {"name": "Listicle Instinct", "requiresLLM": False},
    "anaphora-abuse": {"name": "Anaphora Abuse", "requiresLLM": False},
    "gerund-litany": {"name": "Gerund Fragment Litany", "requiresLLM": False},
    "pedagogical-aside": {"name": "Pedagogical Aside", "requiresLLM": False},
    "listicle-trench-coat": {"name": "Listicle in a Trench Coat", "requiresLLM": False},
    "vague-attribution": {"name": "Vague Attribution", "requiresLLM": False},
    "bold-first-bullets": {"name": "Bold-First Bullets", "requiresLLM": False},
    "unicode-arrows": {"name": "Unicode Decoration", "requiresLLM": False},
    "concept-label": {"name": "Invented Concept Label", "requiresLLM": False},
    "dramatic-fragment": {"name": "Dramatic Fragment", "requiresLLM": False},
    "superficial-analysis": {"name": "Superficial Analysis", "requiresLLM": False},
    "false-range": {"name": "False Range", "requiresLLM": False},
    "triple-construction": {"name": "Triple Construction", "requiresLLM": False},
    "short-hook-paragraph": {"name": "Short-Hook Paragraph", "requiresLLM": False},
    "throat-clearing": {"name": "Throat-Clearing Opener", "requiresLLM": True},
    "sycophantic-frame": {"name": "Sycophantic Frame", "requiresLLM": True},
    "balanced-take": {"name": "Balanced Take", "requiresLLM": True},
    "unnecessary-elaboration": {"name": "Unnecessary Elaboration", "requiresLLM": True},
    "empathy-performance": {"name": "Empathy Performance", "requiresLLM": True},
    "pivot-paragraph": {"name": "Pivot Paragraph", "requiresLLM": True},
    "grandiose-stakes": {"name": "Grandiose Stakes", "requiresLLM": True},
    "historical-analogy": {"name": "Historical Analogy Stack", "requiresLLM": True},
    "false-vulnerability": {"name": "False Vulnerability", "requiresLLM": True},
    "dead-metaphor": {"name": "Dead Metaphor", "requiresLLM": True},
    "one-point-dilution": {"name": "One-Point Dilution", "requiresLLM": True},
    "fractal-summaries": {"name": "Fractal Summaries", "requiresLLM": True},
}


INTENSIFIERS = [
    "crucial", "vital", "robust", "comprehensive", "fundamental", "arguably",
    "straightforward", "noteworthy", "realm", "landscape", "leverage", "delve",
    "tapestry", "multifaceted", "nuanced", "pivotal", "unprecedented", "navigate",
    "foster", "underscore", "resonate", "embark", "streamline", "spearhead",
    "paradigm", "synergy", "holistic", "transformative", "cutting-edge", "innovative",
    "dynamic", "harness",
]
ELEVATED = [
    "utilize", "utilise", "utilization", "commence", "facilitate", "endeavor",
    "endeavour", "demonstrate", "ascertain", "ameliorate", "elucidate", "promulgate",
    "cognizant", "craft", "in the context of", "at this juncture", "moving forward",
]
FILLER = [
    "importantly", "essentially", "fundamentally", "ultimately", "inherently",
    "particularly", "increasingly", "certainly", "undoubtedly", "obviously", "clearly",
    "simply", "basically", "quite", "rather", "very", "really", "truly",
]
METAPHORS = [
    "double-edged sword", "tip of the iceberg", "north star", "elephant in the room",
    "perfect storm", "game changer", "low hanging fruit", "move the needle",
    "paradigm shift", "silver bullet", "deep dive", "at the end of the day",
]


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Self-contained Slop Cop checker.")
    p.add_argument("--input", required=True, help="Path to raw input text file.")
    p.add_argument("--output", required=True, help="Path to output JSON file.")
    p.add_argument(
        "--llm",
        action="store_true",
        help="Enable LLM-only rules (disabled by default).",
    )
    # Backwards-compat: older versions used --no-llm. LLM is disabled by default now,
    # so this flag is parsed but has no effect.
    p.add_argument(
        "--no-llm",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    p.add_argument(
        "--agent-model",
        default="",
        help="Optional Cursor model name for agent CLI (e.g., gpt-5).",
    )
    p.add_argument(
        "--agent-workspace",
        default="",
        help="Optional workspace path for agent CLI. If omitted, auto-detects git repo root.",
    )
    p.add_argument(
        "--allow-llm-fallback",
        action="store_true",
        help="If set, continue with client-only results when LLM pass fails.",
    )
    return p


def split_paragraphs(text: str) -> List[Tuple[str, int]]:
    out: List[Tuple[str, int]] = []
    for m in re.finditer(r"(?:^|\n\s*\n)(.*?)(?=(?:\n\s*\n)|\Z)", text, flags=re.S):
        chunk = m.group(1)
        if chunk.strip():
            out.append((chunk, m.start(1)))
    return out


def split_sentences(text: str) -> List[Tuple[str, int]]:
    out: List[Tuple[str, int]] = []
    for m in re.finditer(r"[^.!?]*[.!?]+(?:\s+|$)|[^.!?]+$", text):
        s = m.group(0)
        if s.strip():
            out.append((s, m.start()))
    return out


def index_to_line_col(text: str, index: int) -> Tuple[int, int]:
    line = text.count("\n", 0, index) + 1
    last_nl = text.rfind("\n", 0, index)
    col = index + 1 if last_nl == -1 else index - last_nl
    return (line, col)


def add_match(results: List[Dict[str, Any]], rule_id: str, start: int, end: int, text: str) -> None:
    results.append({"ruleId": rule_id, "startIndex": start, "endIndex": end, "matchedText": text[start:end]})


def run_client_detectors(text: str) -> List[Dict[str, Any]]:
    r: List[Dict[str, Any]] = []
    for word in INTENSIFIERS:
        for m in re.finditer(rf"\b{re.escape(word)}s?\b", text, flags=re.I):
            add_match(r, "overused-intensifiers", m.start(), m.end(), text)
    for word in ELEVATED:
        for m in re.finditer(rf"\b{re.escape(word)}\b", text, flags=re.I):
            add_match(r, "elevated-register", m.start(), m.end(), text)
    for word in FILLER:
        for m in re.finditer(rf"\b{re.escape(word)}\b", text, flags=re.I):
            add_match(r, "filler-adverbs", m.start(), m.end(), text)
    for phrase in METAPHORS:
        for m in re.finditer(rf"\b{re.escape(phrase)}\b", text, flags=re.I):
            add_match(r, "metaphor-crutch", m.start(), m.end(), text)

    for m in re.finditer(r"[—–]", text):
        add_match(r, "em-dash-pivot", m.start(), m.end(), text)
    for m in re.finditer(r"\b(?:not|don't|doesn't|isn't|wasn't|aren't|never|no longer)\b[^.!?\n]{3,90},?\s+but\b", text, flags=re.I):
        add_match(r, "negation-pivot", m.start(), m.end(), text)
    for m in re.finditer(r"[^.!?\n]{5,50}:[^:\n]{20,}", text):
        c = m.group(0).find(":")
        add_match(r, "colon-elaboration", m.start() + c, m.start() + c + 1, text)
    for m in re.finditer(r"\([^)]{20,}\)", text):
        add_match(r, "parenthetical-qualifier", m.start(), m.end(), text)
    for m in re.finditer(r"\b(whereas|as opposed to|unlike|in contrast to)\b", text, flags=re.I):
        add_match(r, "unnecessary-contrast", m.start(), m.end(), text)
    for m in re.finditer(r"(^|[.!?]\s+|\n\s*)(in conclusion|to summarize|at the end of the day|moving forward)\b", text, flags=re.I):
        s = m.start() + len(m.group(1))
        add_match(r, "false-conclusion", s, m.end(), text)
    for m in re.finditer(r"(^|\n\s*|[.!?]\s+)(furthermore|moreover|additionally|however|that said)[,\s]", text, flags=re.I):
        s = m.start() + len(m.group(1))
        add_match(r, "connector-addiction", s, m.end(), text)
    for m in re.finditer(r"\b(experts argue|experts say|studies show|research suggests)\b", text, flags=re.I):
        add_match(r, "vague-attribution", m.start(), m.end(), text)
    for m in re.finditer(r"^[ \t]*[-*•][ \t]+\*\*[^*\n]+\*\*", text, flags=re.M):
        add_match(r, "bold-first-bullets", m.start(), m.end(), text)
    for m in re.finditer(r"→", text):
        add_match(r, "unicode-arrows", m.start(), m.end(), text)
    for m in re.finditer(r"\b[a-z]+\s+(paradox|trap|creep|vacuum|inversion|chasm)\b", text, flags=re.I):
        add_match(r, "concept-label", m.start(), m.end(), text)
    for m in re.finditer(r",\s+(highlighting|underscoring|showcasing|reflecting|cementing|embodying|encapsulating)\s+(its|the|their|this)\s+(importance|role|significance|legacy|power|spirit|nature|value)\b", text, flags=re.I):
        add_match(r, "superficial-analysis", m.start(), m.end(), text)
    for m in re.finditer(r"(?:doesn't|does not|didn't|did not|comes?|came|emerge[sd]?|appear[sd]?|arose?|arise[s]?|happen[sed]*)\s+from\s+nowhere", text, flags=re.I):
        add_match(r, "false-range", m.start(), m.end(), text)

    # Triple construction and short-hook paragraph (matches your deployment behavior)
    for m in re.finditer(r"\b[^,.!?;\n]{2,80},\s*[^,.!?;\n]{2,80},\s*(?:and|or)\s+[^,.!?;\n]{2,120}\b", text, flags=re.I):
        if m.group(0).count(",") == 2:
            add_match(r, "triple-construction", m.start(), m.end(), text)
    for m in re.finditer(r"\bfrom\s+[^,.!?;\n]{1,60}\s+to\s+[^,.!?;\n]{1,60}\s+to\s+[^,.!?;\n]{1,60}\b", text, flags=re.I):
        add_match(r, "triple-construction", m.start(), m.end(), text)
    for m in re.finditer(r"\bfrom\s+[^,.!?;\n]{1,60}\s+to\s+[^,.!?;\n]{1,60}\s+and\s+[^,.!?;\n]{1,60}\b", text, flags=re.I):
        add_match(r, "triple-construction", m.start(), m.end(), text)

    for para, pstart in split_paragraphs(text):
        sents = [s.strip() for s, _ in split_sentences(para) if s.strip()]
        if len(sents) < 3:
            continue
        fw = len(sents[0].split())
        if fw > 10:
            continue
        longer = [s for s in sents[1:] if len(s.split()) >= max(12, fw + 4)]
        if len(longer) >= 2:
            add_match(r, "short-hook-paragraph", pstart, pstart + len(para), text)

    # Question-then-answer, hedge stack, staccato, listicle, anaphora, gerund, pedagogical, trench coat, dramatic
    sent_pairs = split_sentences(text)
    for i in range(len(sent_pairs) - 1):
        s1, o1 = sent_pairs[i]
        s2, o2 = sent_pairs[i + 1]
        if s1.strip().endswith("?") and not s2.strip().endswith("?") and len(s2.strip()) <= 120:
            add_match(r, "question-then-answer", o1, o2 + len(s2), text)
    hedges = ["perhaps", "arguably", "seemingly", "apparently", "possibly", "potentially", "might", "could", "may"]
    for s, o in sent_pairs:
        c = sum(1 for h in hedges if re.search(rf"\b{re.escape(h)}\b", s, flags=re.I))
        if c >= 2:
            add_match(r, "hedge-stack", o, o + len(s), text)
    i = 0
    while i < len(sent_pairs):
        wc = lambda x: len(x.strip().split())
        if wc(sent_pairs[i][0]) <= 8:
            j = i + 1
            while j < len(sent_pairs) and wc(sent_pairs[j][0]) <= 8:
                j += 1
            if j - i >= 3:
                add_match(r, "staccato-burst", sent_pairs[i][1], sent_pairs[j - 1][1] + len(sent_pairs[j - 1][0]), text)
                i = j
                continue
        i += 1
    for m in re.finditer(r"(?:^|\n)(\s*\d+[.)]\s+[^\n]+)(\n\s*\d+[.)]\s+[^\n]+){2,}", text, flags=re.M):
        items = [x for x in m.group(0).splitlines() if re.match(r"^\s*\d+[.)]\s", x)]
        if len(items) in {3, 5, 7, 10}:
            add_match(r, "listicle-instinct", m.start(), m.end(), text)
    for m in re.finditer(r"(?:^|\n)(\s*[-*•]\s+[^\n]+)(\n\s*[-*•]\s+[^\n]+){2,}", text, flags=re.M):
        items = [x for x in m.group(0).splitlines() if re.match(r"^\s*[-*•]\s", x)]
        if len(items) in {3, 5, 7, 10}:
            add_match(r, "listicle-instinct", m.start(), m.end(), text)
    for m in re.finditer(r"\b(Let's break this down|Let's unpack|Let's explore|Think of it as|Think of this as)\b", text, flags=re.I):
        add_match(r, "pedagogical-aside", m.start(), m.end(), text)
    for m in re.finditer(r"(^|[.!?]\s+|\n\s*)the\s+(first|second|third|fourth|fifth)\b", text, flags=re.I):
        s = m.start() + len(m.group(1))
        add_match(r, "listicle-trench-coat", s, m.end(), text)
    for para, pstart in split_paragraphs(text):
        t = para.strip()
        words = [w for w in re.split(r"\s+", t) if w]
        if 1 <= len(words) <= 4 and not t.endswith(":"):
            if not re.search(r"[.!?]$", t):
                continue
            add_match(r, "dramatic-fragment", pstart, pstart + len(para), text)
    for para, pstart in split_paragraphs(text):
        sents = [x for x in split_sentences(para)]
        if len(sents) < 3:
            continue
        norm = []
        for s, _ in sents:
            w = [x for x in re.split(r"\s+", s.strip()) if x]
            if not w:
                norm.append("")
                continue
            if w[0].lower() in {"and", "but", "or"} and len(w) > 1:
                w = w[1:]
            norm.append(re.sub(r"[^a-z]", "", w[0].lower()) if w else "")
        i = 0
        while i < len(norm):
            if not norm[i] or norm[i] in {"a", "an", "the", "in", "on", "at", "to", "of"}:
                i += 1
                continue
            j = i + 1
            while j < len(norm) and norm[j] == norm[i]:
                j += 1
            if j - i >= 3:
                add_match(r, "anaphora-abuse", pstart + sents[i][1], pstart + sents[j - 1][1] + len(sents[j - 1][0]), text)
                i = j
                continue
            i += 1
    i = 0
    while i < len(sent_pairs):
        st = sent_pairs[i][0].strip()
        if len(st.split()) <= 8 and re.match(r"^[A-Z][a-z]+ing\b", st):
            j = i + 1
            while j < len(sent_pairs):
                st2 = sent_pairs[j][0].strip()
                if len(st2.split()) <= 8 and re.match(r"^[A-Z][a-z]+ing\b", st2):
                    j += 1
                else:
                    break
            if j - i >= 2:
                add_match(r, "gerund-litany", sent_pairs[i][1], sent_pairs[j - 1][1] + len(sent_pairs[j - 1][0]), text)
                i = j
                continue
        i += 1

    # Deduplicate same rule/span
    seen = set()
    deduped: List[Dict[str, Any]] = []
    for v in r:
        key = (v["ruleId"], v["startIndex"], v["endIndex"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(v)
    return deduped


def llm_only_rule_ids() -> List[str]:
    return [rid for rid, meta in RULES.items() if meta["requiresLLM"]]


def _extract_agent_result(stdout: str) -> str:
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError("Agent returned empty output.")
    payload = json.loads(lines[-1])
    if payload.get("type") != "result" or payload.get("subtype") != "success":
        raise RuntimeError(f"Agent call failed: {payload}")
    result = payload.get("result", "")
    if not isinstance(result, str):
        raise RuntimeError("Agent result payload missing text result.")
    return result


def _build_llm_prompt(text: str) -> str:
    rules_json = json.dumps(llm_only_rule_ids(), ensure_ascii=True)
    return (
        "You are extracting ONLY LLM-only Slop Cop violations from text.\n"
        "Return STRICT JSON only. No markdown. No explanation.\n\n"
        "Schema:\n"
        "{\n"
        '  "violations": [\n'
        "    {\n"
        '      "ruleId": "one of allowed IDs",\n'
        '      "startIndex": 0,\n'
        '      "endIndex": 10,\n'
        '      "explanation": "short reason",\n'
        '      "confidence": 0.0\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        f"Allowed rule IDs: {rules_json}\n"
        "Rules:\n"
        "- startIndex/endIndex are character offsets in the given text.\n"
        "- startIndex inclusive, endIndex exclusive.\n"
        "- confidence between 0 and 1.\n"
        "- Return empty list if none.\n\n"
        "Text:\n"
        "-----BEGIN TEXT-----\n"
        f"{text}\n"
        "-----END TEXT-----\n"
    )


def run_agent_llm_rules(text: str, model: str, workspace: str) -> List[Dict[str, Any]]:
    cmd = ["agent", "--trust", "--print", "--output-format", "json", "--mode", "ask", "--workspace", workspace]
    if model:
        cmd.extend(["--model", model])
    cmd.append(_build_llm_prompt(text))
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"agent CLI failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    result_text = _extract_agent_result(proc.stdout)
    data = json.loads(result_text)
    violations = data.get("violations", [])
    if not isinstance(violations, list):
        raise RuntimeError("Invalid agent JSON: 'violations' must be a list.")

    valid: List[Dict[str, Any]] = []
    allowed = set(llm_only_rule_ids())
    n = len(text)
    for v in violations:
        if not isinstance(v, dict):
            continue
        rid = v.get("ruleId")
        if rid not in allowed:
            continue
        try:
            s = int(v.get("startIndex"))
            e = int(v.get("endIndex"))
        except Exception:
            continue
        s = max(0, min(s, n))
        e = max(0, min(e, n))
        if e <= s:
            continue
        conf = v.get("confidence", None)
        try:
            conf = float(conf) if conf is not None else None
        except Exception:
            conf = None
        if conf is not None:
            conf = max(0.0, min(1.0, conf))
        valid.append(
            {
                "ruleId": rid,
                "startIndex": s,
                "endIndex": e,
                "matchedText": text[s:e],
                "explanation": v.get("explanation"),
                "confidence": conf,
                "source": "agent-llm",
            }
        )
    return valid


def resolve_workspace(input_path: Path, explicit_workspace: str) -> str:
    if explicit_workspace:
        return str(Path(explicit_workspace).expanduser().resolve())

    # Prefer git top-level so agent has consistent project context.
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=str(input_path.parent),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return str(input_path.parent)


def main() -> int:
    args = build_arg_parser().parse_args()
    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    text = input_path.read_text(encoding="utf-8")
    violations = run_client_detectors(text)
    for v in violations:
        v["source"] = "client-rule"
        v["confidence"] = 1.0

    llm_error = None
    llm_enabled = args.llm
    if llm_enabled:
        workspace = resolve_workspace(input_path, args.agent_workspace)
        try:
            llm_violations = run_agent_llm_rules(text, args.agent_model, workspace)
            violations.extend(llm_violations)
        except Exception as exc:
            llm_error = str(exc)
            if not args.allow_llm_fallback:
                raise RuntimeError(
                    f"LLM rules are enabled but agent run failed.\n"
                    f"Workspace used: {workspace}\n"
                    f"Error: {llm_error}\n"
                    f"Use --allow-llm-fallback to continue with client-only results."
                )

    rows: List[Dict[str, Any]] = []
    seen = set()
    for v in violations:
        s = int(v["startIndex"])
        e = int(v["endIndex"])
        dedup_key = (v["ruleId"], s, e, v.get("source", ""))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        sl, sc = index_to_line_col(text, s)
        el, ec = index_to_line_col(text, e)
        rows.append(
            {
                "ruleId": v["ruleId"],
                "ruleName": RULES.get(v["ruleId"], {}).get("name", v["ruleId"]),
                "startIndex": s,
                "endIndex": e,
                "startLine": sl,
                "startColumn": sc,
                "endLine": el,
                "endColumn": ec,
                "matchedText": v["matchedText"],
                "explanation": v.get("explanation"),
                "suggestedChange": None,
                "source": v.get("source"),
                "confidence": v.get("confidence"),
            }
        )

    output = {
        "inputFile": str(input_path),
        "detectorMode": "self-contained-client-rules",
        "llmRulesEnabled": llm_enabled,
        "agentWorkspaceUsed": resolve_workspace(input_path, args.agent_workspace),
        "textLength": len(text),
        "totalViolations": len(rows),
        "violations": rows,
        "llmOnlyRulesNotExecuted": [rid for rid, meta in RULES.items() if meta["requiresLLM"]],
    }
    if llm_enabled:
        output["llmOnlyRulesNotExecuted"] = []
        output["llmRunError"] = llm_error
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"Wrote results: {output_path}")
    print(f"Violations: {len(rows)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
