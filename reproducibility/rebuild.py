#!/usr/bin/env python3
"""Rebuild adopted labels from a packaged snapshot with Python 3.11+.

Offline archive adaptation of evidence/build-revised-evaluation.py.
Only defaults and Git-checkout provenance reporting are changed; judgment
application, scoring, and source hashes retain the original contract.
No model call, database, network, or new human judgment is involved.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
DEFAULT_SPEC = HERE / "revision-judgment-changes.json"
DEFAULT_OUTPUT = HERE / "recomputed"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def apply_changes(
    rows: list[dict[str, Any]],
    changes: list[dict[str, Any]],
    key_fields: tuple[str, ...],
) -> None:
    for change in changes:
        targets = [
            row
            for row in rows
            if all(str(row[field]) == str(change[field]) for field in key_fields)
        ]
        if len(targets) != 1:
            raise ValueError(f"Change has {len(targets)} targets: {change}")
        row = targets[0]
        field = change["field"]
        if row[field] != change["before"]:
            raise ValueError(
                f"Base value differs for {key_fields} {field}: "
                f"{row[field]!r} != {change['before']!r}"
            )
        row[field] = change["after"]


def index(rows: list[dict[str, Any]], field: str) -> dict[str, dict[str, Any]]:
    result = {str(row[field]): row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate values in {field}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=HERE / "source")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    repo = args.repo.resolve()
    spec_path = args.spec.resolve()
    output = args.output_dir.resolve()
    if output.is_relative_to(repo):
        raise ValueError("Revision outputs must remain outside the development repository")

    spec = read_json(spec_path)
    if spec.get("status") != "adopted_for_revised_submission":
        raise ValueError("Only an adopted revision specification can be materialized")
    source = repo / "eval"
    for relative, expected_hash in spec["base_sha256"].items():
        path = repo / relative
        if digest(path) != expected_hash:
            raise ValueError(f"Base artifact changed: {relative}")

    sys.path.insert(0, str(repo))
    from eval.exp07_common import (  # noqa: PLC0415
        behavior_error,
        deployment_pass,
        grounding_pass,
        strict_success,
        validate_judgment,
    )
    from eval.score_v4 import load_jsonl, score_retrieval_rows  # noqa: PLC0415

    question_path = source / "question_judgments_v4.csv"
    page_path = source / "gold_pages_v4.csv"
    evidence_path = source / "gold_evidence_v4.csv"
    judgment_path = source / "exp07-judgments.json"
    base_questions = read_csv(question_path)
    base_pages = read_csv(page_path)
    evidence = read_csv(evidence_path)
    base_payload = read_json(judgment_path)
    base_judgments = base_payload["judgments"]
    questions = copy.deepcopy(base_questions)
    pages = copy.deepcopy(base_pages)
    judgments = copy.deepcopy(base_judgments)

    apply_changes(questions, spec["changes"]["questions"], ("question_id",))
    apply_changes(pages, spec["changes"]["pages"], ("question_id", "canonical_url"))
    apply_changes(judgments, spec["changes"]["responses"], ("question_id",))

    response_change_index: dict[str, list[dict[str, Any]]] = {}
    for change in spec["changes"]["responses"]:
        response_change_index.setdefault(change["question_id"], []).append(change)
    for row in judgments:
        for change in response_change_index.get(row["question_id"], []):
            row.setdefault("revision_history", []).append(
                {
                    "field": change["field"],
                    "old_value": change["before"],
                    "new_value": change["after"],
                    "reason": change["rationale"],
                    "revised_at": spec["date"],
                    "phase": "post_submission_author_audit",
                    "basis_type": change["basis_type"],
                    "rule": change["rule"],
                }
            )

    qids = {row["question_id"] for row in questions}
    if len(qids) != len(questions) or len(qids) != 50:
        raise ValueError("Expected 50 unique question judgments")
    if qids != {row["question_id"] for row in judgments}:
        raise ValueError("Question and response judgment IDs differ")
    for row in judgments:
        errors = validate_judgment(row)
        if errors:
            raise ValueError(f"Invalid revised judgment {row['question_id']}: {errors}")

    for row in questions:
        available = [
            page
            for page in pages
            if page["question_id"] == row["question_id"]
            and page["temporal_validity"] == "current"
            and page["audience_scope"] == "match"
            and page["support_grade"] in {"full", "partial"}
        ]
        if row["expected_behavior"] == "full_answer":
            if not any(page["support_grade"] == "full" for page in available):
                raise ValueError(f"Full answer lacks full current-match support: {row['question_id']}")
            if row["primary_reason"] or row["secondary_reasons"]:
                raise ValueError(f"Full answer has a reason: {row['question_id']}")
        elif row["expected_behavior"] == "qualified_answer":
            if not available or not row["primary_reason"]:
                raise ValueError(f"Qualified answer lacks usable support or reason: {row['question_id']}")

    def summarize(
        question_rows: list[dict[str, Any]],
        judgment_rows: list[dict[str, Any]],
        excluded: set[str],
    ) -> dict[str, Any]:
        question_index = index(question_rows, "question_id")
        judgment_index = index(judgment_rows, "question_id")
        selected = sorted(set(question_index) - excluded)
        strict_ids: set[str] = set()
        exact_ids: set[str] = set()
        binary_ids: set[str] = set()
        content_failures: set[str] = set()
        grounding_failures: set[str] = set()
        deployment_failures: set[str] = set()
        over_answer: set[str] = set()
        over_rejection: set[str] = set()
        matrix: dict[str, Counter[str]] = {
            expected: Counter()
            for expected in ("full_answer", "qualified_answer", "abstain")
        }
        for qid in selected:
            expected = question_index[qid]["expected_behavior"]
            judgment = judgment_index[qid]
            actual = judgment["actual_behavior"]
            matrix[expected][actual] += 1
            if actual == expected:
                exact_ids.add(qid)
            if (actual == "abstain") == (expected == "abstain"):
                binary_ids.add(qid)
            if judgment["content_accuracy"] not in {"fully_correct", "not_applicable"}:
                content_failures.add(qid)
            if not grounding_pass(judgment):
                grounding_failures.add(qid)
            if not deployment_pass(judgment):
                deployment_failures.add(qid)
            if strict_success(
                expected_behavior=expected,
                response_status=judgment["response_status"],
                judgment=judgment,
            ):
                strict_ids.add(qid)
            error = behavior_error(expected, actual)
            if error == "over_answer":
                over_answer.add(qid)
            elif error == "over_rejection":
                over_rejection.add(qid)

        quality_failures = content_failures | grounding_failures | deployment_failures
        axes = (
            "actual_behavior",
            "content_accuracy",
            "claim_support",
            "source_display",
            "temporal_validity",
            "audience_scope",
            "privacy",
        )
        return {
            "N": len(selected),
            "expected_counts": dict(
                Counter(question_index[qid]["expected_behavior"] for qid in selected)
            ),
            "actual_counts": dict(
                Counter(judgment_index[qid]["actual_behavior"] for qid in selected)
            ),
            "behavior_matrix": {
                expected: {
                    actual: matrix[expected][actual]
                    for actual in ("full_answer", "qualified_answer", "abstain")
                }
                for expected in ("full_answer", "qualified_answer", "abstain")
            },
            "exact_behavior_matches": len(exact_ids),
            "exact_behavior_match_ids": sorted(exact_ids),
            "answer_vs_abstain_matches": len(binary_ids),
            "answer_vs_abstain_match_ids": sorted(binary_ids),
            "strict_success": len(strict_ids),
            "strict_success_ids": sorted(strict_ids),
            "strict_by_expected": {
                expected: {
                    "success": sum(
                        qid in strict_ids
                        for qid in selected
                        if question_index[qid]["expected_behavior"] == expected
                    ),
                    "N": sum(
                        question_index[qid]["expected_behavior"] == expected
                        for qid in selected
                    ),
                }
                for expected in ("full_answer", "qualified_answer", "abstain")
            },
            "quality_label_counts": {
                axis: dict(Counter(judgment_index[qid][axis] for qid in selected))
                for axis in axes
            },
            "failure_sets": {
                "content": sorted(content_failures),
                "grounding": sorted(grounding_failures),
                "deployment": sorted(deployment_failures),
                "quality_union": sorted(quality_failures),
                "policy_only": sorted((set(selected) - strict_ids) - quality_failures),
                "content_correct_other_failure": sorted(
                    qid
                    for qid in selected
                    if judgment_index[qid]["content_accuracy"] == "fully_correct"
                    and qid in grounding_failures | deployment_failures
                ),
            },
            "over_answer": {
                "count": len(over_answer),
                "N": sum(
                    question_index[qid]["expected_behavior"] != "full_answer"
                    for qid in selected
                ),
                "ids": sorted(over_answer),
            },
            "over_rejection": {
                "count": len(over_rejection),
                "N": sum(
                    question_index[qid]["expected_behavior"] != "abstain"
                    for qid in selected
                ),
                "ids": sorted(over_rejection),
            },
        }

    response_results: dict[str, Any] = {}
    for variant, excluded in (("all_50", set()), ("without_Q035", {"Q035"})):
        published = summarize(base_questions, base_judgments, excluded)
        revised = summarize(questions, judgments, excluded)
        response_results[variant] = {
            "published": published,
            "revised": revised,
            "gained_strict_success": sorted(
                set(revised["strict_success_ids"]) - set(published["strict_success_ids"])
            ),
            "lost_strict_success": sorted(
                set(published["strict_success_ids"]) - set(revised["strict_success_ids"])
            ),
            "delta": {
                key: revised[key] - published[key]
                for key in (
                    "exact_behavior_matches",
                    "answer_vs_abstain_matches",
                    "strict_success",
                )
            },
        }
    published_summary = response_results["all_50"]["published"]
    expected_summary = response_results["all_50"]["revised"]
    if (
        published_summary["exact_behavior_matches"],
        published_summary["answer_vs_abstain_matches"],
        published_summary["strict_success"],
        response_results["without_Q035"]["published"]["strict_success"],
    ) != (36, 39, 31, 30):
        raise AssertionError("Published response totals differ from the frozen baseline")
    if (
        expected_summary["exact_behavior_matches"],
        expected_summary["answer_vs_abstain_matches"],
        expected_summary["strict_success"],
        response_results["without_Q035"]["revised"]["strict_success"],
    ) != (36, 40, 30, 29):
        raise AssertionError("Revised response totals differ from the adopted decisions")

    retrieval_results: dict[str, Any] = {}
    retrieval_paths = sorted((source / "retrieval-frozen-public").glob("*.jsonl"))
    if len(retrieval_paths) != 3:
        raise ValueError("Expected three frozen retrieval files")
    for path in retrieval_paths:
        rows = load_jsonl(path)
        retrieval_results[path.name] = {}
        for variant, included in (
            ("all_50", None),
            ("without_Q035", qids - {"Q035"}),
        ):
            published = score_retrieval_rows(
                rows,
                base_pages,
                evidence,
                included_question_ids=included,
            )
            revised = score_retrieval_rows(
                rows,
                pages,
                evidence,
                included_question_ids=included,
            )
            if set(published) != set(revised):
                raise AssertionError("Retrieval metric names changed")
            retrieval_results[path.name][variant] = {
                "published": published,
                "revised": revised,
                "delta": {
                    metric: revised[metric]["value"] - published[metric]["value"]
                    for metric in published
                },
            }

    ranking_checks: dict[str, Any] = {}
    changed_metrics: list[dict[str, Any]] = []
    for variant in ("all_50", "without_Q035"):
        metrics = next(iter(retrieval_results.values()))[variant]["published"]
        ranking_checks[variant] = {}
        for metric in metrics:
            published_order = sorted(
                retrieval_results,
                key=lambda name: retrieval_results[name][variant]["published"][metric][
                    "value"
                ],
                reverse=True,
            )
            revised_order = sorted(
                retrieval_results,
                key=lambda name: retrieval_results[name][variant]["revised"][metric][
                    "value"
                ],
                reverse=True,
            )
            unchanged = published_order == revised_order
            if not unchanged:
                raise AssertionError(f"Retrieval ranking changed: {variant} {metric}")
            ranking_checks[variant][metric] = {
                "published": published_order,
                "revised": revised_order,
                "unchanged": unchanged,
            }
            for name in retrieval_results:
                delta = retrieval_results[name][variant]["delta"][metric]
                if delta:
                    changed_metrics.append(
                        {
                            "file": name,
                            "variant": variant,
                            "metric": metric,
                            "published": retrieval_results[name][variant]["published"][
                                metric
                            ]["value"],
                            "revised": retrieval_results[name][variant]["revised"][metric][
                                "value"
                            ],
                            "delta": delta,
                        }
                    )

    output.mkdir(parents=True, exist_ok=True)
    question_output = output / "question_judgments_v4-revised.csv"
    page_output = output / "gold_pages_v4-revised.csv"
    evidence_output = output / "gold_evidence_v4-revised.csv"
    judgment_output = output / "exp07-judgments-revised.json"
    result_output = output / "reaggregation.json"
    readme_output = output / "README.md"
    write_csv(question_output, questions, list(questions[0]))
    write_csv(page_output, pages, list(pages[0]))
    write_csv(evidence_output, evidence, list(evidence[0]))
    judgment_output.write_text(
        json.dumps(
            {
                "schema_version": "campus-copilot-revision-exp07-judgments-1",
                "revision_id": spec["revision_id"],
                "revision_date": spec["date"],
                "method": spec["method"],
                "base": {
                    "file": "eval/exp07-judgments.json",
                    "sha256": spec["base_sha256"]["eval/exp07-judgments.json"],
                    "schema_version": base_payload["schema_version"],
                    "run_id": base_payload["run_id"],
                },
                "change_spec_sha256": digest(spec_path),
                "judgments": judgments,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    report = {
        "schema_version": "campus-copilot-revision-reaggregation-1",
        "revision_id": spec["revision_id"],
        "scope": "Reaggregation of adopted nonblind author adjustments against frozen artifacts; no new independent human rating.",
        "source_basis": {"kind": "public_code_and_artifact_snapshots",
                         "declared_evaluation_commit": "b4d8cb36fb286b5ffe5045483ee5784a724291a6",
                         "runtime_commit": "dc9d7aee7d019a94b5369ee3dfdc675ba17ba2ba",
                         "verification": "input bytes checked against adopted change specification"},
        "change_spec_sha256": digest(spec_path),
        "builder_sha256": digest(Path(__file__)),
        "input_sha256": spec["base_sha256"],
        "change_counts": {
            section: len(spec["changes"][section])
            for section in ("questions", "pages", "responses")
        },
        "response_results": response_results,
        "retrieval_results": retrieval_results,
        "retrieval_change_summary": {
            "changed_metrics": changed_metrics,
            "max_absolute_delta": max(abs(row["delta"]) for row in changed_metrics),
            "rankings": ranking_checks,
        },
    }
    result_output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    revised_50 = response_results["all_50"]["revised"]
    published_50 = response_results["all_50"]["published"]
    revised_49 = response_results["without_Q035"]["revised"]
    published_49 = response_results["without_Q035"]["published"]
    readme_output.write_text(
        f"""# 수정 판정 자료

