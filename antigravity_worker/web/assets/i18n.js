"use strict";

const LANG_STORAGE_KEY = "agy.lang";

const UI_STRINGS = {
  ko: {
    "app.title": "Antigravity for HA",
    "sidebar.newChat": "새 대화",
    "sidebar.myChats": "내 대화",
    "sidebar.refreshChats": "대화 목록 새로고침",
    "sidebar.chatListAria": "대화 목록",
    "sidebar.olderChats": "이전 대화 더 보기",
    "sidebar.closeMenu": "메뉴 닫기",
    "sidebar.settings": "⚙ 설정",
    "sidebar.updateBadge": "업데이트",
    "sidebar.updateBadgeTitle": "CLI {version} 업데이트 가능",
    "sidebar.usageSummary": "모델 사용 한도",
    "sidebar.refresh": "새로고침",
    "sidebar.version": "앱 {app} / CLI {cli}",
    "header.openMenu": "대화 목록 및 설정 열기",
    "header.openMenuUpdate": "대화 목록 및 설정 열기 (CLI 업데이트 있음)",
    "header.newChat": "새 대화",
    "header.chatMenu": "대화 작업 메뉴",
    "header.rename": "이름 변경",
    "header.delete": "대화 삭제",
    "header.fullAccess": "전체 접근",
    "chat.empty": "새 대화를 시작해 보세요.",
    "chat.newTitle": "새 대화",
    "chat.renamePrompt": "대화 제목 변경",
    "chat.deleteConfirm": "이 대화를 삭제할까요?",
    "chat.messagesAria": "대화 내용",
    "chat.attachmentPrefix": "첨부 / {names}",
    "chat.copyCode": "코드 복사",
    "chat.copyReply": "응답 복사",
    "chat.copied": "복사됨 ✓",
    "chat.syncRetry": "대화 연결을 다시 시도하고 있습니다.",
    "chat.waitingPrevious": "앞선 작업이 끝나기를 기다리고 있습니다.",
    "chat.cancelling": "작업을 중단하고 있습니다.",
    "chat.preparing": "작업을 준비하고 있습니다.",
    "chat.toolsDone": "도구 작업 {count}건 완료",
    "status.queued": "대기 중",
    "status.running": "응답 생성 중",
    "status.cancelling": "취소 중",
    "status.completed": "완료",
    "status.cancelled": "취소됨",
    "status.failed": "실패",
    "status.interrupted": "중단됨",
    "activity.summary": "활동 기록 ({count})",
    "activity.fallbackPlan": "작업 계획",
    "activity.fallbackProgress": "응답 준비",
    "activity.fallbackTool": "도구 작업",
    "activity.statePending": "대기",
    "activity.stateInProgress": "실행 중",
    "activity.stateCompleted": "완료",
    "activity.stateFailed": "실패",
    "activity.stateCancelled": "취소",
    "activity.stateInterrupted": "중단",
    "activity.approvalRequested": "승인 대기",
    "activity.approvalApproved": "한 번 승인",
    "activity.approvalApprovedFull": "전체 접근",
    "activity.approvalApprovedList": "목록 자동 승인",
    "activity.approvalApprovedChat": "대화에서 허용",
    "activity.approvalRejected": "거부",
    "activity.approvalCancelled": "승인 취소",
    "permission.title": "승인 요청 / {title}",
    "permission.allowOnce": "한 번 허용",
    "permission.deny": "거부",
    "composer.messageLabel": "메시지",
    "composer.placeholder": "Home Assistant에 대해 질문하세요…",
    "composer.attach": "파일 첨부",
    "composer.attachTitle": "파일 첨부 / 최대 6개, 파일당 10 MiB",
    "composer.removeAttachment": "{name} 첨부 제거",
    "composer.cancel": "취소",
    "composer.send": "보내기",
    "composer.attachLimit": "첨부 파일은 최대 6개, 파일당 10 MiB까지 선택할 수 있습니다.",
    "composer.attachReadFail": "첨부 파일을 읽지 못했습니다.",
    "settings.title": "대화 설정",
    "settings.titleWithModel": "대화 설정 / {model}",
    "settings.model": "모델",
    "settings.thoughtLevel": "추론 강도",
    "settings.mode": "승인 방식",
    "settings.applying": "설정을 적용하는 중…",
    "settings.loading": "설정을 불러오는 중…",
    "settings.deferredWithOptions": "작업 진행 중 / 저장된 설정을 표시하고 있습니다 (완료 후 변경 가능)",
    "settings.deferredEmpty": "작업 진행 중 / 완료 후 설정을 불러올 수 있습니다.",
    "settings.noOptions": "선택할 수 있는 설정이 없습니다.",
    "settings.modeFull": "전체 접근 / HA 설정 및 명령",
    "settings.modeDefault": "수동 / 승인 요청 확인",
    "settings.modeAcceptEdits": "부분 자동 / 파일 편집 자동 승인",
    "settings.modeAuto": "자동 / 안전한 작업 우선 승인",
    "settings.effortLow": "낮음",
    "settings.effortMedium": "보통",
    "settings.effortHigh": "높음",
    "settings.effortXHigh": "매우 높음",
    "settings.effortMax": "최대",
    "settings.noteFull": "HA 설정 파일과 터미널 명령을 추가 승인 없이 처리합니다. 모든 HA 상태 조회가 포함됩니다.",
    "settings.noteAcceptEdits": "현재 대화 폴더의 파일 편집을 자동 승인합니다. 명령 실행과 HA MCP 호출은 확인 후 진행합니다.",
    "settings.noteAuto": "자동 모드에서도 CLI가 승인을 요청하면 직접 확인합니다.",
    "quota.window5h": "5시간",
    "quota.window7d": "7일",
    "quota.windowDefault": "사용 한도",
    "quota.loading": "한도를 불러오는 중…",
    "quota.refreshing": "한도를 새로고침하는 중…",
    "quota.deferredWithTime": "작업 진행 중 / 마지막 조회 {time} (완료 후 자동 갱신)",
    "quota.deferred": "작업 진행 중 / 완료 후 자동 갱신됩니다.",
    "quota.deferredLoading": "작업 진행 중 / 완료 후 한도를 자동으로 불러옵니다.",
    "quota.empty": "표시할 모델 사용 한도가 없습니다.",
    "quota.checkingModel": "작업 진행 중 / 모델 정보를 확인하는 중입니다.",
    "quota.selectModel": "대화 설정에서 모델을 확인해 주세요.",
    "quota.openChat": "대화를 열면 모델 한도가 표시됩니다.",
    "quota.unavailableForModel": "{model}의 사용 한도를 확인할 수 없습니다.",
    "quota.lastChecked": "마지막 조회 {time} / {message}",
    "quota.resetTitle": "{time} 갱신",
    "quota.meterAria": "{model} {window} 잔여 한도",
    "prefs.title": "설정",
    "prefs.close": "닫기",
    "prefs.languageTitle": "언어",
    "prefs.languageLabel": "표시 언어",
    "prefs.langAuto": "자동 (브라우저 언어)",
    "prefs.langKo": "한국어",
    "prefs.langEn": "English",
    "prefs.notificationsTitle": "알림",
    "prefs.notificationsDesc": "대화 작업 결과를 Home Assistant 내부 알림으로 받습니다. CLI 업데이트 알림은 별도로 유지됩니다.",
    "prefs.taskNotificationsLabel": "작업 알림",
    "prefs.notifyErrors": "실패·중단 시에만",
    "prefs.notifyAll": "모든 작업 (완료·실패·중단)",
    "prefs.notifyOff": "끄기",
    "prefs.notificationsSaved": "저장했습니다.",
    "prefs.accountTitle": "Google 계정",
    "prefs.login": "Google 로그인",
    "prefs.logout": "로그아웃",
    "prefs.logoutConfirm": "Google 계정에서 로그아웃할까요?",
    "prefs.accountChecking": "계정 상태를 확인하는 중…",
    "prefs.accountDeferred": "작업 진행 중 / 완료 후 Google 계정 상태를 확인합니다.",
    "prefs.accountFailed": "Google 계정 상태를 확인하지 못했습니다.",
    "prefs.accountSignedIn": "Google 계정에 로그인되어 있습니다.",
    "prefs.accountSignedOut": "Google 계정에 로그인되어 있지 않습니다.",
    "prefs.accountDeferredTime": " (작업 진행 중 / 마지막 확인 {time})",
    "prefs.accountDeferredCached": " (작업 진행 중 / 캐시된 상태)",
    "prefs.authAria": "Google 로그인",
    "prefs.authLink": "Google 인증 페이지 열기",
    "prefs.authCodeLabel": "인증 코드 또는 인증 후 돌아온 URL",
    "prefs.authSubmit": "인증 제출",
    "prefs.authCancel": "로그인 취소",
    "prefs.authStarting": "로그인 준비 중",
    "prefs.authWaiting": "Google에서 인증을 완료하세요.",
    "prefs.authVerifying": "인증 확인 중",
    "prefs.authCompleted": "Google 로그인 완료",
    "prefs.authFailed": "Google 로그인 실패",
    "prefs.authInvalidLink": "Google 인증 링크를 확인할 수 없습니다.",
    "prefs.cliTitle": "CLI 업데이트",
    "prefs.cliDesc": "새 버전을 자동 확인하며, 작업이 끝난 뒤 적용합니다.",
    "prefs.cliCheck": "업데이트 확인",
    "prefs.cliInstall": "업데이트 적용",
    "prefs.cliRollback": "이전 버전 복구",
    "prefs.cliCurrent": "현재 CLI {version}",
    "prefs.cliLatest": "최신 {version}",
    "prefs.cliChecked": "확인 {time}",
    "prefs.cliStageChecking": "공식 최신 버전 확인 중…",
    "prefs.cliStageDownloading": "다운로드 중…",
    "prefs.cliStageVerifying": "파일 무결성 검사 중…",
    "prefs.cliStageValidating": "CLI 실행 및 호환성 검사 중…",
    "prefs.cliStageWaiting": "진행 중인 작업이 끝나기를 기다리는 중…",
    "prefs.instructionsTitle": "작업 지침",
    "prefs.instructionsDesc": "새 대화를 시작할 때 AGENTS.md에 적용됩니다.",
    "prefs.instructionsLabel": "AGENTS.md 내용",
    "prefs.saveInstructions": "저장",
    "prefs.resetInstructions": "기본값 복원",
    "prefs.instructionsSaved": "저장했습니다.",
    "prefs.instructionsRestored": "기본값으로 복원했습니다.",
    "error.payloadTooLarge": "첨부 요청이 너무 큽니다. 파일당 10 MiB 이하로 나누어 보내세요.",
    "error.busy": "다른 작업이 진행 중입니다. 잠시 후 다시 시도하세요.",
    "error.cli_update_busy": "CLI 업데이트 작업이 이미 진행 중입니다.",
    "error.chat_limit": "대화는 최대 100개까지 보관할 수 있습니다. 오래된 대화를 삭제한 뒤 다시 시도하세요.",
    "error.queue_limit": "대기 중인 요청이 너무 많습니다. 잠시 후 다시 시도하세요.",
    "error.turn_limit": "이 대화의 최대 메시지 수에 도달했습니다. 새 대화를 시작해 주세요.",
    "error.attachment_count": "첨부 파일은 최대 6개까지 보낼 수 있습니다.",
    "error.attachment_name": "첨부 파일 이름이 올바르지 않습니다.",
    "error.attachment_content": "첨부 파일 데이터를 읽을 수 없습니다.",
    "error.attachment_utf8": "텍스트 첨부 파일은 UTF-8 인코딩이어야 합니다.",
    "error.attachment_type": "지원하지 않는 첨부 파일 형식입니다.",
    "error.unsupported_setting": "지원하지 않는 설정입니다.",
    "error.http": "요청 실패 ({status})",
  },
  en: {
    "app.title": "Antigravity for HA",
    "sidebar.newChat": "New chat",
    "sidebar.myChats": "Chats",
    "sidebar.refreshChats": "Refresh chats",
    "sidebar.chatListAria": "Chat list",
    "sidebar.olderChats": "Show older chats",
    "sidebar.closeMenu": "Close menu",
    "sidebar.settings": "⚙ Settings",
    "sidebar.updateBadge": "Update",
    "sidebar.updateBadgeTitle": "CLI {version} update available",
    "sidebar.usageSummary": "Model usage limits",
    "sidebar.refresh": "Refresh",
    "sidebar.version": "App {app} / CLI {cli}",
    "header.openMenu": "Open chats and settings",
    "header.openMenuUpdate": "Open chats and settings (CLI update available)",
    "header.newChat": "New chat",
    "header.chatMenu": "Chat actions",
    "header.rename": "Rename",
    "header.delete": "Delete chat",
    "header.fullAccess": "Full access",
    "chat.empty": "Start a new conversation.",
    "chat.newTitle": "New chat",
    "chat.renamePrompt": "Rename chat",
    "chat.deleteConfirm": "Delete this chat?",
    "chat.messagesAria": "Conversation",
    "chat.attachmentPrefix": "Attachments / {names}",
    "chat.copyCode": "Copy code",
    "chat.copyReply": "Copy reply",
    "chat.copied": "Copied ✓",
    "chat.syncRetry": "Reconnecting to conversation…",
    "chat.waitingPrevious": "Waiting for the previous task to finish…",
    "chat.cancelling": "Cancelling task…",
    "chat.preparing": "Preparing task…",
    "chat.toolsDone": "{count} tool call(s) completed",
    "status.queued": "Queued",
    "status.running": "Generating",
    "status.cancelling": "Cancelling",
    "status.completed": "Completed",
    "status.cancelled": "Cancelled",
    "status.failed": "Failed",
    "status.interrupted": "Interrupted",
    "activity.summary": "Activity ({count})",
    "activity.fallbackPlan": "Plan",
    "activity.fallbackProgress": "Preparing response",
    "activity.fallbackTool": "Tool call",
    "activity.statePending": "Pending",
    "activity.stateInProgress": "Running",
    "activity.stateCompleted": "Done",
    "activity.stateFailed": "Failed",
    "activity.stateCancelled": "Cancelled",
    "activity.stateInterrupted": "Interrupted",
    "activity.approvalRequested": "Awaiting approval",
    "activity.approvalApproved": "Allowed once",
    "activity.approvalApprovedFull": "Full access",
    "activity.approvalApprovedList": "Allowlisted",
    "activity.approvalApprovedChat": "Allowed in chat",
    "activity.approvalRejected": "Denied",
    "activity.approvalCancelled": "Cancelled",
    "permission.title": "Approval requested / {title}",
    "permission.allowOnce": "Allow once",
    "permission.deny": "Deny",
    "composer.messageLabel": "Message",
    "composer.placeholder": "Ask about Home Assistant…",
    "composer.attach": "Attach files",
    "composer.attachTitle": "Attach files / up to 6 files, 10 MiB each",
    "composer.removeAttachment": "Remove {name}",
    "composer.cancel": "Cancel",
    "composer.send": "Send",
    "composer.attachLimit": "You can attach up to 6 files, 10 MiB each.",
    "composer.attachReadFail": "Failed to read attachment.",
    "settings.title": "Chat settings",
    "settings.titleWithModel": "Chat settings / {model}",
    "settings.model": "Model",
    "settings.thoughtLevel": "Reasoning effort",
    "settings.mode": "Approval mode",
    "settings.applying": "Applying settings…",
    "settings.loading": "Loading settings…",
    "settings.deferredWithOptions": "Task running / showing saved settings (editable after completion)",
    "settings.deferredEmpty": "Task running / settings will load after completion.",
    "settings.noOptions": "No configurable options available.",
    "settings.modeFull": "Full access / HA config & commands",
    "settings.modeDefault": "Manual / ask for approval",
    "settings.modeAcceptEdits": "Semi-auto / auto-approve file edits",
    "settings.modeAuto": "Auto / approve safe actions",
    "settings.effortLow": "Low",
    "settings.effortMedium": "Medium",
    "settings.effortHigh": "High",
    "settings.effortXHigh": "Very high",
    "settings.effortMax": "Max",
    "settings.noteFull": "Runs HA configuration edits and terminal commands without extra prompts. Includes all HA state reads.",
    "settings.noteAcceptEdits": "Automatically approves file edits in this chat folder. Commands and HA MCP tool calls still require approval.",
    "settings.noteAuto": "Even in Auto mode, you will be asked to approve actions flagged by the CLI.",
    "quota.window5h": "5h",
    "quota.window7d": "7d",
    "quota.windowDefault": "Usage",
    "quota.loading": "Loading usage limits…",
    "quota.refreshing": "Refreshing usage limits…",
    "quota.deferredWithTime": "Task running / last checked {time} (auto-refreshes when done)",
    "quota.deferred": "Task running / will auto-refresh when done.",
    "quota.deferredLoading": "Task running / usage limits will load when done.",
    "quota.empty": "No model usage limits to display.",
    "quota.checkingModel": "Task running / checking active model…",
    "quota.selectModel": "Check the selected model in Chat settings.",
    "quota.openChat": "Open a chat to view model usage limits.",
    "quota.unavailableForModel": "Usage limits are unavailable for {model}.",
    "quota.lastChecked": "Last checked {time} / {message}",
    "quota.resetTitle": "Resets {time}",
    "quota.meterAria": "{model} {window} remaining quota",
    "prefs.title": "Settings",
    "prefs.close": "Close",
    "prefs.languageTitle": "Language",
    "prefs.languageLabel": "Display language",
    "prefs.langAuto": "Auto (browser language)",
    "prefs.langKo": "한국어",
    "prefs.langEn": "English",
    "prefs.notificationsTitle": "Notifications",
    "prefs.notificationsDesc": "Send chat task results as Home Assistant persistent notifications. CLI update notifications remain enabled separately.",
    "prefs.taskNotificationsLabel": "Task notifications",
    "prefs.notifyErrors": "Failures & interruptions only",
    "prefs.notifyAll": "All tasks (completed, failed, interrupted)",
    "prefs.notifyOff": "Off",
    "prefs.notificationsSaved": "Saved.",
    "prefs.accountTitle": "Google account",
    "prefs.login": "Sign in with Google",
    "prefs.logout": "Sign out",
    "prefs.logoutConfirm": "Sign out of your Google account?",
    "prefs.accountChecking": "Checking account status…",
    "prefs.accountDeferred": "Task running / will check Google account when done.",
    "prefs.accountFailed": "Failed to check Google account status.",
    "prefs.accountSignedIn": "Signed in to Google.",
    "prefs.accountSignedOut": "Not signed in to Google.",
    "prefs.accountDeferredTime": " (Task running / last checked {time})",
    "prefs.accountDeferredCached": " (Task running / cached)",
    "prefs.authAria": "Google sign-in",
    "prefs.authLink": "Open Google sign-in page",
    "prefs.authCodeLabel": "Authorization code or callback URL",
    "prefs.authSubmit": "Submit code",
    "prefs.authCancel": "Cancel sign-in",
    "prefs.authStarting": "Preparing sign-in…",
    "prefs.authWaiting": "Complete sign-in on Google.",
    "prefs.authVerifying": "Verifying sign-in…",
    "prefs.authCompleted": "Google sign-in complete.",
    "prefs.authFailed": "Google sign-in failed.",
    "prefs.authInvalidLink": "Could not verify the Google sign-in link.",
    "prefs.cliTitle": "CLI updates",
    "prefs.cliDesc": "Checks for updates automatically and applies them after active tasks finish.",
    "prefs.cliCheck": "Check for updates",
    "prefs.cliInstall": "Install update",
    "prefs.cliRollback": "Roll back",
    "prefs.cliCurrent": "Current CLI {version}",
    "prefs.cliLatest": "Latest {version}",
    "prefs.cliChecked": "Checked {time}",
    "prefs.cliStageChecking": "Checking official latest release…",
    "prefs.cliStageDownloading": "Downloading…",
    "prefs.cliStageVerifying": "Verifying file integrity…",
    "prefs.cliStageValidating": "Checking CLI compatibility…",
    "prefs.cliStageWaiting": "Waiting for active tasks to finish…",
    "prefs.instructionsTitle": "Instructions",
    "prefs.instructionsDesc": "Applied to AGENTS.md when starting a new chat.",
    "prefs.instructionsLabel": "AGENTS.md contents",
    "prefs.saveInstructions": "Save",
    "prefs.resetInstructions": "Restore defaults",
    "prefs.instructionsSaved": "Saved.",
    "prefs.instructionsRestored": "Restored to defaults.",
    "error.payloadTooLarge": "Upload is too large. Keep each file under 10 MiB.",
    "error.busy": "Another task is currently running. Please try again shortly.",
    "error.cli_update_busy": "A CLI update is already in progress.",
    "error.chat_limit": "You can store up to 100 chats. Delete older chats and try again.",
    "error.queue_limit": "Too many requests are queued. Please try again shortly.",
    "error.turn_limit": "This chat has reached the maximum number of messages. Start a new chat.",
    "error.attachment_count": "You can attach up to 6 files.",
    "error.attachment_name": "Invalid attachment filename.",
    "error.attachment_content": "Could not read attachment data.",
    "error.attachment_utf8": "Text attachments must use UTF-8 encoding.",
    "error.attachment_type": "Unsupported attachment file type.",
    "error.unsupported_setting": "Unsupported setting.",
    "error.http": "Request failed ({status})",
  },
};

