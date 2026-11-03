# 검증 기록

다음 명령을 실행하면 `deterministic-verification.json`, `d11-verification.json`, `d10-verification.json`, `d10-rating-verification.json`과 `paired-retrieval-verification.json`이 생성된다.

```bash
python -I -B reproducibility/verify.py
```

`deterministic-verification.json`에는 공개 입력의 해시, 9월 수정 판정 파일 네 개의 바이트 비교 결과, 50문항과 49문항의 재집계, 검색 지표와 26개 합성 경계 검사 결과가 기록된다. `d11-verification.json`에는 10월 수정 판정 파일 두 개의 바이트 비교, 별도 집계와 26개 합성 경계 검사, 기준을 확정하기 전에 처음 적용했던 결과의 재계산 결과가 기록된다. `d10-verification.json`에는 11월 수정 판정 파일의 바이트 비교, 별도 집계와 26개 합성 경계 검사, 바뀐 판정이 표시 출처 두 건뿐인지 확인한 결과가 기록된다. `d10-rating-verification.json`에는 독립 평가자와의 일치도 파일이 정본과 같은지와 원고에 보고한 일치 건수, κ와 엄격한 종합 성공 조합이 기록된다. `paired-retrieval-verification.json`에는 다시 만든 대응 비교 파일이 정본과 같은지와 원고에 보고한 핵심 값이 기록된다. 임시 경로와 실행 시각처럼 결과에 영향을 주지 않는 환경 메타데이터는 정본과 비교하지 않는다.

검증 결과로 판정 자료와 계산 코드가 서로 맞는지 확인할 수 있다. 판정 타당성이나 평가자 간 신뢰도는 이 검사에서 다루지 않는다.

공개 전에 수행한 시크릿 검사와 오탐 분류는 `secret-scan-summary.json`에 기록했다. 엔트로피가 높아 탐지된 문자열은 판정·실행 자료의 해시와 식별자였고, 기본 인증 정보로 탐지된 문자열은 로컬 개발용 접속 정보와 테스트 픽스처였다. 10월 수정 판정 자료를 추가할 때도 같은 도구로 새 파일과 바뀐 파일을 검사했다. 탐지된 문자열은 모두 해시와 공개 커밋 식별자였다. 원격에 게시한 뒤에는 GitHub의 secret scanning 결과도 확인해야 한다.
