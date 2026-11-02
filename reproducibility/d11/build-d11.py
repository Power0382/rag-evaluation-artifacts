#!/usr/bin/env python3
"""Apply the D11 temporal claim-unit labels to the September version and recompute dependent results.

Offline archive adaptation of evidence/build-d11-evaluation.py. Only default input and
output locations, the output README and Git-checkout provenance reporting are changed; label application,
scoring and the July/September reproduction check keep the original contract.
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
REPRO = HERE.parent
DEFAULT_SPEC = HERE / "d11-temporal-unit-changes.json"
DEFAULT_OUTPUT = HERE / "recomputed"
BEHAVIORS = ("full_answer", "qualified_answer", "abstain")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def apply_changes(rows: list[dict[str, Any]], changes: list[dict[str, Any]], keys: tuple[str, ...]) -> None:
    for change in changes:
        targets = [row for row in rows if all(row[k] == change[k] for k in keys)]
        if len(targets) != 1:
            raise ValueError(f"Change has {len(targets)} targets: {change}")
        if targets[0][change["field"]] != change["before"]:
            raise ValueError(f"Base value differs: {change}")
        targets[0][change["field"]] = change["after"]


def check_question_invariants(questions: list[dict[str, str]], pages: list[dict[str, str]]) -> None:
    for row in questions:
        usable = [
            page for page in pages
            if page["question_id"] == row["question_id"]
            and page["temporal_validity"] == "current"
            and page["audience_scope"] == "match"
            and page["support_grade"] in {"full", "partial"}
        ]
        has_full = any(page["support_grade"] == "full" for page in usable)
        expected = row["expected_behavior"]
        if expected == "full_answer" and (not has_full or row["primary_reason"] or row["secondary_reasons"]):
            raise ValueError(f"Full answer lacks full current-match support or has a reason: {row['question_id']}")
        if expected == "qualified_answer" and (not usable or not row["primary_reason"]):
            raise ValueError(f"Qualified answer lacks usable support or reason: {row['question_id']}")
        # qrel-v4 criteria section 4: a stale abstention needs the absence of any current-match alternative.
        if expected == "abstain" and row["primary_reason"] == "stale" and usable:
            raise ValueError(f"Stale abstention has current-match support: {row['question_id']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPRO / "source")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    repo = args.repo.resolve()
    spec_path = args.spec.resolve()
    output = args.output_dir.resolve()
    if output.is_relative_to(repo):
        raise ValueError("Revision outputs must remain outside the development repository")

    spec = read_json(spec_path)
    for relative, expected_hash in spec["base_sha256"].items():
        if digest(REPRO / relative) != expected_hash:
            raise ValueError(f"September base artifact changed: {relative}")
    # The development repository keeps changing its RAG logic after the July freeze, so
    # every label, scoring module and retrieval output read from it must match the frozen hashes.
    for relative, expected_hash in read_json(REPRO / "revision-judgment-changes.json")["base_sha256"].items():
        if digest(repo / relative) != expected_hash:
            raise ValueError(f"Frozen development artifact changed: {relative}")

    sys.path.insert(0, str(repo))
    from eval.exp07_common import behavior_error, deployment_pass, grounding_pass, strict_success, validate_judgment  # noqa: PLC0415
    from eval.score_v4 import load_jsonl, score_retrieval_rows  # noqa: PLC0415

    source = repo / "eval"
    september = REPRO / "canonical"
    versions: dict[str, dict[str, Any]] = {
        "july": {
            "questions": read_csv(source / "question_judgments_v4.csv"),
            "pages": read_csv(source / "gold_pages_v4.csv"),
            "judgments": read_json(source / "exp07-judgments.json")["judgments"],
        },
        "september": {
            "questions": read_csv(september / "question_judgments_v4-revised.csv"),
            "pages": read_csv(september / "gold_pages_v4-revised.csv"),
            "judgments": read_json(september / "exp07-judgments-revised.json")["judgments"],
        },
    }
    evidence = read_csv(september / "gold_evidence_v4-revised.csv")
    d11 = copy.deepcopy(versions["september"])
    apply_changes(d11["questions"], spec["changes"]["questions"], ("question_id",))
    apply_changes(d11["pages"], spec["changes"]["pages"], ("question_id", "canonical_url"))
    # The copied September notes argue for the old document-level labels, so every pair with a
    # recorded D11 decision also carries that decision's rationale.
    decisions = [(c, f"D11 {c['before']}->{c['after']}") for c in spec["changes"]["pages"]]
    decisions += [(r, f"D11 retained {r['value']}") for r in spec.get("retained_decisions", [])]
    for decision, label in decisions:
        targets = [row for row in d11["pages"]
                   if row["question_id"] == decision["question_id"] and row["canonical_url"] == decision["canonical_url"]]
        if len(targets) != 1:
            raise ValueError(f"Decision has {len(targets)} targets: {decision}")
        targets[0]["notes"] = " ".join(filter(None, (targets[0]["notes"], f"[{label}: {decision['rationale']}]")))
    if spec["changes"]["responses"]:
        raise ValueError("D11 changes qrel labels only")
    versions["d11"] = d11
    check_question_invariants(d11["questions"], d11["pages"])
    for row in d11["judgments"]:
        if validate_judgment(row):
            raise ValueError(f"Invalid response judgment: {row['question_id']}")

    def summarize(version: dict[str, Any], excluded: set[str]) -> dict[str, Any]:
        expected = {row["question_id"]: row["expected_behavior"] for row in version["questions"]}
        judgments = {row["question_id"]: row for row in version["judgments"]}
        selected = sorted(set(expected) - excluded)
        strict, exact, binary, over_answer, quality_failure = set(), set(), set(), set(), set()
        matrix = {e: Counter() for e in BEHAVIORS}
        for qid in selected:
            judgment = judgments[qid]
            actual = judgment["actual_behavior"]
            matrix[expected[qid]][actual] += 1
            exact |= {qid} if actual == expected[qid] else set()
            binary |= {qid} if (actual == "abstain") == (expected[qid] == "abstain") else set()
            if behavior_error(expected[qid], actual) == "over_answer":
                over_answer.add(qid)
            if (judgment["content_accuracy"] not in {"fully_correct", "not_applicable"}
                    or not grounding_pass(judgment) or not deployment_pass(judgment)):
                quality_failure.add(qid)
            if strict_success(expected_behavior=expected[qid], response_status=judgment["response_status"], judgment=judgment):
                strict.add(qid)
        return {
            "N": len(selected),
            "expected_counts": dict(Counter(expected[qid] for qid in selected)),
            "behavior_matrix": {e: {a: matrix[e][a] for a in BEHAVIORS} for e in BEHAVIORS},
            "exact_behavior_matches": len(exact),
            "answer_vs_abstain_matches": len(binary),
            "strict_success": len(strict),
            "strict_success_ids": sorted(strict),
            "policy_only_failure": sorted(set(selected) - strict - quality_failure),
            "over_answer": {"count": len(over_answer), "N": sum(expected[qid] != "full_answer" for qid in selected), "ids": sorted(over_answer)},
        }

    response_results = {
        variant: {name: summarize(version, excluded) for name, version in versions.items()}
        for variant, excluded in (("all_50", set()), ("without_Q035", {"Q035"}))
    }
    # Bound on the temporal policy: no question is refused for staleness alone. This is a
    # sensitivity condition for reporting, not a judgment version, so it skips the invariants.
    no_stale_abstention = copy.deepcopy(d11)
    relaxed = []
    for row in no_stale_abstention["questions"]:
        if row["expected_behavior"] == "abstain" and row["primary_reason"] == "stale":
            row["expected_behavior"] = "full_answer"
            relaxed.append(row["question_id"])
    temporal_policy_bound = {
        "condition": "Questions whose expected abstention has stale as the primary reason are expected to receive a full answer; all other labels follow D11.",
        "relaxed_questions": relaxed,
        "strict_success": {variant: summarize(no_stale_abstention, excluded)["strict_success"]
                           for variant, excluded in (("all_50", set()), ("without_Q035", {"Q035"}))},
    }
    reproduced = [(response_results["all_50"][name]["strict_success"], response_results["without_Q035"][name]["strict_success"])
                  for name in ("july", "september")]
    if reproduced != [(31, 30), (30, 29)]:
        raise AssertionError(f"July or September totals differ from the frozen baselines: {reproduced}")

    retrieval_paths = sorted((source / "retrieval-frozen-public").glob("*.jsonl"))
    if len(retrieval_paths) != 3:
        raise ValueError("Expected three frozen retrieval files")
    qids = {row["question_id"] for row in d11["questions"]}
    retrieval_results: dict[str, Any] = {}
    for path in retrieval_paths:
        rows = load_jsonl(path)
        retrieval_results[path.name] = {
            variant: {name: score_retrieval_rows(rows, version["pages"], evidence, included_question_ids=included)
                      for name, version in versions.items()}
            for variant, included in (("all_50", None), ("without_Q035", qids - {"Q035"}))
        }
    changed_metrics, rankings = [], {}
    for variant in ("all_50", "without_Q035"):
        rankings[variant] = {}
        for metric in next(iter(retrieval_results.values()))[variant]["september"]:
            order = {name: sorted(retrieval_results, key=lambda f: retrieval_results[f][variant][name][metric]["value"], reverse=True)
                     for name in ("september", "d11")}
            rankings[variant][metric] = {**order, "unchanged": order["september"] == order["d11"]}
            for file in retrieval_results:
                before = retrieval_results[file][variant]["september"][metric]
                after = retrieval_results[file][variant]["d11"][metric]
                if before != after:
                    changed_metrics.append({"file": file, "variant": variant, "metric": metric, "september": before, "d11": after})

    output.mkdir(parents=True, exist_ok=True)
    question_output = output / "question_judgments_v4-d11.csv"
    page_output = output / "gold_pages_v4-d11.csv"
    result_output = output / "reaggregation.json"
    readme_output = output / "README.md"
    write_csv(question_output, d11["questions"])
    write_csv(page_output, d11["pages"])
    page_changes = Counter((c["before"], c["after"]) for c in spec["changes"]["pages"])
    report = {
        "schema_version": "campus-copilot-revision-reaggregation-1",
        "revision_id": spec["revision_id"],
        "base_revision_id": spec["base_revision_id"],
        "status": spec["status"],
        "scope": "Reaggregation after applying the adopted D11 temporal claim-unit rule to the September labels; response judgments are unchanged and no independent human rating was performed.",
        "change_spec_sha256": digest(spec_path),
        "builder_sha256": digest(Path(__file__)),
        "input_sha256": {
            **spec["base_sha256"],
            **{f"eval/{name}": digest(source / name) for name in (
                "question_judgments_v4.csv", "gold_pages_v4.csv", "exp07-judgments.json", "exp07_common.py", "score_v4.py")},
            **{f"eval/retrieval-frozen-public/{path.name}": digest(path) for path in retrieval_paths},
        },
        "review_scope": spec["review_scope"],
        "page_change_counts": {f"{before}->{after}": count for (before, after), count in sorted(page_changes.items())},
        "question_changes": sorted({c["question_id"] for c in spec["changes"]["questions"]}),
        "response_results": response_results,
        "retrieval_results": retrieval_results,
        "temporal_policy_bound": temporal_policy_bound,
        "retrieval_change_summary": {"changed_metrics": changed_metrics, "rankings": rankings},
    }
    result_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    r50, r49 = response_results["all_50"], response_results["without_Q035"]
    deployable = [m for m in changed_metrics if m["variant"] == "all_50"]
    changed_rankings = sorted(f"{v}:{m}" for v, ms in rankings.items() for m, r in ms.items() if not r["unchanged"])
    labels = {"current": "현행", "stale": "만료", "unknown": "불명"}
    page_change_text = ", ".join(f"{labels[before]} → {labels[after]} {count}건" for (before, after), count in sorted(page_changes.items()))
    behavior_row = lambda label, key: f"| {label} | {r50['july'][key]}/50 | {r50['september'][key]}/50 | {r50['d11'][key]}/50 |"
    readme_output.write_text(
        f"""# 10월 수정 판정 자료

