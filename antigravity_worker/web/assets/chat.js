"use strict";

const byId = (id) => document.getElementById(id);
const messages = byId("messages");
const promptInput = byId("prompt");
const turnStatusKeys = [
  "queued", "running", "cancelling", "completed", "cancelled", "failed", "interrupted",
];
let activeChat;
let syncTimer, pendingSync, stateCursor = "", loadId = 0;
let listRequest = 0;

function statusLabel(status) {
  return turnStatusKeys.includes(status) ? t("status." + status) : "";
}

// A new chat, submitted action or foreground transition supersedes any old read.
function syncNow() {
  clearTimeout(syncTimer);
  pendingSync?.abort();
  return activeChat ? readState(activeChat) : Promise.resolve();
}

async function readState(chat) {
  const request = pendingSync = new AbortController();
  const timeout = setTimeout(() => request.abort(), 12000);
  let delay = 2000;
  try {
    const response = await fetch("api/chats/" + chat + "/state?cursor=" + encodeURIComponent(stateCursor), {
      cache: "no-store", signal: request.signal,
    });
    if (!response.ok) throw new Error("sync");
    const data = response.status === 204 ? null : await response.json();
    if (pendingSync !== request || activeChat !== chat) return;
    if (data) {
      render(data.state);
      stateCursor = data.cursor;
    }
    byId("sync-status").hidden = true;
    delay = document.hidden ? 12000 : chatBusy ? 700 : 4500;
  } catch {
    if (pendingSync !== request || activeChat !== chat) return;
    byId("sync-status").hidden = false;
    byId("sync-status").textContent = t("chat.syncRetry");
  } finally {
    clearTimeout(timeout);
    if (pendingSync === request && activeChat === chat) {
      pendingSync = null;
      syncTimer = setTimeout(syncNow, delay);
    }
  }
}

function resumeChat() {
  if (document.hidden) return;
  syncNow();
  refreshChatList().catch(() => {});
  refreshVersion().catch(() => {});
}
document.addEventListener("visibilitychange", resumeChat);
window.addEventListener("online", resumeChat);
window.addEventListener("pageshow", resumeChat);

let loginToken;
let loginPoll;
let settingsPending = false;
let settingsDeferred = false;
let settingsLoaded = false;
let accountDeferred = false;
let chatBusy = false;
let workerBusy = false;
let activeModelName = "";
let usageRefreshQueued = false;
let lastUsage;
let selectedFiles = [];
let shownChats = 12;
let chatList = [];
let lastListStatus;
let sending = false;
let startingStarter = false;
let cliPoll;
let appVersion = "";
let lastState;
let lastCliState;
let lastAccountState;
let lastSettingsState;
let lastVersionState;
let lastAuthStatus = "";
let lastInstructionsAction = "";
let lastBackupExcludesAction = "";
let lastNotificationMode = "errors";
let lastNotificationsAction = "";
const openActivity = new Set();
const openDiffs = new Set();
const restoreResults = new Map();
const excludingPaths = new Set();
const excludeFeedback = new Map();
let restoringTurn = null;
const settingKeys = ["model", "thought_level", "mode"];
const orchestratorKeys = [
  "orchestrator_planner_model",
  "orchestrator_planner_effort",
  "orchestrator_executor_model",
  "orchestrator_executor_effort",
];
const allSettingKeys = [...settingKeys, ...orchestratorKeys];
const mobileQuery = window.matchMedia("(max-width: 760px)");

function setDrawer(open) {
  const isOpen = Boolean(open) && mobileQuery.matches;
  byId("sidebar").classList.toggle("open", isOpen);
  byId("drawer-backdrop").hidden = !isOpen;
  byId("menu-open").setAttribute("aria-expanded", String(isOpen));
  if (isOpen && byId("usage").open && !lastUsage) void loadUsage();
}

function syncPromptRows() {
  promptInput.rows = Math.min(6, Math.max(1, promptInput.value.split("\n").length));
}

async function copyWithFeedback(button, text) {
  await navigator.clipboard.writeText(text);
  const original = button.dataset.label || button.textContent;
  button.dataset.label = original;
  button.textContent = t("chat.copied");
  clearTimeout(Number(button.dataset.timer || 0));
  button.dataset.timer = String(setTimeout(() => {
    button.textContent = button.dataset.label || original;
  }, 1400));
}

byId("menu-open").onclick = () => setDrawer(true);
byId("menu-close").onclick = () => setDrawer(false);
byId("drawer-backdrop").onclick = () => setDrawer(false);
mobileQuery.addEventListener("change", (event) => {
  if (!event.matches) setDrawer(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    setDrawer(false);
    byId("chat-menu").open = false;
    byId("settings").open = false;
  }
});
document.addEventListener("click", (event) => {
  const chatMenu = byId("chat-menu");
  if (chatMenu.open && !chatMenu.contains(event.target)) chatMenu.open = false;
  const settings = byId("settings");
  if (settings.open && !settings.contains(event.target)) settings.open = false;
});

async function api(path, payload) {
  const options = payload === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Agy-UI": "1" },
    body: JSON.stringify(payload),
  };
  const response = await fetch("api/" + path, options);
  if (!response.ok) {
    if (response.status === 413) throw new Error(t("error.payloadTooLarge"));
    const body = await response.json().catch(() => null);
    const codeKey = body?.code ? "error." + body.code : "";
    if (codeKey && t(codeKey) !== codeKey) throw new Error(t(codeKey));
    const detail = body?.error ? localizeServerMessage(body.error) : "";
    const busy = response.status === 409 ? t("error.busy") : "";
    throw new Error(detail || busy || t("error.http", { status: response.status }));
  }
  return response.json();
}

function report(fn) {
  return async (event) => {
    event.preventDefault();
    byId("error").hidden = true;
    try {
      await fn();
    } catch (error) {
      byId("error").textContent = error.message;
      byId("error").hidden = false;
    }
  };
}

function action(chat, name, payload = {}) {
  return api(`chats/${chat}/${name}`, payload).finally(() => {
    if (chat === activeChat && name !== "delete" && name !== "config") syncNow();
  });
}

function activityFor(turn) {
  const details = document.createElement("details");
  details.className = "turn-activity";
  details.open = openActivity.has(turn.id);
  details.ontoggle = () => {
    if (!details.isConnected) return;
    if (details.open) openActivity.add(turn.id);
    else openActivity.delete(turn.id);
  };
  const summary = document.createElement("summary");
  summary.textContent = t("activity.summary", { count: turn.activity.length });
  const rows = document.createElement("ol");
  const states = {
    pending: ["○", t("activity.statePending")],
    in_progress: ["↻", t("activity.stateInProgress")],
    completed: ["✓", t("activity.stateCompleted")],
    failed: ["!", t("activity.stateFailed")],
    cancelled: ["×", t("activity.stateCancelled")],
    interrupted: ["–", t("activity.stateInterrupted")],
  };
  const approvals = {
    requested: t("activity.approvalRequested"),
    approved: t("activity.approvalApproved"),
    approved_full: t("activity.approvalApprovedFull"),
    approved_list: t("activity.approvalApprovedList"),
    approved_chat: t("activity.approvalApprovedChat"),
    rejected: t("activity.approvalRejected"),
    cancelled: t("activity.approvalCancelled"),
  };
  for (const event of turn.activity) {
    const row = document.createElement("li");
    const fallback = event.kind === "plan" ? t("activity.fallbackPlan")
      : event.kind === "progress" ? t("activity.fallbackProgress")
      : t("activity.fallbackTool");
    const ended = ["completed", "failed", "cancelled", "interrupted"].includes(turn.status);
    const state = turn.status === "interrupted" && ["pending", "in_progress"].includes(event.status)
      ? "interrupted" : event.status;
    const [icon, label] = states[state] || ["•", ""];
    const symbol = document.createElement("span");
    symbol.className = "activity-icon";
    symbol.setAttribute("aria-hidden", "true");
    symbol.textContent = icon;
    const title = document.createElement("span");
    title.textContent = event.title ? localizeServerMessage(event.title) : fallback;
    const meta = document.createElement("span");
    meta.className = "activity-state";
    meta.textContent = label;
    row.append(symbol, title, meta);
    if (Object.hasOwn(approvals, event.approval)) {
      const approval = event.approval === "requested" && ended ? "cancelled" : event.approval;
      const badge = document.createElement("span");
      badge.className = `activity-approval ${approval}`;
      badge.textContent = approvals[approval];
      row.append(badge);
    }
    rows.append(row);
  }
  details.append(summary, rows);
  return details;
}

