#!/usr/bin/env python3
"""Apply the D10 source-display corrections to the D11 version and recompute response results.

Offline archive adaptation of evidence/build-d10-correction.py. Only default input and
output locations, the output README and Git-checkout provenance reporting are changed; label application,
scoring and the July/September/October reproduction checks keep the original contract.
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
DEFAULT_SPEC = HERE / "d10-source-display-changes.json"
DEFAULT_OUTPUT = HERE / "recomputed"
BEHAVIORS = ("full_answer", "qualified_answer", "abstain")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def apply_changes(rows: list[dict[str, Any]], changes: list[dict[str, Any]], keys: tuple[str, ...]) -> None:
    for change in changes:
        targets = [row for row in rows if all(row[k] == change[k] for k in keys)]
        if len(targets) != 1:
            raise ValueError(f"Change has {len(targets)} targets: {change}")
        if targets[0][change["field"]] != change["before"]:
            raise ValueError(f"Base value differs: {change}")
        targets[0][change["field"]] = change["after"]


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
            raise ValueError(f"D11 base artifact changed: {relative}")
    # The development repository keeps changing after the July freeze; the labels and scoring
    # module read from it must still match the hashes recorded for the September version.
    for relative, expected_hash in read_json(REPRO / "revision-judgment-changes.json")["base_sha256"].items():
        if digest(repo / relative) != expected_hash:
            raise ValueError(f"Frozen development artifact changed: {relative}")
    if spec["changes"]["questions"] or spec["changes"]["pages"]:
        raise ValueError("D10 corrections change response judgments only")

    sys.path.insert(0, str(repo))
    from eval.exp07_common import behavior_error, deployment_pass, grounding_pass, strict_success, validate_judgment  # noqa: PLC0415

    source = repo / "eval"
    september = REPRO / "canonical"
    d11_dir = REPRO / "d11" / "canonical"
    september_payload = read_json(september / "exp07-judgments-revised.json")
    versions: dict[str, dict[str, Any]] = {
        "july": {"questions": read_csv(source / "question_judgments_v4.csv"),
                 "judgments": read_json(source / "exp07-judgments.json")["judgments"]},
        "september": {"questions": read_csv(september / "question_judgments_v4-revised.csv"),
                      "judgments": september_payload["judgments"]},
        "d11": {"questions": read_csv(d11_dir / "question_judgments_v4-d11.csv"),
                "judgments": september_payload["judgments"]},
    }
    d10 = copy.deepcopy(versions["d11"])
    apply_changes(d10["judgments"], spec["changes"]["responses"], ("question_id",))
    changed = {c["question_id"]: c for c in spec["changes"]["responses"]}
    for row in d10["judgments"]:
        if row["question_id"] in changed:
            change = changed[row["question_id"]]
            row["revision_history"].append({
                "field": change["field"], "old_value": change["before"], "new_value": change["after"],
                "reason": change["rationale"], "revised_at": spec["date"], "phase": "post_rating_author_correction",
                "basis_type": change["basis_type"], "rule": change["rule"],
            })
        if validate_judgment(row):
            raise ValueError(f"Invalid response judgment: {row['question_id']}")
    versions["d10"] = d10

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
            "grounding_pass": sum(grounding_pass(judgments[qid]) for qid in selected),
            "source_display_counts": dict(Counter(judgments[qid]["source_display"] for qid in selected)),
            "policy_only_failure": sorted(set(selected) - strict - quality_failure),
            "over_answer": {"count": len(over_answer), "N": sum(expected[qid] != "full_answer" for qid in selected), "ids": sorted(over_answer)},
        }

    variants = (("all_50", set()), ("without_Q035", {"Q035"}))
    response_results = {variant: {name: summarize(version, excluded) for name, version in versions.items()}
                        for variant, excluded in variants}
    # The three ways of reflecting time in the expected behavior, each paired with the corrected
    # response judgments: the September document-level labels, D11, and no stale-only abstention.
    no_stale = copy.deepcopy(d10)
    relaxed = []
    for row in no_stale["questions"]:
        if row["expected_behavior"] == "abstain" and row["primary_reason"] == "stale":
            row["expected_behavior"] = "full_answer"
            relaxed.append(row["question_id"])
    policies = {"document_unit": {"questions": versions["september"]["questions"], "judgments": d10["judgments"]},
                "claim_unit": d10, "no_stale_abstention": no_stale}
    temporal_policy_range = {
        "relaxed_questions": relaxed,
        "strict_success": {name: {variant: summarize(version, excluded)["strict_success"] for variant, excluded in variants}
                           for name, version in policies.items()},
    }
    d11_report = read_json(d11_dir / "reaggregation.json")
    reproduced = {name: (response_results["all_50"][name]["strict_success"], response_results["without_Q035"][name]["strict_success"])
                  for name in ("july", "september", "d11")}
    if reproduced != {"july": (31, 30), "september": (30, 29), "d11": (32, 31)}:
        raise AssertionError(f"Earlier totals differ from the recorded versions: {reproduced}")
    if d11_report["response_results"]["all_50"]["d11"]["strict_success_ids"] != response_results["all_50"]["d11"]["strict_success_ids"]:
        raise AssertionError("D11 strict success IDs differ from the D11 reaggregation")

    output.mkdir(parents=True, exist_ok=True)
    judgment_output = output / "exp07-judgments-d10.json"
    result_output = output / "reaggregation.json"
    readme_output = output / "README.md"
    payload = {
        "schema_version": september_payload["schema_version"],
        "revision_id": spec["revision_id"],
        "revision_date": spec["date"],
        "method": spec["method"],
        "base": {"file": "canonical/exp07-judgments-revised.json",
                 "sha256": spec["base_sha256"]["canonical/exp07-judgments-revised.json"],
                 "revision_id": september_payload["revision_id"]},
        "change_spec_sha256": digest(spec_path),
        "judgments": d10["judgments"],
    }
    judgment_output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = {
        "schema_version": "campus-copilot-revision-reaggregation-1",
        "revision_id": spec["revision_id"],
        "base_revision_id": spec["base_revision_id"],
        "status": spec["status"],
        "scope": "Reaggregation after correcting two source-display labels in the D11 version; question and page labels are unchanged, so retrieval results equal the D11 reaggregation. No independent human rating is included.",
        "change_spec_sha256": digest(spec_path),
        "builder_sha256": digest(Path(__file__)),
        "input_sha256": {**spec["base_sha256"],
                         **{f"eval/{name}": digest(source / name) for name in (
                             "question_judgments_v4.csv", "exp07-judgments.json", "exp07_common.py")}},
        "response_changes": [{k: c[k] for k in ("question_id", "field", "before", "after")} for c in spec["changes"]["responses"]],
        "response_results": response_results,
        "temporal_policy_range": temporal_policy_range,
        "retrieval": {"unchanged_from": "d11/canonical/reaggregation.json",
                      "sha256": spec["base_sha256"]["d11/canonical/reaggregation.json"]},
    }
    result_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    r50, r49 = response_results["all_50"], response_results["without_Q035"]
    policy = temporal_policy_range["strict_success"]
    row = lambda label, key: f"| {label} | {r50['d11'][key]}/50 | {r50['d10'][key]}/50 |"
    changed = ", ".join(c["question_id"] for c in spec["changes"]["responses"])
    gained = ", ".join(sorted(set(r50["d10"]["strict_success_ids"]) - set(r50["d11"]["strict_success_ids"])))
    readme_output.write_text(
        f"""# 11월 수정 판정 자료

