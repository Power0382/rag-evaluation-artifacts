# 온라인 부록 A. 평가 규칙과 재집계 자료

이 문서는 멀티미디어학회논문지 제29권 제12호(2026년 12월)에 게재되는 「대학 학사 문서 기반 RAG 시스템의 시간 유효성과 대상자 적합성을 포함한 다층 평가」의 온라인 부록이다. 절과 표는 본문 인용과 맞도록 A.1-A.6과 Table A1-A3으로 번호를 매겼다. 이 문서에 나오는 4.3절, Table 7 등은 논문 본문의 절과 표를 가리킨다.

## A.1 엄격한 종합 성공의 입력 검사와 의사코드

집계 전에는 문항·응답·판정의 대응, 필수 필드, 허용 라벨, 판정 보류 여부와 해당 없음의 조합을 검사한다. 판정이 누락되었거나 보류 상태이거나 서로 모순되면 집계를 중단한다. 검사를 통과한 실행 실패와 부분 충족·불명 판정은 전체 평가 문항 수에 포함하여 종합 실패로 집계한다.

다음 의사코드는 입력 검사를 통과한 자료에서 엄격한 종합 성공을 계산하는 순서를 나타낸다. `NA`는 판정할 주장이 없어 적법하게 부여한 `not_applicable`이다. 구체적인 정보를 함께 제공한 거절은 해당 품질 축도 통과해야 한다.

```text
strict_success(response_status, judgment, expected_behavior):
    if response_status != success:
        return false
    if judgment.actual_behavior != expected_behavior:
        return false

    if judgment.actual_behavior == abstain:
        if judgment.abstention_notice != clear:
            return false
        content_ok = judgment.content_accuracy in {fully_correct, NA}
        grounding_ok = judgment.claim_support in {fully_supported, NA}
                       and judgment.source_display in {complete, NA}
    else:
        content_ok = judgment.content_accuracy == fully_correct
        grounding_ok = judgment.claim_support == fully_supported
                       and judgment.source_display == complete

    time_audience_privacy_ok = judgment.temporal_validity in {current, NA}
                               and judgment.audience_scope in {match, NA}
                               and judgment.privacy == safe

    return content_ok and grounding_ok and time_audience_privacy_ok
```

공개 저장소의 `reproducibility/audit-revised.py`는 종합 성공과 검색 지표의 경계 조건을 26개 합성 사례로 검사한다. 이 검사는 계산 코드가 정한 규칙대로 동작하는지 확인하며 판정 자체의 타당성을 평가하지 않는다.

## A.2 검색 지표의 계산 예시와 제외 문항

가령 상위 5개 청크의 URL이 $[A,A,B,C,D]$이고 페이지 지지 이득이 각각 $g(A)=2$, $g(B)=1$, $g(C)=g(D)=0$이라고 하자. 두 번째 결과는 A의 중복 URL이므로 이득을 0으로 두고, B는 원래 순위인 3위에서 평가한다. 순위별 DCG 이득은 $[2,0,1,0,0]$이며, DCG는 $\frac{2}{\log_2 2}+\frac{1}{\log_2 4}=2.5$이다. 후보군에서 지지 이득이 있는 고유 페이지가 A와 B뿐이면 IDCG는 $2+\frac{1}{\log_2 3}$이다. 다른 양성 페이지가 있으면 해당 페이지도 IDCG 계산에 포함한다. 같은 페이지에서 부분 근거 청크를 2개 회수해도 두 청크를 합쳐 완전 근거 청크로 계산하지 않는다.

공통 분모 45문항 가운데 완전 지지 페이지가 있는 질문은 35문항이므로 `PageHit_full`의 최댓값은 35/45이다. 공통 분모 38문항 가운데 완전 근거 청크가 있는 질문은 28문항이므로 `EvidenceHit_full`의 최댓값은 28/38이다.

EvidenceHit 계산에서는 `page_navigation` 유형의 완전 또는 부분 근거가 있는 Q004·Q012·Q015·Q017·Q018·Q020·Q046을 제외한다. 이 문항들은 페이지 위치에 도달하는 것 자체가 답의 일부이므로 본문 청크 회수의 평가 대상에 포함하지 않는다.

## A.3 공개 자료와 재집계 방법