이 디렉터리에는 9월 수정 판정에서 페이지의 시간 판정 기준만 바꾼 별도 버전을 담았다. 2차 수정본은 이 버전에서 응답의 표시 출처 두 건을 고친 11월 수정 판정(`../../d10/`)을 따른다.
9월까지는 신청 기간이 지난 공지를 문서 전체로 만료 처리했다. 이 버전은 질문에 필요한 내용을 기준으로 시간을 판정하므로, 기간이 지난 공지라도 신청처처럼 날짜와 무관한 안내는 현행 근거로 인정한다.
독립 평가자가 새로 판정한 자료는 아니다. Claude Opus 5.5가 9월 라벨을 본 상태에서 기준을 적용했고, 저자가 경계 사례와 재집계 결과를 확인한 뒤 채택했다.

## 판정 버전

- 버전: `{spec['revision_id']}`
- 변경 명세: `../d11-temporal-unit-changes.json`
- 적용 범위: 9월 판정에서 완전·부분 지지로 판정한 질문-페이지 {spec['review_scope']['stale_or_unknown_positive_pairs'] + spec['review_scope']['current_temporal_positive_pairs'] + spec['review_scope'].get('current_nontemporal_positive_pairs', 0)}쌍
- 페이지 시간 판정 변경: {len(spec['changes']['pages'])}건 ({page_change_text})
- 기대 행동 변경: {', '.join(report['question_changes'])} (거절 → 완전 답변)
- 청크 근거 판정과 응답 판정: 9월 수정 판정과 같음

