#!/usr/bin/env python3
"""Compare the frozen retrieval configurations question by question under the October revision qrel.

Offline archive adaptation of the paired-comparison builder used for the manuscript. Only
default input and output locations, input hash labels, the scope note, the output README and
the Python version record are changed; scoring, pairing, bootstrap and exact tests keep the
original contract.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPRO = HERE.parent
DEFAULT_OUTPUT = HERE / "recomputed"
D11 = REPRO / "d11" / "canonical"
CONFIGS = {"bm25": "BM25-only", "semantic": "Semantic-only", "hybrid": "Hybrid"}
PAIRS = (("semantic", "hybrid"), ("semantic", "bm25"), ("hybrid", "bm25"))
METRICS = ("PageHit_full@5", "PageHit_any@5", "nDCG_support@5", "nDCG_deployable@5", "EvidenceHit_full@5", "EvidenceHit_any@5")
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261019
TOLERANCE = 1e-9


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def exact_sign_test(wins: int, losses: int) -> float:
    """Two-sided exact binomial test on the questions where the two configurations differ."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n
    return min(1.0, 2 * tail)


def holm(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p values, returned in the input order."""
    m = len(p_values)
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(sorted(range(m), key=lambda i: p_values[i])):
        running = max(running, min(1.0, (m - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def bootstrap_interval(differences: list[float], rng: random.Random) -> list[float]:
    n = len(differences)
    means = sorted(sum(differences[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOTSTRAP_RESAMPLES))
    return [round(means[int(0.025 * BOOTSTRAP_RESAMPLES) - 1], 6), round(means[int(0.975 * BOOTSTRAP_RESAMPLES) - 1], 6)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPRO / "source")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    repo = args.repo.resolve()
    output = args.output_dir.resolve()
    if output.is_relative_to(repo):
        raise ValueError("Revision outputs must remain outside the development repository")

    # The development repository keeps changing its RAG logic after the July freeze, so
    # the scoring module and retrieval outputs read from it must match the frozen hashes.
    for relative, expected_hash in read_json(REPRO / "revision-judgment-changes.json")["base_sha256"].items():
        if digest(repo / relative) != expected_hash:
            raise ValueError(f"Frozen development artifact changed: {relative}")
    for line in (D11 / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected_hash, name = line.split()
        if digest(D11 / name) != expected_hash:
            raise ValueError(f"D11 artifact changed: {name}")
    spec = read_json(REPRO / "d11" / "d11-temporal-unit-changes.json")
    if spec["status"] != "adopted_for_second_revision":
        raise ValueError("D11 labels are not adopted")
    evidence_path = REPRO / "canonical/gold_evidence_v4-revised.csv"
    if digest(evidence_path) != spec["base_sha256"]["canonical/gold_evidence_v4-revised.csv"]:
        raise ValueError("Chunk evidence labels changed")

    sys.path.insert(0, str(repo))
    from eval.score_v4 import load_jsonl, score_retrieval_rows  # noqa: PLC0415

    pages = read_csv(D11 / "gold_pages_v4-d11.csv")
    evidence = read_csv(evidence_path)
    questions = sorted({row["question_id"] for row in read_csv(D11 / "question_judgments_v4-d11.csv")})
    retrieval_dir = repo / "eval/retrieval-frozen-public"
    files = {config: retrieval_dir / f"retrieval-{config}-20260712-public.jsonl" for config in CONFIGS}
    runs = {config: load_jsonl(path) for config, path in files.items()}
    reaggregation = read_json(D11 / "reaggregation.json")["retrieval_results"]

    # Scoring one question at a time reuses the frozen metric definitions; a metric's
    # denominator holds exactly the questions whose single-question score has N=1.
    per_question: dict[str, dict[str, dict[str, float]]] = {config: {metric: {} for metric in METRICS} for config in CONFIGS}
    for config, rows in runs.items():
        for qid in questions:
            for metric, value in score_retrieval_rows(rows, pages, evidence, included_question_ids={qid}).items():
                if value["N"] == 1:
                    per_question[config][metric][qid] = value["value"]

    variants = {"all_50": set(questions), "without_Q035": set(questions) - {"Q035"}}
    rng = random.Random(BOOTSTRAP_SEED)
    comparisons: dict[str, list[dict[str, Any]]] = {}
    for variant, included in variants.items():
        for config in CONFIGS:
            reported = reaggregation[files[config].name][variant]["d11"]
            for metric in METRICS:
                values = [v for q, v in per_question[config][metric].items() if q in included]
                if len(values) != reported[metric]["N"] or abs(sum(values) / len(values) - reported[metric]["value"]) > 1e-6:
                    raise AssertionError(f"Per-question scores do not reproduce {config} {variant} {metric}")
        comparisons[variant] = []
        p_values = []
        for first, second in PAIRS:
            for metric in METRICS:
                qids = sorted(q for q in per_question[first][metric] if q in included)
                differences = [per_question[first][metric][q] - per_question[second][metric][q] for q in qids]
                first_better = [q for q, d in zip(qids, differences) if d > TOLERANCE]
                second_better = [q for q, d in zip(qids, differences) if d < -TOLERANCE]
                p_values.append(exact_sign_test(len(first_better), len(second_better)))
                comparisons[variant].append({
                    "pair": [first, second],
                    "metric": metric,
                    "N": len(qids),
                    "mean": {first: round(sum(per_question[first][metric][q] for q in qids) / len(qids), 6),
                             second: round(sum(per_question[second][metric][q] for q in qids) / len(qids), 6)},
                    "mean_difference": round(sum(differences) / len(differences), 6),
                    "bootstrap_95_interval": bootstrap_interval(differences, rng),
                    "first_better": len(first_better),
                    "tie": len(qids) - len(first_better) - len(second_better),
                    "second_better": len(second_better),
                    "exact_sign_test_p": round(p_values[-1], 6),
                    "holm_adjusted_p": None,
                    "first_better_ids": first_better,
                    "second_better_ids": second_better,
                })
        # The 18 comparisons of a variant form one family; the bootstrap intervals stay unadjusted.
        for item, adjusted in zip(comparisons[variant], holm(p_values)):
            item["holm_adjusted_p"] = round(adjusted, 6)

    output.mkdir(parents=True, exist_ok=True)
    per_question_output = output / "per-question-scores.csv"
    comparison_output = output / "paired-comparison.json"
    readme_output = output / "README.md"
    with per_question_output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["question_id", "metric", *CONFIGS])
        for metric in METRICS:
            for qid in sorted(per_question["hybrid"][metric]):
                writer.writerow([qid, metric, *(f"{per_question[config][metric][qid]:.6f}" for config in CONFIGS)])
    report = {
        "schema_version": "campus-copilot-paired-retrieval-1",
        "revision_id": spec["revision_id"],
        "scope": "Question-level paired comparison of the three frozen Best Bets-off retrieval outputs on the October revision qrel (D11). The intervals describe resampling uncertainty within the fixed, development-exposed question set. The exact test p values are also Holm-adjusted over the 18 comparisons of each variant; the intervals are not adjusted.",
        "method": {
            "per_question_scores": "eval.score_v4.score_retrieval_rows called with one question at a time",
            "difference": "first configuration minus second configuration, per question",
            "interval": f"percentile bootstrap over questions, {BOOTSTRAP_RESAMPLES} resamples, Python random.Random seed {BOOTSTRAP_SEED}",
            "test": "two-sided exact sign test on questions where the two configurations differ (equal to the exact McNemar test for hit metrics)",
            "multiple_comparisons": "Holm step-down adjustment of the exact test p values over the 18 comparisons of each variant; bootstrap intervals are not adjusted",
        },
        "configurations": CONFIGS,
        "builder_sha256": digest(Path(__file__)),
        "input_sha256": {
            **{f"eval/retrieval-frozen-public/{path.name}": digest(path) for path in files.values()},
            "eval/score_v4.py": digest(repo / "eval/score_v4.py"),
            "d11/canonical/gold_pages_v4-d11.csv": digest(D11 / "gold_pages_v4-d11.csv"),
            "canonical/gold_evidence_v4-revised.csv": digest(evidence_path),
        },
        "comparisons": comparisons,
    }
    comparison_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def row(item: dict[str, Any]) -> str:
        first, second = item["pair"]
        low, high = item["bootstrap_95_interval"]
        count = lambda n, ids: f"{n} ({', '.join(ids)})" if 0 < n <= 3 else str(n)
        p_text = lambda value: "<0.001" if value < 0.001 else f"{value:.3f}"
        return (f"| {CONFIGS[first]} 대 {CONFIGS[second]} | `{item['metric']}` | {item['N']} | {item['mean_difference']:.3f} | "
                f"{low:.3f} ~ {high:.3f} | {count(item['first_better'], item['first_better_ids'])} / {item['tie']} / "
                f"{count(item['second_better'], item['second_better_ids'])} | {p_text(item['exact_sign_test_p'])} | "
                f"{p_text(item['holm_adjusted_p'])} |")

    readme_output.write_text(
        f"""# 검색 구성의 문항별 대응 비교

이 디렉터리에는 Best Bets(질문 의도별로 미리 지정한 문서를 앞에 넣는 기능)를 끈 세 검색 구성의 결과를 같은 질문끼리 짝지어 비교한 결과를 담았다.
동결한 검색 출력을 10월 수정 판정의 qrel로 문항마다 채점한 뒤, 두 구성씩 문항별 점수 차이를 구했다.
비교에 쓴 50문항은 시스템을 개발하는 동안에도 사용한 질문이므로, 이 결과로 새 질문에서의 성능 차이를 추정할 수 없다. 정확 검정의 p값은 비교 18개를 하나의 묶음으로 보고 Holm 방법으로도 보정했고, 구간은 보정하지 않았다.

## 50문항 결과

차이는 앞 구성의 점수에서 뒤 구성의 점수를 뺀 문항별 차이의 평균이다.
"높음 / 같음 / 낮음"은 앞 구성의 점수가 더 높은 문항, 같은 문항, 더 낮은 문항의 수이며, 한 문항에서 세 문항까지는 문항 번호를 함께 적었다.
구간은 질문을 다시 뽑는 부트스트랩으로 구했고, 검정은 점수가 높은 문항과 낮은 문항의 수를 비교하는 양측 정확 부호 검정이다.
"Holm p"는 이 p값을 비교 18개에 걸쳐 Holm 방법으로 보정한 값이다.

| 비교 | 지표 | N | 평균 차이 | 95% 구간 | 높음 / 같음 / 낮음 | 정확 검정 p | Holm p |
| --- | --- | ---: | ---: | --- | --- | ---: | ---: |
{chr(10).join(row(item) for item in comparisons['all_50'])}

Semantic과 Hybrid의 적중 지표 차이는 각각 한 문항에서 생겼다. 두 nDCG 지표는 Semantic이 높은 문항이 더 많았지만, Holm p는 0.05보다 컸다. Holm p가 0.05보다 작은 비교는 BM25-only와의 12개다.
Q035를 제외한 49문항의 결과는 Holm p를 포함해 `paired-comparison.json`의 `without_Q035`에 있다.

## 파일

- `per-question-scores.csv`: 지표별로 계산에 들어간 문항의 세 구성 점수
- `paired-comparison.json`: 50문항과 Q035 제외 49문항의 대응 비교와 계산 방법
- `SHA256SUMS`: 위 산출물의 무결성 확인값

## 재생성

저장소 루트에서 다음 명령을 실행한다.

```bash
python -I -B reproducibility/verify.py
```

문항별 점수는 동결된 채점 함수를 문항 하나씩 불러 구하며, 그 평균이 10월 수정 판정의 재집계 값과 같은지 먼저 확인한다.
부트스트랩은 시드 {BOOTSTRAP_SEED}로 고정해 {BOOTSTRAP_RESAMPLES:,}회 반복하므로 같은 결과가 다시 나온다.
""",
        encoding="utf-8",
    )
    generated = [per_question_output, comparison_output, readme_output]
    (output / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.name}\n" for p in generated), encoding="utf-8")
    semantic_hybrid = [item for item in comparisons["all_50"] if item["pair"] == ["semantic", "hybrid"]]
    print(json.dumps({item["metric"]: [item["first_better"], item["tie"], item["second_better"], item["bootstrap_95_interval"]]
                      for item in semantic_hybrid}, ensure_ascii=False))


if __name__ == "__main__":
    main()
