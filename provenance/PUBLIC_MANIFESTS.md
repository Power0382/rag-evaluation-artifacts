# 공개 실행 명세

`eval/exp07-run-manifest.json`의 `git_commit`은 이 저장소에서 응답 생성 코드 스냅샷을 가리키는 공개 커밋이다. `eval/exp07-stage1-manifest.json`도 같은 공개 코드 스냅샷을 가리키며, `run_manifest_sha256`은 공개 실행 명세의 SHA-256에 맞췄다.

이 변경으로 공개 실행 명세를 참조하는 판정·응답·집계 JSON의 `manifest_sha256`도 함께 갱신했다. 판정과 응답 JSON의 SHA-256이 달라져 집계 JSON의 `public_artifacts`도 새 공개 파일의 값으로 맞췄다. 실행 설정, 입력·출력 내용, 실행 시각, 판정 범위와 집계값은 유지했다.

- `runtime-source-sha256.txt`: 응답 생성 코드 스냅샷과 같은 연구 코드 136개의 SHA-256
- `evaluation-source-sha256.txt`: 평가 자료 스냅샷과 같은 공개 파일 16개의 SHA-256
- `evaluation-public-sha256.txt`: 공개용 README와 해시 계보를 갱신한 다섯 JSON을 포함한 평가 스냅샷 파일 22개의 SHA-256