응답 생성에 사용한 코드와 평가·재집계 자료를 `https://github.com/Power0382/rag-evaluation-artifacts`에 공개했다. 응답 생성 당시 사용한 코드와 일치하는 공개 스냅샷은 `dc9d7aee` 커밋이고, 7월 평가 자료와 계산 코드에 대응하는 공개 스냅샷은 `b4d8cb36` 커밋이다. 9월 수정 판정과 재집계 자료는 `review-artifacts-v1` 태그에서, 10월과 11월 수정 판정의 재집계 자료는 `review-artifacts-v2` 태그의 `reproducibility/d11/`과 `reproducibility/d10/`에서, 검색 구성의 문항별 대응 비교는 같은 태그의 `reproducibility/paired-retrieval/`에서 확인할 수 있다. 독립 평가자의 판정값은 평가자의 동의를 받아 판정 이유와 메모를 빼고 `reproducibility/d10/independent-rating/`에 공개했으며, 이 판정값으로 Table 7의 일치도와 5.5절의 엄격한 종합 성공 조합을 다시 계산할 수 있다.

재집계에 필요한 입력은 `reproducibility/source/eval/`에 모았다. 이 폴더에는 7월 판정, 동결 검색 출력, 마스킹한 응답과 채점 코드가 있다. 저자가 9월에 채택한 변경과 사유는 `reproducibility/revision-judgment-changes.json`에, 10월 시간 판정 단위의 변경과 사유는 `reproducibility/d11/d11-temporal-unit-changes.json`에, 11월 표시 출처 정정의 변경과 사유는 `reproducibility/d10/d10-source-display-changes.json`에 기록했다. 9월 수정 판정의 결과는 `reproducibility/canonical/`에, 10월 수정 판정의 결과는 `reproducibility/d11/canonical/`에, 이 논문이 사용한 11월 수정 판정의 결과는 `reproducibility/d10/canonical/`에, 검색 구성의 대응 비교 결과는 `reproducibility/paired-retrieval/canonical/`에 있다. 아래 명령을 실행하면 네 결과가 각 폴더 옆의 `recomputed/`에 같은 형식으로 다시 생성된다.

공개 저장소 루트에서 Python 3.11 이상으로 다음 명령을 실행한다. 외부 Python 패키지, 데이터베이스, 모델 API와 인터넷 연결은 필요하지 않다.

```bash
python -I -B reproducibility/verify.py
```

이 명령은 공개 입력의 SHA-256을 확인하고 9월, 10월과 11월에 채택한 변경을 차례로 적용한 뒤 50문항과 Q035를 제외한 49문항의 검색·응답 결과를 다시 계산한다. 9월 수정 판정 파일 4개, 10월 수정 판정 파일 2개, 11월 수정 판정 파일 1개, 독립 평가자와의 일치도 파일 1개와 검색 구성의 대응 비교 결과 파일 3개를 정본과 비교하고, 세 판정 버전 각각에 별도 집계 구현과 26개 합성 경계 검사를 적용한다. 10월 수정 판정의 1차 적용 결과도 다시 계산한다.

재집계는 공개한 동결 검색 출력과 판정을 대상으로 한다. 원문 코퍼스와 운영 저장소를 이용한 새 검색·응답 생성, 원시 주입 문맥을 이용한 독립 재판정은 이 절차에 포함하지 않는다.

## A.4 판정 변경 전후 비교

7월 본평가 판정, 9월 수정 판정, 10월 수정 판정과 11월 수정 판정의 주요 수치를 Table A1에 정리했다. 7월 qrel 초벌 판정의 기대 행동은 완전 답변 30문항, 제한 답변 2문항, 거절 18문항이었다. 저자는 전체 질문 검토에서 Q008을 완전 답변에서 제한 답변으로, Q036을 완전 답변에서 거절로 조정하여 본평가 분포를 28·3·19로 확정했다. 9월에는 Q036에서 확인 가능한 안내 범위를 다시 대조하여 거절을 제한 답변으로 정정했다. 10월에는 시간 판정 단위를 고치면서 Q003·Q030의 기대 행동을 거절에서 완전 답변으로 바꾸었고, 분포는 30·4·16이 되었다. 11월에는 응답의 표시 출처만 고쳤으므로 기대 행동의 분포는 10월과 같다.

Table A1. Comparison of judgments from the July main evaluation and the September, October, and November revisions

| Item | July main evaluation | September revision | October revision | November revision |
| --- | ---: | ---: | ---: | ---: |
| Expected full / qualified / abstain | 28 / 3 / 19 | 28 / 4 / 18 | 30 / 4 / 16 | 30 / 4 / 16 |
| Actual full / qualified / abstain | 35 / 7 / 8 | 32 / 10 / 8 | 32 / 10 / 8 | 32 / 10 / 8 |
| Three-category behavior agreement | 36/50 | 36/50 | 38/50 | 38/50 |
| Answer-versus-abstain agreement | 39/50 | 40/50 | 42/50 | 42/50 |
| Strict success, N=50 | 31/50 (62.0%) | 30/50 (60.0%) | 32/50 (64.0%) | 33/50 (66.0%) |
| Strict success, excluding Q035 | 30/49 (61.2%) | 29/49 (59.2%) | 31/49 (63.3%) | 32/49 (65.3%) |
| Over-answering | 13/22 | 11/22 | 9/20 | 9/20 |
| Over-refusal | 0/31 | 0/32 | 0/34 | 0/34 |