function checkLabel(verdict) {
  const keys = {
    valid: "diff.checkValid",
    invalid: "diff.checkInvalid",
    unavailable: "diff.checkUnavailable",
    skipped: "diff.checkSkipped",
  };
  return Object.hasOwn(keys, verdict) ? t(keys[verdict]) : t("diff.checkUnavailable");
}

function diffFor(turn, isBusy = chatBusy || workerBusy) {
  const changes = turn.changes;
  const files = Array.isArray(changes?.files) ? changes.files : [];
  const totalAdded = files.reduce((sum, f) => sum + (f.added || 0), 0);
  const totalRemoved = files.reduce((sum, f) => sum + (f.removed || 0), 0);
  const details = document.createElement("details");
  details.className = "turn-diff";
  details.open = openDiffs.has(turn.id);
  details.ontoggle = () => {
    if (!details.isConnected) return;
    if (details.open) openDiffs.add(turn.id);
    else openDiffs.delete(turn.id);
  };
  const summary = document.createElement("summary");
  summary.textContent = t("diff.summary", {
    count: changes.total || files.length,
    added: totalAdded,
    removed: totalRemoved,
  });
  const body = document.createElement("div");
  body.className = "diff-body";

  const toolbar = document.createElement("div");
  toolbar.className = "diff-toolbar";
  const meta = document.createElement("span");
  meta.className = "diff-meta";
  const metaParts = [];
  if (changes.backup) metaParts.push(changes.backup);
  if (changes.restored_at) {
    metaParts.push(t("diff.restoredAt", { time: new Date(changes.restored_at).toLocaleString(getLocale()) }));
  }
  if (!changes.backup_available) metaParts.push(t("diff.backupExpired"));
  meta.textContent = metaParts.join(" / ");
  toolbar.append(meta);

  if (changes.backup_available) {
    const restoreBtn = document.createElement("button");
    restoreBtn.type = "button";
    restoreBtn.className = "diff-restore-btn";
    restoreBtn.textContent = restoringTurn === turn.id ? t("diff.restoring") : t("diff.restore");
    restoreBtn.disabled = isBusy || restoringTurn !== null;
    restoreBtn.onclick = async () => {
      if (!window.confirm(t("diff.restoreConfirm", { backup: changes.backup }))) return;
      const chat = activeChat;
      restoringTurn = turn.id;
      restoreResults.delete(turn.id);
      if (lastState) render(lastState);
      try {
        const result = await action(chat, "restore", { turn_id: turn.id });
        restoreResults.set(turn.id, { ok: true, result });
      } catch (error) {
        restoreResults.set(turn.id, { ok: false, message: error.message });
      } finally {
        restoringTurn = null;
        if (lastState) render(lastState);
      }
    };
    toolbar.append(restoreBtn);
  }
  body.append(toolbar);

  const feedback = restoreResults.get(turn.id);
  if (feedback) {
    const statusBar = document.createElement("div");
    statusBar.className = feedback.ok ? "diff-restore-status" : "diff-restore-status error";
    statusBar.textContent = feedback.ok
      ? t("diff.restoreDone", {
          restored: feedback.result.restored,
          removed: feedback.result.removed,
          check: checkLabel(feedback.result.check),
        })
      : feedback.message;
    body.append(statusBar);
  }

  const exFeedback = excludeFeedback.get(turn.id);
  if (exFeedback) {
    const statusBar = document.createElement("div");
    statusBar.className = exFeedback.ok ? "diff-restore-status" : "diff-restore-status error";
    statusBar.textContent = exFeedback.ok
      ? t(exFeedback.already ? "diff.excludeAlready" : "diff.excludeDone", { path: exFeedback.path })
      : exFeedback.message;
    body.append(statusBar);
  }

  const statusLabels = {
    added: t("diff.statusAdded"),
    modified: t("diff.statusModified"),
    deleted: t("diff.statusDeleted"),
  };
  for (const file of files) {
    const card = document.createElement("div");
    card.className = "diff-file";
    const head = document.createElement("div");
    head.className = "diff-file-head";
    const badge = document.createElement("span");
    const fileStatus = Object.hasOwn(statusLabels, file.status) ? file.status : "modified";
    badge.className = `diff-badge ${fileStatus}`;
    badge.textContent = statusLabels[fileStatus];
    const pathEl = document.createElement("span");
    pathEl.className = "diff-path";
    pathEl.textContent = file.path;
    const stats = document.createElement("span");
    stats.className = "diff-stats";
    const addSpan = document.createElement("span");
    addSpan.className = "add";
    addSpan.textContent = `+${file.added || 0}`;
    const delSpan = document.createElement("span");
    delSpan.className = "del";
    delSpan.textContent = `-${file.removed || 0}`;
    stats.append(addSpan, delSpan);
    const excludeBtn = document.createElement("button");
    excludeBtn.type = "button";
    const isExcluded = Boolean(file.excluded);
    const isExcluding = excludingPaths.has(file.path);
    excludeBtn.className = isExcluded ? "diff-exclude-btn excluded" : "diff-exclude-btn";
    excludeBtn.textContent = isExcluded ? t("diff.excluded") : isExcluding ? t("diff.excluding") : t("diff.exclude");
    excludeBtn.title = isExcluded ? t("diff.excludedTitle") : t("diff.excludeTitle", { path: file.path });
    excludeBtn.disabled = isExcluded || isExcluding;
    excludeBtn.onclick = async () => {
      if (isExcluded || excludingPaths.has(file.path)) return;
      if (!window.confirm(t("diff.excludeConfirm", { path: file.path }))) return;
      excludingPaths.add(file.path);
      excludeFeedback.delete(turn.id);
      if (lastState) render(lastState);
      try {
        const result = await api("backup-excludes", { add: file.path });
        if (lastState && Array.isArray(lastState.turns)) {
          for (const turnItem of lastState.turns) {
            if (Array.isArray(turnItem?.changes?.files)) {
              for (const f of turnItem.changes.files) {
                if (f.path === file.path) f.excluded = true;
              }
            }
          }
        }
        if (byId("preferences").open && typeof result.text === "string") {
          byId("backup-excludes").value = result.text;
        }
        excludeFeedback.set(turn.id, { ok: true, path: file.path, already: Boolean(result.already_excluded) });
        await syncNow();
      } catch (error) {
        excludeFeedback.set(turn.id, { ok: false, message: error.message });
      } finally {
        excludingPaths.delete(file.path);
        if (lastState) render(lastState);
      }
    };
    head.append(badge, pathEl, stats, excludeBtn);
    card.append(head);

    if (file.binary) {
      const note = document.createElement("p");
      note.className = "diff-note";
      note.textContent = t("diff.binary");
      card.append(note);
    } else if (file.diff) {
      const pre = document.createElement("pre");
      pre.className = "diff-code";
      for (const line of file.diff.split("\n")) {
        const span = document.createElement("span");
        const kind = line.startsWith("@@") ? "diff-hunk"
          : line.startsWith("+") ? "diff-add"
          : line.startsWith("-") ? "diff-del"
          : "diff-ctx";
        span.className = `diff-line ${kind}`;
        span.textContent = line || " ";
        pre.append(span);
      }
      card.append(pre);
    }
    if (file.truncated) {
      const note = document.createElement("p");
      note.className = "diff-note";
      note.textContent = t("diff.truncated");
      card.append(note);
    }
    body.append(card);
  }
  if (changes.total > files.length) {
    const note = document.createElement("p");
    note.className = "diff-note";
    note.textContent = t("diff.filesTruncated", { shown: files.length, total: changes.total });
    body.append(note);
  }
  details.append(summary, body);
  return details;
}