const SERVER_EN_EXACT = {
  "작업 전 HA 설정을 백업하고 있습니다.": "Backing up HA configuration before running…",
  "대화와 작업 환경을 준비하고 있습니다.": "Preparing conversation and workspace…",
  "요청을 확인하고 있습니다.": "Reviewing request…",
  "답변을 작성하고 있습니다.": "Writing response…",
  "작업 결과를 확인하고 있습니다.": "Checking task result…",
  "작업 오류를 확인하고 있습니다.": "Checking task error…",
  "파일을 읽고 있습니다.": "Reading file…",
  "파일을 편집하고 있습니다.": "Editing file…",
  "관련 자료를 찾고 있습니다.": "Searching files…",
  "명령을 처리하고 있습니다.": "Running command…",
  "정보를 조회하고 있습니다.": "Fetching information…",
  "도구를 사용하고 있습니다.": "Using tool…",
  "요청과 작업 결과를 검토하고 있습니다.": "Reviewing request and results…",
  "설정 변경 여부와 검사 결과를 확인하고 있습니다.": "Checking configuration changes and validation…",
  "요청 및 작업 결과 검토": "Review request and results",
  "최신 버전을 사용 중입니다.": "Already up to date.",
  "CLI 최신 버전을 확인하지 못했습니다. 잠시 후 다시 시도하세요.": "Failed to check the latest CLI release. Try again later.",
  "CLI 업데이트를 완료하지 못했습니다. 현재 버전을 확인하고 다시 시도하세요.": "CLI update failed. Check the current version and try again.",
  "CLI 응답 형식이 올바르지 않습니다.": "Invalid CLI response format.",
  "CLI 요청 형식이 올바르지 않습니다.": "Invalid CLI request format.",
  "동시 CLI 요청 한도를 초과했습니다.": "Too many concurrent CLI requests.",
  "Google 계정 로그인이 필요합니다.": "Google sign-in is required.",
  "CLI 응답을 확인할 수 없습니다.": "Could not read CLI response.",
  "CLI 통신을 처리할 수 없습니다.": "Could not process CLI communication.",
  "Antigravity 연결이 종료되었습니다.": "Connection to Antigravity closed.",
  "CLI에서 사용 한도를 확인하지 못했습니다. Google 로그인 상태를 확인하세요.": "Failed to check usage limits. Check your Google sign-in status.",
  "CLI에서 사용 한도를 확인하지 못했습니다.": "Failed to check usage limits.",
  "CLI 사용 한도를 새로고침하지 못했습니다.": "Failed to refresh usage limits.",
  "CLI 사용 한도 응답이 너무 큽니다.": "CLI usage response was too large.",
  "CLI 설정을 불러오거나 변경하지 못했습니다.": "Failed to load or update CLI settings.",
  "CLI가 설정 변경을 확인하지 않았습니다.": "CLI did not confirm the setting change.",
  "Google 계정 상태를 확인하지 못했습니다.": "Failed to check Google account status.",
  "이 CLI에서는 로그아웃을 지원하지 않습니다.": "Sign-out is not supported by this CLI.",
  "이 CLI에서 저장된 세션을 다시 열 수 없습니다.": "This CLI cannot reopen the saved session.",
  "CLI가 유효한 세션을 반환하지 않았습니다.": "CLI did not return a valid session.",
  "선택한 CLI에서 이미지 첨부를 지원하지 않습니다.": "The selected CLI does not support image attachments.",
  "선택한 CLI에서 텍스트 파일 첨부를 지원하지 않습니다.": "The selected CLI does not support text attachments.",
  "CLI가 응답을 끝까지 생성하지 못했습니다.": "CLI did not finish generating a response.",
  "HA 설정 사전 백업 실패로 작업을 시작하지 않았습니다.": "Task did not start because pre-turn HA backup failed.",
  "CLI 연결 또는 요청 처리에 실패했습니다.": "CLI connection or request failed.",
  "CLI 정리가 지연되었습니다.": "CLI cleanup was delayed.",
  "지원하지 않는 CLI 프로토콜 버전입니다.": "Unsupported CLI protocol version.",
  "앱 종료로 연결이 중단되었습니다. 적용 결과를 확인한 뒤 이어서 요청하세요.": "Connection interrupted by app shutdown. Check any applied changes before continuing.",
  "설정 변경 확인 실패 / 백업 보존": "Failed to verify config changes / backup kept",
  "설정 변경 확인 실패 · 백업 보존": "Failed to verify config changes / backup kept",
  "대화 작업 경로가 심볼릭 링크입니다.": "Conversation directory must not be a symlink.",
  "AGENTS.md는 일반 파일이어야 합니다.": "AGENTS.md must be a regular file.",
  "HA 설정 검사 통과": "HA config check valid",
  "HA 설정 검사 실패": "HA config check invalid",
  "HA 설정 검사 확인 불가": "HA config check unavailable",
};

