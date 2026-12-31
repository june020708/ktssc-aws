# 결제 대행 AI 비서: 화면

React + Vite로 만들고 Amplify에 배포한다. 모의 결제만 하며 실제 돈은 나가지 않는다.

## 실행

Node.js 22가 필요하다.

```bash
npm install
npm run dev
```

http://localhost:5173 을 연다. 백엔드도 켜져 있으면 "서버 연결됨"이 보인다. 화면은 `src/App.tsx`에서 고친다.

## AWS Agent Toolkit과 Amplify 스킬 사용 기록

이 프론트엔드의 API 연동 작업에 [AWS 공식 Amplify 스킬](https://docs.aws.amazon.com/amplify/latest/userguide/deploy-with-ai-agents.html)을 사용했다. Windows에서 AWS CLI v2.44.8의 Agent Toolkit으로 Codex용 `aws-amplify` v3를 설치했다. 스킬의 환경 변수와 Git 배포 지침에 따라 빌드 루트(`frontend`), 운영 브랜치(`main`), 두 환경의 URL을 확인하고 API 주소를 빌드에 연결했다.

AWS CLI v2, Codex와 로그인된 AWS 프로필을 준비한 뒤 `frontend`에서 PowerShell로 실행한다. 프로필 이름이 다르면 `-ProfileName` 값을 바꾼다.

```powershell
.\aws-toolkit.ps1 Install -ProfileName ktssc
.\aws-toolkit.ps1 Verify -ProfileName ktssc
```

`Install`은 분리된 `.aws-tools`에서 `aws configure agent-toolkit`을 실행한다. 기본 설치에 Amplify가 빠져 있으면 `aws agent-toolkit add-skill --skill-name aws-amplify --agent codex`로 추가한다. `frontend`에서 새 Codex 세션을 열면 `.agents/skills/aws-amplify`를 사용할 수 있다. AWS 명령은 로컬 CLI로 실행하며 MCP 서버는 필요하지 않다.

`Verify`는 Toolkit 설치 목록과 프로젝트 스킬을 비교한다. 작업 당시 `SKILL.md`의 SHA-256은 `14FF3D0279A0B3CD783EF6F13881CD97FBFE05A9FF7FE2BF0679A6974CFFF551`이었다. 버전이 바뀌면 해시도 바뀔 수 있다. 도구와 자격 증명은 배포 파일에 포함하지 않는다.

## 운영 환경에서 연결 확인

[운영 화면](https://ktssc-aws.amplify.app)을 열면 브라우저가 API Gateway의 `GET /health`를 호출한다. Lambda가 HTTP 200과 `{"status":"ok"}`를 반환하면 "서버 연결됨"을 표시한다. 결제 시나리오는 모의 데이터로 동작한다.

Amplify Gen 3의 production과 preview에 공개 HTTPS 주소만 `VITE_API_BASE_URL`로 설정한다. 변경 후에는 다시 빌드해야 한다. 로컬에서 이 변수를 생략하면 Vite가 `/health`를 로컬 백엔드로 전달한다.

```powershell
aws amplifygen3 app get --app ktssc-aws
aws amplifygen3 env list --app ktssc-aws
aws amplifygen3 deployment list --app ktssc-aws --env production
```