const VERIFICATION_HOSTS = new Set(["accounts.google.com", "myaccount.google.com", "g.co"]);
const AGE_VERIFICATION_URL = "https://myaccount.google.com/age-verification";

function safeVerificationUrl(raw) {
  if (typeof raw !== "string") return "";
  const cleaned = raw.trim();
  if (!cleaned || cleaned.length > 2048) return "";
  try {
    const url = new URL(cleaned);
    if (
      url.protocol !== "https:"
      || url.username
      || url.password
      || url.port
      || !VERIFICATION_HOSTS.has(url.hostname.toLowerCase())
    ) {
      return "";
    }
    return url.href;
  } catch {
    return "";
  }
}

function buildVerificationCard(rawUrl, { showAccountButton = false } = {}) {
  const safeUrl = safeVerificationUrl(rawUrl);
  const card = document.createElement("div");
  card.className = "turn-verification";
  card.setAttribute("role", "alert");

  const heading = document.createElement("strong");
  heading.className = "verify-title";
  heading.textContent = t("verification.title");

  const desc = document.createElement("p");
  desc.className = "verify-desc";
  desc.textContent = t("verification.desc");

  const actions = document.createElement("div");
  actions.className = "button-row verify-actions";
  if (safeUrl) {
    const verifyLink = document.createElement("a");
    verifyLink.className = "verify-link-btn primary";
    verifyLink.href = safeUrl;
    verifyLink.target = "_blank";
    verifyLink.rel = "noopener noreferrer";
    verifyLink.textContent = t("verification.openLink");
    actions.append(verifyLink);
  }
  const ageLink = document.createElement("a");
  ageLink.className = "verify-link-btn";
  ageLink.href = AGE_VERIFICATION_URL;
  ageLink.target = "_blank";
  ageLink.rel = "noopener noreferrer";
  ageLink.textContent = t("verification.openAgeCheck");
  actions.append(ageLink);
  if (showAccountButton) {
    const accountBtn = document.createElement("button");
    accountBtn.type = "button";
    accountBtn.className = "verify-link-btn";
    accountBtn.textContent = t("verification.openAccount");
    accountBtn.onclick = () => { void byId("open-preferences").click(); };
    actions.append(accountBtn);
  }

  const steps = document.createElement("ol");
  steps.className = "verify-steps";
  const prefix = safeUrl ? "verification.stepWithUrl" : "verification.stepNoUrl";
  for (const idx of [1, 2, 3]) {
    const li = document.createElement("li");
    li.textContent = t(prefix + idx);
    steps.append(li);
  }

  card.append(heading, desc, actions, steps);
  return card;
}

function verificationFor(turn) {
  return buildVerificationCard(turn?.verification?.url || "", { showAccountButton: true });
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getStarterPrompts() {
  return [
    { title: t("chat.starter1Title"), prompt: t("chat.starter1Prompt") },
    { title: t("chat.starter2Title"), prompt: t("chat.starter2Prompt") },
    { title: t("chat.starter3Title"), prompt: t("chat.starter3Prompt") },
    { title: t("chat.starter4Title"), prompt: t("chat.starter4Prompt") },
  ];
}

async function applyStarterPrompt(text) {
  if (startingStarter || sending) return;
  if (!activeChat) {
    startingStarter = true;
    for (const btn of messages.querySelectorAll(".starter-card")) btn.disabled = true;
    try {
      await startNewChat();
    } finally {
      startingStarter = false;
      for (const btn of messages.querySelectorAll(".starter-card")) btn.disabled = false;
    }
    if (!activeChat) return;
  }
  promptInput.value = text;
  syncPromptRows();
  promptInput.focus();
  const end = promptInput.value.length;
  promptInput.setSelectionRange(end, end);
}

function renderEmptyChat() {
  const hasChat = Boolean(activeChat);
  const showSettingsBtn = !chatList.length || lastAccountState?.signed_in === false;
  const emptyKey = `${getLang()}:${hasChat ? 1 : 0}:${showSettingsBtn ? 1 : 0}`;
  const existing = messages.firstElementChild;
  if (existing?.classList.contains("empty-state") && existing.dataset.emptyKey === emptyKey) return;

  const empty = document.createElement("section");
  empty.className = "empty-state";
  empty.dataset.emptyKey = emptyKey;

  const title = document.createElement("h3");
  title.className = "empty-title";
  title.textContent = t("chat.empty");

  const hint = document.createElement("p");
  hint.className = "empty-hint";
  hint.textContent = hasChat ? t("chat.emptyHint") : t("chat.emptyHintNoChat");

  const grid = document.createElement("div");
  grid.className = "starter-grid";
  grid.setAttribute("role", "group");
  grid.setAttribute("aria-label", t("chat.startersAria"));

  for (const { title: starterTitle, prompt } of getStarterPrompts()) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "starter-card";
    button.disabled = startingStarter;

    const label = document.createElement("span");
    label.className = "starter-title";
    label.textContent = starterTitle;

    const preview = document.createElement("span");
    preview.className = "starter-prompt";
    preview.textContent = prompt;

    button.append(label, preview);
    button.onclick = report(() => applyStarterPrompt(prompt));
    grid.append(button);
  }

  empty.append(title, hint, grid);
  if (showSettingsBtn) {
    const actions = document.createElement("div");
    actions.className = "empty-actions";
    const settingsBtn = document.createElement("button");
    settingsBtn.type = "button";
    settingsBtn.className = "empty-settings-btn";
    settingsBtn.textContent = t("chat.openSettings");
    settingsBtn.onclick = () => { void byId("open-preferences").click(); };
    actions.append(settingsBtn);
    empty.append(actions);
  }

  messages.replaceChildren(empty);
}