function getLangPref() {
  try {
    const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (saved === "ko" || saved === "en" || saved === "auto") return saved;
  } catch {
    // Ignore storage access errors.
  }
  return "auto";
}

function resolveLang(pref = getLangPref()) {
  if (pref === "ko" || pref === "en") return pref;
  const candidates = Array.isArray(navigator.languages) && navigator.languages.length
    ? navigator.languages
    : [navigator.language || ""];
  for (const tag of candidates) {
    if (typeof tag === "string" && tag.toLowerCase().startsWith("ko")) return "ko";
  }
  return "en";
}

function getLang() {
  return resolveLang(getLangPref());
}

function getLocale() {
  return getLang() === "ko" ? "ko-KR" : "en-US";
}

function setLangPref(pref) {
  const normalized = pref === "ko" || pref === "en" ? pref : "auto";
  try {
    window.localStorage.setItem(LANG_STORAGE_KEY, normalized);
  } catch {
    // Ignore storage access errors.
  }
  return resolveLang(normalized);
}

function t(key, vars = {}) {
  const lang = getLang();
  const table = UI_STRINGS[lang] || UI_STRINGS.ko;
  const raw = Object.hasOwn(table, key) ? table[key] : (UI_STRINGS.ko[key] || key);
  return raw.replace(/\{([a-zA-Z0-9_]+)\}/g, (match, name) => (
    Object.hasOwn(vars, name) ? String(vars[name]) : match
  ));
}