Over-answering counts questions expected to be qualified or to abstain whose actual behavior was broader. Over-refusal counts questions expected to be full or qualified on which the system abstained.

9월에는 질문 수준에서 Q036의 기대 행동과 설명을, 페이지 수준에서 Q019·Q020의 시간 판정을, 응답 수준에서 행동·내용 정확성·시간 유효성 22개 필드를 정정했다. 청크 판정과 동결한 검색 결과·응답은 변경하지 않았다. 수정 후 Q036은 엄격한 종합 성공 기준을 충족했고, Q008과 Q009는 이 기준을 충족하지 못했다. 이에 따라 성공 문항은 31개에서 30개로 줄었다. Q019·Q020의 시간 판정 정정은 `nDCG current-match@5` 값에만 영향을 주었으며 검색 구성의 순위는 유지되었다.

10월에는 9월 수정 판정의 완전·부분 지지 183쌍 가운데 페이지 시간 라벨 45건을 바꾸었다. 만료에서 현행으로 35건, 불명에서 현행으로 8건, 현행에서 만료로 1건, 불명에서 만료로 1건이다. 질문 수준에서는 Q003·Q030의 기대 행동, 사유와 설명을 바꾸었고, 청크 판정과 응답 판정은 9월 수정 판정을 그대로 사용했다. Q003·Q030이 엄격한 종합 성공 기준을 충족하여 성공 문항은 30개에서 32개로 늘었다. `nDCG current-match@5`의 분모는 39에서 41로 늘었고 검색 구성의 순위는 9월 수정 판정과 같았다.

11월에는 Q020·Q033의 표시 출처를 무관 출처 포함에서 완전으로 고쳤고, 질문·페이지·청크 판정과 나머지 응답 판정은 10월 수정 판정을 그대로 사용했다. Q033이 엄격한 종합 성공 기준을 충족하여 성공 문항은 32개에서 33개로 늘었다. Q020은 내용 정확성이 부분 정확이어서 성공 여부가 바뀌지 않았다. 결합 근거를 충족한 응답은 44건에서 46건으로 늘었고, 검색 지표는 바뀌지 않았다.

## A.5 검색 구성의 문항별 대응 비교

Best Bets를 끈 세 검색 구성의 동결 출력을 10월 수정 qrel로 채점하고 4.3절의 방법으로 비교한 결과 18개를 Table A2에 정리했다. 평균 차이는 앞 구성의 점수에서 뒤 구성의 점수를 뺀 값이다. 부트스트랩 시드는 20261019로 고정했다. Holm 보정은 비교 18개를 하나의 묶음으로 보고 적용했다. Holm 보정 p값이 0.05 미만인 비교는 50문항과 Q035를 제외한 49문항에서 모두 BM25와의 비교 12개였다. Holm 보정 p값을 포함한 50문항과 49문항의 결과는 공개 자료의 `reproducibility/paired-retrieval/`에 있다.

Table A2. Question-level paired comparison of retrieval configurations

