(() => {
  const script = document.currentScript;
  const measurementId = script?.dataset.measurementId || "";
  const tenantSlug = script?.dataset.tenantSlug || "";
  const consentKey = "mindmetric_analytics_consent";
  const deliveredKey = "mindmetric_analytics_delivered";
  if (!/^G-[A-Z0-9]+$/.test(measurementId)) return;

  let consent = null;
  let loaded = false;
  let lastPage = "";
  let pending = [];
  const startedPlayers = new WeakSet();
  const answeredPlayers = new WeakSet();
  try { consent = localStorage.getItem(consentKey); } catch (_) {}
  try { pending = JSON.parse(document.getElementById("analytics-conversion-events")?.textContent || "[]"); } catch (_) {}

  // Never send search text, invite tokens, payment callback parameters or other
  // private URL contents. Retain campaign attribution on public routes.
  function safePath(path) {
    if (/^\/diagnostic\/.+/.test(path)) return path.endsWith("/plan/") ? "/diagnostic/plan/" : "/diagnostic/session/";
    if (/^\/practice\/peer-review\//.test(path)) return "/practice/peer-review/";
    if (/^\/practice\/adaptive\//.test(path)) return "/practice/adaptive/";
    if (/^\/accounts\//.test(path)) return /^\/accounts\/(signup|login)\/$/.test(path) ? path : "/accounts/";
    if (/^\/(assess|results|recruiter|tenant-access|companies\/research)\//.test(path)) return `/${path.split("/")[1]}/`;
    return path.replace(/\b[0-9a-f]{8}-[0-9a-f-]{27,}\b/gi, "record").replace(/\/\d+(?=\/|$)/g, "/record");
  }

  function pageTitle() {
    const path = safePath(location.pathname);
    return /\/(dashboard|results|diagnostic\/(plan|session)|recruiter|assess|accounts|subscription|login|tenant-access|practice\/(peer-review|adaptive))\b/.test(path)
      ? "MindMetric account or assessment" : document.title;
  }

  function pageLocation() {
    const url = new URL(location.href);
    const path = safePath(url.pathname);
    const safe = new URL(path, url.origin);
    for (const key of ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "gclid"]) {
      const value = url.searchParams.get(key);
      if (value && /^[\w .-]{1,100}$/.test(value)) safe.searchParams.set(key, value);
    }
    return safe.href;
  }

  function deliveredIds() {
    try { return JSON.parse(localStorage.getItem(deliveredKey) || "[]"); } catch (_) { return []; }
  }

  function track(name, parameters = {}, id = "") {
    if (consent !== "granted" || !loaded) return;
    const delivered = deliveredIds();
    if (id && delivered.includes(id)) return;
    window.gtag("event", name, { ...parameters, page_location: pageLocation() });
    if (id) {
      try { localStorage.setItem(deliveredKey, JSON.stringify([...delivered.slice(-199), id])); } catch (_) {}
    }
  }
  window.mindmetricAnalytics = { track };

  function pageView() {
    const path = pageLocation();
    if (lastPage === path) return;
    const previous = lastPage;
    lastPage = path;
    let referrer = previous;
    if (!referrer && document.referrer) {
      try { referrer = new URL(document.referrer).origin; } catch (_) {}
    }
    track("page_view", {page_title: pageTitle(), page_referrer: referrer});
    if (location.pathname === "/pricing/") track("pricing_view");
  }

  function loadAnalytics() {
    if (loaded) return;
    loaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function gtag() { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", measurementId, {
      page_title: pageTitle(),
      tenant_slug: tenantSlug || "mindmetric",
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
      send_page_view: false,
      page_location: pageLocation(),
      page_referrer: "",
    });
    const googleTag = document.createElement("script");
    googleTag.async = true;
    googleTag.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`;
    document.head.appendChild(googleTag);
    pageView();
    pending.forEach(event => track(event.name, event.parameters, event.id));
    pending = [];
  }

  function choose(value) {
    consent = value;
    try { localStorage.setItem(consentKey, value); } catch (_) {}
    window[`ga-disable-${measurementId}`] = value !== "granted";
    if (value === "granted") {
      if (loaded) pageView();
      else loadAnalytics();
    } else {
      pending = [];
      lastPage = "";
    }
  }

  function initialize() {
    const banner = document.querySelector("[data-analytics-consent]");
    const preference = document.querySelector("[data-analytics-preferences]");
    function showBanner(show) {
      if (banner) banner.hidden = !show;
      preference?.setAttribute("aria-expanded", String(show));
    }
    if (banner) {
      if (window.matchMedia?.("(max-width: 700px)").matches) {
        const anchor = document.querySelector(".landing-hero, .guide-hero, .gia-start, .diagnostic-intro, .test-player, .full-test-player");
        if (anchor) anchor.after(banner);
        else document.querySelector(".page-main")?.append(banner);
      }
      preference?.addEventListener("click", () => {
        showBanner(true);
        banner.scrollIntoView?.({block: "center"});
        banner.querySelector("[data-analytics-reject]")?.focus?.({preventScroll: true});
      });
      banner.querySelector("[data-analytics-accept]")?.addEventListener("click", () => { showBanner(false); choose("granted"); });
      banner.querySelector("[data-analytics-reject]")?.addEventListener("click", () => { showBanner(false); choose("denied"); });
    }
    if (consent === "granted") loadAnalytics();
    else if (consent !== "denied") showBanner(true);

    document.addEventListener("htmx:afterSettle", () => { if (loaded) pageView(); });
    window.addEventListener("popstate", () => { if (loaded) pageView(); });
    document.addEventListener("click", event => {
      const button = event.target.closest("button");
      const player = button?.closest("[data-test-player], [data-full-test-player], [data-adaptive-player]");
      if (!player) return;
      const assessment = player.dataset.assessmentType || "unknown";
      const mode = player.hasAttribute("data-test-player") ? "section" : "full";
      if (button.matches("[data-test-practice-start], [data-test-fullscreen-start], [data-full-start], [data-full-fullscreen-start], [data-adaptive-start]")) {
        if (!startedPlayers.has(player)) {
          startedPlayers.add(player);
          track("practice_start", { assessment_type: assessment, mode });
        }
      } else if (button.closest("[data-test-options], [data-full-options], [data-adaptive-options]")) {
        if (!answeredPlayers.has(player)) {
          answeredPlayers.add(player);
          track("first_question_answered", { assessment_type: assessment, mode });
        }
      }
    }, true);
    document.addEventListener("submit", event => {
      const form = event.target;
      if (form.matches("[data-analytics-checkout]")) track("begin_checkout", {items: [{item_id: form.dataset.analyticsCheckout, item_name: "MindMetric preparation pass"}]});
    }, true);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initialize, { once: true });
  else initialize();
})();