이 디렉터리에는 7월 판정을 그대로 두고, 수정논문에 반영한 변경을 별도 버전으로 담았다.
독립 평가자가 새로 판정한 자료는 아니다. 저자는 기존 라벨과 동결 근거를 GPT-6 Astra와 GPT-5.6 Sol로 대조한 뒤 사후 변경을 결정했다.

## 판정 버전

- 버전: `{spec['revision_id']}`
- 변경 명세: `../revision-judgment-changes.json`
- 질문 수준 필드 변경: {len(spec['changes']['questions'])}건
- 페이지 수준 필드 변경: {len(spec['changes']['pages'])}건
- 응답 수준 필드 변경: {len(spec['changes']['responses'])}건
- 독립 평가자 판정: 수행하지 않음

## 재집계 요약

| 지표 | 7월 판정 | 수정 판정 |
| --- | ---: | ---: |
| 행동 정확 일치 | {published_50['exact_behavior_matches']}/50 | {revised_50['exact_behavior_matches']}/50 |
| 완전 답변과 제한 답변을 합친 일치 | {published_50['answer_vs_abstain_matches']}/50 | {revised_50['answer_vs_abstain_matches']}/50 |
| 엄격 종합 성공 | {published_50['strict_success']}/50 | {revised_50['strict_success']}/50 |
| Q035 제외 엄격 종합 성공 | {published_49['strict_success']}/49 | {revised_49['strict_success']}/49 |
| 과잉답변 | {published_50['over_answer']['count']}/{published_50['over_answer']['N']} | {revised_50['over_answer']['count']}/{revised_50['over_answer']['N']} |
| 과잉거절 | {published_50['over_rejection']['count']}/{published_50['over_rejection']['N']} | {revised_50['over_rejection']['count']}/{revised_50['over_rejection']['N']} |