## 재집계 요약

| 지표 | 7월 판정 | 9월 수정 판정 | 10월 수정 판정 |
| --- | ---: | ---: | ---: |
{behavior_row('행동 정확 일치', 'exact_behavior_matches')}
{behavior_row('완전 답변과 제한 답변을 합친 일치', 'answer_vs_abstain_matches')}
{behavior_row('엄격 종합 성공', 'strict_success')}
| Q035 제외 엄격 종합 성공 | {r49['july']['strict_success']}/49 | {r49['september']['strict_success']}/49 | {r49['d11']['strict_success']}/49 |
| 과잉답변 | {r50['july']['over_answer']['count']}/{r50['july']['over_answer']['N']} | {r50['september']['over_answer']['count']}/{r50['september']['over_answer']['N']} | {r50['d11']['over_answer']['count']}/{r50['d11']['over_answer']['N']} |

품질 조건은 모두 충족했지만 기대 행동과 맞지 않은 문항은 9월 {len(r50['september']['policy_only_failure'])}개({', '.join(r50['september']['policy_only_failure']) or '없음'}), 10월 {len(r50['d11']['policy_only_failure'])}개({', '.join(r50['d11']['policy_only_failure']) or '없음'})다.
시점 만료를 거절 사유로 두지 않으면 엄격 종합 성공은 {temporal_policy_bound['strict_success']['all_50']}/50, Q035 제외 {temporal_policy_bound['strict_success']['without_Q035']}/49가 된다.
50문항 기준으로 값이 바뀐 검색 지표는 {', '.join(f'`{m}`' for m in sorted({m['metric'] for m in deployable})) or '없'}{'이며' if deployable else '고'}, {'검색 구성의 순위가 바뀐 지표는 ' + ', '.join(changed_rankings) + '이다' if changed_rankings else '검색 구성의 순위는 바뀌지 않았다'}.
기준을 다듬기 전에 처음 적용한 결과는 `../first-application/`에 있다.