이 디렉터리에는 10월 수정 판정에서 응답의 표시 출처 두 건만 고친 별도 버전을 담았다. 2차 수정본의 수치는 이 버전을 따른다.
독립 평가자 한 명의 판정과 저자 판정을 비교하던 중, 응답 판정 기준으로는 설명되지 않는 저자의 표시 출처 판정 두 건이 나왔다. 두 응답의 표시 출처는 모두 답변 문장을 뒷받침했지만 저자는 "무관 출처 포함"으로 판정했고, 당시 판정 이유는 남아 있지 않았다. 저자는 두 판정을 "완전"으로 고쳤다.
독립 평가자가 새로 판정한 자료는 아니다. 독립 평가자의 판정을 본 뒤 저자가 자신의 판정 두 건을 고친 것이다.

## 판정 버전

- 버전: `{spec['revision_id']}`
- 변경 명세: `../d10-source-display-changes.json`
- 응답 판정 변경: {changed}의 표시 출처 (무관 출처 포함 → 완전)
- 고치지 않은 후보: Q006의 내용 정확성. 당시 판정 이유가 기록되어 있고 자료를 두 가지로 읽을 수 있다
- 질문·페이지·청크 판정: 10월 수정 판정과 같음

## 재집계 요약

| 지표 | 10월 수정 판정 | 11월 수정 판정 |
| --- | ---: | ---: |
{row('행동 정확 일치', 'exact_behavior_matches')}
{row('완전 답변과 제한 답변을 합친 일치', 'answer_vs_abstain_matches')}
{row('내용 지지와 표시 출처를 모두 충족', 'grounding_pass')}
{row('엄격 종합 성공', 'strict_success')}
| Q035 제외 엄격 종합 성공 | {r49['d11']['strict_success']}/49 | {r49['d10']['strict_success']}/49 |