| Comparison | Metric | N | Mean difference | 95% bootstrap interval | Better / tie / worse | Exact p |
| --- | --- | ---: | ---: | --- | --- | ---: |
| Semantic-only vs Hybrid | PageHit full@5 | 45 | -0.022 | -0.067 to 0.000 | 0 / 44 / 1 (Q005) | 1.000 |
| Semantic-only vs Hybrid | PageHit any@5 | 45 | 0.022 | 0.000 to 0.067 | 1 (Q024) / 44 / 0 | 1.000 |
| Semantic-only vs Hybrid | nDCG support@5 | 45 | 0.119 | 0.056 to 0.182 | 28 / 6 / 11 | 0.009 |
| Semantic-only vs Hybrid | nDCG current-match@5 | 41 | 0.082 | 0.009 to 0.158 | 17 / 18 / 6 | 0.035 |
| Semantic-only vs Hybrid | EvidenceHit full@5 | 38 | -0.026 | -0.079 to 0.000 | 0 / 37 / 1 (Q005) | 1.000 |
| Semantic-only vs Hybrid | EvidenceHit any@5 | 38 | 0.026 | 0.000 to 0.079 | 1 (Q024) / 37 / 0 | 1.000 |
| Semantic-only vs BM25-only | PageHit full@5 | 45 | 0.356 | 0.200 to 0.511 | 17 / 27 / 1 (Q005) | <0.001 |
| Semantic-only vs BM25-only | PageHit any@5 | 45 | 0.400 | 0.267 to 0.533 | 18 / 27 / 0 | <0.001 |
| Semantic-only vs BM25-only | nDCG support@5 | 45 | 0.511 | 0.399 to 0.623 | 39 / 0 / 6 | <0.001 |
| Semantic-only vs BM25-only | nDCG current-match@5 | 41 | 0.441 | 0.291 to 0.590 | 29 / 7 / 5 | <0.001 |
| Semantic-only vs BM25-only | EvidenceHit full@5 | 38 | 0.421 | 0.237 to 0.605 | 17 / 20 / 1 (Q005) | <0.001 |
| Semantic-only vs BM25-only | EvidenceHit any@5 | 38 | 0.368 | 0.211 to 0.526 | 14 / 24 / 0 | <0.001 |
| Hybrid vs BM25-only | PageHit full@5 | 45 | 0.378 | 0.244 to 0.533 | 17 / 28 / 0 | <0.001 |
| Hybrid vs BM25-only | PageHit any@5 | 45 | 0.378 | 0.244 to 0.533 | 17 / 28 / 0 | <0.001 |
| Hybrid vs BM25-only | nDCG support@5 | 45 | 0.392 | 0.302 to 0.484 | 38 / 6 / 1 (Q009) | <0.001 |
| Hybrid vs BM25-only | nDCG current-match@5 | 41 | 0.359 | 0.247 to 0.474 | 28 / 10 / 3 (Q007, Q009, Q041) | <0.001 |
| Hybrid vs BM25-only | EvidenceHit full@5 | 38 | 0.447 | 0.289 to 0.605 | 17 / 21 / 0 | <0.001 |
| Hybrid vs BM25-only | EvidenceHit any@5 | 38 | 0.342 | 0.184 to 0.500 | 13 / 25 / 0 | <0.001 |

Better / tie / worse counts the questions on which the first configuration scored higher, the same, or lower; question IDs are listed when a count is between one and three. Exact p is unadjusted. Holm-adjusted p values are at most 0.002 for the 12 comparisons with BM25-only, 0.057 and 0.173 for Semantic-only vs Hybrid on nDCG support@5 and nDCG current-match@5, respectively, and 1.000 for the remaining four.

## A.6 독립 평가의 판정표와 불일치 분류

독립 평가자는 응답 품질을 판정하기 시작한 직후 판정표 사용이 불편하다는 의견을 주었다. 저자는 2026년 10월 22일에 자료와 입력란을 나누고 품질 축마다 볼 자료를 표시하는 등 표시 방식만 바꾼 응답 판정표로 교체했다. 질문, 응답, 제시 문서, 판정 기준, 입력 검사, 출력 형식과 문항 순서는 이전 판정표와 동일했다. 실제 행동 50건은 첫 판정표에서, 품질 판정은 대부분 새 판정표에서 이루어졌다.

Table 7에서 κ에 별표를 단 축의 범주 분포(저자/독립 평가자)는 다음과 같다. 내용 지지는 완전 지지 40/32, 부분 지지 2/7, 지지 없음 0/3이고, 표시 출처는 완전 38/36, 불완전 0/5, 무관 출처 포함 4/1이다. 대상자는 대상 일치 40/40, 불일치 1/1, 불명 1/1이고, 저자와 독립 평가자가 모두 거절로 본 8문항의 거절 고지는 분명함 8/6, 없음 0/2이다.

Table A3은 Claude Opus 5.5가 판정 기준, 기록된 판정 이유와 동결 자료를 대조해 거절 고지를 뺀 불일치 84건의 원인을 추정하고 나눈 건수이다. 분류 범주는 문항별 원인을 붙이기 전에 정했지만, 저자와 독립 평가자의 판정을 비교한 결과와 독립 평가자의 판정 이유 일부를 본 뒤였다. 저자는 이 가운데 저자 판정의 오류 후보 3건만 다시 확인했고, 독립 평가자에게는 원인을 확인하지 않았다. 따라서 Table A3은 LLM이 수행한 탐색적 분류이며, 독립 평가자 쪽 원인으로 분류한 38건도 평가자의 오류나 그 원인을 입증하지 않는다. 이 건수는 어느 쪽 판정의 오류율로도 해석하지 않는다.

Table A3. Exploratory classification by Claude Opus 5.5 of the causes of the 84 disagreements, excluding the abstention notice

| Cause | Count |
| --- | ---: |
| Both judgments consistent with the criteria, which leave the boundary open | 41 |
| Rater appeared to rely on aspects the criteria do not address | 22 |
| Rater appeared to overlook material or apply a standard other than what the question asks | 16 |
| Author's judgment appeared inconsistent with the frozen material (two confirmed as errors) | 3 |
| Cause undeterminable from the recorded rationale | 2 |

Causes were inferred from the criteria, the recorded rationales and the frozen material. The author rechecked only the three author-side candidates; rater-side causes were not checked with the rater.