function render(state) {
  lastState = state;
  const locale = getLocale();
  if (state.title && activeChat) {
    byId("title").textContent = state.title;
    const row = chatList.find((chat) => chat.id === activeChat);
    if (row && row.title !== state.title) {
      row.title = state.title;
      renderChatList();
    }
  }
  if (state.model_name && state.model_name !== activeModelName) {
    activeModelName = state.model_name;
    if (!byId("model").selectedOptions.length) {
      byId("settings-summary").textContent = t("settings.titleWithModel", { model: activeModelName });
    }
    if (lastUsage?.groups?.length && byId("usage").open) renderUsage(lastUsage);
  }
  const busy = ["queued", "running", "cancelling"].includes(state.turns.at(-1)?.status);
  const nextWorkerBusy = typeof state.worker_busy === "boolean" ? (state.worker_busy || busy) : workerBusy;
  const nearBottom = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 50;
  if (!state.turns.length && !state.loading) {
    renderEmptyChat();
  } else {
    messages.replaceChildren(...state.turns.map((turn) => {
      const item = document.createElement("article");
      const question = document.createElement("p");
      question.className = "user";
      question.textContent = turn.prompt;
      if (turn.attachments?.length) {
        const names = document.createElement("small");
        names.textContent = t("chat.attachmentPrefix", { names: turn.attachments.join(", ") });
        if (turn.prompt) question.append(document.createElement("br"));
        question.append(names);
      }
      const status = document.createElement("small");
      status.textContent = [
        statusLabel(turn.status),
        turn.created_at && new Date(turn.created_at).toLocaleString(locale),
        turn.detail && localizeServerMessage(turn.detail),
      ].filter(Boolean).join(" / ");
      const reply = renderMarkdown(turn.reply, "reply");
      for (const code of reply.querySelectorAll("pre code")) {
        const copy = document.createElement("button");
        copy.type = "button";
        copy.className = "code-copy-btn";
        copy.textContent = t("chat.copyCode");
        copy.onclick = report(() => copyWithFeedback(copy, code.textContent));
        (code.closest(".md-code") || code.closest("pre")).after(copy);
      }
      item.append(question);
      if (turn.activity?.length) item.append(activityFor(turn));
      if (turn.reply) {
        const copy = document.createElement("button");
        copy.type = "button";
        copy.className = "copy-btn";
        copy.textContent = t("chat.copyReply");
        copy.onclick = report(() => copyWithFeedback(copy, turn.reply));
        item.append(reply, copy);
      }
      if (turn.media?.length) {
        const gallery = document.createElement("div");
        gallery.className = "turn-media";
        for (const media of turn.media) {
          if (!media || typeof media.url !== "string" || !MARKDOWN_MEDIA_RE.test(media.url)) continue;
          const figure = document.createElement("figure");
          figure.className = "reply-media-card";
          const link = document.createElement("a");
          link.className = "reply-image-link";
          link.href = media.url;
          link.target = "_blank";
          link.rel = "noreferrer noopener";
          link.setAttribute("aria-label", t("chat.openImage"));
          link.title = t("chat.openImage");
          const img = document.createElement("img");
          img.className = "reply-image";
          img.src = media.url;
          img.alt = media.alt || media.name || t("chat.generatedImage");
          img.loading = "lazy";
          link.append(img);
          figure.append(link);
          if (media.name) {
            const caption = document.createElement("figcaption");
            caption.textContent = media.name;
            figure.append(caption);
          }
          gallery.append(figure);
        }
        if (gallery.childElementCount) item.append(gallery);
      }
      if (turn.downloads?.length) {
        const list = document.createElement("div");
        list.className = "turn-downloads";
        for (const file of turn.downloads) {
          if (!file || typeof file.url !== "string" || !MARKDOWN_FILE_RE.test(file.url)) continue;
          const link = document.createElement("a");
          link.className = "download-chip";
          link.href = file.url;
          link.download = "";
          link.rel = "noreferrer noopener";
          const name = file.name || file.url.split("/").pop() || "";
          link.setAttribute("aria-label", t("chat.downloadFile", { name }));
          const sizeText = formatBytes(file.size);
          link.textContent = "⬇ " + name + (sizeText ? ` (${sizeText})` : "");
          list.append(link);
        }
        if (list.childElementCount) item.append(list);
      }
      if (turn.changes?.files?.length) item.append(diffFor(turn, busy || nextWorkerBusy));
      if (turn.verification) item.append(verificationFor(turn));
      item.append(status);
      return item;
    }));
  }
  if (state.turns.length && nearBottom) messages.scrollTop = messages.scrollHeight;
  const finished = chatBusy && !busy && state.turns.length > 0;
  const latest = state.turns.at(-1);
  byId("chat-meta").textContent = latest ? [
    statusLabel(latest.status),
    latest.created_at && new Date(latest.created_at).toLocaleString(locale),
  ].filter(Boolean).join(" / ") : "";
  if (latest && latest.status !== lastListStatus) {
    lastListStatus = latest.status;
    refreshChatList().catch(() => {});
  }
  if (state.full_access) byId("chat-meta").textContent += " / " + t("header.fullAccess");
  chatBusy = busy;
  let workerFinished = false;
  if (typeof state.worker_busy === "boolean") {
    workerFinished = workerBusy && !nextWorkerBusy;
    workerBusy = nextWorkerBusy;
  }
  if (finished || workerFinished) {
    if (byId("usage").open) loadUsage(true);
    if (byId("settings").open && settingsDeferred && !settingsPending) void loadSettings();
    if (byId("preferences").open && !loginToken && accountDeferred) {
      api("auth/account", {}).then(showAccount)
        .catch((error) => { byId("account-status").textContent = error.message; });
    }
  }
  if (state.config_options && Object.keys(state.config_options).length && !settingsPending) {
    const isBusy = busy || nextWorkerBusy;
    if (
      (state.config_cached && (!lastSettingsState || !settingsLoaded || settingsDeferred !== isBusy))
      || (!state.config_cached && isBusy && !lastSettingsState)
    ) {
      renderSettings(state.config_options, isBusy, "");
      if (state.config_cached && !isBusy) settingsLoaded = true;
    }
  }
  setSettingsDisabled();
  byId("cancel").hidden = !busy;
  const progress = byId("work-progress");
  progress.hidden = !busy || !!state.permission;
  const message = latest?.status === "queued" ? t("chat.waitingPrevious")
    : latest?.status === "cancelling" ? t("chat.cancelling")
    : state.progress ? localizeServerMessage(state.progress) : t("chat.preparing");
  const tools = (latest?.activity || []).filter((item) => item.kind === "tool" && item.status === "completed").length;
  const line = message + (tools ? " / " + t("chat.toolsDone", { count: tools }) : "");
  if (progress.textContent !== line) progress.textContent = line;
  const pane = byId("permission");
  pane.hidden = !state.permission;
  // Keep keyboard focus and command scroll position during streaming updates.
  if (state.permission && pane.dataset.token === state.permission.token) return;
  pane.replaceChildren();
  pane.dataset.token = state.permission?.token || "";
  if (state.permission) {
    const chat = activeChat;
    const label = document.createElement("span");
    label.tabIndex = 0;
    label.textContent = t("permission.title", { title: state.permission.title });
    pane.append(label);
    for (const option of state.permission.options) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = option.kind === "allow_once" ? t("permission.allowOnce") : t("permission.deny");
      button.onclick = report(() => action(chat, "permission", {
        token: state.permission.token, option: option.id,
      }));
      pane.append(button);
    }
  }
}