엄격 종합 성공을 새로 충족한 문항은 {gained}이다.
기대 행동에 시간을 반영하는 방식만 바꾸면 엄격 종합 성공은 9월 수정 판정의 기대 행동으로 {policy['document_unit']['all_50']}/50, 10월 수정 판정의 기대 행동으로 {policy['claim_unit']['all_50']}/50, 시점 만료를 거절 사유로 두지 않으면({', '.join(relaxed)}) {policy['no_stale_abstention']['all_50']}/50이다(Q035 제외 {policy['document_unit']['without_Q035']}/49, {policy['claim_unit']['without_Q035']}/49, {policy['no_stale_abstention']['without_Q035']}/49).
질문·페이지 판정이 바뀌지 않았으므로 검색 지표는 10월 수정 판정(`../../d11/canonical/reaggregation.json`)과 같다.

## 파일

- `exp07-judgments-d10.json`: 11월 수정 판정의 응답 판정. 바꾼 판정은 `revision_history`에 사유를 남겼다
- `reaggregation.json`: 7월·9월·10월·11월 판정의 응답 결과와 시간 반영 방식별 엄격 종합 성공
- `SHA256SUMS`: 위 산출물의 무결성 확인값

기대 행동과 페이지 판정은 `../../d11/canonical/`, 청크 근거 판정은 `../../canonical/`의 파일을 그대로 쓴다.

## 재생성

저장소 루트에서 다음 명령을 실행한다.

```bash
python -I -B reproducibility/verify.py
```

입력의 SHA-256이 변경 명세와 다르면 검증을 중단한다. 입력이 일치하면 7월·9월·10월·11월 판정의 결과를 함께 계산하고, 7월·9월·10월의 엄격 종합 성공이 이전에 보고한 값과 같을 때만 저장한다. 이어 11월 판정 파일을 정본과 바이트 단위로 비교한다.
""",
        encoding="utf-8",
    )
    generated = [judgment_output, result_output, readme_output]
    (output / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in generated), encoding="utf-8")
    print(json.dumps({
        "revision_id": spec["revision_id"],
        "strict_success": {name: (r50[name]["strict_success"], r49[name]["strict_success"]) for name in versions},
        "new_successes": sorted(set(r50["d10"]["strict_success_ids"]) - set(r50["d11"]["strict_success_ids"])),
        "grounding_pass": {name: r50[name]["grounding_pass"] for name in versions},
        "temporal_policy_range": policy,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
