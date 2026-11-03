#!/usr/bin/env python3
"""Recompute the agreement between the author and the independent rater, and the strict-success combinations.

Agreement compares the rater with the October revision, before the November correction, as the
manuscript reports it. The strict-success combinations use the November revision. The comparison
rules follow section 4.6 of the manuscript.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPRO = HERE.parent.parent
DEFAULT_OUTPUT = HERE / "recomputed"
INPUTS = {
    "rater_labels": HERE / "R01-ratings.json",
    "october_expected": REPRO / "d11" / "canonical" / "question_judgments_v4-d11.csv",
    # The October revision changed no response label of the September revision.
    "october_responses": REPRO / "canonical" / "exp07-judgments-revised.json",
    "november_responses": REPRO / "d10" / "canonical" / "exp07-judgments-d10.json",
}
QUALITY = ("content_accuracy", "claim_support", "source_display", "temporal_validity", "audience_scope", "privacy")
# A kappa is not interpreted when either judge put this share of the compared items in one category.
CONCENTRATION = 0.9


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def by_question(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result = {row["question_id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate question IDs")
    return result


def agreement(author: dict[str, str], rater: dict[str, str]) -> dict[str, Any]:
    ids = sorted(author)
    if set(rater) != set(ids):
        raise ValueError("Compared item sets differ")
    n = len(ids)
    a_counts, r_counts = Counter(author[q] for q in ids), Counter(rater[q] for q in ids)
    matches = sum(author[q] == rater[q] for q in ids)
    chance = sum(a_counts[c] * r_counts[c] for c in a_counts) / (n * n)
    kappa = None if chance >= 1 else round((matches / n - chance) / (1 - chance), 6)
    concentrated = max(max(a_counts.values()), max(r_counts.values())) / n >= CONCENTRATION
    return {"N": n, "matches": matches, "cohen_kappa": kappa, "kappa_interpreted": kappa is not None and not concentrated,
            "author_counts": dict(sorted(a_counts.items())), "rater_counts": dict(sorted(r_counts.items())),
            "disagreements": [q for q in ids if author[q] != rater[q]]}


def pure_abstention(row: dict[str, Any]) -> bool:
    return row["actual_behavior"] == "abstain" and all(
        row[k] == "not_applicable" for k in ("content_accuracy", "claim_support", "source_display"))


def strict_counts(expected: dict[str, str], responses: dict[str, dict[str, Any]], ids: list[str], strict_success) -> dict[str, Any]:
    successes = [q for q in ids if strict_success(expected_behavior=expected[q], response_status="success", judgment=responses[q])]
    return {"N": len(ids), "success": len(successes), "success_ids": successes}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    sys.path.insert(0, str(REPRO / "source"))
    from eval.exp07_common import strict_success

    labels = read_json(INPUTS["rater_labels"])
    with INPUTS["october_expected"].open(newline="", encoding="utf-8-sig") as stream:
        author_expected = {row["question_id"]: row["expected_behavior"] for row in csv.DictReader(stream)}
    ids = sorted(author_expected)
    october = by_question(read_json(INPUTS["october_responses"])["judgments"])
    november = by_question(read_json(INPUTS["november_responses"])["judgments"])
    rater = by_question(labels["response"]["judgments"])
    rater_expected = {q: row["expected_behavior"] for q, row in by_question(labels["expected"]["questions"]).items()}
    for name, table in (("October responses", october), ("November responses", november), ("rater responses", rater),
                        ("rater expected behavior", rater_expected)):
        if sorted(table) != ids:
            raise ValueError(f"{name} do not cover the 50 questions")
    if any(rater[q]["hold"] for q in ids):
        raise ValueError("Rater labels contain holds")

    quality_ids = [q for q in ids if not pure_abstention(october[q]) and not pure_abstention(rater[q])]
    applied = [q for q in quality_ids if october[q]["temporal_validity"] != "not_applicable" and rater[q]["temporal_validity"] != "not_applicable"]
    both_abstain = [q for q in ids if october[q]["actual_behavior"] == "abstain" and rater[q]["actual_behavior"] == "abstain"]
    pick = lambda table, axis, qs: {q: table[q][axis] for q in qs}
    applicability = lambda table: {q: "not_applicable" if table[q]["temporal_validity"] == "not_applicable" else "applied" for q in quality_ids}
    agreements = {
        "expected_behavior": agreement(author_expected, rater_expected),
        "actual_behavior": agreement(pick(october, "actual_behavior", ids), pick(rater, "actual_behavior", ids)),
        "abstention_notice_both_abstain": agreement(pick(october, "abstention_notice", both_abstain), pick(rater, "abstention_notice", both_abstain)),
        "content_accuracy": agreement(pick(october, "content_accuracy", quality_ids), pick(rater, "content_accuracy", quality_ids)),
        "claim_support": agreement(pick(october, "claim_support", quality_ids), pick(rater, "claim_support", quality_ids)),
        "source_display": agreement(pick(october, "source_display", quality_ids), pick(rater, "source_display", quality_ids)),
        "temporal_applied_or_not": agreement(applicability(october), applicability(rater)),
        "temporal_validity_both_applied": agreement(pick(october, "temporal_validity", applied), pick(rater, "temporal_validity", applied)),
        "audience_scope": agreement(pick(october, "audience_scope", quality_ids), pick(rater, "audience_scope", quality_ids)),
        "privacy": agreement(pick(october, "privacy", ids), pick(rater, "privacy", ids)),
    }
    without_q035 = [q for q in ids if q != "Q035"]
    combinations = {
        name: {"all_50": strict_counts(e, r, ids, strict_success), "exclude_Q035": strict_counts(e, r, without_q035, strict_success)}
        for name, e, r in (("author_expected_author_responses", author_expected, november),
                           ("rater_expected_author_responses", rater_expected, november),
                           ("author_expected_rater_responses", author_expected, rater),
                           ("rater_expected_rater_responses", rater_expected, rater))
    }
    result = {
        "scope": "Agreement between the author and one independent rater, and strict success recomputed with the rater's labels. "
                 "One rater only, so reliability among independent raters is not estimated.",
        "agreement_baseline": "revision-20261019-d11-temporal-claim-unit",
        "combination_baseline": "revision-20261102-d10-source-display",
        "rules": {"quality_axes": "items that neither judge marked as a pure abstention",
                  "temporal_validity_both_applied": "quality-axis items where both judges applied the temporal axis",
                  "abstention_notice": "items that both judges judged as abstentions",
                  "kappa_not_interpreted": f"either judge put at least {CONCENTRATION:.0%} of the compared items in one category"},
        "input_sha256": {k: digest(v) for k, v in INPUTS.items()},
        "compared_items": {"quality_axes": len(quality_ids), "temporal_both_applied": len(applied), "both_abstain": len(both_abstain)},
        "agreement": agreements,
        "strict_success": combinations,
    }
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "agreement.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: (v["matches"], v["N"], v["cohen_kappa"]) for k, v in agreements.items()}))
    print(json.dumps({k: (v["all_50"]["success"], v["exclude_Q035"]["success"]) for k, v in combinations.items()}))


if __name__ == "__main__":
    main()