async function load(selected) {
  const id = ++loadId;
  const list = await api("chats?summary=1");
  if (id !== loadId) return;
  ++listRequest;
  chatList = list;
  const current = chatList.find((chat) => chat.id === selected) || chatList[0];
  if (activeChat !== current?.id) {
    selectedFiles = [];
    promptInput.value = "";
    syncPromptRows();
    activeModelName = "";
    renderAttachments();
  }
  activeChat = current?.id;
  lastListStatus = undefined;
  lastSettingsState = undefined;
  byId("chat-menu").open = false;
  byId("chat-menu").hidden = !current;
  byId("settings").open = false;
  settingsDeferred = false;
  settingsLoaded = false;
  byId("settings").hidden = !current;
  byId("settings-fields").hidden = true;
  byId("orchestrator-fields").hidden = true;
  byId("approval-note").hidden = true;
  byId("settings-summary").textContent = t("settings.title");
  byId("settings-status").textContent = "";
  for (const key of allSettingKeys) byId(key).replaceChildren();
  if (!current && lastUsage?.groups?.length) renderUsage(lastUsage);
  renderChatList();
  clearTimeout(syncTimer);
  pendingSync?.abort();
  pendingSync = null;
  stateCursor = "";
  byId("sync-status").hidden = true;
  render({ turns: [], loading: Boolean(current?.status) });
  byId("title").textContent = current?.title || t("app.title");
  for (const id of ["composer", "rename", "delete"]) byId(id).hidden = !current;
  const initialSync = syncNow();
  if (byId("usage").open) {
    if (current) {
      const syncedChat = activeChat;
      void initialSync.then(() => {
        if (activeChat === syncedChat && byId("usage").open) void loadUsage();
      });
    } else {
      void loadUsage();
    }
  }
}

function renderChatList() {
  const locale = getLocale();
  const visible = chatList.slice(0, shownChats);
  const selected = chatList.find((chat) => chat.id === activeChat);
  if (selected && !visible.includes(selected)) visible.unshift(selected);
  byId("older").hidden = chatList.length <= shownChats;
  byId("chats").replaceChildren(...visible.map((chat) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chat-row";
    button.setAttribute("aria-current", String(chat.id === activeChat));
    for (const [className, content] of [
      ["chat-label", chat.title],
      ["chat-preview", chat.preview ? markdownPlain(chat.preview) : ""],
      ["chat-detail", [statusLabel(chat.status), chat.created_at && new Date(chat.created_at).toLocaleDateString(locale)]
        .filter(Boolean).join(" / ")],
    ]) {
      if (!content) continue;
      const line = document.createElement("span");
      line.className = className;
      line.textContent = content;
      button.append(line);
    }
    button.onclick = report(() => {
      setDrawer(false);
      return load(chat.id);
    });
    return button;
  }));
}

async function refreshChatList() {
  const id = ++listRequest;
  const list = await api("chats?summary=1");
  if (id !== listRequest) return;
  chatList = list;
  renderChatList();
}

byId("refresh-chats").onclick = report(async () => { syncNow(); await refreshChatList(); });
byId("older").onclick = () => {
  shownChats += 12;
  renderChatList();
};

function renderAttachments() {
  const area = byId("attachment-list");
  area.hidden = !selectedFiles.length;
  area.replaceChildren(...selectedFiles.map((file) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "attachment-chip";
    chip.textContent = file.name + " ×";
    chip.setAttribute("aria-label", t("composer.removeAttachment", { name: file.name }));
    chip.onclick = () => {
      selectedFiles = selectedFiles.filter((candidate) => candidate !== file);
      renderAttachments();
    };
    return chip;
  }));
}

byId("attach").onclick = () => byId("files").click();
byId("files").onchange = report(async () => {
  const input = byId("files");
  const combined = [...selectedFiles, ...input.files];
  input.value = "";
  if (combined.length > 6 || combined.some((file) => file.size > 10 * 1024 * 1024)) {
    throw new Error(t("composer.attachLimit"));
  }
  selectedFiles = combined;
  renderAttachments();
});

function encodeAttachment(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({ name: file.name, data: reader.result.split(",", 2)[1] });
    reader.onerror = () => reject(new Error(t("composer.attachReadFail")));
    reader.readAsDataURL(file);
  });
}

async function startNewChat() {
  setDrawer(false);
  const chat = await api("chats", { title: t("chat.newTitle") });
  await load(chat.id);
  promptInput.focus();
}

byId("new").onclick = report(startNewChat);
byId("quick-new").onclick = report(startNewChat);
byId("rename").onclick = report(async () => {
  byId("chat-menu").open = false;
  const chat = activeChat;
  const title = window.prompt(t("chat.renamePrompt"), byId("title").textContent);
  if (title?.trim()) {
    await action(chat, "rename", { title });
    await load(chat);
  }
});
byId("delete").onclick = report(async () => {
  byId("chat-menu").open = false;
  if (window.confirm(t("chat.deleteConfirm"))) {
    await action(activeChat, "delete");
    await load();
  }
});
byId("cancel").onclick = report(() => action(activeChat, "cancel"));

function setSettingsDisabled() {
  for (const id of ["send", "delete", "attach"]) {
    byId(id).disabled = sending || settingsPending || chatBusy;
  }
  for (const id of allSettingKeys) {
    byId(id).disabled = sending || settingsPending || chatBusy || workerBusy || settingsDeferred || byId(id).options?.length === 0;
  }
  for (const btn of document.querySelectorAll(".diff-restore-btn")) {
    btn.disabled = sending || chatBusy || workerBusy || restoringTurn !== null;
  }
}

function renderSettings(options, deferred, warning) {
  lastSettingsState = { options, deferred, warning };
  settingsDeferred = Boolean(deferred);
  const optionLabels = {
    full: t("settings.modeFull"),
    default: t("settings.modeDefault"),
    "accept-edits": t("settings.modeAcceptEdits"),
    auto: t("settings.modeAuto"),
    low: t("settings.effortLow"),
    medium: t("settings.effortMedium"),
    high: t("settings.effortHigh"),
    xhigh: t("settings.effortXHigh"),
    max: t("settings.effortMax"),
  };
  for (const id of settingKeys) {
    const select = byId(id);
    const option = options[id];
    const choices = option?.choices || [];
    select.replaceChildren(...choices.map(({ value, name }) =>
      new Option(id === "model" ? name : optionLabels[value] || name, value)));
    select.parentElement.hidden = !choices.length;
    if (option) select.value = option.current;
  }
  const orch = options.orchestrator;
  const orchContainer = byId("orchestrator-fields");
  if (orch) {
    orchContainer.hidden = false;
    for (const id of orchestratorKeys) {
      const subkey = id.replace(/^orchestrator_/, "");
      const isEffort = subkey.endsWith("_effort");
      const field = orch[subkey];
      const select = byId(id);
      const choices = field?.choices || [];
      const defaultLabel = field?.default
        ? (isEffort ? optionLabels[field.default] || field.default : field.default)
        : "";
      select.replaceChildren(...choices.map(({ value, name }) => {
        if (value === "") {
          const text = defaultLabel
            ? t("settings.orchestratorDefaultWith", { value: defaultLabel })
            : t("settings.orchestratorDefault");
          return new Option(text, "");
        }
        return new Option(isEffort ? optionLabels[value] || name : name, value);
      }));
      select.value = field?.current ?? "";
    }
  } else {
    orchContainer.hidden = true;
    for (const id of orchestratorKeys) byId(id).replaceChildren();
  }
  const model = byId("model").selectedOptions[0]?.text;
  activeModelName = model || activeModelName;
  byId("settings-summary").textContent = model
    ? t("settings.titleWithModel", { model })
    : t("settings.title");
  const hasOptions = Object.keys(options).length > 0;
  byId("settings-fields").hidden = !hasOptions;
  const note = byId("approval-note");
  const mode = options.mode?.current;
  note.hidden = mode !== "full" && mode !== "accept-edits" && mode !== "auto";
  note.textContent = mode === "full" ? t("settings.noteFull")
    : mode === "accept-edits" ? t("settings.noteAcceptEdits")
    : t("settings.noteAuto");
  byId("settings-status").textContent = deferred && hasOptions ? t("settings.deferredWithOptions")
    : deferred ? t("settings.deferredEmpty")
    : warning ? localizeServerMessage(warning)
    : hasOptions ? ""
    : t("settings.noOptions");
}

