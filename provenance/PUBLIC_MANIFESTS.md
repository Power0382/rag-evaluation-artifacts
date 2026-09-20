# 공개 실행 명세

공개 저장소의 `eval/exp07-run-manifest.json`은 응답 생성 코드 스냅샷을 가리킨다. `eval/exp07-stage1-manifest.json`도 같은 커밋을 가리키며, `run_manifest_sha256`은 공개 실행 명세의 SHA-256과 일치한다.

공개 커밋에 맞춰 판정·응답·집계 JSON의 `manifest_sha256`도 갱신했다. 판정과 응답 JSON의 SHA-256이 달라진 만큼 집계 JSON의 `public_artifacts`도 새 값으로 맞췄다. 실행 설정, 입력·출력 내용, 실행 시각, 판정 범위와 집계값은 바꾸지 않았다.

- `runtime-source-sha256.txt`: 응답 생성 코드 스냅샷과 바이트 단위로 일치하는 연구 코드 136개의 SHA-256
- `evaluation-source-sha256.txt`: 평가 자료 스냅샷과 바이트 단위로 일치하는 공개 파일 16개의 SHA-256
- `evaluation-public-sha256.txt`: 공개용 README와 해시 계보를 갱신한 JSON 5개를 포함해, 평가 스냅샷 파일 22개의 SHA-256을 기록한다.
