# Antigravity for Home Assistant

[English](README.md) | 한국어

Home Assistant 안에서 공식 [Google Antigravity CLI](https://antigravity.google/) (`agy`)를 Ingress 웹 UI(한국어 / 영어)로 사용할 수 있는 **비공식** Home Assistant 앱 저장소입니다.

> **면책 조항**: 이 프로젝트는 독립적인 비공식 커뮤니티 프로젝트이며 Google 또는 Home Assistant(Nabu Casa)와 제휴·보증·후원 관계가 없습니다. 사용에 따른 책임은 사용자 본인에게 있으며, 항상 정기적인 Home Assistant 백업을 유지하세요.

---

## 저장소 추가

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmokiengineer%2Fhome-assistant-antigravity)

또는 **설정 → 앱 → 앱 스토어 → ⋮ → 저장소**에서 아래 저장소 URL을 직접 추가하세요:

```text
https://github.com/mokiengineer/home-assistant-antigravity
```

*(AppArmor 프로필 슬러그가 자동으로 일치하도록 `.git`이나 끝 슬래시(`/`) 없이 입력해 주세요.)*

---

## 요구 사항

- **아키텍처**: `amd64` (`x86_64`, 공식 지원) 및 `aarch64` (`arm64`, 실험적 — GitHub Actions 네이티브 ARM64 러너 CI 검증 적용, 실제 HA OS 기기 동작 피드백 환영).
- **Home Assistant**: Supervisor Ingress를 지원하는 Home Assistant OS 또는 Supervised 환경.
- **로컬 빌드**: 독점 바이너리가 포함된 사전 빌드 Docker 이미지는 배포하지 않습니다. 첫 설치 시 Supervisor가 호스트에서 `Dockerfile`로 이미지를 로컬 빌드합니다(보통 1~3분 소요).
- **계정**: Antigravity 접근 권한이 있는 본인 명의의 **개인 Google 계정**. *(처음 Antigravity를 사용하는 계정은 Google 2차 확인(`Verification Required`)이 요구될 수 있으므로, 공식 Antigravity 앱·IDE 확장·로컬 CLI에서 1회 인증을 마친 계정을 권장합니다.)*

---

## 주요 기능

- **Ingress 웹 UI (한국어 / 영어)**: 관리자 전용(`system-admin`) 웹 채팅 인터페이스로 대화 기록, 파일/이미지 첨부, 모델 및 추론 강도 선택, 모델 사용 한도 막대를 지원합니다.
- **공식 Home Assistant MCP (`ha-native`) 및 선택적 외부 MCP**: 격리된 Unix 소켓 브로커를 통해 Home Assistant 내장 `/api/mcp` 엔드포인트에 자동 연결하며, 필요 시 외부 Streamable HTTP MCP 서버(`ha-mcp` 등)도 같은 브로커로 중계해 `SUPERVISOR_TOKEN`·비밀 URL·Bearer 토큰을 에이전트 프로세스에 노출하지 않습니다.
- **작업 알림 설정**: **⚙ 설정 → 알림**에서 Home Assistant 내부 알림을 실패·중단 시에만(기본값), 모든 작업, 또는 끄기로 즉시 전환할 수 있습니다.
- **작업 전 백업·Diff 뷰어·파일 보호 훅·설정 검사**: 매 턴 시작 전 `/config` 스냅샷 백업을 자동 생성하고(`secrets.yaml` 제외), 응답 하단 접이식 Diff 뷰어와 원클릭 백업 복원을 제공하며, 모든 승인 모드에서 내장 fail-closed `PreToolUse` 훅(`ha-file-guard`)으로 핵심 HA/앱 파일을 보호하고 YAML 변경 시 `check_config` 검사를 수행합니다.
- **내장 모범 사례 스킬**: `home-assistant-best-practices` 스킬을 에이전트 스킬 디렉터리에 자동으로 동기화합니다.
- **앱 내 CLI 업데이트**: Google 공식 Linux `amd64` / `arm64` 릴리스 매니페스트를 주기적으로 확인하며, SHA-512 무결성 검증 업그레이드 및 이전 버전 복구를 지원합니다.
- **선택적 SSH 프로필**: 필요 시 검증된 Ed25519 호스트 키 기반 SSH 접속 옵션을 구성할 수 있습니다.

---

## 시작하기

1. Home Assistant에 이 저장소 URL을 추가하고 **Antigravity for HA**를 설치합니다.
2. 앱을 시작한 뒤 **웹 UI**를 엽니다.
3. **⚙ 설정 → Google 계정**에서 **Google 로그인**을 완료합니다.
4. **새 대화**를 열고 필요에 따라 대화별 승인 방식을 조정합니다.

자세한 사용법은 [`antigravity_worker/DOCS.ko.md`](antigravity_worker/DOCS.ko.md)를 참고하세요.

---

## 보안 및 사용 주의

- **개인 사용 전용**: Google Antigravity 약관에 따라 단일 계정의 사용 권한을 여러 사용자가 공유·풀링·재판매하지 마세요.
- **승인 방식**: 새 대화는 기본값으로 **전체 접근**(작업 전 백업 후 `/config` 편집 및 도구 자동 실행)이 적용됩니다. 명령 실행이나 HA MCP 호출 전 직접 확인하려면 대화 설정에서 **부분 자동** 또는 **수동**으로 전환하세요.
- **공유 알림 주의**: Home Assistant 내부 알림은 모든 HA 사용자에게 표시되므로 프롬프트에 자격 증명이나 민감한 개인정보를 입력하지 마세요.
- **저장소 포크 시 주의**: Home Assistant Supervisor는 AppArmor 프로필 이름을 `sha1(repo_url.lower())[:8]_antigravity_worker` 규칙으로 생성합니다. 포크 후 다른 저장소 URL로 설치하는 경우 `antigravity_worker/apparmor.txt`의 `734581e5_antigravity_worker`를 새 저장소 URL의 8자리 SHA-1 해시로 변경해야 합니다.

---

## 라이선스 및 서드파티 고지

- **앱 코드**: [MIT License](LICENSE)가 적용됩니다.
- **`antigravity_worker/skills/home-assistant-best-practices`**: [MIT License](antigravity_worker/skills/LICENSE) (업스트림: [`homeassistant-ai/skills`](antigravity_worker/skills/UPSTREAM.txt)).
- **`antigravity_worker/web/assets/vendor/marked.umd.js`**: [MIT License / Markdown BSD 고지](antigravity_worker/web/assets/vendor/marked.LICENSE.md).
- **`antigravity_worker/apparmor.txt`**: Moby 기본 컨테이너 AppArmor 프로필을 기반으로 수정되었습니다 ([Apache License 2.0](licenses/APACHE-2.0.txt), The Moby Authors).
- **Google Antigravity CLI (`agy`)**: Google의 독점 소프트웨어입니다. 이 저장소에 포함되거나 재배포되지 않으며, 로컬 컨테이너 빌드 시 Google 공식 배포처에서 직접 다운로드되고 Google 서비스 약관의 적용을 받습니다.