async function loadSettings(key, value) {
  const chat = activeChat;
  if (!chat || settingsPending) return;
  settingsPending = true;
  setSettingsDisabled();
  byId("settings-status").textContent = key ? t("settings.applying") : t("settings.loading");
  try {
    const { options, deferred, warning } = await action(chat, "config", key ? { key, value } : {});
    if (activeChat !== chat) return;
    renderSettings(options, deferred, warning);
    settingsLoaded = !deferred && Object.keys(options || {}).length > 0;
    if (lastUsage?.groups?.length) renderUsage(lastUsage);
  } catch (error) {
    if (activeChat === chat) {
      if (!lastSettingsState?.options || !Object.keys(lastSettingsState.options).length) {
        byId("settings-fields").hidden = true;
      }
      byId("settings-status").textContent = error.message;
    }
  } finally {
    settingsPending = false;
    setSettingsDisabled();
  }
}

byId("settings").ontoggle = () => {
  if (byId("settings").open && (!settingsLoaded || settingsDeferred)) loadSettings();
};
for (const id of allSettingKeys) {
  byId(id).onchange = () => loadSettings(id, byId(id).value);
}

function currentModelName() {
  return byId("model").selectedOptions[0]?.text || activeModelName || "";
}

function formatClock(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString(getLocale(), { hour: "2-digit", minute: "2-digit" });
}

function deferredStatusText(checked) {
  const time = formatClock(checked);
  return time ? t("quota.deferredWithTime", { time }) : t("quota.deferred");
}

function renderUsage(usage, meta = usage) {
  const limits = byId("usage-limits");
  const status = byId("usage-status");
  const modelName = currentModelName();
  if (!usage?.groups?.length) {
    if (!lastUsage?.groups?.length) limits.replaceChildren();
    status.textContent = meta?.deferred
      ? t("quota.deferredLoading")
      : (meta?.warning ? localizeServerMessage(meta.warning) : t("quota.empty"));
    return;
  }
  if (!modelName) {
    if (activeChat && limits.childElementCount > 0) {
      status.textContent = meta?.deferred ? deferredStatusText(usage.checked) : "";
      return;
    }
    limits.replaceChildren();
    status.textContent = activeChat
      ? (meta?.deferred ? t("quota.checkingModel") : t("quota.selectModel"))
      : t("quota.openChat");
    return;
  }
  limits.replaceChildren();
  const group = quotaGroup(usage.groups, modelName);
  if (!group) {
    status.textContent = t("quota.unavailableForModel", { model: modelName });
    return;
  }
  const locale = getLocale();
  const percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 });
  const heading = document.createElement("div");
  heading.className = "quota-model";
  heading.textContent = modelName;
  heading.title = group.name;
  limits.append(heading);
  const sorted = [...group.buckets].sort((a, b) => Number(isFiveHourBucket(b)) - Number(isFiveHourBucket(a)));
  for (const bucket of sorted) {
    const row = document.createElement("div");
    row.className = "quota-row";
    const label = document.createElement("span");
    label.textContent = quotaWindow(bucket);
    const bar = document.createElement("meter");
    bar.min = 0;
    bar.max = 1;
    bar.value = bucket.remaining;
    bar.setAttribute("aria-label", t("quota.meterAria", { model: modelName, window: label.textContent }));
    const number = document.createElement("span");
    number.textContent = percent.format(bucket.remaining);
    if (bucket.reset) row.title = t("quota.resetTitle", { time: new Date(bucket.reset).toLocaleString(locale) });
    row.append(label, bar, number);
    limits.append(row);
  }
  if (meta?.deferred) {
    status.textContent = deferredStatusText(usage.checked);
  } else if (meta?.warning) {
    const time = formatClock(usage.checked);
    const message = localizeServerMessage(meta.warning);
    status.textContent = time ? t("quota.lastChecked", { time, message }) : message;
  } else {
    status.textContent = "";
  }
}

async function loadUsage(refresh = false) {
  const button = byId("usage-refresh");
  if (button.disabled) {
    if (refresh) usageRefreshQueued = true;
    return;
  }
  button.disabled = true;
  usageRefreshQueued = false;
  const status = byId("usage-status");
  status.textContent = lastUsage?.groups?.length ? t("quota.refreshing") : t("quota.loading");
  try {
    if (activeChat && !currentModelName() && !workerBusy && !chatBusy) {
      await loadSettings().catch(() => {});
    }
    const data = (!lastUsage || !lastUsage.groups?.length || refresh || lastUsage.deferred)
      ? await api("usage", { force: refresh })
      : lastUsage;
    if (data.groups?.length) {
      lastUsage = data;
      renderUsage(lastUsage, data);
    } else if (lastUsage?.groups?.length) {
      renderUsage(lastUsage, { ...data, checked: lastUsage.checked });
    } else {
      lastUsage = data;
      renderUsage(data, data);
    }
  } catch (error) {
    const time = formatClock(lastUsage?.checked);
    status.textContent = time ? t("quota.lastChecked", { time, message: error.message }) : error.message;
  } finally {
    button.disabled = false;
    if (usageRefreshQueued) {
      usageRefreshQueued = false;
      void loadUsage(true);
    }
  }
}

byId("usage").ontoggle = () => {
  if (byId("usage").open) loadUsage();
};
byId("usage-refresh").onclick = () => loadUsage(true);

function showAccount(state) {
  lastAccountState = state;
  const { signed_in, tier, checked, deferred, warning, verification_required, verification_url } = state;
  accountDeferred = Boolean(deferred);
  const verifyBox = byId("account-verification");
  if (signed_in === null || signed_in === undefined) {
    byId("account-status").textContent = deferred
      ? t("prefs.accountDeferred")
      : (warning ? localizeServerMessage(warning) : t("prefs.accountFailed"));
    byId("logout").disabled = true;
    verifyBox.hidden = true;
    verifyBox.replaceChildren();
    return;
  }
  const base = !signed_in
    ? t("prefs.accountSignedOut")
    : verification_required
      ? t("prefs.accountVerificationRequired")
      : [t("prefs.accountSignedIn"), tier].filter(Boolean).join(" / ");
  if (deferred) {
    const time = formatClock(checked);
    byId("account-status").textContent = base + (time
      ? t("prefs.accountDeferredTime", { time })
      : t("prefs.accountDeferredCached"));
  } else if (warning) {
    byId("account-status").textContent = `${base} / ${localizeServerMessage(warning)}`;
  } else {
    byId("account-status").textContent = base;
  }
  if (signed_in && verification_required) {
    verifyBox.replaceChildren(buildVerificationCard(verification_url || "", { showAccountButton: false }));
    verifyBox.hidden = false;
  } else {
    verifyBox.hidden = true;
    verifyBox.replaceChildren();
  }
  byId("logout").disabled = !signed_in || Boolean(deferred) || workerBusy;
  if (lastState && !lastState.turns.length && !lastState.loading) renderEmptyChat();
}