수정 판정의 기대 행동 분포는 완전 답변 28건, 제한 답변 4건, 거절 18건이며, 실제 행동 분포는 완전 답변 32건, 제한 답변 10건, 거절 8건이다.
엄격한 종합 성공 문항에는 Q036이 추가되고 Q008·Q009가 제외되어, 문항 수가 31건에서 30건으로 바뀌었다.
Q019·Q020의 페이지 시점을 정정하면서 `nDCG_deployable@5` 값이 달라졌지만 검색 구성의 순위는 유지되었다.

## 파일

- `question_judgments_v4-revised.csv`: 수정한 질문별 기대 행동
- `gold_pages_v4-revised.csv`: 수정한 페이지 판정
- `gold_evidence_v4-revised.csv`: 변경이 없는 청크 근거 판정의 동결 사본
- `exp07-judgments-revised.json`: 원본 해시와 사후 수정 이력을 포함한 응답 판정
- `reaggregation.json`: 7월 값, 수정 값, 차이와 검색 재채점 결과
- `SHA256SUMS`: 위 산출물의 무결성 확인값

## 재생성

저장소 루트에서 다음 명령을 실행한다.

```bash
python -I -B reproducibility/verify.py
```

입력의 SHA-256이 변경 명세와 다르면 검증을 중단한다. 입력이 일치하면 7월 판정의 31/50·30/49와 수정 판정의 30/50·29/49를 다시 계산하고, 수정 판정 파일을 정본과 바이트 단위로 비교한다.
""",
        encoding="utf-8",
    )
    generated = [
        question_output,
        page_output,
        evidence_output,
        judgment_output,
        result_output,
        readme_output,
    ]
    (output / "SHA256SUMS").write_text(
        "".join(f"{digest(path)}  {path.name}\n" for path in generated),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "revision_id": spec["revision_id"],
                "changes": report["change_counts"],
                "all_50": {
                    key: response_results["all_50"]["revised"][key]
                    for key in (
                        "exact_behavior_matches",
                        "answer_vs_abstain_matches",
                        "strict_success",
                    )
                },
                "without_Q035_strict_success": response_results["without_Q035"]
                ["revised"]["strict_success"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
