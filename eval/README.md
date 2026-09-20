# 평가 자료

이 디렉터리에는 판정 기준과 공개 입력·출력, 검색·응답 집계 코드를 모아 두었다.

## 주요 입력과 판정

- `questions.csv`: 고정 평가 질문 50개
- `qrel-v4-primary-initial.json`: 후보군의 초벌 판정
- `qrel-v4-question-review.json`: 질문 수준 검토
- `qrel-v4-adjudicated.json`: 7월에 확정한 qrel
- `gold_pages_v4.csv`: 질문-페이지 판정
- `gold_evidence_v4.csv`: 질문-청크 판정
- `question_judgments_v4.csv`: 질문별 기대 행동과 사유
- `target_sources_v4.csv`: 수집되지 않은 목표 출처 기록

## 동결 출력과 응답

- `retrieval-frozen-public/`: BM25, Semantic과 Hybrid의 상위 검색 결과에서 본문을 제거한 공개 사본
- `exp07-responses-public.json`: 마스킹한 최종 응답 150건
- `exp07-judgments.json`: 첫 응답 50건의 7월 판정
- `exp07-results.json`, `exp07-results.csv`: 7월 판정 기준 집계
- `exp07-run-manifest.json`: 응답 생성 실행 조건과 입력·출력 해시
- `exp07-stage1-manifest.json`: 단계별 판정 범위와 해시 계보

공개 후보군의 판정과 동결 검색 결과의 집계는 이 자료만으로 확인할 수 있다. 원문 코퍼스와 검색기의 원시 출력은 공개하지 않았다.