byId("open-preferences").onclick = report(async () => {
  setDrawer(false);
  byId("ui-lang").value = getLangPref();
  applyEnterMode();
  byId("preferences").showModal();
  byId("instructions-status").textContent = "";
  lastInstructionsAction = "";
  byId("backup-excludes-status").textContent = "";
  lastBackupExcludesAction = "";
  byId("notifications-status").textContent = "";
  lastNotificationsAction = "";
  const notifySelect = byId("task-notifications");
  notifySelect.disabled = true;
  if (!loginToken) {
    byId("account-status").textContent = t("prefs.accountChecking");
    byId("logout").disabled = true;
  }
  const account = loginToken ? Promise.resolve() : api("auth/account", {}).then(showAccount)
    .catch((error) => { byId("account-status").textContent = error.message; });
  const rules = api("instructions").then(({ text }) => { byId("instructions").value = text; })
    .catch((error) => { byId("instructions-status").textContent = error.message; });
  const backupExcludes = api("backup-excludes").then(({ text }) => { byId("backup-excludes").value = text; })
    .catch((error) => { byId("backup-excludes-status").textContent = error.message; });
  const notifications = api("notifications").then(({ mode }) => {
    lastNotificationMode = mode;
    notifySelect.value = mode;
  }).catch((error) => {
    byId("notifications-status").textContent = error.message;
  }).finally(() => {
    notifySelect.disabled = false;
  });
  await Promise.all([account, rules, backupExcludes, notifications, refreshCLI()]);
});

byId("close-preferences").onclick = () => byId("preferences").close();

function cliStageLabel(stage) {
  const keys = {
    checking: "prefs.cliStageChecking",
    downloading: "prefs.cliStageDownloading",
    verifying: "prefs.cliStageVerifying",
    validating: "prefs.cliStageValidating",
    waiting: "prefs.cliStageWaiting",
  };
  return Object.hasOwn(keys, stage) ? t(keys[stage]) : "";
}

