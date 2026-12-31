# Antigravity for Home Assistant

[English](README.md) / 한국어 / [웹 가이드](https://mokiengineer.github.io/home-assistant-antigravity/ko/)

[![CI](https://github.com/mokiengineer/home-assistant-antigravity/actions/workflows/ci.yml/badge.svg)](https://github.com/mokiengineer/home-assistant-antigravity/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mokiengineer/home-assistant-antigravity)](https://github.com/mokiengineer/home-assistant-antigravity/releases)
![Arch](https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-blue)
[![License: MIT](https://img.shields.io/github/license/mokiengineer/home-assistant-antigravity)](LICENSE)

홈어시스턴트(Home Assistant) 사이드바의 전용 **Ingress 웹 UI**(한국어, 영어)에서 [Google Antigravity CLI](https://antigravity.google/) (`agy`)를 실행하는 **AI 에이전트 앱(구 애드온, Add-on)** 저장소입니다. 별도의 API 키 없이 **개인 Google 계정**으로 로그인해 **Model Context Protocol(MCP)**로 기기와 상태를 연동하고, **작업 전 자동 `/config` 백업**, 컬러 **Diff 뷰어 및 원클릭 복원**, YAML 설정 검사(`check_config`), **핵심 파일 보호 훅(`ha-file-guard`)**으로 안전하게 자동화를 관리할 수 있습니다.

> **안내**: 이 프로젝트는 독립 커뮤니티 프로젝트이며 Google 또는 Home Assistant(Nabu Casa)와 제휴, 보증, 후원 관계가 없습니다. 사용에 따른 책임은 사용자 본인에게 있으며, 항상 정기적인 Home Assistant 백업을 유지하세요.

## 실제 사용 화면

![예시 프롬프트 클릭부터 YAML 자동화 수정, 컬러 Diff 확인, 작업 이전 상태로 복구까지 보여 주는 Antigravity for HA 15초 데모](docs/images/ko-demo.gif)

| 모바일 화면 | 설정 창 |
| --- | --- |
| <img src="docs/images/ko-mobile.png" alt="복도 모션 자동화 오류 원인을 확인하고 한 줄 YAML 수정 Diff를 보여 주는 Antigravity for HA 모바일 화면" width="260"> | <img src="docs/images/ko-settings.png" alt="언어, Enter 키 동작, 작업 알림, Google 계정 로그인, CLI 업데이트가 보이는 Antigravity for HA 설정 화면" width="500"> |

---

## 왜 Antigravity for HA인가요?

기존 AI 코딩 에이전트 애드온 대부분은 브라우저 터미널(`ttyd`, `tmux`)에 CLI를 그대로 띄우는 방식입니다. **Antigravity for HA**는 스마트홈 설정 작업의 안전성과 모바일 사용성을 중심으로 설계된 전용 웹 UI 기반 AI 에이전트 앱입니다.

| 항목 | Antigravity for HA | 일반 웹 터미널 애드온 (`ttyd`, `tmux`) |
| --- | --- | --- |
| **인터페이스** | 모바일 친화적 전용 Ingress 웹 UI | 일반 브라우저 터미널 화면 |
| **`/config` 안전장치** | 작업 전 자동 스냅샷, 컬러 Diff 뷰어, 원클릭 복원, 자동 `check_config` | 수동 git 커밋 또는 수동 백업 |
| **핵심 파일 보호** | 내장 fail-closed `ha-file-guard`(`PreToolUse` 훅) + AppArmor | 에이전트 준수나 사용자 주의에 의존 |
| **MCP 및 비밀 값 격리** | 격리된 Unix 소켓 브로커로 `ha-native` 및 `mcp.servers` 중계(에이전트에 토큰 미노출) | 환경 변수 또는 평문 `mcp_config.json` 노출 |
| **미디어 및 첨부** | 이미지와 파일 첨부, 생성 이미지 인라인 갤러리, 안전한 파일 다운로드 | 터미널 텍스트 출력 위주 |
| **설정 및 사용 한도** | 대화별 모델, 추론 강도, Orchestrator Planner/Executor 설정, 승인 모드, 잔여 한도 바 | CLI 플래그 직접 입력 |
| **CLI 유지보수** | 앱 내 SHA-512 검증 업데이트, 롤백, HA 업데이트 알림 | 수동 컨테이너 재빌드 |
| **언어 지원** | 한국어, 영어 네이티브 웹 UI 및 문서 (`자동`, `한국어`, `English`) | 영어 전용 |

---

## 저장소 추가

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmokiengineer%2Fhome-assistant-antigravity)

또는 아래 저장소 URL을 직접 추가하세요:

- **Home Assistant 2026+**: **설정 → 앱 → 앱 설치 → ⋮ → 저장소**
- **이전 UI 명칭**: *설정 → 애드온 → 애드온 스토어 → ⋮ → 저장소*

```text
https://github.com/mokiengineer/home-assistant-antigravity
```

*(AppArmor 프로필 슬러그가 자동으로 일치하도록 `.git`이나 끝 슬래시(`/`) 없이 입력해 주세요.)*

---

## 시작하기

1. Home Assistant에 이 저장소 URL을 추가하고 **Antigravity for HA**를 설치합니다.
2. 앱을 시작한 뒤 사이드바에서 **웹 UI**(Ingress)를 엽니다.
3. **⚙ 설정 → Google 계정**에서 **Google 로그인**을 완료합니다.
4. **새 대화**를 열고 필요에 따라 모델, 추론 강도, 승인 방식을 조정합니다.

자세한 설정 방법은 [`antigravity_worker/DOCS.ko.md`](antigravity_worker/DOCS.ko.md)를, 버전별 변경 내역은 [`antigravity_worker/CHANGELOG.md`](antigravity_worker/CHANGELOG.md)를 참고하세요.

---

## 이런 작업을 요청할 수 있습니다 (예시 프롬프트)

- **YAML 자동화 안전하게 작성**: *"평일 22:30 이후 거실에 15분 동안 움직임이 없으면 조명을 끄는 자동화를 만들고 `check_config`로 검증해 줘."*
- **자동화 오류 및 로그 점검**: *"최근 Home Assistant 로그에서 템플릿이나 통합 오류를 찾아 가장 중요한 3가지 원인과 수정 방법을 알려 줘."*
- **Lovelace 대시보드 개선**: *"태블릿 대시보드 스크린샷을 첨부했어. 조명과 냉난방 위주의 깔끔한 Sections 레이아웃으로 개선안을 제안해 줘."*
- **MCP로 노출된 기기 조회 및 제어**: *"현재 켜져 있는 노출된 조명 목록을 보여 주고, 침실 외 조명은 모두 꺼 줘."*
- **`configuration.yaml` 및 패키지 정리**: *"`/config/packages`의 YAML 파일에서 구식 문법이나 중복 트리거를 점검해 줘. Diff를 보고 적용 여부를 결정할게."*
- **시각 다이어그램 및 요약 생성**: *"우리 집 난방 자동화 동작 흐름을 이해하기 쉽게 다이어그램 이미지로 그려서 보여 줘."*

---

## 주요 기능

- **전용 Ingress 웹 UI (한국어, 영어)**: 관리자 전용(`system-admin`) 반응형 웹 UI로 대화 기록, 모바일 슬라이드 메뉴, Enter 키 동작 전환(`전송` / `줄바꿈`), 파일과 이미지 첨부(최대 6개, 파일당 10 MiB), 생성 이미지 인라인 갤러리, 생성 파일 안전 다운로드 링크, 모델 사용 한도 막대를 지원합니다.
- **모델, 추론 강도, Orchestrator 세부 설정**: 대화별로 모델, 추론 강도, 승인 방식을 지정할 수 있으며, **Orchestrator** 선택 시 **계획(Planner)**과 **실행(Executor)**의 모델과 추론 강도를 각각 설정해 자동 동기화합니다.
- **공식 Home Assistant MCP (`ha-native`) 및 선택적 외부 MCP**: 격리된 Unix 소켓 브로커를 통해 Home Assistant 내장 `/api/mcp` 엔드포인트에 자동 연결하며, 필요 시 외부 Streamable HTTP MCP 서버(`ha-mcp` 등)도 같은 브로커로 중계해 `SUPERVISOR_TOKEN`, 비밀 URL, Bearer 토큰을 에이전트 프로세스에 노출하지 않습니다.
- **작업 전 백업, Diff 뷰어, 파일 보호 훅, 설정 검사**: 매 턴 시작 전 `/config` 스냅샷 백업을 자동 생성하고(`secrets.yaml` 및 런타임 캐시 파일 제외, 최근 20개 보관), 응답 하단 접이식 Diff 뷰어(**백업 제외** 버튼 포함)와 원클릭 **작업 이전 상태로 복구**(복구 전 `restore-*.zip` 안전 백업 저장)를 제공하며, **⚙ 설정 → 백업 제외 규칙**에서 제외 패턴을 재시작 없이 관리할 수 있습니다. 모든 승인 모드에서 내장 fail-closed `PreToolUse` 훅(`ha-file-guard`)으로 핵심 HA 및 앱 파일을 보호하고 YAML 변경 시 `check_config` 검사를 수행합니다.
- **작업 알림 설정**: **⚙ 설정 → 알림**에서 Home Assistant 내부 알림을 실패나 중단 시에만(기본값), 모든 작업, 또는 끄기로 즉시 전환할 수 있습니다.
- **내장 모범 사례 스킬**: `home-assistant-best-practices` 스킬을 에이전트 스킬 디렉터리에 자동으로 동기화합니다.
- **앱 내 CLI 업데이트**: Google 공식 Linux `amd64` / `arm64` 릴리스 매니페스트를 주기적으로 확인하며, SHA-512 무결성 검증 업그레이드 및 이전 버전 복구를 지원합니다.
- **선택적 SSH 프로필**: 필요 시 검증된 Ed25519 호스트 키 기반 SSH 접속 옵션을 구성할 수 있습니다.

---

## 요구 사항

- **아키텍처**: `amd64` (`x86_64`, 공식 지원) 및 `aarch64` (`arm64`, 실험적 — GitHub Actions 네이티브 ARM64 러너 CI 검증 적용, 실제 HA OS 기기 동작 피드백 환영).
- **Home Assistant**: Supervisor Ingress를 지원하는 Home Assistant OS 또는 Supervised 환경(앱, 애드온 지원 환경).
- **로컬 빌드**: 독점 바이너리가 포함된 사전 빌드 Docker 이미지는 배포하지 않습니다. 첫 설치 시 Supervisor가 호스트에서 `Dockerfile`로 이미지를 로컬 빌드합니다(보통 1~3분 소요).
- **계정**: Antigravity 접근 권한이 있는 본인 명의의 **개인 Google 계정**. *(처음 Antigravity를 사용하는 계정은 Google 2차 확인(`Verification Required`)이 요구될 수 있으므로, 공식 Antigravity 앱, IDE 확장, 로컬 CLI에서 1회 인증을 마친 계정을 권장합니다.)*

---

## 자주 묻는 질문 (FAQ)

### Gemini 또는 Google API 키가 필요한가요?

아니요. 별도의 종량제 API 키 없이 Antigravity 접근 권한이 있는 **개인 Google 계정**으로 OAuth 로그인하여 바로 사용할 수 있습니다.

### 첫 설치에 1~3분 정도 걸리는 이유는 무엇인가요?

Google 약관을 준수하고 독점 바이너리를 재배포하지 않기 위해 `agy`가 포함된 사전 빌드 Docker 이미지를 배포하지 않습니다. 대신 설치 시 Supervisor가 [`antigravity_worker/Dockerfile`](antigravity_worker/Dockerfile)로 호스트에서 직접 이미지를 빌드하며, Google 공식 배포처에서 `agy`를 내려받아 SHA-512 무결성 검증을 수행합니다.

### Raspberry Pi나 Home Assistant Green, Yellow(`aarch64`, ARM64)에서도 동작하나요?

네, `aarch64`(`arm64`) 빌드를 지원하며 GitHub Actions 네이티브 ARM64 러너에서 컨테이너 빌드, `agy acp --sandbox` 핸드셰이크, `/health`, 한글 폰트 및 이미지 도구, 단위 테스트를 자동 검증하고 있습니다. 실제 HA OS 기기 피드백을 더 모으기 전까지 *실험적(experimental)* 지원으로 표기되어 있으며, Raspberry Pi, HA Green, Yellow 등에서 테스트하셨다면 [ARM64 실기기 동작 제보 양식](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=arm64_report.yml)으로 결과를 공유해 주세요.

### `secrets.yaml`, `.storage/`, DB 같은 핵심 파일은 안전한가요?

다중 안전장치로 보호합니다:
1. **`ha-file-guard` (`PreToolUse` 훅)**: **전체 접근 모드를 포함한 모든 승인 모드**에서 fail-closed로 동작하여 `.storage/`, `.cloud/`, `home-assistant_v2.db*`, `secrets.yaml`, `secrets.yml`, `hooks.json`, `/data/app`, `/opt/antigravity`의 수정과 삭제, `configuration.yaml` 등 주요 YAML 파일의 삭제와 덮어쓰기를 차단합니다.
2. **백업 및 Diff 제외**: 작업 전 스냅샷과 Diff 뷰어에서 `secrets.yaml` 및 비-Lovelace `.storage/` 파일을 제외합니다.
3. **브로커 및 AppArmor 격리**: `/data/options.json` 권한을 `0600`으로 제한하고, `SUPERVISOR_TOKEN`과 외부 MCP 토큰은 에이전트 프로세스 밖의 격리된 소켓 브로커에서만 처리하며 AppArmor로 컨테이너 권한을 제한합니다.

*(일반 자동화와 설정 YAML 편집은 계속 허용됩니다.)*

### `ha-mcp` 같은 외부 MCP 서버도 함께 연결할 수 있나요?

네. Home Assistant 내장 공식 MCP 서버(`ha-native`, `/api/mcp`)는 자동 연결되며, `ha-mcp` 같은 Streamable HTTP MCP 서버는 앱의 **구성** 탭 `mcp.servers` 항목에 추가하면 동일한 격리 브로커로 중계됩니다(URL 경로에 비밀 값이 포함된 서버는 `bearer_token`을 비워 두세요). YAML 예시는 [`antigravity_worker/DOCS.ko.md`](antigravity_worker/DOCS.ko.md)에서 확인할 수 있습니다.

### 로그인 후 `Verification Required` 오류가 뜨면 어떻게 하나요?

처음 Antigravity를 사용하는 계정이거나 보안 검토 대상 계정은 Google 백엔드에서 2차 확인(`VALIDATION_REQUIRED`)을 요구할 수 있습니다. 앱이 이 상태를 감지하면 **Google 계정 2차 확인 필요** 안내 카드를 띄우며, CLI가 검증된 링크를 반환한 경우 **Google 2차 인증 열기** 버튼을 제공합니다. 시크릿 창에서 인증을 마치거나 PC의 공식 Antigravity 앱, IDE 확장, 로컬 `agy` CLI에서 테스트 프롬프트를 1회 실행한 뒤 로그아웃 후 다시 로그인하세요. 자세한 절차는 [`antigravity_worker/DOCS.ko.md`](antigravity_worker/DOCS.ko.md#문제-해결)를 참고하세요.

---

## 보안 및 사용 주의

- **개인 사용 전용**: Google Antigravity 약관에 따라 단일 계정의 사용 권한을 여러 사용자가 공유, 풀링, 재판매하지 마세요.
- **승인 방식**: 새 대화는 기본값으로 **전체 접근**(작업 전 백업 후 `/config` 편집 및 도구 자동 실행)이 적용됩니다. 명령 실행이나 HA MCP 호출 전 직접 확인하려면 대화 설정에서 **부분 자동** 또는 **수동**으로 전환하세요.
- **공유 알림 주의**: Home Assistant 내부 알림은 모든 HA 사용자에게 표시되므로 프롬프트에 자격 증명이나 민감한 개인정보를 입력하지 마세요.
- **저장소 포크 시 주의**: Home Assistant Supervisor는 AppArmor 프로필 이름을 `sha1(repo_url.lower())[:8]_antigravity_worker` 규칙으로 생성합니다. 포크 후 다른 저장소 URL로 설치하는 경우 `antigravity_worker/apparmor.txt`의 `734581e5_antigravity_worker`를 새 저장소 URL의 8자리 SHA-1 해시로 변경해야 합니다.

---

## 기여 및 제보

- 버그나 개선 아이디어가 있다면 [버그 제보](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=bug_report.yml) 또는 [기능 제안](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=feature_request.yml) 이슈를 열어 주세요.
- Raspberry Pi, HA Green, Yellow 등에서 사용해 보셨다면 [ARM64 실기기 동작 제보](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=arm64_report.yml)를 남겨 주세요.

---

## 라이선스 및 서드파티 고지

- **앱 코드**: [MIT License](LICENSE)가 적용됩니다.
- **`antigravity_worker/skills/home-assistant-best-practices`**: [MIT License](antigravity_worker/skills/LICENSE) (업스트림: [`homeassistant-ai/skills`](antigravity_worker/skills/UPSTREAM.txt)).
- **`antigravity_worker/web/assets/vendor/marked.umd.js`**: [MIT License / Markdown BSD 고지](antigravity_worker/web/assets/vendor/marked.LICENSE.md).
- **`antigravity_worker/apparmor.txt`**: Moby 기본 컨테이너 AppArmor 프로필을 기반으로 수정되었습니다 ([Apache License 2.0](licenses/APACHE-2.0.txt), The Moby Authors).
- **Google Antigravity CLI (`agy`)**: Google의 독점 소프트웨어입니다. 이 저장소에 포함되거나 재배포되지 않으며, 로컬 컨테이너 빌드 시 Google 공식 배포처에서 직접 다운로드되고 Google 서비스 약관의 적용을 받습니다.
