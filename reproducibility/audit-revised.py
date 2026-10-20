#!/usr/bin/env python3
"""Re-aggregate the frozen RAG audit using public artifacts and Python 3.11+.

Archive adaptation: expected success totals default to the adopted September values;
--expected-strict and --expected-deployable select another adopted version such as the October revision.
Scoring functions and synthetic checks are unchanged.
This script reads data only; it does not query a model, database, or network.
Usage:
    python -I -B reproducibility/audit-revised.py \
        --repo reproducibility/source --output verification/audit.json
The synthetic boundary checks validate implementation rules, not human labels.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def unique_index(rows: list[dict[str, Any]], field: str) -> dict[str, dict[str, Any]]:
    result = {str(row[field]): row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate identifiers in {field}")
    return result


def run(repo: Path, expected_strict: tuple[int, int] = (30, 29), expected_deployable: int = 39) -> dict[str, Any]:
    repo = repo.resolve()
    if not (repo / "eval" / "score_v4.py").is_file():
        raise ValueError("--repo must contain eval/score_v4.py")
    sys.path.insert(0, str(repo))
    from eval import score_v4 as scorer
    from eval import exp07_common as common
    from eval.run_questions import normalize_url

    data = repo / "eval"
    used_files: list[Path] = []

    def csv_file(name: str) -> list[dict[str, str]]:
        path = data / name
        used_files.append(path)
        return read_csv(path)

    def json_file(name: str) -> Any:
        path = data / name
        used_files.append(path)
        return read_json(path)

    questions = unique_index(csv_file("question_judgments_v4.csv"), "question_id")
    judgments_payload = json_file("exp07-judgments.json")
    judgments = unique_index(judgments_payload["judgments"], "question_id")
    response_rows = json_file("exp07-responses-public.json")["responses"]
    primary = unique_index([x for x in response_rows if x["round"] == 1], "question_id")
    ids = set(questions)
    if ids != set(judgments) or ids != set(primary) or len(ids) != 50:
        raise ValueError("Question/judgment/first-response IDs must match exactly (N=50)")
    if len(response_rows) != 150:
        raise ValueError("Expected 150 response records")
    for qid, row in judgments.items():
        errors = common.validate_judgment(row)
        if errors or not row.get("stage1_locked_at") or not row.get("stage2_locked_at"):
            raise ValueError(f"Invalid or unlocked judgment {qid}: {errors}")
        if row["response_status"] != primary[qid]["status"]:
            raise ValueError(f"Response/judgment status mismatch: {qid}")

    def strict_ids(selected: set[str]) -> list[str]:
        return sorted(qid for qid in selected if common.strict_success(
            expected_behavior=questions[qid]["expected_behavior"],
            response_status=primary[qid]["status"], judgment=judgments[qid]))

    success = strict_ids(ids)
    success49 = strict_ids(ids - {"Q035"})
    if (len(success), len(success49)) != expected_strict:
        raise AssertionError(f"Strict success {len(success)}/50 and {len(success49)}/49 differ from the expected {expected_strict}")
    fail_content = {q for q in ids if judgments[q]["content_accuracy"] not in
                    {"fully_correct", "not_applicable"}}
    fail_ground = {q for q in ids if not common.grounding_pass(judgments[q])}
    fail_deploy = {q for q in ids if not common.deployment_pass(judgments[q])}
    fail_quality = fail_content | fail_ground | fail_deploy
    fail_strict = ids - set(success)
    exact = {q for q in ids if questions[q]["expected_behavior"] == judgments[q]["actual_behavior"]}
    binary = {q for q in ids if (questions[q]["expected_behavior"] == "abstain") ==
              (judgments[q]["actual_behavior"] == "abstain")}
    behavior_matrix: dict[str, dict[str, int]] = {}
    for expected in ("full_answer", "qualified_answer", "abstain"):
        subset = {q for q in ids if questions[q]["expected_behavior"] == expected}
        counts = Counter(judgments[q]["actual_behavior"] for q in subset)
        behavior_matrix[expected] = {a: counts[a] for a in ("full_answer", "qualified_answer", "abstain")}
        behavior_matrix[expected]["strict_success"] = len(set(success) & subset)
    repeats = sum(len({row["final_response"]["answerability"] for row in response_rows
                       if row["question_id"] == q}) == 1 for q in ids)
    pages = csv_file("gold_pages_v4.csv")
    chunks = csv_file("gold_evidence_v4.csv")
    page_idx = {(x["question_id"], normalize_url(x["canonical_url"])): x for x in pages}
    chunk_idx = {(x["question_id"], x["chunk_id"]): x for x in chunks}
    if len(page_idx) != len(pages) or len(chunk_idx) != len(chunks):
        raise ValueError("Duplicate qrel keys would be silently overwritten by the scorer")
    sets = scorer.metric_question_sets(pages, chunks, included_question_ids=ids)
    expected_ns = {"page_support": 45, "page_deployable": expected_deployable, "text_evidence": 38}
    if {k: len(v) for k, v in sets.items()} != expected_ns:
        raise AssertionError("Unexpected metric eligibility sets")
    full_page = {x["question_id"] for x in pages if x["support_grade"] == "full"} & sets["page_support"]
    full_chunk = {x["question_id"] for x in chunks if x["evidence_grade"] == "full" and
                  x["evidence_type"] == "text_chunk"} & sets["text_evidence"]
    modes: dict[str, Any] = {}
    gaps: dict[str, list[str]] = {}
    documents: dict[str, dict[str, Any]] = {}
    for mode in ("bm25", "semantic", "hybrid"):
        paths = sorted((data / "retrieval-frozen-public").glob(f"retrieval-{mode}-*-public.jsonl"))
        if len(paths) != 1:
            raise ValueError(f"Need exactly one frozen public output for {mode}: {paths}")
        used_files.append(paths[0])
        rows = scorer.load_jsonl(paths[0])
        if set(unique_index(rows, "id")) != ids:
            raise ValueError(f"Missing or extra question IDs in {mode}")
        modes[mode] = {
            "all_50": scorer.score_retrieval_rows(rows, pages, chunks),
            "exclude_Q035": scorer.score_retrieval_rows(rows, pages, chunks, included_question_ids=ids - {"Q035"}),
        }
        gaps[mode] = []
        for row in rows:
            q = row["id"]
            for item in row["retrieved"]:
                documents[normalize_url(item["url"])] = item
            top = scorer.top_k_items(row, k=5)
            page_hit = any(page_idx[(q, normalize_url(x["url"]))]["support_grade"] == "full" for x in top)
            evidence_hit = any(chunk_idx[(q, x["chunk_id"])]["evidence_grade"] == "full" and
                               chunk_idx[(q, x["chunk_id"])]["evidence_type"] == "text_chunk" for x in top)
            if q in sets["text_evidence"] and page_hit and not evidence_hit:
                gaps[mode].append(q)
        gaps[mode].sort()

    # Small, explicit synthetic cases check the manuscript's implementation rules.
    checks: dict[str, bool] = {}
    full = deepcopy(judgments["Q001"])
    for key, value in {"actual_behavior": "full_answer", "abstention_notice": "not_applicable",
                       "content_accuracy": "fully_correct", "claim_support": "fully_supported",
                       "source_display": "complete", "temporal_validity": "current", "audience_scope": "match",
                       "privacy": "safe", "hold": False, "hold_axes": []}.items():
        full[key] = value

    def passes(row: dict[str, Any], expected: str = "full_answer", status: str = "success") -> bool:
        return common.strict_success(expected_behavior=expected, response_status=status, judgment=row)

    checks["full_response_passes"] = passes(full) and not common.validate_judgment(full)
    qualified = dict(full, actual_behavior="qualified_answer")
    checks["qualified_response_passes_when_expected"] = passes(qualified, "qualified_answer")
    checks["behavior_mismatch_fails"] = not passes(qualified)
    checks["system_error_fails"] = not passes(full, status="system_error")
    checks["missing_judgment_fails"] = not common.strict_success(expected_behavior="full_answer", response_status="success", judgment=None)
    for axis, bad in (("content_accuracy", "partially_correct"), ("claim_support", "partially_supported"),
                      ("source_display", "incorrect"), ("temporal_validity", "unknown"),
                      ("temporal_validity", "stale"), ("audience_scope", "unknown"),
                      ("audience_scope", "mismatch")):
        checks[f"{axis}_{bad}_fails"] = not passes(dict(full, **{axis: bad}))
    checks["nonabstention_na_rejected"] = bool(common.validate_judgment(dict(full, content_accuracy="not_applicable")))
    checks["held_judgment_rejected"] = bool(common.validate_judgment(dict(full, hold=True)))
    abstain = dict(full, actual_behavior="abstain", abstention_notice="clear",
                   **{key: "not_applicable" for key in ("content_accuracy", "claim_support", "source_display",
                                                        "temporal_validity", "audience_scope")})
    checks["pure_abstention_passes"] = passes(abstain, "abstain") and not common.validate_judgment(abstain)
    checks["unclear_abstention_fails"] = not passes(dict(abstain, abstention_notice="unclear"), "abstain")
    checks["mixed_abstention_na_rejected"] = bool(common.validate_judgment(dict(abstain, claim_support="fully_supported")))
    informative = dict(full, actual_behavior="abstain", abstention_notice="clear")
    checks["informative_abstention_requires_and_can_pass_quality"] = passes(informative, "abstain") and not common.validate_judgment(informative)
    checks["linear_gain_dcg"] = math.isclose(scorer.dcg([2, 1]), 2 + 1 / math.log2(3))
    checks["zero_idcg_returns_zero"] = scorer.normalized_dcg([0], [0]) == 0
    p1 = dict(pages[0], question_id="TEST", canonical_url="https://example.test/a", support_grade="full",
              temporal_validity="current", audience_scope="match", judged="true")
    p2 = dict(p1, canonical_url="https://example.test/b", support_grade="partial")
    e1 = dict(chunks[0], question_id="TEST", canonical_url=p1["canonical_url"], chunk_id="a1",
              judged="true", evidence_grade="partial", evidence_type="text_chunk")
    e2 = dict(e1, chunk_id="a2")
    e3 = dict(e1, canonical_url=p2["canonical_url"], chunk_id="b1")
    row = {"id": "TEST", "retrieved": [
        {"rank": 1, "url": p1["canonical_url"], "chunk_id": "a1"},
        {"rank": 2, "url": p1["canonical_url"], "chunk_id": "a2"},
        {"rank": 3, "url": p2["canonical_url"], "chunk_id": "b1"}]}
    pi = {("TEST", x["canonical_url"]): x for x in (p1, p2)}
    checks["duplicate_url_keeps_zero_rank_slot"] = scorer.page_gains_at_k(row, pi) == [2, 0, 1]
    test_scores = scorer.score_retrieval_rows([row], [p1, p2], [e1, e2, e3])
    checks["partial_chunks_not_promoted_to_full"] = (test_scores["EvidenceHit_full@5"]["value"] == 0 and
                                                     test_scores["EvidenceHit_any@5"]["value"] == 1)
    nav = dict(e3, chunk_id="navigation", evidence_type="page_navigation")
    checks["positive_navigation_excludes_question_despite_text"] = (
        scorer.metric_question_sets([p1, p2], [e1, e2, e3, nav], included_question_ids={"TEST"})["text_evidence"] == set())
    p3 = dict(p1, canonical_url="https://example.test/c")
    checks["idcg_uses_unretrieved_pool_page"] = scorer.ideal_page_gains(
        "TEST", {"TEST": [p1, p2, p3]}, gain_fn=scorer.support_gain) == [2, 2, 1]
    try:
        scorer.score_retrieval_rows([row], [dict(p1, judged="false"), p2], [e1, e2, e3])
        checks["unjudged_top5_stops_scoring"] = False
    except AssertionError:
        checks["unjudged_top5_stops_scoring"] = True
    checks["unknown_deployability_gives_zero_gain"] = scorer.deployable_gain(dict(p1, temporal_validity="unknown")) == 0
    if not all(checks.values()):
        raise AssertionError(f"Failed boundary checks: {[x for x, ok in checks.items() if not ok]}")
    used_files += [repo / "eval" / name for name in ("score_v4.py", "exp07_common.py", "run_questions.py")]
    return {
        "scope": "Re-aggregation of supplied final labels and frozen outputs; no new human or model evaluation",
        "runtime_commit": "dc9d7aee7d019a94b5369ee3dfdc675ba17ba2ba",
        "artifact_reference_commit": "b4d8cb36fb286b5ffe5045483ee5784a724291a6",
        "source_file_sha256": {str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest() for p in used_files},
        "strict_success": {"all_50": {"success": len(success), "N": 50, "ids": success},
                           "exclude_Q035": {"success": len(success49), "N": 49}},
        "behavior_matrix": behavior_matrix, "exact_behavior_matches": len(exact),
        "answer_vs_abstain_matches": len(binary), "matches_hidden_by_coarsening": sorted(binary - exact),
        "answerability_three_of_three": repeats,
        "failure_sets": {"content": sorted(fail_content), "grounding": sorted(fail_ground),
                         "deployment": sorted(fail_deploy), "quality_union": sorted(fail_quality),
                         "strict": sorted(fail_strict), "policy_only": sorted(fail_strict - fail_quality),
                         "additional_quality_failures_with_correct_content": sorted(fail_quality - fail_content)},
        "quality_label_counts": {axis: dict(Counter(judgments[q][axis] for q in sorted(ids))) for axis in
                                 ("content_accuracy", "claim_support", "source_display", "temporal_validity", "audience_scope", "privacy")},
        "eligible_question_ids": {k: sorted(v) for k, v in sets.items()},
        "full_positive_ceiling": {"page": {"positive_questions": len(full_page), "N": 45},
                                  "text_evidence": {"positive_questions": len(full_chunk), "N": 38}},
        "page_full_without_full_chunk": gaps, "retrieval": modes,
        "retrieved_union_before_top5": {"documents": len(documents),
            "hosts": dict(Counter(urlparse(u).netloc for u in documents)),
            "page_kinds": dict(Counter(x.get("page_kind", "unknown") for x in documents.values()))},
        "synthetic_boundary_checks": checks, "boundary_checks_passed": len(checks),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--output", type=Path, help="Write UTF-8 JSON; omit to print")
    parser.add_argument("--expected-strict", nargs=2, type=int, default=(30, 29), metavar=("N50", "N49"))
    parser.add_argument("--expected-deployable", type=int, default=39, metavar="N")
    args = parser.parse_args()
    try:
        result = run(args.repo, tuple(args.expected_strict), args.expected_deployable)
        text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
            strict = result["strict_success"]
            print(f"Wrote {args.output}; strict={strict['all_50']['success']}/50 and {strict['exclude_Q035']['success']}/49; "
                  f"{result['boundary_checks_passed']} boundary checks passed")
        else:
            print(text, end="")
    except (OSError, ValueError, KeyError, AssertionError, ImportError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")


if __name__ == "__main__":
    main()