function formatCheckedTime(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(getLocale(), { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function setCliUpdateIndicator(available, latest, current) {
  const hasUpdate = Boolean(available);
  const badge = byId("cli-update-badge");
  badge.hidden = !hasUpdate;
  badge.textContent = hasUpdate && latest ? "CLI " + latest : t("sidebar.updateBadge");
  badge.title = hasUpdate && latest ? t("sidebar.updateBadgeTitle", { version: latest }) : "";
  const menuOpen = byId("menu-open");
  menuOpen.classList.toggle("has-update", hasUpdate);
  menuOpen.setAttribute("aria-label", hasUpdate ? t("header.openMenuUpdate") : t("header.openMenu"));
  if (appVersion && current) {
    byId("version").textContent = t("sidebar.version", { app: appVersion, cli: current });
  }
}

async function refreshVersion() {
  const version = await api("version");
  lastVersionState = version;
  appVersion = version.app;
  setCliUpdateIndicator(version.cli_update_available, version.cli_latest, version.cli);
}

function renderCLI(state) {
  lastCliState = state;
  const checked = formatCheckedTime(state.checked);
  const parts = [t("prefs.cliCurrent", { version: state.current })];
  if (state.latest) parts.push(t("prefs.cliLatest", { version: state.latest }));
  if (checked) parts.push(t("prefs.cliChecked", { time: checked }));
  byId("cli-version").textContent = parts.join(" / ");
  byId("cli-status").textContent = cliStageLabel(state.stage) || localizeServerMessage(state.message) || "";
  byId("cli-check").disabled = state.busy;
  byId("cli-install").disabled = state.busy || !state.available;
  byId("cli-rollback").disabled = state.busy || !state.previous || state.previous === state.current;
  setCliUpdateIndicator(state.available, state.latest, state.current);
  clearTimeout(cliPoll);
  if (state.busy) cliPoll = setTimeout(refreshCLI, 1500);
}

async function refreshCLI() {
  try {
    renderCLI(await api("cli-update"));
  } catch (error) {
    byId("cli-status").textContent = error.message;
    clearTimeout(cliPoll);
    if (byId("preferences").open) cliPoll = setTimeout(refreshCLI, 5000);
  }
}

for (const actionName of ["check", "install", "rollback"]) {
  byId("cli-" + actionName).onclick = report(async () => {
    renderCLI(await api("cli-update", { action: actionName }));
  });
}

async function updateInstructions(reset) {
  const status = byId("instructions-status");
  try {
    const rules = await api("instructions", reset ? { reset: true } : { text: byId("instructions").value });
    byId("instructions").value = rules.text;
    lastInstructionsAction = reset ? "restored" : "saved";
    status.textContent = reset ? t("prefs.instructionsRestored") : t("prefs.instructionsSaved");
  } catch (error) {
    lastInstructionsAction = "";
    status.textContent = error.message;
  }
}

byId("save-instructions").onclick = () => updateInstructions(false);
byId("reset-instructions").onclick = () => updateInstructions(true);

async function updateBackupExcludes(reset) {
  const status = byId("backup-excludes-status");
  try {
    const result = await api(
      "backup-excludes",
      reset ? { reset: true } : { text: byId("backup-excludes").value },
    );
    byId("backup-excludes").value = result.text;
    lastBackupExcludesAction = reset ? "restored" : "saved";
    status.textContent = reset ? t("prefs.backupExcludesRestored") : t("prefs.backupExcludesSaved");
    void syncNow();
  } catch (error) {
    lastBackupExcludesAction = "";
    status.textContent = error.message;
  }
}

byId("save-backup-excludes").onclick = () => updateBackupExcludes(false);
byId("reset-backup-excludes").onclick = () => updateBackupExcludes(true);
byId("task-notifications").onchange = async (event) => {
  const select = event.target;
  const status = byId("notifications-status");
  select.disabled = true;
  try {
    const result = await api("notifications", { mode: select.value });
    lastNotificationMode = result.mode;
    select.value = result.mode;
    lastNotificationsAction = "saved";
    status.textContent = t("prefs.notificationsSaved");
  } catch (error) {
    select.value = lastNotificationMode;
    lastNotificationsAction = "";
    status.textContent = error.message;
  } finally {
    select.disabled = false;
  }
};
byId("logout").onclick = async () => {
  if (!window.confirm(t("prefs.logoutConfirm"))) return;
  byId("logout").disabled = true;
  try {
    showAccount(await api("auth/logout", {}));
    lastUsage = undefined;
    byId("usage-limits").replaceChildren();
    byId("usage-status").textContent = "";
  } catch (error) {
    byId("account-status").textContent = error.message;
    byId("logout").disabled = false;
  }
};

function authStatusLabel(status) {
  const keys = {
    starting: "prefs.authStarting",
    waiting: "prefs.authWaiting",
    verifying: "prefs.authVerifying",
    completed: "prefs.authCompleted",
    verification_required: "prefs.authVerificationRequired",
    failed: "prefs.authFailed",
  };
  return Object.hasOwn(keys, status) ? t(keys[status]) : "";
}

async function loginStatus(token) {
  const state = await api("auth/status", { token });
  if (token !== loginToken) return;
  lastAuthStatus = state.status;
  byId("auth-status").textContent = authStatusLabel(state.status);
  byId("auth-cancel").textContent = (state.status === "completed" || state.status === "verification_required")
    ? t("prefs.close")
    : t("prefs.authCancel");
  const link = byId("auth-link");
  if (state.status === "verification_required") {
    const verifyHref = safeVerificationUrl(state.verification_url);
    if (verifyHref) {
      link.href = verifyHref;
      link.textContent = t("prefs.authVerifyLink");
      link.hidden = false;
    } else {
      link.removeAttribute("href");
      link.textContent = t("prefs.authLink");
      link.hidden = true;
    }
    showAccount({
      signed_in: true,
      verification_required: true,
      verification_url: verifyHref || "",
    });
  } else if (state.url) {
    const url = new URL(state.url);
    if (url.origin !== "https://accounts.google.com" || url.pathname !== "/o/oauth2/auth") {
      throw new Error(t("prefs.authInvalidLink"));
    }
    link.href = url.href;
    link.textContent = t("prefs.authLink");
    link.hidden = false;
  } else {
    link.removeAttribute("href");
    link.textContent = t("prefs.authLink");
    link.hidden = true;
  }
  byId("auth-form").hidden = state.status !== "waiting";
  if (state.status === "completed") {
    showAccount({ signed_in: true });
    api("auth/account", {}).then(showAccount).catch(() => {});
  }
  if (["starting", "waiting", "verifying"].includes(state.status)) {
    loginPoll = setTimeout(() => loginStatus(token).catch((error) => {
      byId("auth-status").textContent = error.message;
    }), 750);
  }
}

byId("login").onclick = report(async () => {
  byId("login").disabled = true;
  try {
    const result = await api("auth/start", {});
    lastUsage = undefined;
    byId("usage-limits").replaceChildren();
    byId("usage-status").textContent = "";
    loginToken = result.token;
    lastAuthStatus = "starting";
    byId("auth").hidden = false;
    byId("auth-cancel").textContent = t("prefs.authCancel");
    byId("auth-status").textContent = authStatusLabel("starting");
    await loginStatus(loginToken);
  } catch (error) {
    if (!loginToken) byId("login").disabled = false;
    throw error;
  }
});
byId("auth-form").onsubmit = report(async () => {
  const input = byId("auth-code");
  const code = input.value.trim();
  input.value = "";
  await api("auth/code", { token: loginToken, code });
  byId("auth-form").hidden = true;
});
byId("auth-cancel").onclick = report(async () => {
  const token = loginToken;
  loginToken = undefined;
  lastAuthStatus = "";
  clearTimeout(loginPoll);
  byId("auth-code").value = "";
  byId("auth").hidden = true;
  byId("auth-link").removeAttribute("href");
  byId("auth-link").hidden = true;
  byId("auth-form").hidden = true;
  byId("auth-cancel").textContent = t("prefs.authCancel");
  try {
    await api("auth/cancel", { token });
  } finally {
    byId("login").disabled = false;
  }
});

function applyLanguage() {
  applyStaticI18n();
  if (lastVersionState) {
    setCliUpdateIndicator(lastVersionState.cli_update_available, lastVersionState.cli_latest, lastVersionState.cli);
  }
  if (lastCliState) renderCLI(lastCliState);
  if (lastAccountState) showAccount(lastAccountState);
  if (lastAuthStatus && !byId("auth").hidden) {
    byId("auth-status").textContent = authStatusLabel(lastAuthStatus);
    byId("auth-cancel").textContent = (lastAuthStatus === "completed" || lastAuthStatus === "verification_required")
      ? t("prefs.close")
      : t("prefs.authCancel");
    byId("auth-link").textContent = lastAuthStatus === "verification_required"
      ? t("prefs.authVerifyLink")
      : t("prefs.authLink");
  }
  if (lastInstructionsAction === "saved") byId("instructions-status").textContent = t("prefs.instructionsSaved");
  else if (lastInstructionsAction === "restored") byId("instructions-status").textContent = t("prefs.instructionsRestored");
  if (lastBackupExcludesAction === "saved") byId("backup-excludes-status").textContent = t("prefs.backupExcludesSaved");
  else if (lastBackupExcludesAction === "restored") byId("backup-excludes-status").textContent = t("prefs.backupExcludesRestored");
  if (lastNotificationsAction === "saved") byId("notifications-status").textContent = t("prefs.notificationsSaved");
  if (lastSettingsState) {
    renderSettings(lastSettingsState.options, lastSettingsState.deferred, lastSettingsState.warning);
  } else {
    byId("settings-summary").textContent = activeModelName
      ? t("settings.titleWithModel", { model: activeModelName })
      : t("settings.title");
  }
  if (chatList.length) renderChatList();
  if (!activeChat) byId("title").textContent = t("app.title");
  if (lastState) {
    byId("permission").dataset.token = "";
    render(lastState);
  }
  if (lastUsage) renderUsage(lastUsage, lastUsage);
  renderAttachments();
}

const ENTER_MODE_STORAGE_KEY = "agy.enterMode";

function getEnterMode() {
  try {
    const saved = window.localStorage.getItem(ENTER_MODE_STORAGE_KEY);
    if (saved === "send" || saved === "newline") return saved;
  } catch {
    // Ignore storage access errors.
  }
  return "send";
}

function setEnterMode(mode) {
  const normalized = mode === "newline" ? "newline" : "send";
  try {
    window.localStorage.setItem(ENTER_MODE_STORAGE_KEY, normalized);
  } catch {
    // Ignore storage access errors.
  }
  return normalized;
}

function applyEnterMode(mode = getEnterMode()) {
  const select = byId("enter-key-mode");
  if (select) select.value = mode;
  promptInput.enterKeyHint = mode === "newline" ? "enter" : "send";
}

byId("ui-lang").onchange = (event) => {
  setLangPref(event.target.value);
  applyLanguage();
};

byId("enter-key-mode").onchange = (event) => {
  applyEnterMode(setEnterMode(event.target.value));
};

promptInput.addEventListener("input", syncPromptRows);
promptInput.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.isComposing || event.keyCode === 229) return;
  const mode = getEnterMode();
  const shouldSend = mode === "newline"
    ? (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey
    : !event.shiftKey && !event.altKey;
  if (!shouldSend) return;
  event.preventDefault();
  if (!event.repeat) byId("composer").requestSubmit();
});

byId("composer").onsubmit = report(async () => {
  const chat = activeChat;
  const prompt = promptInput.value.trim();
  if (sending || (!prompt && !selectedFiles.length)) return;
  sending = true;
  setSettingsDisabled();
  try {
    const attachments = await Promise.all(selectedFiles.map(encodeAttachment));
    await action(chat, "prompt", { prompt, attachments });
    if (activeChat === chat) {
      selectedFiles = [];
      renderAttachments();
      promptInput.value = "";
      syncPromptRows();
    }
  } finally {
    sending = false;
    setSettingsDisabled();
  }
});

report(async () => {
  byId("ui-lang").value = getLangPref();
  applyEnterMode();
  applyStaticI18n();
  await refreshVersion();
  await load();
  byId("usage").open = true;
})({ preventDefault() {} });
