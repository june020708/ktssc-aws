# ktssc-aws

[AI 결제 대행 비서](https://ktssc-aws.amplify.app)는 상품을 비교하고 사용자의 승인을 거쳐 모의 결제를 진행하는 웹 앱입니다.

## AWS Amplify Gen 3 & Verification

[AWS Agent Toolkit 설치 확인 화면 (PowerShell)](docs/proof/agent-toolkit-amplify-skill.png)

AWS CLI의 설치 목록에서 Codex용 `aws-amplify` 스킬을 확인했습니다. 프로젝트 검증 스크립트는 설치본과 프로젝트의 `SKILL.md` 해시를 비교하고 버전 `v3`를 표시합니다.

Amplify 스킬의 Git 배포 및 환경 변수 지침에 따라 운영과 미리보기 환경에 `VITE_API_BASE_URL`을 설정했습니다. React 앱은 이 주소로 API Gateway의 `GET /health`를 호출해 Lambda 연결 상태를 표시합니다.

- [스킬 설치 및 검증 방법](frontend/README.md)
- [프론트엔드 API 연동 커밋](https://github.com/june020708/ktssc-aws/commit/190dff2faccbcdf0446c18adda9646dfeb197145)
