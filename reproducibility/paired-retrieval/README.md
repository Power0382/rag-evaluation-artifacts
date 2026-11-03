# 검색 구성의 문항별 대응 비교

2차 수정본 5.1절과 부록 A.5의 대응 비교를 다시 계산하는 자료다.
세 검색 구성(BM25-only, Semantic-only, Hybrid)의 동결 출력을 10월 수정 판정의 qrel로 문항마다 채점하고, 두 구성씩 같은 질문의 점수를 짝지어 비교한다.

## 구성

- `build-paired-retrieval.py`: 문항별 점수, 평균 차이, 부트스트랩 구간, 정확 검정과 그 p값의 Holm 보정을 계산하는 코드
- `canonical/`: 2차 수정본에 사용한 결과. 결과 표와 읽는 법은 [`canonical/README.md`](canonical/README.md)에 있다
- `recomputed/`: 검증 명령으로 다시 만든 결과

저장소 루트에서 `python -I -B reproducibility/verify.py`를 실행하면 `recomputed/`를 다시 만들어 `canonical/`과 바이트 단위로 비교한다. 결과는 `../../verification/paired-retrieval-verification.json`에 저장된다.

## 공개 사본에서 바꾼 부분

`build-paired-retrieval.py`는 원본 코드에서 입력·출력 기본 위치, 입력 해시의 이름과 결과 파일의 설명 문구만 바꾸고 Python 버전 기록을 뺐다. Python 버전 기록을 뺀 것은 다른 버전에서 실행해도 같은 파일이 나오도록 하기 위해서다. 문항별 점수와 비교 결과는 원본과 같다.
