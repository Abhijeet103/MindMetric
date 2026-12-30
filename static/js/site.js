// Interface translations for localized players (Thomas GIA in German and
// Spanish). Pages embed {"English text": "translation"} in #player-i18n; the
// English text is both the key and the fallback, so English pages are unchanged.
let PLAYER_I18N = null;
function tr(text, vars) {
  if (PLAYER_I18N === null) {
    PLAYER_I18N = {};
    const el = document.getElementById("player-i18n");
    if (el) {
      try {
        PLAYER_I18N = JSON.parse(el.textContent || "{}") || {};
      } catch (error) {
        PLAYER_I18N = {};
      }
    }
  }
  let out = Object.prototype.hasOwnProperty.call(PLAYER_I18N, text) ? PLAYER_I18N[text] : text;
  if (vars) {
    out = out.replace(/\{(\w+)\}/g, (match, key) => (key in vars ? String(vars[key]) : match));
  }
  return out;
}

document.addEventListener("DOMContentLoaded", () => {
  const body = document.body;
  const role = body.dataset.role;
  if (role) {
    body.classList.add(`role-context-${role}`);
  }

  initPageLoadOverlay();
  initButtonLoaders();
  initSectionHelpToggle();
  initSectionPlayer();
  initFullTestPlayer();
  initModalDialogs();
  initFeedback();
  initPlayerKeyboardShortcuts();
  initThemeToggle();
  initGuideExamples();
});

document.addEventListener("htmx:afterSwap", () => {
  initSectionHelpToggle();
  initSectionPlayer();
});

function initPageLoadOverlay() {
  const loader = document.querySelector("[data-page-loader]");
  if (!loader) {
    return;
  }

  const isPrimaryActivation = (event) => {
    if (event.defaultPrevented) {
      return false;
    }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return false;
    }
    if ("button" in event && event.button !== 0) {
      return false;
    }
    return true;
  };

  const togglePlayerLoader = (isVisible) => {
    const fullscreenHost = document.fullscreenElement;
    const playerLoader = fullscreenHost?.querySelector?.("[data-player-loader]");
    if (!playerLoader) {
      return;
    }
    if (isVisible) {
      playerLoader.removeAttribute("hidden");
    } else {
      playerLoader.setAttribute("hidden", "");
    }
  };

  const showLoader = () => {
    loader.removeAttribute("hidden");
    document.body.classList.add("is-loading");
    togglePlayerLoader(true);
  };

  const hideLoader = () => {
    loader.setAttribute("hidden", "");
    document.body.classList.remove("is-loading");
    document.querySelectorAll("[data-player-loader]").forEach((playerLoader) => {
      playerLoader.setAttribute("hidden", "");
    });
  };

  window.showPageLoader = showLoader;
  window.hidePageLoader = hideLoader;
  hideLoader();
  window.addEventListener("pageshow", hideLoader);

  const navigateWithLoader = (anchor) => {
    if (!(anchor instanceof HTMLAnchorElement)) {
      return false;
    }
    if (!anchor.href || anchor.target === "_blank" || anchor.hasAttribute("download")) {
      return false;
    }
    const destination = new URL(anchor.href, window.location.href);
    if (destination.origin !== window.location.origin) {
      return false;
    }
    showLoader();
    window.requestAnimationFrame(() => {
      window.location.assign(destination.href);
    });
    return true;
  };

  document.addEventListener("pointerdown", (event) => {
    const trigger = event.target.closest("[data-page-loader-trigger]");
    if (!trigger || !isPrimaryActivation(event)) {
      return;
    }
    showLoader();
  });

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-page-loader-trigger]");
    if (!trigger || !isPrimaryActivation(event)) {
      return;
    }
    if (navigateWithLoader(trigger)) {
      event.preventDefault();
      return;
    }
    showLoader();
  });
}

function initButtonLoaders() {
  const setButtonLoading = (trigger) => {
    if (!(trigger instanceof HTMLElement)) {
      return;
    }
    const isButtonStyle = trigger.classList.contains("button") || trigger.classList.contains("button-secondary");
    if (!isButtonStyle || trigger.classList.contains("is-loading")) {
      return;
    }
    if (!trigger.querySelector(".btn-spinner")) {
      const spinner = document.createElement("span");
      spinner.className = "btn-spinner";
      spinner.setAttribute("aria-hidden", "true");
      trigger.appendChild(spinner);
    }
    trigger.classList.add("is-loading");
    if (trigger instanceof HTMLButtonElement || trigger instanceof HTMLInputElement) {
      trigger.disabled = true;
    }
  };

  const clearButtonLoading = (trigger) => {
    if (!(trigger instanceof HTMLElement)) {
      return;
    }
    trigger.classList.remove("is-loading");
    if (trigger instanceof HTMLButtonElement || trigger instanceof HTMLInputElement) {
      trigger.disabled = false;
    }
  };

  const resetButtonLoading = () => {
    document.querySelectorAll(".is-loading").forEach((el) => {
      el.classList.remove("is-loading");
      if (el instanceof HTMLButtonElement || el instanceof HTMLInputElement) {
        el.disabled = false;
      }
    });
  };

  window.setButtonLoading = setButtonLoading;
  window.clearButtonLoading = clearButtonLoading;

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest(
      "a[data-show-loader], button[data-show-loader], input[data-show-loader], a[data-btn-loader], button[data-btn-loader], input[data-btn-loader]"
    );
    if (!trigger || event.defaultPrevented) {
      return;
    }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
      return;
    }
    if (trigger instanceof HTMLButtonElement && trigger.disabled) {
      return;
    }
    setButtonLoading(trigger);
  });

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || event.defaultPrevented) {
      return;
    }
    if (form.dataset.showLoader === undefined && form.dataset.btnLoader === undefined) {
      return;
    }
    const submitter = event.submitter || form.querySelector('button[type="submit"], input[type="submit"]');
    setButtonLoading(submitter);
  });

  window.addEventListener("pageshow", resetButtonLoading);
}

// ---- Site-wide feedback and "Something went wrong" reporting ----
// One popup (partials/feedback_modal.html) opened from the floating button,
// footer, account menu and dashboard. When something fails, reportProblem()
// shows a small notice; "Report this problem" opens the popup pre-filled with
// the error and technical details so the team can fix it.
const reportedProblems = new Set();
let currentProblemContext = null;

// Capture the failure before the student opens the form. Never forward raw
// exception messages or stacks, which can contain answers or URL secrets.
window.addEventListener("error", (event) => {
  if (!event.filename) return;
  let source;
  try {
    source = new URL(event.filename);
  } catch {
    return;
  }
  if (source.origin !== window.location.origin) return;
  const name = event.error?.name;
  const filename = source.pathname.split("/").pop();
  const diagnostics = {
    exception: /^(?:Type|Reference|Syntax|Range|URI|Eval|Aggregate)?Error$/.test(name) ? name : "Error",
    script: source.pathname.startsWith("/static/") && /^[\w.-]+\.js$/.test(filename) ? filename : "inline",
    line: event.lineno,
    column: event.colno,
  };
  if (/null is not an object|properties of null|property .* of null/i.test(event.message)) {
    diagnostics.reason = "null reference";
  }
  reportProblem(tr("Part of this page stopped working."), null, diagnostics);
});

function problemContext(message) {
  const player = document.querySelector("[data-test-player], [data-full-test-player]");
  return {
    error: message || "",
    page: window.location.pathname,
    test: player?.dataset.assessmentType || player?.dataset.assessmentTitle || "",
    section: player?.dataset.sectionKey || "",
    mode: player?.dataset.mode || player?.dataset.fullTestMode || "",
    language: document.documentElement.lang || "",
    browser: navigator.userAgent,
    screen: `${window.innerWidth}x${window.innerHeight}`,
    time: new Date().toISOString(),
  };
}

function openFeedback({category = "", message = "", context = null} = {}) {
  const modal = document.querySelector("[data-feedback-modal]");
  if (!modal) return;
  const form = modal.querySelector("[data-feedback-form]");
  const title = modal.querySelector("[data-feedback-title]");
  const select = modal.querySelector("[data-feedback-category]");
  const textarea = modal.querySelector("[data-feedback-message]");
  const details = modal.querySelector("[data-feedback-details]");
  const contextField = modal.querySelector("[data-feedback-context]");
  const status = modal.querySelector("[data-feedback-status]");
  if (select && category) select.value = category;
  if (title) title.textContent = category === "issue" ? title.dataset.issueTitle : title.dataset.defaultTitle;
  if (textarea && message && !textarea.value.trim()) textarea.value = message;
  if (contextField) contextField.value = context ? JSON.stringify(context) : "";
  if (details) details.hidden = !context;
  if (status) { status.textContent = ""; status.className = "feedback-status"; }
  const source = form?.querySelector("[data-feedback-source]");
  if (source) source.value = window.location.pathname;
  modal.removeAttribute("hidden");
  document.body.classList.add("has-open-modal");
  window.setTimeout(() => textarea?.focus(), 30);
}

function reportProblem(message, error, diagnostics = {}) {
  const text = String(message || error?.message || "").trim() || tr("An unexpected error occurred.");
  if (reportedProblems.has(text)) return;
  reportedProblems.add(text);
  const context = {...problemContext(text), ...diagnostics};
  const show = () => {
    const toast = document.querySelector("[data-problem-toast]");
    if (!toast) return;
    toast.querySelector("[data-problem-toast-message]").textContent = text;
    currentProblemContext = context;
    toast.dataset.problemMessage = text;
    toast.removeAttribute("hidden");
  };
  // A fullscreen test hides everything else; show the notice once it closes.
  if (document.fullscreenElement) {
    const onExit = () => {
      if (document.fullscreenElement) return;
      document.removeEventListener("fullscreenchange", onExit);
      show();
    };
    document.addEventListener("fullscreenchange", onExit);
  } else {
    show();
  }
}
window.reportProblem = reportProblem;

function initFeedback() {
  const modal = document.querySelector("[data-feedback-modal]");
  if (!modal || modal.dataset.feedbackReady) return;
  modal.dataset.feedbackReady = "true";
  const form = modal.querySelector("[data-feedback-form]");
  const status = modal.querySelector("[data-feedback-status]");
  const submit = modal.querySelector("[data-feedback-submit]");

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-feedback-open]");
    if (!trigger) return;
    event.preventDefault();
    trigger.closest("details")?.removeAttribute("open");
    openFeedback({category: trigger.dataset.feedbackCategory || ""});
  });

  if (new URLSearchParams(window.location.search).get("feedback") === "open") {
    openFeedback();
  }

  const toast = document.querySelector("[data-problem-toast]");
  toast?.querySelector("[data-problem-dismiss]")?.addEventListener("click", () => toast.setAttribute("hidden", ""));
  toast?.querySelector("[data-problem-report]")?.addEventListener("click", () => {
    const message = toast.dataset.problemMessage || "";
    toast.setAttribute("hidden", "");
    openFeedback({
      category: "issue",
      message: tr("I ran into this problem: {message}", {message}),
      context: currentProblemContext,
    });
  });

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    submit.disabled = true;
    status.className = "feedback-status";
    status.textContent = tr("Sending…");
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: {"Accept": "application/json", "X-CSRFToken": getCookie("csrftoken")},
        credentials: "same-origin",
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok || !result.ok) {
        const fieldError = Object.values(result.errors || {}).flat()[0];
        throw new Error(fieldError || result.message || tr("Your message couldn't be sent."));
      }
      status.className = "feedback-status is-success";
      status.textContent = tr("Thanks! Your message has been sent.");
      form.reset();
      window.setTimeout(() => {
        modal.setAttribute("hidden", "");
        document.body.classList.remove("has-open-modal");
        status.textContent = "";
      }, 1800);
    } catch (error) {
      status.className = "feedback-status is-error";
      status.textContent = error.message && error.message !== "Failed to fetch"
        ? error.message
        : tr("Your message couldn't be sent. Check your connection, or email support@mindmetric.store.");
    } finally {
      submit.disabled = false;
    }
  });
}

function initModalDialogs() {
  const modals = Array.from(document.querySelectorAll("[data-modal]"));
  if (!modals.length) {
    return;
  }

  const updateBodyLock = () => {
    const hasOpenModal = modals.some((modal) => !modal.hasAttribute("hidden"));
    document.body.classList.toggle("has-open-modal", hasOpenModal);
  };

  const openModal = (modal) => {
    if (!modal) return;
    modal.removeAttribute("hidden");
    updateBodyLock();
  };

  const closeModal = (modal) => {
    if (!modal) return;
    modal.setAttribute("hidden", "");
    updateBodyLock();
  };

  document.querySelectorAll("[data-modal-open]").forEach((trigger) => {
    trigger.addEventListener("click", () => {
      openModal(document.getElementById(trigger.dataset.modalOpen));
    });
  });

  modals.forEach((modal) => {
    modal.querySelectorAll("[data-modal-close]").forEach((closer) => {
      closer.addEventListener("click", () => closeModal(modal));
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }
    modals.forEach((modal) => {
      if (!modal.hasAttribute("hidden")) {
        closeModal(modal);
      }
    });
  });

  updateBodyLock();
}

function initSectionHelpToggle() {
  window.sectionHelpAbortController?.abort();

  const toggle = document.querySelector("[data-section-help-toggle]");
  const panel = document.querySelector("[data-section-help-panel]");
  const wrap = toggle?.closest(".section-help-wrap");
  const chevron = toggle?.querySelector(".section-help-chevron");

  if (!toggle || !panel || !wrap) {
    return;
  }

  const controller = new AbortController();
  window.sectionHelpAbortController = controller;
  const listenerOptions = { signal: controller.signal };

  const closePanel = ({ restoreFocus = false } = {}) => {
    toggle.setAttribute("aria-expanded", "false");
    panel.setAttribute("hidden", "");
    panel.classList.remove("open");
    if (chevron) chevron.style.transform = "rotate(0deg)";
    if (restoreFocus) toggle.focus();
  };

  const openPanel = () => {
    toggle.setAttribute("aria-expanded", "true");
    panel.removeAttribute("hidden");
    panel.classList.add("open");
    if (chevron) chevron.style.transform = "rotate(180deg)";
  };

  toggle.addEventListener("click", () => {
    const isExpanded = toggle.getAttribute("aria-expanded") === "true";
    if (isExpanded) {
      closePanel();
    } else {
      openPanel();
    }
  }, listenerOptions);

  document.addEventListener("click", (event) => {
    if (toggle.getAttribute("aria-expanded") !== "true" || wrap.contains(event.target)) {
      return;
    }
    closePanel();
  }, listenerOptions);

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || toggle.getAttribute("aria-expanded") !== "true") {
      return;
    }
    closePanel({ restoreFocus: true });
  }, listenerOptions);
}