function applyStaticI18n() {
  document.documentElement.lang = getLang();
  for (const el of document.querySelectorAll("[data-i18n]")) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of document.querySelectorAll("[data-i18n-placeholder]")) {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  }
  for (const el of document.querySelectorAll("[data-i18n-aria]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nAria));
  }
  for (const el of document.querySelectorAll("[data-i18n-title]")) {
    el.title = t(el.dataset.i18nTitle);
  }
}

function localizeServerSegment(segment) {
  if (!segment) return "";
  if (Object.hasOwn(SERVER_EN_EXACT, segment)) return SERVER_EN_EXACT[segment];
  let match = /^CLI ([0-9.]+) 적용을 완료했습니다\.$/.exec(segment);
  if (match) return `CLI ${match[1]} installed.`;
  match = /^새 CLI 버전\(([0-9.]+)\)을 사용할 수 있습니다\.$/.exec(segment);
  if (match) return `CLI ${match[1]} is available.`;
  match = /^CLI 요청이 실패했습니다 \(코드 ([^)]+)\)\.$/.exec(segment);
  if (match) return `CLI request failed (code ${match[1]}).`;
  match = /^변경 (\d+)개$/.exec(segment);
  if (match) return `${match[1]} file(s) changed`;
  match = /^백업 (.+)$/.exec(segment);
  if (match) return `Backup ${match[1]}`;
  match = /^진행 중 [·\/] (.+)$/.exec(segment);
  if (match) return `In progress / ${match[1]}`;
  return segment;
}

function localizeServerMessage(text) {
  if (!text) return "";
  if (getLang() === "ko") return text.replace(/ · /g, " / ");
  if (Object.hasOwn(SERVER_EN_EXACT, text)) return SERVER_EN_EXACT[text];
  if (/ [·\/] /.test(text)) {
    return text.split(/ [·\/] /).map(localizeServerSegment).join(" / ");
  }
  return localizeServerSegment(text);
}
