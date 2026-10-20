# 검색 구성의 문항별 대응 비교

이 디렉터리에는 Best Bets(질문 의도별로 미리 지정한 문서를 앞에 넣는 기능)를 끈 세 검색 구성의 결과를 같은 질문끼리 짝지어 비교한 결과를 담았다.
동결한 검색 출력을 10월 수정 판정의 qrel로 문항마다 채점한 뒤, 두 구성씩 문항별 점수 차이를 구했다.
비교에 쓴 50문항은 시스템을 개발하는 동안에도 사용한 질문이므로, 이 결과로 새 질문에서의 성능 차이를 추정할 수 없다. 비교 18개에 다중 비교 보정은 적용하지 않았다.

## 50문항 결과

차이는 앞 구성의 점수에서 뒤 구성의 점수를 뺀 문항별 차이의 평균이다.
"높음 / 같음 / 낮음"은 앞 구성의 점수가 더 높은 문항, 같은 문항, 더 낮은 문항의 수이며, 한 문항에서 세 문항까지는 문항 번호를 함께 적었다.
구간은 질문을 다시 뽑는 부트스트랩으로 구했고, 검정은 점수가 높은 문항과 낮은 문항의 수를 비교하는 양측 정확 부호 검정이다.

| 비교 | 지표 | N | 평균 차이 | 95% 구간 | 높음 / 같음 / 낮음 | 정확 검정 p |
| --- | --- | ---: | ---: | --- | --- | ---: |
| Semantic-only 대 Hybrid | `PageHit_full@5` | 45 | -0.022 | -0.067 ~ 0.000 | 0 / 44 / 1 (Q005) | 1.000 |
| Semantic-only 대 Hybrid | `PageHit_any@5` | 45 | 0.022 | 0.000 ~ 0.067 | 1 (Q024) / 44 / 0 | 1.000 |
| Semantic-only 대 Hybrid | `nDCG_support@5` | 45 | 0.119 | 0.056 ~ 0.182 | 28 / 6 / 11 | 0.009 |
| Semantic-only 대 Hybrid | `nDCG_deployable@5` | 41 | 0.082 | 0.009 ~ 0.158 | 17 / 18 / 6 | 0.035 |
| Semantic-only 대 Hybrid | `EvidenceHit_full@5` | 38 | -0.026 | -0.079 ~ 0.000 | 0 / 37 / 1 (Q005) | 1.000 |
| Semantic-only 대 Hybrid | `EvidenceHit_any@5` | 38 | 0.026 | 0.000 ~ 0.079 | 1 (Q024) / 37 / 0 | 1.000 |
| Semantic-only 대 BM25-only | `PageHit_full@5` | 45 | 0.356 | 0.200 ~ 0.511 | 17 / 27 / 1 (Q005) | <0.001 |
| Semantic-only 대 BM25-only | `PageHit_any@5` | 45 | 0.400 | 0.267 ~ 0.533 | 18 / 27 / 0 | <0.001 |
| Semantic-only 대 BM25-only | `nDCG_support@5` | 45 | 0.511 | 0.399 ~ 0.623 | 39 / 0 / 6 | <0.001 |
| Semantic-only 대 BM25-only | `nDCG_deployable@5` | 41 | 0.441 | 0.291 ~ 0.590 | 29 / 7 / 5 | <0.001 |
| Semantic-only 대 BM25-only | `EvidenceHit_full@5` | 38 | 0.421 | 0.237 ~ 0.605 | 17 / 20 / 1 (Q005) | <0.001 |
| Semantic-only 대 BM25-only | `EvidenceHit_any@5` | 38 | 0.368 | 0.211 ~ 0.526 | 14 / 24 / 0 | <0.001 |
| Hybrid 대 BM25-only | `PageHit_full@5` | 45 | 0.378 | 0.244 ~ 0.533 | 17 / 28 / 0 | <0.001 |
| Hybrid 대 BM25-only | `PageHit_any@5` | 45 | 0.378 | 0.244 ~ 0.533 | 17 / 28 / 0 | <0.001 |
| Hybrid 대 BM25-only | `nDCG_support@5` | 45 | 0.392 | 0.302 ~ 0.484 | 38 / 6 / 1 (Q009) | <0.001 |
| Hybrid 대 BM25-only | `nDCG_deployable@5` | 41 | 0.359 | 0.247 ~ 0.474 | 28 / 10 / 3 (Q007, Q009, Q041) | <0.001 |
| Hybrid 대 BM25-only | `EvidenceHit_full@5` | 38 | 0.447 | 0.289 ~ 0.605 | 17 / 21 / 0 | <0.001 |
| Hybrid 대 BM25-only | `EvidenceHit_any@5` | 38 | 0.342 | 0.184 ~ 0.500 | 13 / 25 / 0 | <0.001 |

Semantic과 Hybrid의 적중 지표 차이는 각각 한 문항에서 생겼다. 두 nDCG 지표는 Semantic이 높은 문항이 더 많았다.
Q035를 제외한 49문항의 결과는 `paired-comparison.json`의 `without_Q035`에 있다.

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
부트스트랩은 시드 20261019로 고정해 10,000회 반복하므로 같은 결과가 다시 나온다.