function initSectionPlayer() {
  const player = document.querySelector("[data-test-player]");
  const practiceDataScript = document.getElementById("section-practice-question-data");
  const testDataScript = document.getElementById("section-test-question-data");

  if (!player || !practiceDataScript || !testDataScript) {
    return;
  }
  if (player.dataset.playerInitialized === "true") {
    return;
  }

  const practiceQuestions = parsePlayerQuestions(practiceDataScript).map(normalizePlayerQuestion);
  let testQuestions = parsePlayerQuestions(testDataScript).map(normalizePlayerQuestion);
  player.dataset.playerInitialized = "true";
  let currentIndex = 0;
  let correctCount = 0;
  let activeMode = player.dataset.mode || "practice";
  const assessmentType = player.dataset.assessmentType || "prepgia";
  const sectionKey = player.dataset.sectionKey || "";
  const practiceTotal = Number(player.dataset.practiceTotal || 0);
  let practiceSolved = Number(player.dataset.practiceSolved || 0);
  let timeLimitSeconds = Number(player.dataset.timeLimitSeconds || 0);
  let remainingSeconds = timeLimitSeconds;
  let timerInterval = null;
  let finished = false;
  let testStarted = false;
  let practiceStarted = false;
  let practiceElapsedSeconds = 0;
  let practiceReviewing = false;
  let practiceTimerInterval = null;
  const submittedAnswers = [];
  let testSetupLoaded = testQuestions.length > 0;

  const seedEl = player.querySelector("[data-test-seed]");
  const progressEl = player.querySelector("[data-test-progress]");
  const progressFillEl = player.querySelector("[data-test-progress-fill]");
  const practiceProgressWrapEl = player.querySelector("[data-practice-progress-wrap]");
  const practiceProgressCopyEl = player.querySelector("[data-practice-progress-copy]");
  const timerEls = Array.from(player.querySelectorAll("[data-test-timer]"));
  const questionFeedback = player.querySelector("[data-feedback-banner]");
  let feedbackEl = questionFeedback;
  const completeSummaryEl = player.querySelector("[data-complete-summary]");
  const contextEl = player.querySelector("[data-test-context]");
  const contextHelperEl = player.querySelector("[data-test-context-helper]");
  const questionEl = player.querySelector("[data-test-question]");
  const optionsEl = player.querySelector("[data-test-options]");
  const modeCopyEl = player.querySelector(".section-mode-copy");
  const modeButtons = player.querySelectorAll("[data-player-mode]");
  const railPhaseEl = player.querySelector("[data-test-rail-phase]");
  const railProgressEl = player.querySelector("[data-test-progress]");

  const contextStage = player.querySelector('[data-test-stage="context"]');
  const questionStage = player.querySelector('[data-test-stage="question"]');
  const completeStage = player.querySelector('[data-test-stage="complete"]');
  const practiceIntroStage = player.querySelector('[data-test-stage="practice-intro"]');
  const testIntroStage = player.querySelector('[data-test-stage="test-intro"]');
  const loadingStage = player.querySelector('[data-test-stage="loading"]');
  const fullscreenStartButton = player.querySelector("[data-test-fullscreen-start]");
  const practiceStartButton = player.querySelector("[data-test-practice-start]");
  const endTestButton = player.querySelector("[data-test-end]");
  const returnUrl = player.dataset.returnUrl || player.dataset.dashboardUrl || "";
  let endUrl = player.dataset.endUrl || "";

  const isTestMode = () => activeMode === "test";
  const getQuestions = () => (isTestMode() ? testQuestions : practiceQuestions);
  const getActiveIntroStage = () => (isTestMode() ? testIntroStage : practiceIntroStage);

  const persistTestProgress = async () => {
    if (!isTestMode() || !player.dataset.progressUrl) {
      return;
    }
    try {
      await fetch(player.dataset.progressUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCookie("csrftoken"),
        },
        body: JSON.stringify({ answers: submittedAnswers }),
      });
    } catch (error) {
      // Progress save should not block the test flow.
    }
  };

  const syncFullscreenTestUI = () => {
    const isFullscreenTestActive =
      isTestMode() &&
      testStarted &&
      (document.fullscreenElement === player || player.classList.contains("mobile-focus")) &&
      !finished;
    player.classList.toggle("is-fullscreen-test-active", isFullscreenTestActive);
    if (endTestButton) {
      if (isFullscreenTestActive) {
        endTestButton.removeAttribute("hidden");
      } else {
        endTestButton.setAttribute("hidden", "");
      }
    }
  };

  const showStage = (stage) => {
    if (stage === completeStage) player.classList.remove("mobile-focus");
    [practiceIntroStage, testIntroStage, contextStage, questionStage, completeStage, loadingStage].forEach((node) => {
      if (!node) return;
      if (node === stage) {
        node.removeAttribute("hidden");
        if (player.classList.contains("mobile-focus")) player.scrollTop = 0;
        else if ((stage === questionStage || stage === contextStage) && window.matchMedia("(max-width: 700px)").matches) {
          stage.scrollIntoView({block: "start", behavior: "instant"});
        }
      } else {
        node.setAttribute("hidden", "");
      }
    });
  };

  const showFeedback = (message, type) => {
    if (!feedbackEl) return;
    feedbackEl.textContent = message;
    feedbackEl.className = `section-inline-feedback feedback-${type}`;
    feedbackEl.removeAttribute("hidden");
  };

  // Free users who reach a members-only timed test get a way forward, not an error.
  const showUpgradePrompt = (message, upgradeUrl) => {
    if (!feedbackEl) return;
    feedbackEl.textContent = "";
    feedbackEl.className = "section-inline-feedback feedback-upgrade";
    const text = document.createElement("span");
    text.textContent = `${message || tr("Timed tests are part of membership.")} `;
    const link = document.createElement("a");
    link.href = upgradeUrl || "/pricing/";
    link.className = "feedback-upgrade-link";
    link.textContent = tr("See membership");
    feedbackEl.append(text, link);
    feedbackEl.removeAttribute("hidden");
    link.focus({preventScroll: true});
  };

  const hideFeedback = () => {
    if (!feedbackEl) return;
    feedbackEl.setAttribute("hidden", "");
    feedbackEl.textContent = "";
    feedbackEl.className = "section-inline-feedback";
  };

  const updateTimer = () => {
    if (!timerEls.length) return;
    const setTimerText = (text) => {
      timerEls.forEach((timerEl) => {
        timerEl.textContent = text;
      });
    };
    timerEls.forEach((timerEl) => applyCountdownState(timerEl, isTestMode() ? remainingSeconds : null, timeLimitSeconds));
    if (!isTestMode()) {
      if (!practiceStarted) {
        const suggestedSeconds = practiceTotal ? Math.max(1, Math.round(timeLimitSeconds / practiceTotal)) : 0;
        setTimerText(suggestedSeconds
          ? `Target ${formatSeconds(suggestedSeconds)}`
          : tr("Ready"));
        return;
      }
      const solvedCount = Math.max(practiceSolved, 1);
      const averageSeconds = Math.round(practiceElapsedSeconds / solvedCount);
      setTimerText(tr("Avg {time}", {time: formatSeconds(averageSeconds)}));
      return;
    }
    const minutes = Math.floor(remainingSeconds / 60);
    const seconds = remainingSeconds % 60;
    setTimerText(`${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`);
  };

  const updateProgress = () => {
    const questions = getQuestions();
    const total = questions.length;
    const displayIndex = Math.min(currentIndex + 1, total || 1);
    if (progressEl) {
      progressEl.textContent = tr("Question {n} of {total}", {n: displayIndex, total});
    }
    if (railProgressEl) {
      railProgressEl.textContent = `${displayIndex} / ${total || 1}`;
    }
    if (progressFillEl) {
      const progressPercent =
        !isTestMode()
          ? (practiceTotal ? Math.min(Math.round((practiceSolved / practiceTotal) * 100), 100) : 0)
          : total
            ? Math.max(1, Math.round((displayIndex / total) * 100))
            : 0;
      progressFillEl.style.width = `${progressPercent}%`;
      progressFillEl.parentElement?.setAttribute("aria-valuenow", String(progressPercent));
    }
    if (practiceProgressCopyEl && !isTestMode()) {
      practiceProgressCopyEl.textContent = tr("{solved} of {total} practice questions solved", {solved: practiceSolved, total: practiceTotal});
    }
  };

  const syncModeUI = () => {
    if (practiceProgressWrapEl) {
      if (isTestMode()) {
        practiceProgressWrapEl.setAttribute("hidden", "");
      } else {
        practiceProgressWrapEl.removeAttribute("hidden");
      }
    }
    if (modeCopyEl) {
      modeCopyEl.textContent = isTestMode() ? (modeCopyEl.dataset.testCopy || "") : (modeCopyEl.dataset.practiceCopy || "");
    }
    if (railPhaseEl) {
      railPhaseEl.textContent = isTestMode() ? tr("Test") : tr("Practice");
    }
    modeButtons.forEach((button) => {
      const selected = button.dataset.playerMode === activeMode;
      button.classList.toggle("button", selected);
      button.classList.toggle("button-secondary", !selected);
      button.setAttribute("aria-selected", selected ? "true" : "false");
    });
  };

  const resetForMode = () => {
    currentIndex = 0;
    correctCount = 0;
    finished = false;
    testStarted = false;
    submittedAnswers.length = 0;
    if (timerInterval) {
      window.clearInterval(timerInterval);
      timerInterval = null;
    }
    if (practiceTimerInterval) {
      window.clearInterval(practiceTimerInterval);
      practiceTimerInterval = null;
    }
    if (isTestMode()) {
      practiceStarted = false;
      practiceElapsedSeconds = 0;
    }
    hideFeedback();
    feedbackEl = questionFeedback;
    syncModeUI();
    syncFullscreenTestUI();
    updateProgress();
    updateTimer();
    showStage(getActiveIntroStage());
  };

  const loadTestSetup = async () => {
    if (testSetupLoaded) {
      return true;
    }
    const response = await fetch(player.dataset.testSetupUrl, {
      method: "POST",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
        "X-Requested-With": "XMLHttpRequest",
      },
    });
    // Login-required redirects point back to a POST endpoint. Return to the playable page.
    if (response.redirected) {
      const login = new URL(response.url);
      if (login.origin === window.location.origin && login.pathname.endsWith("/login/")) {
        login.searchParams.set("next", window.location.pathname + "?mode=test");
        window.location.assign(login.href);
        return false;
      }
    }
    const payload = await response.json();
    if (!response.ok) {
      const error = new Error(payload.detail || tr("Could not start test mode."));
      error.requiresUpgrade = Boolean(payload.access_requires_upgrade);
      error.upgradeUrl = payload.upgrade_url || "/pricing/";
      throw error;
    }
    if (payload.adaptive_url) {
      window.location.assign(payload.adaptive_url);
      return false;
    }
    testQuestions = (payload.previews || []).map(normalizePlayerQuestion);
    player.dataset.submitUrl = payload.submit_url || payload.submitUrl || "";
    player.dataset.progressUrl = payload.progress_url || payload.progressUrl || "";
    player.dataset.attemptId = payload.attempt_id || payload.attemptId || "";
    player.dataset.endUrl = payload.end_url || payload.endUrl || "";
    endUrl = payload.end_url || payload.endUrl || "";
    timeLimitSeconds = Number(payload.time_limit_seconds || timeLimitSeconds);
    testSetupLoaded = true;
    return true;
  };

  const syncPracticeProgress = async () => {
    if (!player.dataset.practiceProgressUrl || !sectionKey || player.dataset.authenticated === "false") {
      return;
    }
    const notice = player.querySelector("[data-practice-save-status]");
    const message = player.querySelector("[data-practice-save-message]");
    const login = player.querySelector("[data-practice-save-login]");
    const outcome = await savePracticeProgress(player.dataset.practiceProgressUrl, {
      assessment_type: assessmentType, section_type: sectionKey, solved_increment: 1,
    });
    if (!outcome.saved) {
      notice?.removeAttribute("hidden");
      if (message) message.textContent = outcome.authenticationRequired
        ? tr("Your session has expired. This answer was not saved.")
        : tr("This answer could not be saved. Check your connection before continuing; the dashboard may be incomplete.");
      if (outcome.authenticationRequired) {
        login?.removeAttribute("hidden");
        player.dataset.authenticated = "false";
      } else {
        reportProblem(tr("This answer could not be saved. Check your connection before continuing; the dashboard may be incomplete."));
      }
    }
  };

  const finishPlayer = async () => {
    if (finished) {
      return;
    }
    finished = true;
    syncFullscreenTestUI();
    if (timerInterval) {
      window.clearInterval(timerInterval);
    }
    if (practiceTimerInterval) {
      window.clearInterval(practiceTimerInterval);
    }
    if (completeSummaryEl) {
      const questions = getQuestions();
      const base = tr("You answered {correct} out of {total} correctly.", {correct: correctCount, total: questions.length});
      completeSummaryEl.textContent =
        !isTestMode()
          ? `${base} ${tr("Practice mode shows immediate feedback after each answer.")}`
          : `${base} ${tr("Test mode finished without per-question feedback.")}`;
    }
    hideFeedback();
    if (isTestMode() && player.dataset.submitUrl) {
      window.showPageLoader?.();
      if (completeSummaryEl) {
        completeSummaryEl.textContent = tr("Saving your section test result...");
      }
      try {
        const response = await fetch(player.dataset.submitUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCookie("csrftoken"),
          },
          body: JSON.stringify({ answers: submittedAnswers }),
        });
        const result = await response.json();
        if (!response.ok) {
          throw new Error(result.detail || tr("Could not save the section test result."));
        }
        if (completeSummaryEl) {
          completeSummaryEl.textContent = tr("Final section score: {score}.", {score: result.section_score});
        }
        if (result.results_url) {
          window.location.assign(result.results_url);
          return;
        }
        if (player.dataset.dashboardUrl) {
          window.location.assign(player.dataset.dashboardUrl);
          return;
        }
      } catch (error) {
        window.hidePageLoader?.();
        if (completeSummaryEl) {
          completeSummaryEl.textContent = error.message || tr("Could not save the section test result.");
        }
        reportProblem(error.message || tr("Could not save the section test result."));
      }
    }
    showStage(completeStage);
  };

  const redirectToPracticeAfterEnd = async () => {
    const target = endUrl ? (returnUrl ? `${endUrl}?next=${encodeURIComponent(returnUrl)}` : endUrl) : returnUrl;
    if (!target) {
      finishPlayer();
      return;
    }
    showStage(loadingStage);
    window.showPageLoader?.();
    hideFeedback();
    if (timerInterval) {
      window.clearInterval(timerInterval);
    }
    try {
      if (document.fullscreenElement && document.exitFullscreen) {
        await document.exitFullscreen();
      }
    } catch (error) {
      // Even if fullscreen exit fails, continue to redirect away from the player.
    }
    window.setTimeout(() => {
      window.location.replace(target);
    }, 180);
  };

  const renderQuestion = () => {
    const questions = getQuestions();
    const item = questions[currentIndex] && normalizePlayerQuestion(questions[currentIndex]);
    if (!item) {
      finishPlayer();
      return;
    }

    practiceReviewing = false;
    updateProgress();

    if (seedEl) {
      seedEl.textContent = item.seed || "";
    }
    if (contextEl) renderContext(contextEl, item);
    if (questionEl) {
      questionEl.textContent = item.question_text || item.summary || "";
      renderComparison(questionEl, item);
      renderCcatSpatialStimulus(questionEl, item);
      renderQuestionTable(questionEl, item);
    }
    if (optionsEl) {
      optionsEl.innerHTML = "";
      optionsEl.classList.toggle("ccat-spatial-answer-options", item.context_kind === "ccat_spatial");
      (item.options || []).forEach((option, optionIndex) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "answer-option";
        renderCcatSpatialOption(button, item, option, optionIndex);
        button.addEventListener("click", () => {
          if (!isTestMode()) {
            optionsEl.querySelectorAll(".answer-option").forEach((node) => {
              node.classList.remove("is-selected-correct", "is-selected-wrong", "is-correct-answer");
            });
          }
          const selected = String(option);
          const isCorrect = selected === String(item.correct_answer || "");
          if (isCorrect) {
            correctCount += 1;
          }

          if (!isTestMode()) {
            if (item.context_kind === "letter_pairs") offerSpatialReplay(questionStage);
            recordPracticeItem(item, selected);
            practiceReviewing = true;
            if (isCorrect) {
              button.classList.add("is-selected-correct");
              practiceSolved += 1;
              syncPracticeProgress();
              updateProgress();
              showFeedback(`${tr("Correct.")} ${practiceExplanation(item)}`, "correct");
              optionsEl.querySelectorAll(".answer-option").forEach((node) => { node.disabled = true; });
              appendFeedbackContinue(feedbackEl, () => {
                hideFeedback();
                currentIndex += 1;
                renderQuestion();
              });
            } else {
              button.classList.add("is-selected-wrong");
              optionsEl.querySelectorAll(".answer-option").forEach((node) => {
                if (String(node.dataset.optionValue || "") === String(item.correct_answer || "")) {
                  node.classList.add("is-correct-answer");
                }
              });
              showFeedback(wrongPracticeFeedback(item, selected), "wrong");
            }
          } else {
            const answerRow = { question_index: currentIndex, selected_option: selected };
            const existingIndex = submittedAnswers.findIndex((row) => row.question_index === currentIndex);
            if (existingIndex >= 0) {
              submittedAnswers[existingIndex] = answerRow;
            } else {
              submittedAnswers.push(answerRow);
            }
            persistTestProgress();
            currentIndex += 1;
            renderQuestion();
          }
        });
        optionsEl.appendChild(button);
      });
    }

    if (item.reveal_mode === "question_only" || ["pairs", "letter_pairs"].includes(item.context_kind)) {
      showStage(questionStage);
      return;
    }
    showStage(contextStage);
  };

  contextStage?.addEventListener("click", () => {
    showStage(questionStage);
  });

  endTestButton?.addEventListener("click", () => {
    redirectToPracticeAfterEnd();
  });

  document.addEventListener("fullscreenchange", syncFullscreenTestUI);

  modeButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const nextMode = button.dataset.playerMode || "practice";
      if (nextMode === activeMode) {
        return;
      }
      activeMode = nextMode;
      player.dataset.mode = activeMode;
      resetForMode();
    });
  });

  fullscreenStartButton?.addEventListener("click", async () => {
    const notice = testIntroStage.querySelector("[data-start-notice]") || document.createElement("p");
    notice.dataset.startNotice = "";
    notice.setAttribute("role", "alert");
    testIntroStage.append(notice);
    feedbackEl = notice;
    hideFeedback();
    window.showPageLoader?.();
    try {
      if (!await loadTestSetup()) return;
    } catch (error) {
      window.hidePageLoader?.();
      if (error.requiresUpgrade) {
        showUpgradePrompt(error.message, error.upgradeUrl);
      } else {
        showFeedback(error.message || tr("Could not start test mode."), "wrong");
        reportProblem(error.message || tr("Could not start test mode."));
      }
      return;
    }
    const enteredFullscreen = await requestFullscreenFor(player);
    if (!enteredFullscreen) {
      window.hidePageLoader?.();
      showFeedback(tr("Fullscreen is required to start test mode."), "wrong");
      return;
    }
    feedbackEl = questionFeedback;
    activeMode = "test";
    player.dataset.mode = activeMode;
    currentIndex = 0;
    correctCount = 0;
    remainingSeconds = timeLimitSeconds;
    finished = false;
    testStarted = true;
    hideFeedback();
    syncModeUI();
    syncFullscreenTestUI();
    updateProgress();
    updateTimer();
    timerInterval = window.setInterval(() => {
      remainingSeconds -= 1;
      updateTimer();
      if (remainingSeconds <= 0) {
        finishPlayer();
      }
    }, 1000);
    renderQuestion();
    await waitForNextPaint();
    await waitForNextPaint();
    window.hidePageLoader?.();
  });

  practiceStartButton?.addEventListener("click", () => {
    if (practiceStarted) {
      return;
    }
    activeMode = "practice";
    player.dataset.mode = activeMode;
    practiceStarted = true;
    practiceElapsedSeconds = 0;
    submittedAnswers.length = 0;
    syncModeUI();
    updateProgress();
    updateTimer();
    practiceTimerInterval = window.setInterval(() => {
      if (!practiceReviewing) practiceElapsedSeconds += 1;
      updateTimer();
    }, 1000);
    renderQuestion();
  });

  syncModeUI();
  updateProgress();
  updateTimer();
  showStage(getActiveIntroStage());

  window.addEventListener("beforeunload", () => {
    if (!isTestMode() || !player.dataset.progressUrl || finished) return;
    fetch(player.dataset.progressUrl, {
      method: "POST",
      keepalive: true,
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getCookie("csrftoken"),
      },
      body: JSON.stringify({ answers: submittedAnswers }),
    });
  });
}

