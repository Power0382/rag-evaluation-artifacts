# RAG Evaluation Artifacts

이 저장소는 단일 대학 학사 안내 RAG 시스템의 오프라인 평가에 사용한 코드와 자료를 모은 스냅샷이다.

## 구성

- `backend/`: 검색, 근거 구성, 응답 생성과 출처 후처리
- `worker/`: 공식 문서 수집, 파싱, 청킹과 색인
- `chromadb/`: 벡터 저장소 설정
- `eval/`: 평가 실행 코드, 동결 검색 출력, 마스킹 응답과 7월 판정
- `reproducibility/`: 9월, 10월, 11월 수정 판정의 변경 명세, 정본과 재집계 코드, 검색 구성의 문항별 대응 비교, 독립 평가자의 판정값과 일치도
- `verification/`: 결정적 재집계와 경계 검사 결과
- `provenance/`: 공개한 연구 코드의 파일별 SHA-256

## 공개 범위

공개한 코드로 시스템 구현과 평가 경로를 살펴볼 수 있다. 원문 코퍼스, 운영 데이터베이스, 벡터 저장소, BM25 색인, API 키와 크롤 캐시는 공개하지 않아 평가 당시의 검색과 응답 생성 전체를 그대로 다시 실행할 수는 없다.

동결한 검색 출력과 마스킹한 응답은 `eval/`에, 수정논문에 반영한 판정 변경과 재집계 자료는 `reproducibility/`에 두었다.

자세한 범위는 [`PUBLICATION_SCOPE.md`](PUBLICATION_SCOPE.md)를 참조한다.

## 재집계

Python 3.11 이상에서 아래 명령을 실행한다. 별도 Python 패키지나 데이터베이스, 모델 API, 인터넷 연결은 필요하지 않다.

```bash
python -I -B reproducibility/verify.py
```

명령을 실행하면 9월 수정 판정의 엄격한 종합 성공 30/50, Q035 제외 29/49, 행동 정확 일치 36/50, 완전 답변과 제한 답변을 합친 일치 40/50과 합성 경계 검사 26/26이 출력된다. 이어 10월 수정 판정의 32/50, 31/49, 38/50, 42/50과 합성 경계 검사 26/26, 2차 수정본이 따르는 11월 수정 판정의 33/50, 32/49, 38/50, 42/50과 합성 경계 검사 26/26이 출력되고, 마지막으로 독립 평가자와의 일치도와 검색 구성의 대응 비교를 검증한 결과가 출력된다. 검증 범위와 디렉터리별 역할은 [`reproducibility/README.md`](reproducibility/README.md)에 설명했다.

## 공개 스냅샷

- 응답 생성 코드: `dc9d7aee7d019a94b5369ee3dfdc675ba17ba2ba`
- 평가 자료와 계산 코드: `b4d8cb36fb286b5ffe5045483ee5784a724291a6`
- 9월 수정 판정과 재집계 자료: `review-artifacts-v1` 태그가 가리키는 커밋
- 10월 수정 판정과 재집계 자료: `reproducibility/d11/`
- 11월 수정 판정과 재집계 자료: `reproducibility/d10/`
- 검색 구성의 문항별 대응 비교: `reproducibility/paired-retrieval/`
- 독립 평가자의 판정값과 일치도: `reproducibility/d10/independent-rating/`

## 라이선스

소스 코드는 [`LICENSE`](LICENSE)의 MIT License에 따라 제공한다. 평가 자료에 포함된 공식 웹 문서의 URL과 발췌문은 각 원출처의 권리에 따른다.