## 파일

- `question_judgments_v4-d11.csv`: 10월 수정 판정의 질문별 기대 행동
- `gold_pages_v4-d11.csv`: 10월 수정 판정의 페이지 판정. 변경 명세에 판정 사유가 적힌 쌍은 `notes` 끝에 그 사유를 덧붙였다
- `reaggregation.json`: 7월·9월·10월 판정의 응답 결과와 검색 재채점 결과
- `SHA256SUMS`: 위 산출물의 무결성 확인값

청크 근거 판정과 응답 판정은 `../../canonical/`의 9월 수정 판정 파일을 그대로 쓴다.

## 재생성

저장소 루트에서 다음 명령을 실행한다.

```bash
python -I -B reproducibility/verify.py
```

입력의 SHA-256이 변경 명세와 다르면 검증을 중단한다. 입력이 일치하면 7월·9월·10월 판정의 결과를 함께 계산하고, 7월과 9월의 엄격 종합 성공이 이전에 보고한 값과 같을 때만 저장한다. 이어 10월 판정 파일을 정본과 바이트 단위로 비교한다.
""",
        encoding="utf-8",
    )
    generated = [question_output, page_output, result_output, readme_output]
    (output / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in generated), encoding="utf-8")
    print(json.dumps({
        "revision_id": spec["revision_id"],
        "page_changes": report["page_change_counts"],
        "strict_success": {name: (r50[name]["strict_success"], r49[name]["strict_success"]) for name in versions},
        "exact_behavior": {name: r50[name]["exact_behavior_matches"] for name in versions},
        "policy_only_failure": r50["d11"]["policy_only_failure"],
        "changed_metrics": len(changed_metrics),
        "temporal_policy_bound": temporal_policy_bound["strict_success"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