function formatSeconds(totalSeconds) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function initFullTestPlayer() {
  const player = document.querySelector("[data-full-test-player]");
  const dataScript = document.getElementById("full-test-data");

  if (!player || !dataScript) {
    return;
  }

  const sections = JSON.parse(dataScript.textContent || "[]");
  const isMixedFullTest = player.dataset.fullTestMode === "mixed";
  const fullTestDurationSeconds = Number(player.dataset.fullTestDurationSeconds || 0);
  const fullTestDescription = player.dataset.fullTestDescription || "";
  const assessmentTitle = player.dataset.assessmentTitle || tr("Assessment");
  let sectionIndex = 0;
  let phase = "intro";
  let questionIndex = 0;
  let remainingSeconds = 0;
  let timerInterval = null;
  let activeQuestion = null;
  let currentSectionRuntime = null;
  let mixedQuestions = [];
  let mixedRuntimeLoaded = false;
  const collectedTestAnswers = [];
  let isSubmitting = false;
  let shouldAdvanceDirectlyToNextSection = false;

  const timerEls = Array.from(player.querySelectorAll("[data-full-timer]"));
  const titleEl = player.querySelector("[data-full-section-title]");
  const descriptionEl = player.querySelector("[data-full-section-description]");
  const instructionEl = player.querySelector("[data-full-instruction]");
  const phaseLabelEl = player.querySelector("[data-full-phase-label]");
  const railSectionEl = player.querySelector("[data-full-rail-section]");
  const railPhaseEl = player.querySelector("[data-full-rail-phase]");
  const railProgressEl = player.querySelector("[data-full-rail-progress]");
  const railProgressFillEl = player.querySelector("[data-full-rail-progress-fill]");
  const feedbackEl = player.querySelector("[data-full-feedback]");
  const contextEl = player.querySelector("[data-full-context]");
  const questionEl = player.querySelector("[data-full-question]");
  const optionsEl = player.querySelector("[data-full-options]");
  const inlineFeedbackEl = player.querySelector("[data-full-inline-feedback]");
  const startButton = player.querySelector("[data-full-start]");
  const fullscreenStartButton = player.querySelector("[data-full-fullscreen-start]");
  const nextPhaseButton = player.querySelector("[data-full-next-phase]");
  const skipPracticeButton = player.querySelector("[data-full-skip-practice]");
  const endTestButton = player.querySelector("[data-full-end-test]");
  const endModalEl = player.querySelector("[data-full-end-modal]");
  const endModalCancelButton = player.querySelector("[data-full-end-cancel]");
  const endModalConfirmButton = player.querySelector("[data-full-end-confirm]");

  const persistFullTestProgress = async () => {
    if (!player.dataset.progressUrl) {
      return;
    }
    try {
      await fetch(player.dataset.progressUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCookie("csrftoken"),
        },
        body: JSON.stringify({ sections: collectedTestAnswers }),
      });
    } catch (error) {
      // Progress save should not block the full test flow.
    }
  };

  const updateEndTestButton = () => {
    if (!endTestButton) return;
    if (phase === "practice" || phase === "test") {
      endTestButton.removeAttribute("hidden");
    } else {
      endTestButton.setAttribute("hidden", "");
    }
  };
  const updateSkipPracticeButton = () => {
    if (!skipPracticeButton) return;
    if (phase === "practice") {
      skipPracticeButton.removeAttribute("hidden");
    } else {
      skipPracticeButton.setAttribute("hidden", "");
    }
  };
  const sectionCompleteLabelEl = player.querySelector("[data-full-section-complete-label]");
  const sectionCompleteTitleEl = player.querySelector("[data-full-section-complete-title]");
  const sectionCompleteCopyEl = player.querySelector("[data-full-section-complete-copy]");
  const completeSummaryEl = player.querySelector("[data-full-complete-summary]");

  const introStage = player.querySelector('[data-full-stage="intro"]');
  const fullscreenStage = player.querySelector('[data-full-stage="fullscreen"]');
  const contextStage = player.querySelector('[data-full-stage="context"]');
  const questionStage = player.querySelector('[data-full-stage="question"]');
  const sectionCompleteStage = player.querySelector('[data-full-stage="section-complete"]');
  const completeStage = player.querySelector('[data-full-stage="complete"]');

  const allStages = [introStage, fullscreenStage, contextStage, questionStage, sectionCompleteStage, completeStage];

  const getCurrentSection = () => sections[sectionIndex];
  const getCurrentQuestionCount = () => {
    if (isMixedFullTest && phase === "test") {
      return mixedQuestions.length || sections.reduce((total, section) => total + Number(section.test_count || 0), 0);
    }
    return phase === "practice"
      ? currentSectionRuntime?.practice_questions?.length || getCurrentSection()?.practice_count || 0
      : currentSectionRuntime?.test_questions?.length || getCurrentSection()?.test_count || 0;
  };
  const getCurrentSectionAnswers = (sectionId = getCurrentSection()?.section_id) => {
    if (!sectionId) {
      return null;
    }
    let entry = collectedTestAnswers.find((row) => row.section_id === sectionId);
    if (!entry) {
      entry = { section_id: sectionId, answers: [] };
      collectedTestAnswers.push(entry);
    }
    return entry;
  };
  const getActiveQuestions = () => {
    if (isMixedFullTest && phase === "test") {
      return mixedQuestions;
    }
    if (!currentSectionRuntime) {
      return [];
    }
    return phase === "practice" ? currentSectionRuntime.practice_questions || [] : currentSectionRuntime.test_questions || [];
  };
  const getRailPhaseLabel = () => {
    if (isMixedFullTest && phase === "intro") {
      return tr("Ready");
    }
    if (phase === "practice") {
      return tr("Practice");
    }
    if (phase === "test") {
      return tr("Timed test");
    }
    if (phase === "test-intro") {
      return tr("Ready");
    }
    return tr("Intro");
  };
  const updateRail = () => {
    const section = getCurrentSection();
    const currentQuestionCount = getCurrentQuestionCount();
    let progressLabel = `${Math.min(sectionIndex + 1, sections.length)} / ${sections.length}`;
    let progressRatio = sections.length ? (sectionIndex + 1) / sections.length : 0;

    if (isMixedFullTest) {
      const totalQuestions = currentQuestionCount || sections.reduce(
        (total, item) => total + Number(item.test_count || 0),
        0,
      );
      if (phase === "test" && totalQuestions > 0) {
        const currentStep = Math.min(questionIndex + 1, totalQuestions);
        progressLabel = `${currentStep} / ${totalQuestions}`;
        progressRatio = currentStep / totalQuestions;
      } else {
        progressLabel = `${totalQuestions} questions`;
        progressRatio = 0;
      }
    } else if ((phase === "practice" || phase === "test") && currentQuestionCount > 0) {
      const currentStep = Math.min(questionIndex + 1, currentQuestionCount);
      progressLabel = `${currentStep} / ${currentQuestionCount}`;
      progressRatio = currentStep / currentQuestionCount;
    }

    if (railSectionEl) {
      railSectionEl.textContent = isMixedFullTest ? assessmentTitle : section?.title || tr("Section");
    }
    if (railPhaseEl) {
      railPhaseEl.textContent = getRailPhaseLabel();
    }
    if (railProgressEl) {
      railProgressEl.textContent = progressLabel;
    }
    if (railProgressFillEl) {
      railProgressFillEl.style.width = `${Math.max(0, Math.min(progressRatio, 1)) * 100}%`;
    }
  };

  const showStage = (stage) => {
    if (stage === completeStage) player.classList.remove("mobile-focus");
    updateSkipPracticeButton();
    updateRail();
    allStages.forEach((node) => {
      if (!node) return;
      if (node === stage) {
        node.removeAttribute("hidden");
        if (player.classList.contains("mobile-focus")) player.scrollTop = 0;
        else if ((stage === questionStage || stage === contextStage) && window.matchMedia("(max-width: 700px)").matches) {
          stage.scrollIntoView({block: "start", behavior: "instant"});
        }
      } else {
        node.setAttribute("hidden", "");
      }
    });
  };

  const showFeedback = (message, type) => {
    if (!feedbackEl) return;
    feedbackEl.textContent = message;
    feedbackEl.className = `feedback-banner feedback-${type}`;
    feedbackEl.removeAttribute("hidden");
  };

  const hideFeedback = () => {
    if (!feedbackEl) return;
    feedbackEl.setAttribute("hidden", "");
    feedbackEl.textContent = "";
    feedbackEl.className = "feedback-banner";
  };

  const hideInlineFeedback = () => {
    if (!inlineFeedbackEl) return;
    inlineFeedbackEl.setAttribute("hidden", "");
    inlineFeedbackEl.textContent = "";
    inlineFeedbackEl.className = "section-inline-feedback full-test-inline-feedback";
  };

  const showInlineFeedback = (message, type) => {
    if (!inlineFeedbackEl) return;
    inlineFeedbackEl.textContent = message;
    inlineFeedbackEl.className = `section-inline-feedback full-test-inline-feedback feedback-${type}`;
    inlineFeedbackEl.removeAttribute("hidden");
  };

  const openEndModal = () => {
    if (!endModalEl) {
      return;
    }
    endModalEl.removeAttribute("hidden");
    document.body.classList.add("has-open-modal");
    endModalConfirmButton?.focus();
  };

  const closeEndModal = () => {
    if (!endModalEl) {
      return;
    }
    endModalEl.setAttribute("hidden", "");
    document.body.classList.remove("has-open-modal");
    endTestButton?.focus();
  };

  const updateTimer = () => {
    if (!timerEls.length) return;
    if (phase !== "test") {
      timerEls.forEach((timerEl) => {
        timerEl.setAttribute("hidden", "");
      });
      updateRail();
      return;
    }
    const minutes = Math.floor(remainingSeconds / 60);
    const seconds = remainingSeconds % 60;
    const totalSeconds = isMixedFullTest ? fullTestDurationSeconds : getCurrentSection()?.time_limit_seconds || 0;
    timerEls.forEach((timerEl) => {
      applyCountdownState(timerEl, remainingSeconds, totalSeconds);
      timerEl.removeAttribute("hidden");
      timerEl.textContent = `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
    });
    updateRail();
  };

  const stopTimer = () => {
    if (timerInterval) {
      window.clearInterval(timerInterval);
      timerInterval = null;
    }
  };

  const startTimer = () => {
    stopTimer();
    remainingSeconds = isMixedFullTest
      ? fullTestDurationSeconds
      : getCurrentSection()?.time_limit_seconds || 0;
    updateTimer();
    timerInterval = window.setInterval(() => {
      remainingSeconds -= 1;
      updateTimer();
      if (remainingSeconds <= 0) {
        finishPhase();
      }
    }, 1000);
  };

  const loadSectionRuntime = async (force = false) => {
    const section = getCurrentSection();
    if (!section) {
      throw new Error(tr("Could not load the current test section."));
    }
    if (!force && currentSectionRuntime?.section_id === section.section_id) {
      return currentSectionRuntime;
    }
    const params = new URLSearchParams({
      section_index: String(sectionIndex),
    });
    const response = await fetch(`${player.dataset.sectionUrl}?${params.toString()}`, {
      headers: {
        "X-Requested-With": "XMLHttpRequest",
      },
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || tr("Could not load the full test section."));
    }
    currentSectionRuntime = payload;
    return payload;
  };

  const loadMixedRuntime = async (force = false) => {
    if (!force && mixedRuntimeLoaded) {
      return mixedQuestions;
    }

    const sectionRuntimes = await Promise.all(
      sections.map(async (section, sourceSectionIndex) => {
        const params = new URLSearchParams({
          section_index: String(sourceSectionIndex),
        });
        const response = await fetch(`${player.dataset.sectionUrl}?${params.toString()}`, {
          headers: {
            "X-Requested-With": "XMLHttpRequest",
          },
        });
        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.detail || tr("Could not load {title}.", {title: section.title || tr("an assessment section")}));
        }
        return (payload.test_questions || []).map((question, sourceQuestionIndex) => ({
          ...question,
          source_section_id: section.section_id,
          source_question_index: sourceQuestionIndex,
        }));
      }),
    );

    mixedQuestions = orderMixedQuestions(sectionRuntimes, Number(player.dataset.attemptId || 1));
    mixedRuntimeLoaded = true;
    return mixedQuestions;
  };

  const renderQuestion = async () => {
    if (isMixedFullTest) {
      await loadMixedRuntime();
    } else {
      await loadSectionRuntime();
    }
    const questions = getActiveQuestions();
    if (questionIndex >= questions.length) {
      await finishPhase();
      return;
    }

    try {
      activeQuestion = questions[questionIndex];
      hideFeedback();
      hideInlineFeedback();
      if (contextEl) renderContext(contextEl, activeQuestion);
      if (questionEl) {
        questionEl.textContent = activeQuestion.question_text || activeQuestion.summary || "";
        renderComparison(questionEl, activeQuestion);
        renderCcatSpatialStimulus(questionEl, activeQuestion);
        renderQuestionTable(questionEl, activeQuestion);
      }
      if (optionsEl) {
        optionsEl.innerHTML = "";
        optionsEl.classList.toggle("ccat-spatial-answer-options", activeQuestion.context_kind === "ccat_spatial");
        (activeQuestion.options || []).forEach((option, optionIndex) => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "answer-option";
          renderCcatSpatialOption(button, activeQuestion, option, optionIndex);
          button.addEventListener("click", () => {
            const selected = String(option);
            const isCorrect = selected === String(activeQuestion.correct_answer || "");

            if (phase === "practice") {
              if (activeQuestion.context_kind === "letter_pairs") offerSpatialReplay(questionStage);
              recordPracticeItem(activeQuestion, selected);
              const answerButtons = Array.from(optionsEl.querySelectorAll(".answer-option"));
              answerButtons.forEach((node) => {
                node.disabled = true;
                node.classList.remove("is-selected-correct", "is-selected-wrong", "is-correct-answer");
              });
              answerButtons.forEach((node) => {
                const nodeValue = String(node.dataset.optionValue || node.textContent || "");
                if (nodeValue === selected) {
                  node.classList.add(isCorrect ? "is-selected-correct" : "is-selected-wrong");
                }
                if (nodeValue === String(activeQuestion.correct_answer || "")) {
                  node.classList.add("is-correct-answer");
                }
              });
              showInlineFeedback(isCorrect ? `${tr("Correct.")} ${practiceExplanation(activeQuestion)}` : wrongPracticeFeedback(activeQuestion, selected), isCorrect ? "correct" : "wrong");
              appendFeedbackContinue(inlineFeedbackEl, () => {
                hideInlineFeedback();
                questionIndex += 1;
                void renderQuestion();
              });
              return;
            }

            const answerSectionId = isMixedFullTest
              ? activeQuestion.source_section_id
              : getCurrentSection()?.section_id;
            const answerQuestionIndex = isMixedFullTest
              ? activeQuestion.source_question_index
              : questionIndex;
            const entry = getCurrentSectionAnswers(answerSectionId);
            const answerRow = { question_index: answerQuestionIndex, selected_option: selected };
            if (entry) {
              const existingIndex = entry.answers.findIndex((row) => row.question_index === answerQuestionIndex);
              if (existingIndex >= 0) {
                entry.answers[existingIndex] = answerRow;
              } else {
                entry.answers.push(answerRow);
              }
            }

            persistFullTestProgress();
            questionIndex += 1;
            void renderQuestion();
          });
          optionsEl.appendChild(button);
        });
      }
      if (activeQuestion.reveal_mode === "question_only" || ["pairs", "letter_pairs"].includes(activeQuestion.context_kind)) {
        showStage(questionStage);
      } else {
        showStage(contextStage);
      }
    } catch (error) {
      if (completeSummaryEl) {
        completeSummaryEl.textContent = error.message || tr("There was a problem loading the test question.");
      }
      showStage(completeStage);
      reportProblem(error.message || tr("There was a problem loading the test question."));
    }
  };

  const renderIntro = () => {
    const section = getCurrentSection();
    if (!section) {
      showStage(completeStage);
      return;
    }

    stopTimer();
    hideFeedback();
    updateTimer();

    if (isMixedFullTest) {
      if (titleEl) titleEl.textContent = assessmentTitle;
      if (descriptionEl) descriptionEl.textContent = fullTestDescription;
      if (instructionEl) {
        instructionEl.textContent = tr("Work quickly and accurately. Calculators are not permitted.");
      }
      if (phaseLabelEl) phaseLabelEl.textContent = tr("Full test");
      if (startButton) startButton.textContent = tr("Enter fullscreen and start {title}", {title: assessmentTitle});
    } else {
      if (titleEl) titleEl.textContent = section.title;
      if (descriptionEl) descriptionEl.textContent = section.description;
      if (instructionEl) instructionEl.textContent = section.instruction;
      if (phaseLabelEl) {
        phaseLabelEl.textContent = phase === "test-intro" ? tr("Timed test") : tr("Section intro");
      }
      if (startButton) startButton.textContent = tr("Enter fullscreen and start full test");
    }
    updateRail();
    showStage(introStage);
  };

  const renderFullscreenStage = () => {
    stopTimer();
    hideFeedback();
    updateTimer();
    showStage(fullscreenStage);
  };

  const startSectionPractice = async () => {
    hideFeedback();
    hideInlineFeedback();
    questionIndex = 0;
    phase = "practice";
    currentSectionRuntime = null;
    shouldAdvanceDirectlyToNextSection = false;
    updateEndTestButton();
    updateSkipPracticeButton();
    updateTimer();
    await loadSectionRuntime(true);
    await renderQuestion();
    await waitForNextPaint();
    await waitForNextPaint();
  };

  const startMixedTest = async () => {
    hideFeedback();
    hideInlineFeedback();
    sectionIndex = 0;
    questionIndex = 0;
    phase = "test";
    currentSectionRuntime = null;
    mixedQuestions = [];
    mixedRuntimeLoaded = false;
    shouldAdvanceDirectlyToNextSection = false;
    updateEndTestButton();
    updateSkipPracticeButton();
    await loadMixedRuntime(true);
    startTimer();
    await renderQuestion();
    await waitForNextPaint();
    await waitForNextPaint();
  };

  const submitCurrentSection = async () => {
    const section = getCurrentSection();
    if (!section?.section_id || !player.dataset.sectionSubmitUrl) {
      return;
    }
    const entry = getCurrentSectionAnswers();
    const response = await fetch(player.dataset.sectionSubmitUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getCookie("csrftoken"),
      },
      body: JSON.stringify({ section_id: section.section_id, answers: entry?.answers || [] }),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || tr("Could not save the completed section."));
    }
  };

  const finishPhase = async () => {
    stopTimer();
    if (isMixedFullTest && phase === "test") {
      await submitFullTest();
      return;
    }
    const section = getCurrentSection();
    if (!section) {
      showStage(completeStage);
      return;
    }

    if (phase === "practice") {
      phase = "test-intro";
      questionIndex = 0;
      shouldAdvanceDirectlyToNextSection = false;
      updateEndTestButton();
      updateSkipPracticeButton();
      if (sectionCompleteLabelEl) sectionCompleteLabelEl.textContent = tr("Practice complete");
      if (sectionCompleteTitleEl) sectionCompleteTitleEl.textContent = tr("{title} practice complete", {title: section.title});
      if (sectionCompleteCopyEl) sectionCompleteCopyEl.textContent = tr("Next, start the timed test for this section.");
      if (nextPhaseButton) nextPhaseButton.textContent = tr("Start timed test");
      showStage(sectionCompleteStage);
      return;
    }

    window.showPageLoader?.();
    try {
      await submitCurrentSection();
    } catch (error) {
      window.hidePageLoader?.();
      if (completeSummaryEl) {
        completeSummaryEl.textContent = error.message || tr("Could not save the completed section.");
      }
      showStage(completeStage);
      reportProblem(error.message || tr("Could not save the completed section."));
      return;
    }

    sectionIndex += 1;
    questionIndex = 0;
    currentSectionRuntime = null;
    if (sectionIndex >= sections.length) {
      await submitFullTest();
      return;
    }

    phase = "intro";
    shouldAdvanceDirectlyToNextSection = true;
    if (sectionCompleteLabelEl) sectionCompleteLabelEl.textContent = tr("Section complete");
    if (sectionCompleteTitleEl) sectionCompleteTitleEl.textContent = tr("{title} test complete", {title: section.title});
    if (sectionCompleteCopyEl) sectionCompleteCopyEl.textContent = tr("Continue directly into the next section practice flow.");
    if (nextPhaseButton) nextPhaseButton.textContent = tr("Next section");
    showStage(sectionCompleteStage);
    window.hidePageLoader?.();
  };

  const startFullTestFromButton = async (button, failureMessage, stagedStart) => {
    window.setButtonLoading?.(button);
    window.showPageLoader?.();
    try {
      const enteredFullscreen = await requestFullscreenFor(player);
      if (!enteredFullscreen) {
        showFeedback(failureMessage, "wrong");
        return;
      }
      if (isMixedFullTest) {
        await startMixedTest();
      } else {
        await stagedStart();
      }
    } catch (error) {
      player.classList.remove("mobile-focus");
      showFeedback(error.message || tr("The test could not be loaded. Please try again."), "wrong");
      reportProblem(error.message || tr("The test could not be loaded. Please try again."));
    } finally {
      window.clearButtonLoading?.(button);
      window.hidePageLoader?.();
    }
  };

  startButton?.addEventListener("click", async () => {
    await startFullTestFromButton(
      startButton,
      tr("Fullscreen is required to start the full test."),
      startSectionPractice,
    );
  });

  fullscreenStartButton?.addEventListener("click", async () => {
    await startFullTestFromButton(
      fullscreenStartButton,
      tr("Fullscreen is required to start timed test mode."),
      async () => {
        hideFeedback();
        questionIndex = 0;
        phase = "test";
        currentSectionRuntime = null;
        updateEndTestButton();
        await loadSectionRuntime(true);
        startTimer();
        await renderQuestion();
        await waitForNextPaint();
        await waitForNextPaint();
      },
    );
  });

  nextPhaseButton?.addEventListener("click", async () => {
    window.setButtonLoading?.(nextPhaseButton);
    if (phase === "test-intro") {
      if (document.fullscreenElement || player.classList.contains("mobile-focus")) {
        questionIndex = 0;
        phase = "test";
        currentSectionRuntime = null;
        updateEndTestButton();
        window.showPageLoader?.();
        await loadSectionRuntime(true);
        startTimer();
        await renderQuestion();
        await waitForNextPaint();
        await waitForNextPaint();
        window.clearButtonLoading?.(nextPhaseButton);
        window.hidePageLoader?.();
        return;
      }
      window.clearButtonLoading?.(nextPhaseButton);
      renderFullscreenStage();
      return;
    }
    if (shouldAdvanceDirectlyToNextSection) {
      window.showPageLoader?.();
      if (!document.fullscreenElement) {
        const enteredFullscreen = await requestFullscreenFor(player);
        if (!enteredFullscreen) {
          window.clearButtonLoading?.(nextPhaseButton);
          window.hidePageLoader?.();
          showFeedback(tr("Fullscreen is required to continue into the next section."), "wrong");
          return;
        }
      }
      await startSectionPractice();
      window.clearButtonLoading?.(nextPhaseButton);
      window.hidePageLoader?.();
      return;
    }
    updateEndTestButton();
    updateSkipPracticeButton();
    window.clearButtonLoading?.(nextPhaseButton);
    renderIntro();
  });

  skipPracticeButton?.addEventListener("click", async () => {
    if (phase !== "practice") {
      return;
    }
    window.setButtonLoading?.(skipPracticeButton);
    window.showPageLoader?.();
    hideFeedback();
    questionIndex += 1;
    await renderQuestion();
    await waitForNextPaint();
    window.clearButtonLoading?.(skipPracticeButton);
    window.hidePageLoader?.();
  });

  contextStage?.addEventListener("click", () => {
    showStage(questionStage);
  });

  async function submitFullTest() {
    if (isSubmitting) {
      return;
    }
    isSubmitting = true;
    stopTimer();
    hideFeedback();
    if (!player.dataset.submitUrl) {
      showStage(completeStage);
      return;
    }

    try {
      window.showPageLoader?.();
      const response = await fetch(player.dataset.submitUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCookie("csrftoken"),
        },
        body: JSON.stringify({ sections: collectedTestAnswers }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || tr("Submission failed."));
      }
      if (completeSummaryEl) {
        const breakdown = (result.section_scores || [])
          .map((item) => `${item.section_type}: ${item.score}`)
          .join(" | ");
        completeSummaryEl.textContent = `${tr("Final score: {score}.", {score: result.overall_score})} ${breakdown}`;
      }
      if (result.results_url) {
        window.location.assign(result.results_url);
        return;
      }
      if (player.dataset.dashboardUrl) {
        window.location.assign(player.dataset.dashboardUrl);
        return;
      }
    } catch (error) {
      window.hidePageLoader?.();
      if (completeSummaryEl) {
        completeSummaryEl.textContent = error.message || tr("There was a problem submitting the test.");
      }
      reportProblem(error.message || tr("There was a problem submitting the test."));
      isSubmitting = false;
    }

    showStage(completeStage);
  }

  endTestButton?.addEventListener("click", () => {
    openEndModal();
  });

  endModalCancelButton?.addEventListener("click", () => {
    closeEndModal();
  });

  endModalEl?.addEventListener("click", (event) => {
    if (event.target === endModalEl) {
      closeEndModal();
    }
  });

  endModalConfirmButton?.addEventListener("click", () => {
    closeEndModal();
    window.setButtonLoading?.(endTestButton);
    window.showPageLoader?.();
    void submitFullTest().finally(() => {
      window.clearButtonLoading?.(endTestButton);
    });
  });

  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && endModalEl && !endModalEl.hasAttribute("hidden")) {
      closeEndModal();
    }
  });

  window.addEventListener("beforeunload", () => {
    if (isSubmitting || !player.dataset.progressUrl || phase === "complete") return;
    fetch(player.dataset.progressUrl, {
      method: "POST",
      keepalive: true,
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getCookie("csrftoken"),
      },
      body: JSON.stringify({ sections: collectedTestAnswers }),
    });
  });

  renderIntro();
  updateRail();
}

function inferCcatSpatialPresentation(item) {
  const question = String(item.question_text || item.summary || "").toLowerCase();
  if (question.includes("rotate")) {
    return {
      stimulus: [
        { shape: "triangle", rotation: 0 },
        { shape: "triangle", rotation: 90 },
        { shape: "triangle", rotation: 180 },
        { shape: "missing" },
      ],
      options: [0, 90, 180, 270].map((rotation, index) => ({
        value: String((item.options || [])[index] || ""),
        shape: "triangle",
        rotation,
      })),
    };
  }
  if (question.includes("mirror")) {
    return {
      stimulus: [
        { shape: "split_square", fill: "left" },
        { shape: "mirror_axis" },
        { shape: "missing" },
      ],
      options: ["left", "right", "top", "bottom"].map((fill, index) => ({
        value: String((item.options || [])[index] || ""),
        shape: "split_square",
        fill,
      })),
    };
  }
  return {
    stimulus: [3, 4, 5].map((sides) => ({ shape: "polygon", sides })).concat({ shape: "missing" }),
    options: [3, 4, 5, 6].map((sides, index) => ({
      value: String((item.options || [])[index] || ""),
      shape: "polygon",
      sides,
    })),
  };
}

function getCcatSpatialPresentation(item) {
  const fallback = inferCcatSpatialPresentation(item);
  return {
    stimulus:
      Array.isArray(item.spatial_stimulus) && item.spatial_stimulus.length
        ? item.spatial_stimulus
        : fallback.stimulus,
    options:
      Array.isArray(item.option_visuals) && item.option_visuals.length
        ? item.option_visuals
        : fallback.options,
  };
}

function polygonPoints(sides, radius = 31) {
  const safeSides = Math.max(3, Math.min(8, Number(sides) || 3));
  return Array.from({ length: safeSides }, (_, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / safeSides;
    return `${50 + radius * Math.cos(angle)},${50 + radius * Math.sin(angle)}`;
  }).join(" ");
}

function renderCcatSpatialSvg(spec = {}) {
  const svgNS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("class", "ccat-spatial-svg");
  svg.setAttribute("aria-hidden", "true");

  const shape = String(spec.shape || "missing");
  if (shape === "missing") {
    const circle = document.createElementNS(svgNS, "circle");
    circle.setAttribute("cx", "50");
    circle.setAttribute("cy", "50");
    circle.setAttribute("r", "29");
    circle.setAttribute("class", "ccat-spatial-missing-ring");
    const text = document.createElementNS(svgNS, "text");
    text.setAttribute("x", "50");
    text.setAttribute("y", "64");
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("class", "ccat-spatial-missing-text");
    text.textContent = "?";
    svg.append(circle, text);
    return svg;
  }

  if (shape === "mirror_axis") {
    const line = document.createElementNS(svgNS, "line");
    const horizontal = spec.orientation === "horizontal";
    line.setAttribute("x1", horizontal ? "12" : "50");
    line.setAttribute("y1", horizontal ? "50" : "12");
    line.setAttribute("x2", horizontal ? "88" : "50");
    line.setAttribute("y2", horizontal ? "50" : "88");
    line.setAttribute("class", "ccat-spatial-mirror-axis");
    svg.appendChild(line);
    return svg;
  }

  if (shape === "split_square") {
    const fill = String(spec.fill || "left");
    const filled = document.createElementNS(svgNS, "rect");
    const fillRects = {
      left: [20, 20, 30, 60],
      right: [50, 20, 30, 60],
      top: [20, 20, 60, 30],
      bottom: [20, 50, 60, 30],
    };
    const [x, y, width, height] = fillRects[fill] || fillRects.left;
    filled.setAttribute("x", String(x));
    filled.setAttribute("y", String(y));
    filled.setAttribute("width", String(width));
    filled.setAttribute("height", String(height));
    filled.setAttribute("class", "ccat-spatial-shape-fill");
    const outline = document.createElementNS(svgNS, "rect");
    outline.setAttribute("x", "20");
    outline.setAttribute("y", "20");
    outline.setAttribute("width", "60");
    outline.setAttribute("height", "60");
    outline.setAttribute("class", "ccat-spatial-shape-outline");
    svg.append(filled, outline);
    return svg;
  }

  if (shape === "symbol_box") {
    const box = document.createElementNS(svgNS, "rect");
    box.setAttribute("x", "8"); box.setAttribute("y", "8"); box.setAttribute("width", "84"); box.setAttribute("height", "84");
    box.setAttribute("class", "ccat-spatial-shape-outline"); svg.appendChild(box);
    const positions = { top_left: [28, 28], top_right: [72, 28], bottom_left: [28, 72], bottom_right: [72, 72], center: [50, 50] };
    const sideMap = { triangle: 3, square: 4, diamond: 4, pentagon: 5, hexagon: 6, octagon: 8 };
    (Array.isArray(spec.marks) ? spec.marks : []).forEach((mark) => {
      const [cx, cy] = positions[mark.position] || positions.center;
      const markShape = String(mark.shape || "circle");
      if (markShape === "circle") {
        const circle = document.createElementNS(svgNS, "circle"); circle.setAttribute("cx", String(cx)); circle.setAttribute("cy", String(cy)); circle.setAttribute("r", "9");
        circle.setAttribute("class", mark.filled ? "ccat-spatial-shape-fill" : "ccat-spatial-shape-outline"); svg.appendChild(circle); return;
      }
      if (markShape === "star") {
        const points = Array.from({ length: 10 }, (_, index) => {
          const angle = -Math.PI / 2 + index * Math.PI / 5; const radius = index % 2 ? 4.5 : 10;
          return `${cx + radius * Math.cos(angle)},${cy + radius * Math.sin(angle)}`;
        }).join(" ");
        const star = document.createElementNS(svgNS, "polygon"); star.setAttribute("points", points); star.setAttribute("class", mark.filled ? "ccat-spatial-shape-fill" : "ccat-spatial-shape-outline"); svg.appendChild(star); return;
      }
      const sides = sideMap[markShape] || 3;
      const points = Array.from({ length: sides }, (_, index) => {
        const angle = -Math.PI / 2 + index * 2 * Math.PI / sides; const radius = 10;
        return `${cx + radius * Math.cos(angle)},${cy + radius * Math.sin(angle)}`;
      }).join(" ");
      const polygon = document.createElementNS(svgNS, "polygon"); polygon.setAttribute("points", points); polygon.setAttribute("class", mark.filled ? "ccat-spatial-shape-fill" : "ccat-spatial-shape-outline");
      if (markShape === "diamond") polygon.setAttribute("transform", `rotate(45 ${cx} ${cy})`);
      svg.appendChild(polygon);
    });
    return svg;
  }

  const group = document.createElementNS(svgNS, "g");
  const scale = Math.max(0.35, Math.min(1, Number(spec.scale) || 1));
  const shapeRotation = Number(spec.rotation) || 0;
  if (scale !== 1 || shapeRotation) group.setAttribute("transform", `${shapeRotation ? `rotate(${shapeRotation} 50 50) ` : ""}${scale !== 1 ? `translate(50 50) scale(${scale}) translate(-50 -50)` : ""}`);

  if (shape === "circle_dot") {
    const outline = document.createElementNS(svgNS, "circle");
    outline.setAttribute("cx", "50"); outline.setAttribute("cy", "50"); outline.setAttribute("r", "31");
    outline.setAttribute("class", "ccat-spatial-shape-outline");
    const positions = { top: [50, 30], right: [70, 50], bottom: [50, 70], left: [30, 50] };
    const [cx, cy] = positions[String(spec.position)] || positions.top;
    const dot = document.createElementNS(svgNS, "circle");
    dot.setAttribute("cx", String(cx)); dot.setAttribute("cy", String(cy)); dot.setAttribute("r", "8");
    dot.setAttribute("class", "ccat-spatial-shape-fill");
    group.append(outline, dot); svg.appendChild(group); return svg;
  }

  if (shape === "dot_grid") {
    const count = Math.max(1, Math.min(9, Number(spec.count) || 1));
    const positions = [30, 50, 70];
    positions.forEach((y) => positions.forEach((x) => {
      const index = positions.indexOf(y) * 3 + positions.indexOf(x);
      if (index >= count) return;
      const dot = document.createElementNS(svgNS, "circle");
      dot.setAttribute("cx", String(x)); dot.setAttribute("cy", String(y)); dot.setAttribute("r", "7");
      dot.setAttribute("class", "ccat-spatial-shape-fill"); group.appendChild(dot);
    }));
    svg.appendChild(group); return svg;
  }

  if (shape === "quadrant_square") {
    const rects = { top_left: [20, 20], top_right: [50, 20], bottom_left: [20, 50], bottom_right: [50, 50] };
    const [x, y] = rects[String(spec.fill)] || rects.top_left;
    const filled = document.createElementNS(svgNS, "rect");
    filled.setAttribute("x", String(x)); filled.setAttribute("y", String(y)); filled.setAttribute("width", "30"); filled.setAttribute("height", "30");
    filled.setAttribute("class", "ccat-spatial-shape-fill");
    const outline = document.createElementNS(svgNS, "rect");
    outline.setAttribute("x", "20"); outline.setAttribute("y", "20"); outline.setAttribute("width", "60"); outline.setAttribute("height", "60"); outline.setAttribute("class", "ccat-spatial-shape-outline");
    const vertical = document.createElementNS(svgNS, "line"); vertical.setAttribute("x1", "50"); vertical.setAttribute("y1", "20"); vertical.setAttribute("x2", "50"); vertical.setAttribute("y2", "80"); vertical.setAttribute("class", "ccat-spatial-shape-outline");
    const horizontal = document.createElementNS(svgNS, "line"); horizontal.setAttribute("x1", "20"); horizontal.setAttribute("y1", "50"); horizontal.setAttribute("x2", "80"); horizontal.setAttribute("y2", "50"); horizontal.setAttribute("class", "ccat-spatial-shape-outline");
    group.append(filled, outline, vertical, horizontal); svg.appendChild(group); return svg;
  }

  if (shape === "bars") {
    const count = Math.max(1, Math.min(5, Number(spec.count) || 1));
    const horizontal = spec.orientation === "horizontal";
    for (let index = 0; index < count; index += 1) {
      const line = document.createElementNS(svgNS, "line");
      const offset = 50 + (index - (count - 1) / 2) * 15;
      line.setAttribute("x1", horizontal ? "22" : String(offset)); line.setAttribute("y1", horizontal ? String(offset) : "22");
      line.setAttribute("x2", horizontal ? "78" : String(offset)); line.setAttribute("y2", horizontal ? String(offset) : "78");
      line.setAttribute("class", "ccat-spatial-shape-outline"); group.appendChild(line);
    }
    svg.appendChild(group); return svg;
  }

  if (["plus", "cross", "l_shape", "chevron"].includes(shape)) {
    const line = (x1, y1, x2, y2) => {
      const segment = document.createElementNS(svgNS, "line");
      segment.setAttribute("x1", String(x1)); segment.setAttribute("y1", String(y1)); segment.setAttribute("x2", String(x2)); segment.setAttribute("y2", String(y2)); segment.setAttribute("class", "ccat-spatial-shape-outline"); group.appendChild(segment);
    };
    if (shape === "plus") { line(50, 20, 50, 80); line(20, 50, 80, 50); }
    if (shape === "cross") { line(25, 25, 75, 75); line(75, 25, 25, 75); }
    if (shape === "l_shape") { line(30, 20, 30, 72); line(30, 72, 78, 72); }
    if (shape === "chevron") { line(25, 28, 50, 55); line(50, 55, 75, 28); }
    svg.appendChild(group); return svg;
  }

  if (shape === "star") {
    const points = Array.from({ length: 10 }, (_, index) => {
      const angle = -Math.PI / 2 + index * Math.PI / 5;
      const radius = index % 2 ? 15 : 32;
      return `${50 + radius * Math.cos(angle)},${50 + radius * Math.sin(angle)}`;
    }).join(" ");
    const star = document.createElementNS(svgNS, "polygon"); star.setAttribute("points", points); star.setAttribute("class", "ccat-spatial-shape-outline"); group.appendChild(star); svg.appendChild(group); return svg;
  }

  if (shape === "arrow" || shape === "kite" || shape === "trapezoid") {
    const points = {
      arrow: "50,16 82,50 64,50 64,82 36,82 36,50 18,50",
      kite: "50,15 75,50 50,85 32,50",
      trapezoid: "30,22 70,22 82,78 18,78",
    };
    const polygon = document.createElementNS(svgNS, "polygon"); polygon.setAttribute("points", points[shape]); polygon.setAttribute("class", "ccat-spatial-shape-outline"); group.appendChild(polygon); svg.appendChild(group); return svg;
  }

  if (shape === "circle") {
    const circle = document.createElementNS(svgNS, "circle");
    circle.setAttribute("cx", "50"); circle.setAttribute("cy", "50"); circle.setAttribute("r", "31");
    circle.setAttribute("class", "ccat-spatial-shape-outline");
    group.appendChild(circle); svg.appendChild(group); return svg;
  }

  const polygon = document.createElementNS(svgNS, "polygon");
  const sideMap = { triangle: 3, square: 4, diamond: 4, pentagon: 5, hexagon: 6, octagon: 8 };
  const sides = sideMap[shape] || spec.sides;
  polygon.setAttribute("points", polygonPoints(sides));
  polygon.setAttribute("class", "ccat-spatial-shape-outline");
  const rotation = shape === "diamond" ? 45 : 0;
  if (rotation) polygon.setAttribute("transform", `rotate(${rotation} 50 50)`);
  group.appendChild(polygon);
  svg.appendChild(group);
  return svg;
}

function renderCcatSpatialStimulus(questionEl, item) {
  const shell = questionEl?.parentElement;
  if (!shell) return;
  shell.querySelector("[data-ccat-spatial-stimulus]")?.remove();
  shell.classList.toggle("is-ccat-spatial", item.context_kind === "ccat_spatial");
  if (item.context_kind !== "ccat_spatial") return;

  const stimulus = document.createElement("div");
  stimulus.className = "ccat-spatial-stimulus";
  const isMatrix = item.spatial_stimulus_layout === "matrix";
  stimulus.classList.toggle("ccat-spatial-matrix", isMatrix);
  stimulus.dataset.ccatSpatialStimulus = "";
  stimulus.setAttribute("aria-label", "Spatial pattern to complete");
  getCcatSpatialPresentation(item).stimulus.forEach((spec, index, values) => {
    const cell = document.createElement("div");
    cell.className = "ccat-spatial-stimulus-cell";
    cell.appendChild(renderCcatSpatialSvg(spec));
    stimulus.appendChild(cell);
    if (!isMatrix && index < values.length - 1) {
      const arrow = document.createElement("span");
      arrow.className = "ccat-spatial-sequence-arrow";
      arrow.textContent = "→";
      arrow.setAttribute("aria-hidden", "true");
      stimulus.appendChild(arrow);
    }
  });
  shell.insertBefore(stimulus, questionEl);
}

function orderMixedQuestions(sectionRuntimes, attemptId) {
  const blocks = [];
  sectionRuntimes.forEach((questions) => {
    let block = null;
    questions.forEach((question) => {
      const caseId = question.case_study?.id;
      if (caseId && block?.caseId === caseId) {
        block.questions.push(question);
      } else {
        block = {caseId, questions: [question]};
        blocks.push(block);
      }
    });
  });
  let state = attemptId >>> 0;
  for (let i = blocks.length - 1; i > 0; i -= 1) {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    const j = state % (i + 1);
    [blocks[i], blocks[j]] = [blocks[j], blocks[i]];
  }
  return blocks.flatMap((block) => block.questions);
}

function renderDataChart(spec) {
  const figure = document.createElement("figure");
  figure.className = "question-bar-chart data-chart";
  const caption = document.createElement("figcaption");
  caption.textContent = spec.title || "Question chart";
  figure.appendChild(caption);
  const labels = Array.isArray(spec.labels) ? spec.labels.map(String) : [];
  const values = (Array.isArray(spec.values) ? spec.values : []).map((v) => Number.isFinite(Number(v)) ? Number(v) : 0);
  const series = spec.type === "stacked" && Array.isArray(spec.series) ? spec.series : [{name: "Value", values}];
  if (spec.type === "line") {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 640 250");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `${spec.title}. ${labels.map((label, i) => `${label}: ${values[i]}`).join("; ")}`);
    const low = Math.min(0, ...values), high = Math.max(1, ...values);
    const y = (value) => 210 - (value - low) / (high - low) * 175;
    const x = (i) => 65 + i * 520 / Math.max(1, labels.length - 1);
    const axis = document.createElementNS(ns, "line");
    axis.setAttribute("x1", "55"); axis.setAttribute("x2", "605"); axis.setAttribute("y1", y(0)); axis.setAttribute("y2", y(0)); axis.setAttribute("stroke", "currentColor");
    svg.appendChild(axis);
    const path = document.createElementNS(ns, "polyline");
    path.setAttribute("points", values.map((value, i) => `${x(i)},${y(value)}`).join(" "));
    path.setAttribute("fill", "none"); path.style.stroke = "var(--teal)"; path.setAttribute("stroke-width", "3");
    svg.appendChild(path);
    labels.forEach((label, i) => {
      const dot = document.createElementNS(ns, "circle");
      dot.setAttribute("cx", x(i)); dot.setAttribute("cy", y(values[i])); dot.setAttribute("r", "4"); dot.style.fill = "var(--teal)";
      const number = document.createElementNS(ns, "text");
      number.setAttribute("x", x(i)); number.setAttribute("y", y(values[i]) - 12); number.setAttribute("text-anchor", "middle"); number.textContent = (typeof formatDisplayNumber === "function" ? formatDisplayNumber(values[i]) : String(values[i]));
      const text = document.createElementNS(ns, "text");
      text.setAttribute("x", x(i)); text.setAttribute("y", "237"); text.setAttribute("text-anchor", "middle"); text.textContent = label;
      svg.append(dot, number, text);
    });
    figure.appendChild(svg);
  } else if (spec.type === "stacked") {
    const totals = labels.map((_label, i) => series.reduce((sum, s) => sum + Math.max(0, Number(s.values[i]) || 0), 0));
    const maximum = Math.max(1, ...totals);
    const colors = ["#2563eb", "#d97706", "#059669", "#7c3aed"];
    const legend = document.createElement("p");
    legend.textContent = series.map((s) => s.name).join(" · ");
    figure.appendChild(legend);
    labels.forEach((label, i) => {
      const row = document.createElement("div");
      const name = document.createElement("p"); name.textContent = `${label}: total ${(typeof formatDisplayNumber === "function" ? formatDisplayNumber(totals[i]) : String(totals[i]))}`;
      const track = document.createElement("div"); track.className = "chart-stacked-track";
      series.forEach((s, j) => {
        const value = Math.max(0, Number(s.values[i]) || 0);
        const bar = document.createElement("span");
        bar.style.width = `${value / maximum * 100}%`; bar.style.backgroundColor = colors[j % colors.length];
        bar.textContent = (typeof formatDisplayNumber === "function" ? formatDisplayNumber(value) : String(value)); bar.title = `${s.name}: ${value}`; bar.setAttribute("aria-label", `${s.name}: ${value}`);
        track.appendChild(bar);
      });
      row.append(name, track); figure.appendChild(row);
    });
  } else {
    const maximum = Math.max(1, ...values.map(Math.abs));
    if (values.some((v) => v < 0)) {
      const note = document.createElement("p"); note.textContent = "Bar lengths show magnitude; labels retain positive and negative signs."; figure.appendChild(note);
    }
    labels.forEach((label, i) => {
      const row = document.createElement("div");
      const name = document.createElement("span"); name.textContent = `${label}: ${(typeof formatDisplayNumber === "function" ? formatDisplayNumber(values[i]) : String(values[i]))}`;
      const bar = document.createElement("span"); bar.className = "question-chart-bar"; bar.style.width = `${Math.abs(values[i]) / maximum * 100}%`; bar.setAttribute("aria-hidden", "true");
      row.append(name, bar); figure.appendChild(row);
    });
  }
  const details = document.createElement("details");
  const summary = document.createElement("summary"); summary.textContent = "Exact chart values";
  const table = document.createElement("table");
  const header = document.createElement("tr");
  ["Period / category", ...series.map((s) => s.name)].forEach((name) => { const th = document.createElement("th"); th.scope = "col"; th.textContent = name; header.appendChild(th); });
  const head = document.createElement("thead"); head.appendChild(header); table.appendChild(head);
  const body = document.createElement("tbody");
  labels.forEach((label, i) => {
    const row = document.createElement("tr");
    [label, ...series.map((s) => s.values[i])].forEach((value, j) => { const cell = document.createElement(j ? "td" : "th"); if (!j) cell.scope = "row"; cell.textContent = String(value); row.appendChild(cell); }); body.appendChild(row);
  });
  table.appendChild(body); details.append(summary, table); figure.appendChild(details);
  return figure;
}

function renderItemReporting(shell, item) {
  shell.querySelector("[data-item-report]")?.remove();
  item.displayedAt = performance.now();
  if (!item.report_token) return;
  const details = document.createElement("details"); details.dataset.itemReport = ""; details.className = "item-report";
  const summary = document.createElement("summary"); summary.textContent = tr("Report a question issue");
  const reason = document.createElement("select"); reason.setAttribute("aria-label", tr("Issue type"));
  [["ambiguous", tr("Ambiguous wording")], ["answer", tr("Answer key")], ["display", tr("Display problem")], ["other", tr("Other")]].forEach(([value, label]) => { const option = document.createElement("option"); option.value = value; option.textContent = label; reason.appendChild(option); });
  const text = document.createElement("textarea"); text.maxLength = 2000; text.setAttribute("aria-label", tr("Describe the issue"));
  const button = document.createElement("button"); button.type = "button"; button.textContent = tr("Send issue for review");
  const status = document.createElement("p"); status.setAttribute("role", "status");
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const response = await fetch("/api/tests/item-events/", {method: "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken")}, body: JSON.stringify({action: "report", token: item.report_token, reason: reason.value, detail: text.value})});
      if (!response.ok || response.redirected) throw new Error(tr("Could not send the report. Sign in and retry."));
      status.textContent = tr("Saved for editorial review.");
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  });
  details.append(summary, reason, text, button, status); shell.appendChild(details);
}

function recordPracticeItem(item, answer) {
  if (!item.report_token) return;
  void fetch("/api/tests/item-events/", {method: "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken")}, body: JSON.stringify({action: "answer", token: item.report_token, answer, response_ms: Math.max(0, Math.round(performance.now() - (item.displayedAt || performance.now())))})}).catch(() => {});
}

function renderQuestionTable(questionEl, item) {
  const shell = questionEl.parentElement;
  renderItemReporting(shell, item);
  shell.querySelector("[data-question-table]")?.remove();
  if (!item.data_table && !item.case_study && !item.chart) return;
  const wrapper = document.createElement("div");
  wrapper.dataset.questionTable = "";
  wrapper.className = "question-data-table";
  if (item.case_study) {
    const heading = document.createElement("h3");
    heading.textContent = `${item.case_study.title} · ${item.case_study.question_index}/${item.case_study.question_total}`;
    const background = document.createElement("p");
    background.textContent = item.case_study.background;
    wrapper.append(heading, background);
  }
  if (item.chart) wrapper.appendChild(renderDataChart(item.chart));
  if (item.instruction) {
    const instruction = document.createElement("p");
    instruction.className = "muted";
    instruction.textContent = item.instruction;
    wrapper.appendChild(instruction);
  }
  if (!item.data_table) {
    shell.insertBefore(wrapper, questionEl);
    return;
  }
  const table = document.createElement("table");
  const caption = document.createElement("caption");
  caption.textContent = item.data_table.caption || "Question data";
  table.appendChild(caption);
  const head = document.createElement("thead");
  const headings = document.createElement("tr");
  (item.data_table.columns || []).forEach((heading) => {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = String(heading);
    headings.appendChild(cell);
  });
  head.appendChild(headings);
  table.appendChild(head);
  const body = document.createElement("tbody");
  (item.data_table.rows || []).forEach((row) => {
    const tr = document.createElement("tr");
    row.forEach((value, index) => {
      const cell = document.createElement(index === 0 ? "th" : "td");
      if (index === 0) cell.scope = "row";
      cell.textContent = index === 0 ? String(value) : formatDisplayNumber(value);
      tr.appendChild(cell);
    });
    body.appendChild(tr);
  });
  table.appendChild(body);
  wrapper.appendChild(table);
  shell.insertBefore(wrapper, questionEl);
}

function renderCcatSpatialOption(button, item, option, optionIndex) {
  const value = String(option);
  button.dataset.optionValue = value;
  if (item.context_kind !== "ccat_spatial") {
    button.textContent = formatDisplayNumber(value);
    appendOptionKeyHint(button, optionIndex);
    return;
  }
  const spec = getCcatSpatialPresentation(item).options[optionIndex];
  button.classList.add("ccat-spatial-answer-option");
  button.setAttribute("aria-label", tr("Option {n}", {n: optionIndex + 1}));
  button.appendChild(renderCcatSpatialSvg(spec || { shape: "missing" }));
  appendOptionKeyHint(button, optionIndex);
}

function appendOptionKeyHint(button, optionIndex) {
  if (optionIndex > 8) return;
  const hint = document.createElement("span");
  hint.className = "option-key";
  hint.setAttribute("aria-hidden", "true");
  hint.textContent = String(optionIndex + 1);
  button.appendChild(hint);
}

// Adds thousands separators to large plain numbers (133000 -> 133,000) for
// display only. Short numbers and anything that is not a plain number (years
// in labels, ranges, units) are left exactly as authored.
function formatDisplayNumber(value) {
  const text = String(value).trim();
  if (!/^-?\d{5,}(\.\d+)?$/.test(text)) return String(value);
  const [whole, fraction] = text.split(".");
  const grouped = Number(whole).toLocaleString("en-US");
  return fraction === undefined ? grouped : `${grouped}.${fraction}`;
}

// Countdown pill: a small ring that drains with the remaining time and turns
// amber in the final stretch. Pass remaining = null to show the neutral pill.
function applyCountdownState(timerEl, remaining, total) {
  if (!timerEl) return;
  if (remaining === null || !total) {
    timerEl.classList.remove("is-countdown", "is-low");
    timerEl.style.removeProperty("--timer-pct");
    return;
  }
  const pct = Math.max(0, Math.min(100, (remaining / total) * 100));
  timerEl.classList.add("is-countdown");
  timerEl.classList.toggle("is-low", remaining <= Math.max(10, total * 0.1));
  timerEl.style.setProperty("--timer-pct", pct.toFixed(1));
  timerEl.setAttribute("aria-label", tr("{minutes} minutes {seconds} seconds left", {minutes: Math.floor(remaining / 60), seconds: remaining % 60}));
}

// Keyboard: 1-9 picks an answer, Enter/Space reveals the question or moves on.
function initPlayerKeyboardShortcuts() {
  const isVisible = (el) => el && !el.closest("[hidden]") && el.getClientRects().length > 0;
  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
    const target = event.target;
    if (target instanceof HTMLElement && target.closest("input, textarea, select, [contenteditable='true']")) return;
    const player = document.querySelector("[data-test-player], [data-full-test-player]");
    if (!player) return;

    if (/^[1-9]$/.test(event.key)) {
      const options = Array.from(player.querySelectorAll(".answer-option")).filter(isVisible);
      const option = options[Number(event.key) - 1];
      if (option && !option.disabled) {
        event.preventDefault();
        option.click();
      }
      return;
    }

    if (event.key !== "Enter" && event.key !== " ") return;
    if (target instanceof HTMLButtonElement || target instanceof HTMLAnchorElement) return;
    const continueButton = Array.from(player.querySelectorAll(".feedback-continue")).find(isVisible);
    if (continueButton) {
      event.preventDefault();
      continueButton.click();
      return;
    }
    const reveal = Array.from(player.querySelectorAll(".reveal-question-button")).find(isVisible);
    if (reveal) {
      event.preventDefault();
      reveal.click();
    }
  });
}

function appendFeedbackContinue(container, onContinue) {
  if (!container) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button button-small feedback-continue";
  button.textContent = tr("Next question ");
  const key = document.createElement("kbd");
  key.setAttribute("aria-hidden", "true");
  key.textContent = "Enter";
  button.appendChild(key);
  button.addEventListener("click", onContinue, { once: true });
  container.appendChild(button);
}

function practiceExplanation(item) {
  if (item.explanation) return String(item.explanation);
  const kind = String(item.context_kind || "");
  if (kind === "pairs") return tr("Count only pairs whose letters match apart from upper- and lower-case.");
  if (kind === "numbers") return tr("Order the three values, identify the middle one, then compare each outer value's distance from it.");
  if (kind === "words") return tr("Find the relationship shared by two words; choose the third word that does not fit that relationship.");
  if (kind === "letter_pairs") return tr("A figure can be rotated and still match, but a mirror image reverses its handedness.");
  if (kind === "statements") return tr("Use the comparison statement to determine the relationship before choosing the named person or thing.");
  if (kind === "ccat_spatial") return tr("Check every visual property—shape, position, count, fill, and rotation—before selecting an option.");
  return tr("Re-read the condition and eliminate any option that does not satisfy every part of it.");
}

function wrongPracticeFeedback(item, selected) {
  const correct = String(item.correct_answer || "");
  return `${tr("Wrong: “{selected}” does not satisfy the rule.", {selected})} ${practiceExplanation(item)} ${tr("The correct answer is {correct}.", {correct})}`;
}

// Spatial and perceptual speed are comparison tasks. Keep the stimulus visible
// alongside the choices. Reasoning retains its two-stage memory prompt.
function renderComparison(heading, item) {
  const shell = heading.parentElement;
  shell.querySelector("[data-comparison]")?.remove();
  if (!["letter_pairs", "pairs"].includes(item.context_kind)) return;
  const panel = document.createElement("div");
  panel.dataset.comparison = item.context_kind;
  renderContext(panel, {...item, instruction: ""});
  heading.after(panel);
}

function drawSpatialFigure(points) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("class", "shape-svg");
  svg.setAttribute("aria-hidden", "true");
  const line = document.createElementNS(ns, "polyline");
  line.setAttribute("points", points.map(point => point.join(",")).join(" "));
  line.setAttribute("fill", "none");
  line.setAttribute("stroke", "currentColor");
  line.setAttribute("stroke-width", "8");
  line.setAttribute("stroke-linecap", "round");
  line.setAttribute("stroke-linejoin", "round");
  svg.append(line);
  return svg;
}

function offerSpatialReplay(root) {
  const pairs = root.querySelector(".spatial-pairs-wrap");
  if (!pairs || root.querySelector(".spatial-replay")) return;
  const replay = document.createElement("button");
  replay.type = "button";
  replay.className = "button-secondary spatial-replay";
  replay.textContent = tr("Align the shapes");
  replay.setAttribute("aria-pressed", "false");
  replay.addEventListener("click", () => {
    const aligned = pairs.classList.toggle("is-aligned");
    replay.setAttribute("aria-pressed", String(aligned));
    replay.textContent = tr(aligned ? "Show original positions" : "Align the shapes");
  });
  pairs.after(replay);
  if (root.matches("[data-test-stage], [data-full-stage]") && window.matchMedia("(max-width: 700px)").matches) {
    requestAnimationFrame(() => root.scrollIntoView({block: "start", behavior: "instant"}));
  }
}

function renderContext(container, item) {
  container.innerHTML = "";
  const appendContinuePrompt = () => {};

  const addParagraph = (text) => {
    const p = document.createElement("p");
    p.textContent = text;
    p.style.fontWeight = "700";
    container.appendChild(p);
  };

  if (item.context_kind === "statements") {
    (item.context_lines || []).forEach(addParagraph);
    appendContinuePrompt();
    return;
  }

  if (item.instruction) {
    const intro = document.createElement("p");
    intro.className = "muted";
    intro.textContent = item.instruction;
    container.appendChild(intro);
  }

  if (item.context_kind === "pairs") {
    const pairGrid = document.createElement("div");
    pairGrid.className = "pair-grid";
    (item.pairs || []).forEach((pair) => {
      const pairCell = document.createElement("div");
      pairCell.className = "pair-cell";
      const topLetter = document.createElement("span");
      topLetter.className = "pair-letter";
      topLetter.textContent = String(pair.left || "");
      const bottomLetter = document.createElement("span");
      bottomLetter.className = "pair-letter";
      bottomLetter.textContent = String(pair.right || "");
      pairCell.appendChild(topLetter);
      pairCell.appendChild(bottomLetter);
      pairGrid.appendChild(pairCell);
    });
    container.appendChild(pairGrid);
    appendContinuePrompt();
    return;
  }

  if (item.context_kind === "numbers") {
    const row = document.createElement("div");
    row.className = "number-row";
    (item.numbers || []).forEach((number) => {
      const chip = document.createElement("div");
      chip.className = "number-chip";
      chip.textContent = String(number);
      row.appendChild(chip);
    });
    container.appendChild(row);
    appendContinuePrompt();
    return;
  }

  if (item.context_kind === "words") {
    const row = document.createElement("div");
    row.className = "word-row";
    (item.words || []).forEach((word) => {
      const chip = document.createElement("div");
      chip.className = "word-chip";
      chip.textContent = String(word);
      row.appendChild(chip);
    });
    container.appendChild(row);
    appendContinuePrompt();
    return;
  }

  if (item.context_kind === "letter_pairs") {
    const pairsWrap = document.createElement("div");
    pairsWrap.className = "spatial-pairs-wrap";
    (item.letter_pairs || []).forEach((pair) => {
      const pairEl = document.createElement("div");
      pairEl.className = "spatial-pair";
      const angle = Number(pair.rotation) || 0;
      pairEl.style.setProperty("--undo-turn", (angle === 270 ? 90 : -angle) + "deg");
      if (pair.top && pair.bottom) {
        pairEl.append(drawSpatialFigure(pair.top), drawSpatialFigure(pair.bottom));
      } else {
        pairEl.append(renderLetterSvg(pair.letter, false, 0), renderLetterSvg(pair.letter, !pair.same, angle));
      }
      pairsWrap.appendChild(pairEl);
    });
    container.appendChild(pairsWrap);
    return;
  }

  addParagraph(item.summary || "");
  appendContinuePrompt();
}

function normalizePlayerQuestion(item) {
  const preview = {
    seed: "",
    summary: "Question preview unavailable.",
    context_kind: "generic",
    instruction: "",
    context_lines: [],
    pairs: [],
    numbers: [],
    words: [],
    letter_pairs: [],
    shapes: {},
    spatial_stimulus: [],
    spatial_stimulus_layout: "sequence",
    option_visuals: [],
    question_text: "",
    options: [],
    reveal_mode: "context_then_question",
  };

  if (!item || typeof item !== "object") {
    return preview;
  }

  const normalized = {
    ...preview,
    ...item,
    options: Array.isArray(item.options) ? item.options.map((option) => String(option)) : [],
    spatial_stimulus: Array.isArray(item.spatial_stimulus) ? item.spatial_stimulus : [],
    spatial_stimulus_layout: item.spatial_stimulus_layout === "matrix" ? "matrix" : "sequence",
    option_visuals: Array.isArray(item.option_visuals) ? item.option_visuals : [],
  };

  if (!("payload" in item)) {
    return normalized;
  }

  const payload = item.payload && typeof item.payload === "object" ? item.payload : {};
  const prompt = payload.prompt && typeof payload.prompt === "object" ? payload.prompt : {};
  const sectionType = String(item.section_type || "");
  const rawCorrectAnswer = item.correct_answer;
  const correctAnswer =
    rawCorrectAnswer && typeof rawCorrectAnswer === "object"
      ? String(rawCorrectAnswer.answer || "")
      : String(rawCorrectAnswer || "");

  const fromPayload = {
    ...preview,
    seed: String(item.seed || ""),
    summary: String(prompt.question || prompt.instruction || item.summary || preview.summary),
    explanation: String(prompt.explanation || ""),
    data_table: prompt.data_table || null,
    options: Array.isArray(payload.options) ? payload.options.map((option) => String(option)) : [],
    correct_answer: correctAnswer,
  };

  if (sectionType === "reasoning") {
    return {
      ...fromPayload,
      context_kind: "statements",
      context_lines: Array.isArray(prompt.statements) ? prompt.statements.map((line) => String(line)) : [],
      question_text: String(prompt.question || tr("Choose one answer.")),
    };
  }

  if (sectionType === "perceptual_speed") {
    return {
      ...fromPayload,
      context_kind: "pairs",
      instruction: String(prompt.instruction || ""),
      pairs: Array.isArray(prompt.pairs) ? prompt.pairs : [],
      question_text: tr("How many matching pairs are there?"),
    };
  }

  if (sectionType === "number_speed_accuracy") {
    return {
      ...fromPayload,
      context_kind: "numbers",
      instruction: String(prompt.instruction || ""),
      numbers: Array.isArray(prompt.numbers) ? prompt.numbers : [],
      question_text: String(prompt.instruction || tr("Choose one answer.")),
      reveal_mode: "question_only",
    };
  }

  if (sectionType === "word_meaning") {
    return {
      ...fromPayload,
      context_kind: "words",
      instruction: String(prompt.instruction || ""),
      words: Array.isArray(prompt.words) ? prompt.words : [],
      question_text: String(prompt.instruction || tr("Choose one answer.")),
      reveal_mode: "question_only",
    };
  }

  if (sectionType === "spatial_visualization") {
    return {
      ...fromPayload,
      context_kind: "letter_pairs",
      instruction: String(prompt.instruction || ""),
      letter_pairs: Array.isArray(prompt.letter_pairs) ? prompt.letter_pairs : [],
      question_text: tr("How many pairs show the same image?"),
    };
  }

  if (["ccat_spatial", "shl_inductive"].includes(sectionType)) {
    return {
      ...fromPayload,
      context_kind: "ccat_spatial",
      instruction: String(prompt.instruction || ""),
      spatial_stimulus: Array.isArray(prompt.stimulus) ? prompt.stimulus : [],
      option_visuals: Array.isArray(payload.option_visuals) ? payload.option_visuals : [],
      question_text: String(prompt.question || tr("Choose the missing figure.")),
      reveal_mode: "question_only",
    };
  }

  if (["ccat_numerical", "ccat_verbal", "shl_numerical", "shl_deductive"].includes(sectionType)) {
    return {
      ...fromPayload,
      instruction: String(prompt.instruction || ""),
      question_text: String(prompt.question || prompt.instruction || tr("Choose one answer.")),
      reveal_mode: "question_only",
    };
  }

  return {
    ...fromPayload,
    instruction: String(prompt.instruction || ""),
    question_text: String(prompt.question || prompt.instruction || ""),
  };
}

function parsePlayerQuestions(script) {
  let value;
  try {
    value = JSON.parse(script?.textContent || "[]");
  } catch (error) {
    return [];
  }

  // Older templates encoded an empty collection as the JSON string "[]".
  if (typeof value === "string") {
    try {
      value = JSON.parse(value);
    } catch (error) {
      return [];
    }
  }

  if (Array.isArray(value)) {
    return value;
  }
  if (value && typeof value === "object") {
    const collection = value.previews || value.questions || value.results || value.data;
    return Array.isArray(collection) ? collection : [];
  }
  return [];
}

async function requestFullscreenFor(element) {
  if (document.fullscreenElement || element.classList.contains("mobile-focus")) return true;
  if (element.requestFullscreen) {
    try {
      await element.requestFullscreen();
      return true;
    } catch {
      // Some phone browsers only support fullscreen video.
    }
  }
  if (!window.matchMedia("(pointer: coarse), (max-width: 700px)").matches) return false;
  element.classList.add("mobile-focus");
  element.scrollTop = 0;
  return true;
}

function waitForNextPaint() {
  return new Promise((resolve) => {
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(resolve);
    });
  });
}

function renderLetterSvg(letter, mirrored, rotation = 0) {
  const svgNS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("class", "shape-svg");

  // Original fixed outlines avoid platform-dependent font silhouettes.
  const glyphPaths = {
    F: "M30 82 L30 18 L73 18 M30 46 L60 46",
    P: "M30 82 L30 18 L60 18 Q78 18 78 36 Q78 52 60 52 L30 52",
    R: "M30 82 L30 18 L60 18 Q78 18 78 36 Q78 52 60 52 L30 52 M54 52 L78 82",
    L: "M30 18 L30 82 L73 82",
    b: "M30 18 L30 82 M30 49 Q42 37 59 42 Q78 47 74 65 Q70 85 50 82 Q39 81 30 74",
    q: "M70 88 L70 40 M70 48 Q58 35 40 42 Q23 48 27 65 Q31 82 49 79 Q62 77 70 69",
  };
  const group = document.createElementNS(svgNS, "g");
  const transforms = [];
  if (rotation) transforms.push(`rotate(${rotation} 50 50)`);
  if (mirrored) transforms.push("translate(100,0) scale(-1,1)");
  if (transforms.length) group.setAttribute("transform", transforms.join(" "));
  const path = document.createElementNS(svgNS, "path");
  path.setAttribute("d", glyphPaths[letter] || glyphPaths.R);
  path.setAttribute("fill", "none");
  path.style.stroke = "var(--teal)";
  path.setAttribute("stroke-width", "7");
  path.setAttribute("stroke-linecap", "square");
  path.setAttribute("stroke-linejoin", "round");
  group.appendChild(path);
  svg.appendChild(group);
  return svg;
}

// Reject redirected login HTML and failed responses instead of silently claiming a save.
async function savePracticeProgress(url, payload) {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken")},
      body: JSON.stringify(payload),
    });
    if (response.redirected || response.status === 401) {
      return {saved: false, authenticationRequired: true};
    }
    if (!response.ok) return {saved: false};
    const result = await response.json();
    return {saved: Number.isFinite(result.practice_questions_solved)};
  } catch (error) {
    return {saved: false};
  }
}

function getCookie(name) {
  if (name === "csrftoken") {
    const formToken = document.querySelector('[name="csrfmiddlewaretoken"]')?.value;
    if (formToken) return formToken;
  }
  const candidates = name === "csrftoken"
    ? ["__Host-mindmetric_csrf_v2", "mindmetric_csrf_v2", "csrftoken"]
    : [name];
  for (const candidate of candidates) {
    const row = document.cookie.split(/;\s*/).find((cookie) => cookie.startsWith(`${candidate}=`));
    if (row) return decodeURIComponent(row.slice(candidate.length + 1));
  }
  return "";
}

function dismissFlash(msg) {
  msg.classList.add("flash-hiding");
  setTimeout(() => msg.remove(), 400);
}

document.querySelectorAll(".flash-message").forEach((msg) => {
  msg.querySelector(".flash-close")?.addEventListener("click", () => dismissFlash(msg));
  setTimeout(() => dismissFlash(msg), 5000);
});

// Header light/dark switch. The choice is remembered on this device.
function initThemeToggle() {
  const root = document.documentElement;
  const toggle = document.querySelector("[data-theme-toggle]");
  const themeColor = document.querySelector("[data-theme-color]");
  const apply = (theme) => {
    root.setAttribute("data-theme", theme);
    themeColor?.setAttribute("content", theme === "dark" ? "#0d1613" : "#0f5c4c");
    if (toggle) {
      toggle.setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
      toggle.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
    }
  };
  apply(root.getAttribute("data-theme") === "dark" ? "dark" : "light");
  toggle?.addEventListener("click", () => {
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.classList.add("is-theme-switching");
    apply(next);
    try { localStorage.setItem("mm-theme", next); } catch (error) { /* storage blocked: still switches for this page */ }
    window.setTimeout(() => root.classList.remove("is-theme-switching"), 300);
  });
}

function initGuideExamples() {
  document.querySelectorAll("[data-gia-example]").forEach(example => {
    const options = example.querySelector(".gia-options");
    if (!options) return;
    const explanation = options.nextElementSibling;
    options.addEventListener("click", event => {
      const choice = event.target.closest("button");
      if (!choice || choice.disabled) return;
      const correct = choice.textContent === options.dataset.answer;
      for (const button of options.querySelectorAll("button")) {
        button.disabled = true;
        if (button.textContent === options.dataset.answer) button.classList.add("gia-correct");
      }
      if (!correct) choice.classList.add("gia-incorrect");
      const result = example.querySelector("[role=status]");
      result.textContent = (correct ? "Correct. " : "Answer: " + options.dataset.answer + ". ") + explanation.textContent;
      offerSpatialReplay(example);
      example.querySelector("a").hidden = false;
      window.mindmetricAnalytics?.track("guide_example_answered", {
        assessment_type: "prepgia", module: example.dataset.giaExample,
      });
    });
  });
}
