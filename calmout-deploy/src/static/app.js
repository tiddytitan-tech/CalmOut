/* CalmOut — Warm, Gentle, Orderly Mobile-App Controller
   - 3-tab bottom hotbar: Home · Map · Profile (Visit guide opens from Map -> Location)
   - 2-location interactive Singapore map (Gardens by the Bay & Northpoint City)
   - Verified 200-OK pinpointed links + honest caregiver reports + succinct AI reasons
   - Zero-question emergency "Too much" screen using active live location + auto-opened large warm Quiet Card
*/

const PROFILE_STORAGE_KEY = "calmout_profile_v2";
const TRIPS_STORAGE_KEY = "calmout_trips_v1";
const REPORTS_STORAGE_KEY = "calmout_community_reports_v1";
const ACCESS_STORAGE_KEY = "calmout_access_code_v1";
// The last Visit guide, so it still opens with no signal at the venue.
const LAST_GUIDE_STORAGE_KEY = "calmout_last_guide_v1";
// Public venue data (not personal), so the app can open offline.
const BOOTSTRAP_CACHE_KEY = "calmout_bootstrap_cache_v1";

/* Access code for test rounds. Only used when the server sets CALMOUT_ACCESS_CODE:
   every /api/ call carries the saved code; if the server says it is missing or
   wrong, a sheet asks for it once and the call is retried. */
const nativeFetch = window.fetch.bind(window);
let accessPrompt = null;

function askAccessCode(wasWrong) {
  if (accessPrompt) return accessPrompt;
  accessPrompt = new Promise((resolve) => {
    const modal = document.getElementById("accessModal");
    const input = document.getElementById("accessCodeInput");
    const msg = document.getElementById("accessCodeMsg");
    msg.textContent = wasWrong ? "That code did not work. Please check it and try again." : "";
    modal.classList.remove("hidden");
    input.value = "";
    input.focus();
    document.getElementById("accessForm").onsubmit = (e) => {
      e.preventDefault();
      const code = input.value.trim();
      if (!code) return;
      localStorage.setItem(ACCESS_STORAGE_KEY, code);
      modal.classList.add("hidden");
      accessPrompt = null;
      resolve(true);
    };
  });
  return accessPrompt;
}

window.fetch = async (input, init = {}) => {
  const url = typeof input === "string" ? input : input.url;
  if (!url.startsWith("/api/")) return nativeFetch(input, init);
  const send = () => {
    const headers = new Headers(init.headers || {});
    const code = localStorage.getItem(ACCESS_STORAGE_KEY);
    if (code) headers.set("X-Access-Code", code);
    return nativeFetch(input, { ...init, headers });
  };
  let res = await send();
  for (let tries = 0; res.status === 401 && tries < 5; tries += 1) {
    const body = await res.clone().json().catch(() => ({}));
    if (body.code !== "access_code") break;
    await askAccessCode(Boolean(localStorage.getItem(ACCESS_STORAGE_KEY)));
    res = await send();
  }
  return res;
};

/* A calm, readable error from a failed API call (uses the server's own message). */
async function apiError(res) {
  const body = await res.json().catch(() => ({}));
  const detail = typeof body.detail === "string" ? body.detail : "";
  return new Error(detail || "Something went wrong. Please try again.");
}

/* Anonymous usage counts for testing: an event name, plus which place and time
   of day where useful. Nothing about the person. */
function placeContext() {
  return { venue_id: state.selectedVenueId, time_window: state.timeWindow };
}

function track(name, extra = {}) {
  nativeFetch("/api/event", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(localStorage.getItem(ACCESS_STORAGE_KEY) ? { "X-Access-Code": localStorage.getItem(ACCESS_STORAGE_KEY) } : {}),
    },
    body: JSON.stringify({ name, ...extra }),
    keepalive: true,
  }).catch(() => {});
}

/* Shrink a photo before it leaves the phone: at most 1280px, re-saved as JPEG.
   Re-drawing also drops hidden details such as the GPS location in the file. */
function shrinkPhoto(file, maxSide = 1280, quality = 0.8) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", quality));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Could not read that photo"));
    };
    img.src = url;
  });
}

const SENSORY_GROUPS = [
  { id: "sound", emoji: "🔊", title: "Sound", senses: ["sudden_noise", "background_noise", "loud_music"] },
  { id: "light_space", emoji: "💡", title: "Lights & Crowds", senses: ["bright_flashing_lights", "dim_dark_spaces", "crowds"] },
  { id: "comfort", emoji: "🌡️", title: "Comfort & Smells", senses: ["cold_aircon", "heat_humidity_mist", "strong_smells"] },
  { id: "change", emoji: "🌿", title: "Touch & Change", senses: ["touch_contact", "animals_closeup", "transitions"] },
];

const MAP_PLACES = {
  gardens_by_the_bay: {
    id: "gardens_by_the_bay",
    name: "Gardens by the Bay",
    area: "Marina Bay",
    emoji: "🌿",
    blurb: "Calm mornings in the domes. Light and music shows in the evening.",
  },
  northpoint_city: {
    id: "northpoint_city",
    name: "Northpoint City",
    area: "Yishun",
    emoji: "🏬",
    blurb: "Busy mall with a quiet public library on Level 4. Some things are still being checked.",
  },
};

// 1-5 sensitivity scale (labels come from /api/bootstrap; these are fallbacks)
const SCALE_FALLBACK = [
  { value: 1, emoji: "😄", label: "Doesn't bother them", label_self: "Doesn't bother me" },
  { value: 2, emoji: "🙂", label: "Slightly", label_self: "Slightly" },
  { value: 3, emoji: "😐", label: "Sometimes too much", label_self: "Sometimes too much" },
  { value: 4, emoji: "😟", label: "Often too much", label_self: "Often too much" },
  { value: 5, emoji: "😣", label: "Always too much", label_self: "Always too much" },
];
const SCALE_VERSION = 2;
const LEGACY_SCALE_CONVERSION = { 1: 1, 2: 3, 3: 5 };

// Statuses: always icon + word, never colour alone. Colours are reserved for these.
const STATUS_ICON_PATHS = {
  green: '<circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M6 10.4l2.7 2.7L14.2 7.4" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
  amber: '<circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M10 2a8 8 0 0 1 0 16z" fill="currentColor"/>',
  red: '<path d="M5 18V2.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><path d="M5 3h10.5l-2.6 4 2.6 4H5z" fill="currentColor"/>',
  grey: '<circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="3 2.6"/><circle cx="6.5" cy="10" r="1.3" fill="currentColor"/><circle cx="10" cy="10" r="1.3" fill="currentColor"/><circle cx="13.5" cy="10" r="1.3" fill="currentColor"/>',
  optional: '<circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M6 10h8M11 7l3 3-3 3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
};
const STATUS_WORDS = {
  green: "All good",
  amber: "Easy with support",
  red: "Plan ahead",
  grey: "Still checking",
  optional: "Optional",
};

function statusIcon(key) {
  return `<svg class="status-ico" viewBox="0 0 20 20" aria-hidden="true" focusable="false">${STATUS_ICON_PATHS[key] || STATUS_ICON_PATHS.grey}</svg>`;
}

/* A status pill: icon + word (+ optional count). */
function statusPill(key, count) {
  const k = STATUS_WORDS[key] ? key : "grey";
  const countTxt = count ? ` · ${count}` : "";
  return `<span class="status status--${k}">${statusIcon(k)}${STATUS_WORDS[k]}${countTxt}</span>`;
}

// Display themes: only design-token values change (see styles.css)
const DISPLAY_STORAGE_KEY = "calmout_display_v1";
const DISPLAY_OPTIONS = [
  { id: "postcard", name: "Postcard", sub: "Warm and clear (default)", swatch: "Aa" },
  { id: "dusk", name: "Dusk", sub: "Dark and dim, easy on the eyes", swatch: "Aa" },
  { id: "big", name: "Big & simple", sub: "Larger text, fewer pictures", swatch: "Aa" },
];

function prefersReducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
}

function scrollBehaviour() {
  return prefersReducedMotion() ? "auto" : "smooth";
}

// What each support level does to the Visit guide (colours never change)
const PLAN_RULE_TEXT = {
  mild: "Visit guide: “Easy with support” places stay in, with a tip.",
  moderate: "Visit guide: “Easy with support” places are optional, with extra breaks.",
  high: "Visit guide: “Easy with support” and “Plan ahead” places are left out where possible. Every place shows its nearest quiet spot.",
};

const TIER_LABELS = {
  verified: "✓ Verified",
  reported: "👥 Caregiver report",
  ai_estimate: "✨ AI estimate",
  unknown: "? Not confirmed",
};

const state = {
  view: "role", // 'role' | 'home' | 'prefs' | 'map' | 'check' | 'plan' | 'checkin'
  supportedConditions: [],
  supportLevels: [],
  sensitivityScale: SCALE_FALLBACK,
  presetDraft: null, // pending condition preset draft, shown until the user confirms
  draftPrevConditions: null,
  showScaleNotice: false,
  senses: [],
  demoProfiles: {},
  venues: [],
  profile: null,
  trips: [],
  communityReports: {},
  selectedPinId: "gardens_by_the_bay",
  selectedVenueId: "gardens_by_the_bay",
  activeZoneId: "gbtb_cloud_forest", // Live active zone for instant 0-question "Too much"
  timeWindow: "morning",
  scored: null,
  roadmapResult: null,
  openPrefGroups: new Set(),
  openVenueGroups: new Set(),
  checkinMood: "calm",
  checkinScaleVal: 0,
  checkinMemoryTags: new Set(),
  pendingPhotoBase64: null,
  pendingPhotoMime: null,
  geminiConfigured: false,
  configuredModel: "gemini-4-neon",
};

function el(id) {
  return document.getElementById(id);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function saveProfile() {
  try {
    localStorage.setItem(PROFILE_STORAGE_KEY, JSON.stringify(state.profile));
  } catch {
    // ignore
  }
}

function loadSavedProfile() {
  try {
    const raw = localStorage.getItem(PROFILE_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function saveTrips() {
  try {
    localStorage.setItem(TRIPS_STORAGE_KEY, JSON.stringify(state.trips));
  } catch {
    // ignore
  }
}

function loadTrips() {
  try {
    const raw = localStorage.getItem(TRIPS_STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveReports() {
  try {
    localStorage.setItem(REPORTS_STORAGE_KEY, JSON.stringify(state.communityReports));
  } catch {
    // ignore
  }
}

function loadReports() {
  try {
    const raw = localStorage.getItem(REPORTS_STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

/* Converts a profile saved on the old 1-3 scale (no scale_version) once: 1->1, 2->3, 3->5.
   A profile with any value above 3 is already on the new scale. Returns true if converted. */
function migrateProfileScale(profile) {
  if (!profile) return false;
  if (!Array.isArray(profile.conditions) || !profile.conditions.length) {
    profile.conditions = [profile.condition || "autism"];
  }
  if (!profile.user_overrides) profile.user_overrides = {};
  if (Number(profile.scale_version || 1) >= SCALE_VERSION) return false;
  const vals = Object.values(profile.sensitivities || {}).map(Number);
  if (vals.some((v) => v > 3)) {
    profile.scale_version = SCALE_VERSION;
    return false;
  }
  const converted = {};
  Object.entries(profile.sensitivities || {}).forEach(([sid, v]) => {
    const old = Math.max(1, Math.min(3, Math.round(Number(v) || 1)));
    converted[sid] = LEGACY_SCALE_CONVERSION[old];
  });
  profile.sensitivities = converted;
  profile.scale_version = SCALE_VERSION;
  return true;
}

function getScaleStep(val) {
  return state.sensitivityScale.find((s) => s.value === Number(val)) || state.sensitivityScale[0];
}

function scaleLabel(val) {
  const step = getScaleStep(val);
  return state.profile?.mode === "self" ? step.label_self || step.label : step.label;
}

function getConditionLabels(ids) {
  return (ids || ["autism"])
    .map((id) => state.supportedConditions.find((c) => c.id === id)?.label || id)
    .join(" + ");
}

function getCurrentVenue() {
  return state.venues.find((v) => v.id === state.selectedVenueId) || state.venues[0];
}

function getSenseById(id) {
  return state.senses.find((s) => s.id === id) || { id, label: id, short_label: id };
}

function getSupportMeta(levelId) {
  return (
    state.supportLevels.find((s) => s.id === levelId) || {
      id: "moderate",
      label: "Steady support",
      subtitle: "Moderate",
      description: "",
    }
  );
}

function buildProfilePayload() {
  return {
    mode: state.profile.mode,
    name: state.profile.name,
    conditions: state.profile.conditions?.length ? state.profile.conditions : ["autism"],
    support_level: state.profile.support_level || "moderate",
    sensitivities: state.profile.sensitivities || {},
    scale_version: SCALE_VERSION,
    user_overrides: state.profile.user_overrides || {},
    helpers: state.profile.helpers || [],
    loves: state.profile.loves || [],
    trip_memory: state.profile.trip_memory || [],
  };
}

function syncDefaultLiveZone(venueId) {
  const venue = state.venues.find((v) => v.id === venueId);
  if (!venue?.zones?.length) return;
  // Default to Cloud Forest for GBTB (most active sensory story), first zone otherwise
  const preferred = venue.zones.find((z) => z.id === "gbtb_cloud_forest") || venue.zones[0];
  state.activeZoneId = preferred.id;
}

async function init() {
  // Venue data. A copy is kept on the phone so the app still opens with no signal.
  let data;
  try {
    const res = await fetch("/api/bootstrap");
    if (!res.ok) throw await apiError(res);
    data = await res.json();
    try {
      localStorage.setItem(BOOTSTRAP_CACHE_KEY, JSON.stringify(data));
    } catch (_) {
      /* no space: the app just needs signal to open */
    }
  } catch (err) {
    data = JSON.parse(localStorage.getItem(BOOTSTRAP_CACHE_KEY) || "null");
    if (!data) {
      el("demoNote").innerHTML = navigator.onLine
        ? "CalmOut didn't load. Please refresh the page."
        : "No signal. Please open CalmOut once with signal, then it works offline too.";
      el("demoNote").setAttribute("role", "alert");
      return;
    }
  }
  state.feedbackUrl = data.feedback_url || "";
  document.querySelectorAll("[data-feedback]").forEach((a) => {
    if (!state.feedbackUrl) return;
    a.href = state.feedbackUrl;
    a.classList.remove("hidden");
    a.addEventListener("click", () => track("feedback_opened"));
  });

  state.supportedConditions = data.supported_conditions || [];
  state.supportLevels = data.support_levels || [];
  if (data.sensitivity_scale?.length === 5) state.sensitivityScale = data.sensitivity_scale;
  state.senses = data.senses || [];
  state.demoProfiles = data.demo_profiles || {};
  state.venues = data.venues || [];
  state.geminiConfigured = Boolean(data.gemini_configured);
  state.configuredModel = data.configured_model || "";
  state.trips = loadTrips();
  state.communityReports = loadReports();

  const saved = loadSavedProfile();
  state.profile = saved || structuredClone(state.demoProfiles.ethan);
  if (migrateProfileScale(state.profile)) {
    // Old 1-3 profile converted once on this device; ask the user to check it
    state.showScaleNotice = true;
    saveProfile();
  }
  syncDefaultLiveZone(state.selectedVenueId);

  // Only shown when AI wording is switched on; testers don't need to see it otherwise
  el("runtimeStatusText").textContent = "AI wording on";
  el("runtimeStatusText").classList.toggle("hidden", !state.geminiConfigured);

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  bindEvents();
  renderDisplayOptions();
  renderCheckinSelect();
  setView("role");
}

/* Phone Back button: each screen change is a browser history step, so Back
   returns to the previous screen instead of leaving CalmOut. If a sheet is
   open, Back closes the sheet first. */
const CLOSABLE_SHEETS = ["displayModal", "sourceModal", "tooMuchModal"];

function openSheetId() {
  return CLOSABLE_SHEETS.find((id) => !el(id).classList.contains("hidden"));
}

window.addEventListener("popstate", (e) => {
  const sheet = openSheetId();
  if (sheet) {
    el(sheet).classList.add("hidden");
    history.pushState({ view: state.view }, "");
    return;
  }
  const view = e.state?.view || "role";
  setView(view, { fromHistory: true });
});

function setView(viewName, { fromHistory = false } = {}) {
  if (!fromHistory) {
    if (!history.state?.view) history.replaceState({ view: viewName }, "");
    else if (history.state.view !== viewName) history.pushState({ view: viewName }, "");
  }
  state.view = viewName;
  const views = ["role", "home", "prefs", "map", "check", "plan", "checkin"];
  views.forEach((v) => {
    const id = `view${v.charAt(0).toUpperCase() + v.slice(1)}`;
    el(id).classList.toggle("hidden", v !== viewName);
  });

  const inApp = viewName !== "role";
  if (inApp) el("clearedNote").classList.add("hidden");
  el("bottomNav").classList.toggle("hidden", !inApp);
  el("headerProfilePill").classList.toggle("hidden", !inApp);
  updateHeaderPill();

  // Map sub-screens (check / plan / checkin) keep Map highlighted in the 3-tab hotbar
  const navTarget = ["check", "plan", "checkin"].includes(viewName) ? "map" : viewName;
  document.querySelectorAll(".nav-item").forEach((item) => {
    item.classList.toggle("active", item.dataset.view === navTarget);
  });

  if (viewName === "home") renderHome();
  else if (viewName === "prefs") {
    el("prefsSavedBar").classList.add("hidden");
    renderPreferencesPage();
  } else if (viewName === "map") renderMapSelection();
  else if (viewName === "check") {
    renderMiniVenueSwitch();
    refreshScore();
    track("venue_checked", placeContext());
  } else if (viewName === "plan") {
    renderPlanHeader();
  } else if (viewName === "checkin") {
    renderCheckinView();
  }

  window.scrollTo({ top: 0, behavior: scrollBehaviour() });

  // Screen readers: announce the new screen by moving focus to its title
  // (not on first load, so the page starts at the top as usual).
  if (state.hasNavigated) {
    const title = el(`view${viewName.charAt(0).toUpperCase() + viewName.slice(1)}`)?.querySelector("h1:not(.hidden)");
    if (title) {
      title.setAttribute("tabindex", "-1");
      title.focus({ preventScroll: true });
    }
  }
  state.hasNavigated = true;
}

function updateHeaderPill() {
  const name = state.profile?.name || "Ethan";
  el("headerProfilePill").textContent = name;
  el("headerProfilePill").setAttribute("aria-label", `${name}, open profile`);
}

function bindEvents() {
  el("brandHomeBtn").addEventListener("click", () => {
    setView(state.view === "role" ? "role" : "home");
  });

  el("headerProfilePill").addEventListener("click", () => setView("prefs"));

  // Display settings sheet (Aa), reachable from every screen
  el("displayBtn").addEventListener("click", () => {
    renderDisplayOptions();
    el("displayModal").classList.remove("hidden");
    el("closeDisplayModal").focus();
  });
  el("closeDisplayModal").addEventListener("click", () => el("displayModal").classList.add("hidden"));
  el("displayModal").addEventListener("click", (e) => {
    if (e.target === el("displayModal")) el("displayModal").classList.add("hidden");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    ["displayModal", "sourceModal", "tooMuchModal"].forEach((id) => el(id).classList.add("hidden"));
  });

  // 3-tab bottom hotbar
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });

  // Screen 0: Role Picker
  el("pickCaregiverBtn").addEventListener("click", () => {
    if (state.profile.mode !== "caregiver") {
      state.profile = structuredClone(state.demoProfiles.ethan);
      saveProfile();
    }
    state.openPrefGroups.clear();
    setView("prefs");
  });

  el("pickSelfBtn").addEventListener("click", () => {
    if (state.profile.mode !== "self") {
      state.profile = structuredClone(state.demoProfiles.alex_self);
      saveProfile();
    }
    state.openPrefGroups.clear();
    setView("prefs");
  });

  const startQuickDemo = (profileId) => {
    state.profile = structuredClone(state.demoProfiles[profileId]);
    migrateProfileScale(state.profile);
    state.presetDraft = null;
    state.selectedVenueId = "gardens_by_the_bay";
    state.selectedPinId = "gardens_by_the_bay";
    syncDefaultLiveZone("gardens_by_the_bay");
    state.timeWindow = "morning";
    saveProfile();
    syncTimeButtons();
    clearRoadmap();
    state.openVenueGroups.clear();
    setView("check");
  };
  el("quickEthanDemoBtn").addEventListener("click", () => startQuickDemo("ethan"));
  el("quickMayaDemoBtn").addEventListener("click", () => startQuickDemo("maya"));

  // Screen 1: Home
  el("homeExploreMapBtn").addEventListener("click", () => setView("map"));
  el("homeSwitchRoleBtn").addEventListener("click", () => setView("role"));
  document.querySelectorAll(".quick-place-tile").forEach((tile) => {
    tile.addEventListener("click", () => {
      state.selectedVenueId = tile.dataset.venue;
      state.selectedPinId = tile.dataset.venue;
      syncDefaultLiveZone(tile.dataset.venue);
      state.openVenueGroups.clear();
      clearRoadmap();
      setView("check");
    });
  });

  // Screen 2: Profile & Explicit Save Button
  el("prefsNameInput").addEventListener("input", (e) => {
    state.profile.name =
      e.target.value.trim() || (state.profile.mode === "self" ? "Alex" : "Ethan");
    el("prefsSavedBar").classList.add("hidden");
  });

  el("prefsLovesInput").addEventListener("input", (e) => {
    state.profile.loves = e.target.value
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean)
      .slice(0, 6);
    el("prefsSavedBar").classList.add("hidden");
  });

  el("dismissScaleNoticeBtn").addEventListener("click", () => {
    state.showScaleNotice = false;
    el("scaleNoticeBar").classList.add("hidden");
  });

  el("resetPresetBtn").addEventListener("click", () => {
    const preset =
      state.profile.mode === "self"
        ? state.demoProfiles.alex_self
        : state.demoProfiles.ethan;
    state.profile = structuredClone(preset);
    migrateProfileScale(state.profile);
    state.presetDraft = null;
    saveProfile();
    renderPreferencesPage();
    updateHeaderPill();
    el("prefsSavedBar").classList.remove("hidden");
  });

  el("onboardingDraftBtn").addEventListener("click", handleOnboardingDraft);

  el("savePrefsBtn").addEventListener("click", async () => {
    if (state.presetDraft) {
      alert("Please choose “Use draft” or “Keep my answers” first.");
      return;
    }
    const res = await fetch("/api/preferences/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildProfilePayload()),
    });
    if (!res.ok) {
      const err = await res.json();
      alert(err.detail || "Some answers need another look. Please check and try again.");
      return;
    }
    saveProfile();
    updateHeaderPill();
    clearRoadmap();
    el("prefsSavedBar").classList.remove("hidden");
    track("profile_saved");
  });

  el("prefsGoMapBtn").addEventListener("click", () => setView("map"));

  // One-tap "would you use it again?" after check-in (counted anonymously, once per visit)
  document.querySelectorAll("[data-would-use]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.disabled) return;
      document.querySelectorAll("[data-would-use]").forEach((b) => {
        b.setAttribute("aria-pressed", String(b === btn));
        b.disabled = true;
      });
      el("wouldUseThanks").classList.remove("hidden");
      track("would_use", { answer: btn.dataset.wouldUse });
    });
  });

  // Clear my data: for shared phones at test sessions. Keeps only the display
  // choice and the access code, which are not about the person.
  el("clearDataBtn").addEventListener("click", () => {
    el("clearDataBtn").classList.add("hidden");
    el("clearDataConfirm").classList.remove("hidden");
    el("clearDataNoBtn").focus();
  });
  el("clearDataNoBtn").addEventListener("click", () => {
    el("clearDataConfirm").classList.add("hidden");
    el("clearDataBtn").classList.remove("hidden");
    el("clearDataBtn").focus();
  });
  el("clearDataYesBtn").addEventListener("click", () => {
    clearPersonalData();
    el("clearDataConfirm").classList.add("hidden");
    el("clearDataBtn").classList.remove("hidden");
    setView("role");
    el("clearedNote").classList.remove("hidden");
  });

  // Screen 3: 2-Location Singapore Map
  document.querySelectorAll(".map-pin").forEach((pin) => {
    pin.addEventListener("click", () => {
      state.selectedPinId = pin.dataset.pin;
      state.selectedVenueId = pin.dataset.pin;
      syncDefaultLiveZone(pin.dataset.pin);
      renderMapSelection();
    });
  });

  // Screen 4: Venue Sensory Check
  el("checkBackToMapBtn").addEventListener("click", () => setView("map"));

  document.querySelectorAll(".time-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.timeWindow = btn.dataset.time;
      syncTimeButtons();
      clearRoadmap();
      await refreshScore();
    });
  });

  el("goToPlanBtn").addEventListener("click", openFreeAndEasyPlan);

  // Screen 5: Visit guide
  el("planBackToCheckBtn").addEventListener("click", () => setView("check"));
  el("rebuildPlanBtn").addEventListener("click", handleBuildRoadmap);
  el("finishVisitBtn").addEventListener("click", () => setView("checkin"));
  document.querySelectorAll(".jump-link").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      jumpToSection(link.dataset.jump);
    });
  });

  // Screen 6: Check-in & Continuity
  document.querySelectorAll(".mood-tile").forEach((tile) => {
    tile.addEventListener("click", () => {
      state.checkinMood = tile.dataset.mood;
      document.querySelectorAll(".mood-tile").forEach((t) => {
        t.classList.toggle("active", t === tile);
        t.setAttribute("aria-pressed", String(t === tile));
      });
    });
  });

  document.querySelectorAll("#checkinScaleBtns .scale-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.checkinScaleVal = Number(btn.dataset.val);
      selectOnly(document.querySelectorAll("#checkinScaleBtns .scale-pill"), btn);
    });
  });

  document.querySelectorAll("#checkinTagsGrid .mem-tag-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tag = btn.dataset.tag;
      if (state.checkinMemoryTags.has(tag)) {
        state.checkinMemoryTags.delete(tag);
        btn.classList.remove("active");
      } else {
        state.checkinMemoryTags.add(tag);
        btn.classList.add("active");
      }
      btn.setAttribute("aria-pressed", String(btn.classList.contains("active")));
    });
  });

  el("saveCheckinBtn").addEventListener("click", handleSaveCheckin);
  el("donePlanNextBtn").addEventListener("click", () => {
    clearRoadmap();
    setView("map");
  });
  el("doneGoHomeBtn").addEventListener("click", () => {
    clearRoadmap();
    setView("home");
  });

  // Instant Zero-Question "Too Much" Emergency Stop
  el("tooMuchBtn").addEventListener("click", () => openTooMuchModal(state.activeZoneId));
  el("closeRescueModal").addEventListener("click", () =>
    el("tooMuchModal").classList.add("hidden")
  );
  el("tooMuchModal").addEventListener("click", (e) => {
    if (e.target === el("tooMuchModal")) el("tooMuchModal").classList.add("hidden");
  });

  // Source Proof Sheet
  el("closeSourceModal").addEventListener("click", () =>
    el("sourceModal").classList.add("hidden")
  );
  el("sourceModal").addEventListener("click", (e) => {
    if (e.target === el("sourceModal")) el("sourceModal").classList.add("hidden");
  });
}

function syncTimeButtons() {
  document.querySelectorAll(".time-btn").forEach((b) => {
    const on = b.dataset.time === state.timeWindow;
    b.classList.toggle("active", on);
    b.setAttribute("aria-pressed", String(on));
  });
}

/* Mark one button in a set as selected (class + aria-pressed). */
function selectOnly(buttons, chosen) {
  buttons.forEach((b) => {
    const on = b === chosen;
    b.classList.toggle("is-selected", on);
    b.setAttribute("aria-pressed", String(on));
  });
}

/* ==================== DISPLAY SETTING ==================== */
function getDisplay() {
  try {
    const t = localStorage.getItem(DISPLAY_STORAGE_KEY);
    return DISPLAY_OPTIONS.some((o) => o.id === t) ? t : "postcard";
  } catch {
    return "postcard";
  }
}

function setDisplay(id) {
  if (id === "postcard") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = id;
  try {
    localStorage.setItem(DISPLAY_STORAGE_KEY, id);
  } catch {
    // ignore
  }
  renderDisplayOptions();
}

function renderDisplayOptions() {
  const current = getDisplay();
  document.querySelectorAll("[data-display-options]").forEach((box) => {
    box.innerHTML = DISPLAY_OPTIONS.map(
      (o) => `
      <button type="button" class="display-opt" role="radio" aria-checked="${o.id === current}" data-display="${o.id}">
        <span class="display-swatch swatch-${o.id}" aria-hidden="true">${o.swatch}</span>
        <span class="display-opt-copy">
          <strong>${escapeHtml(o.name)}</strong>
          <span class="display-opt-sub">${escapeHtml(o.sub)}</span>
        </span>
        ${o.id === current ? '<span class="display-check" aria-hidden="true">✓</span>' : ""}
      </button>`
    ).join("");
    box.querySelectorAll(".display-opt").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.display;
        setDisplay(id);
        box.querySelector(`[data-display="${id}"]`)?.focus();
      });
    });
  });
}

async function openFreeAndEasyPlan() {
  setView("plan");
  await handleBuildRoadmap();
}

/* ==================== SCREEN 1: HOME ==================== */
function renderHome() {
  const isSelf = state.profile.mode === "self";
  const name = state.profile.name || (isSelf ? "Alex" : "Ethan");
  const lvl = getSupportMeta(state.profile.support_level);

  el("homeKicker").textContent = isSelf ? "Your CalmOut home" : `${name}'s CalmOut home`;
  el("homeTitle").textContent = isSelf
    ? `Hi ${name}, ready to go out?`
    : `Ready for ${name}'s next outing?`;
  el("homeAvatar").textContent = isSelf ? "🧭" : "🌿";

  const highCount = Object.values(state.profile.sensitivities || {}).filter((v) => Number(v) >= 4).length;
  const latestTags = state.profile.trip_memory?.[0]?.tags || [];
  const memChip = latestTags.length
    ? `<span class="chip">Remembered: ${escapeHtml(latestTags[0])}</span>`
    : `<span class="chip">${highCount} often or always too much</span>`;
  el("homeProfileChips").innerHTML = `
    <span class="chip">${escapeHtml(getConditionLabels(state.profile.conditions))} · ${escapeHtml(lvl.label)}</span>
    ${memChip}
  `;

  const tripsEl = el("recentTripsList");
  if (!state.trips.length) {
    tripsEl.innerHTML = `<div class="trip-empty">No saved outings yet. Finish a visit guide to save one here.</div>`;
    return;
  }

  const moodIcons = { calm: "😌 Calm", mixed: "🙂 Okay", tough: "😣 Too much" };
  tripsEl.innerHTML = state.trips
    .slice(0, 4)
    .map(
      (t) => `
      <div class="trip-row">
        <div>
          <strong>${escapeHtml(t.venueName)}</strong>
          <span class="group-sub">${escapeHtml(t.timeWindow)} · ${escapeHtml(t.note || "Saved")}</span>
        </div>
        <span class="chip">${moodIcons[t.mood] || "😌 Calm"}</span>
      </div>
    `
    )
    .join("");
}

/* ==================== SCREEN 2: PREFERENCES ==================== */
function renderPreferencesPage() {
  const isSelf = state.profile.mode === "self";
  const name = state.profile.name || (isSelf ? "Alex" : "Ethan");
  const draft = state.presetDraft;
  const conds = draft ? draft.conditions : state.profile.conditions || ["autism"];
  const shownValues = draft ? draft.sensitivities : state.profile.sensitivities || {};
  const sources = draft ? draft.source : state.profile.value_source || {};

  el("prefsKicker").textContent = isSelf ? "My profile" : "Parent / Guardian";
  el("prefsTitle").textContent = isSelf ? "Your sensory profile" : `${name}'s sensory profile`;
  el("prefsNameLabel").textContent = isSelf ? "Your name" : "Child / Person's name";
  el("prefsNameInput").value = name;
  el("scaleWho").textContent = isSelf ? "you" : "them";
  el("prefsLovesLabel").textContent = isSelf ? "What do you love or seek?" : "What do they love or seek?";
  el("prefsLovesInput").value = (state.profile.loves || []).join(", ");
  el("scaleNoticeBar").classList.toggle("hidden", !state.showScaleNotice);

  // Conditions: choose one or more. Changing them makes a preset DRAFT to confirm.
  el("conditionPills").innerHTML = state.supportedConditions
    .map((c) =>
      c.enabled
        ? `<button type="button" class="cond-pill ${conds.includes(c.id) ? "active" : ""}" data-cond="${c.id}" aria-pressed="${conds.includes(c.id)}">${conds.includes(c.id) ? "✓ " : ""}${escapeHtml(c.label)}</button>`
        : `<button type="button" class="cond-pill locked" disabled>${escapeHtml(c.label)} · Soon</button>`
    )
    .join("");

  el("conditionPills")
    .querySelectorAll(".cond-pill[data-cond]")
    .forEach((btn) => {
      btn.addEventListener("click", () => toggleCondition(btn.dataset.cond));
    });

  const draftBar = el("presetDraftBar");
  if (draft) {
    const keptCount = Object.keys(state.profile.user_overrides || {}).length;
    draftBar.innerHTML = `
      <div>
        <strong>Draft from ${escapeHtml(draft.conditions_label)} presets</strong>
        <span class="group-sub">Starting values only (2–4). ${keptCount ? `${keptCount} of your own answer(s) kept.` : ""} Check below, then confirm.</span>
      </div>
      <div class="draft-actions">
        <button id="confirmDraftBtn" class="btn-primary-sm" type="button">Use draft ✓</button>
        <button id="discardDraftBtn" class="text-btn" type="button">Keep my answers</button>
      </div>
    `;
    draftBar.classList.remove("hidden");
    el("confirmDraftBtn").addEventListener("click", confirmPresetDraft);
    el("discardDraftBtn").addEventListener("click", () => {
      state.presetDraft = null;
      renderPreferencesPage();
    });
  } else {
    draftBar.classList.add("hidden");
  }

  const currentLvl = state.profile.support_level || "moderate";
  el("supportLevelGrid").innerHTML = state.supportLevels
    .map((lvl) => {
      const shortName = lvl.id === "mild" ? "Gentle" : lvl.id === "moderate" ? "Steady" : "High";
      const sub = lvl.id === "mild" ? "Mild" : lvl.id === "moderate" ? "Moderate" : "Intensive";
      return `
        <button type="button" class="support-chip ${currentLvl === lvl.id ? "active" : ""}" data-level="${lvl.id}" aria-pressed="${currentLvl === lvl.id}">
          <strong>${shortName}</strong>
          <span>${sub}</span>
        </button>
      `;
    })
    .join("");

  el("supportLevelHint").textContent = `${getSupportMeta(currentLvl).description} ${PLAN_RULE_TEXT[currentLvl] || ""}`;

  el("supportLevelGrid")
    .querySelectorAll(".support-chip")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        state.profile.support_level = btn.dataset.level;
        el("prefsSavedBar").classList.add("hidden");
        renderPreferencesPage();
      });
    });

  el("scaleLegend").innerHTML = state.sensitivityScale
    .map(
      (st) =>
        `<span class="legend-row"><span class="legend-num">${st.value}</span><span aria-hidden="true">${st.emoji}</span> ${escapeHtml(isSelf ? st.label_self || st.label : st.label)}</span>`
    )
    .join("");

  const scaleButtons = (attrs, cur) =>
    state.sensitivityScale
      .map(
        (st) =>
          `<button type="button" class="mini-scale-btn ${cur === st.value ? "is-selected" : ""}" ${attrs} data-val="${st.value}" aria-pressed="${cur === st.value}" aria-label="${st.value}: ${escapeHtml(scaleLabel(st.value))}"><span class="scale-emoji" aria-hidden="true">${st.emoji}</span>${st.value}</button>`
      )
      .join("");

  el("prefsGroupList").innerHTML = SENSORY_GROUPS.map((grp) => {
    const vals = grp.senses.map((id) => Number(shownValues?.[id] || 1));
    const maxVal = Math.max(...vals);
    const isOpen = state.openPrefGroups.has(grp.id);
    const badgeText = `Up to ${maxVal} ${getScaleStep(maxVal).emoji}`;
    const subLabels = grp.senses.map((id) => getSenseById(id).short_label).join(", ");

    const itemsHtml = isOpen
      ? `
        <div class="group-items">
          <div class="group-quick-row">
            <span>Set all in ${escapeHtml(grp.title)}</span>
            <div class="mini-scale">${scaleButtons(`data-group="${grp.id}" data-set-all="1"`, null)}</div>
          </div>
          ${grp.senses
            .map((sid) => {
              const s = getSenseById(sid);
              const cur = Number(shownValues?.[sid] || 1);
              const src = sources?.[sid];
              const srcTag = src && src !== "default" ? `<span class="source-tag">${src === "you" ? "Your choice" : `From ${escapeHtml(src)}`}</span>` : "";
              return `
                <div class="pref-sub-row">
                  <span class="pref-sub-label">${escapeHtml(s.label)}
                    <span class="pref-sub-value">${cur} · ${escapeHtml(scaleLabel(cur))}</span>
                    ${srcTag}
                  </span>
                  <div class="mini-scale">${scaleButtons(`data-sense="${sid}"`, cur)}</div>
                </div>
              `;
            })
            .join("")}
        </div>
      `
      : "";

    return `
      <div class="group-card ${isOpen ? "open" : ""}">
        <button type="button" class="group-summary pref-group-toggle" data-group="${grp.id}" aria-expanded="${isOpen}">
          <div class="group-left">
            <span class="group-emoji">${grp.emoji}</span>
            <div>
              <span class="group-title">${escapeHtml(grp.title)}</span>
              <span class="group-sub">${escapeHtml(subLabels)}</span>
            </div>
          </div>
          <div class="group-right">
            <span class="chip">${badgeText}</span>
            <span class="expand-arrow" aria-hidden="true">▾</span>
          </div>
        </button>
        ${itemsHtml}
      </div>
    `;
  }).join("");

  el("prefsGroupList")
    .querySelectorAll(".pref-group-toggle")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        const gid = btn.dataset.group;
        if (state.openPrefGroups.has(gid)) state.openPrefGroups.delete(gid);
        else state.openPrefGroups.add(gid);
        renderPreferencesPage();
      });
    });

  el("prefsGroupList")
    .querySelectorAll(".mini-scale-btn[data-set-all]")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        const grp = SENSORY_GROUPS.find((g) => g.id === btn.dataset.group);
        if (grp) grp.senses.forEach((sid) => setUserValue(sid, Number(btn.dataset.val)));
        el("prefsSavedBar").classList.add("hidden");
        renderPreferencesPage();
      });
    });

  el("prefsGroupList")
    .querySelectorAll(".mini-scale-btn[data-sense]")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        setUserValue(btn.dataset.sense, Number(btn.dataset.val));
        el("prefsSavedBar").classList.add("hidden");
        renderPreferencesPage();
      });
    });
}

/* The user's own choice always wins over presets, and only the user can pick 5. */
function setUserValue(senseId, val) {
  const v = Math.max(1, Math.min(5, val));
  if (!state.profile.user_overrides) state.profile.user_overrides = {};
  state.profile.user_overrides[senseId] = v;
  if (!state.profile.value_source) state.profile.value_source = {};
  state.profile.value_source[senseId] = "you";
  if (state.presetDraft) {
    state.presetDraft.sensitivities[senseId] = v;
    state.presetDraft.source[senseId] = "you";
  } else {
    state.profile.sensitivities[senseId] = v;
  }
}

async function toggleCondition(condId) {
  const current = state.presetDraft ? state.presetDraft.conditions : state.profile.conditions || ["autism"];
  let next = current.includes(condId) ? current.filter((c) => c !== condId) : [...current, condId];
  if (!next.length) return; // at least one condition
  try {
    const res = await fetch("/api/preferences/preset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conditions: next, user_overrides: state.profile.user_overrides || {} }),
    });
    if (!res.ok) throw await apiError(res);
    state.presetDraft = await res.json();
    el("prefsSavedBar").classList.add("hidden");
    // Open every group so the draft can be checked before confirming
    SENSORY_GROUPS.forEach((g) => state.openPrefGroups.add(g.id));
    renderPreferencesPage();
  } catch (err) {
    alert(`The starting values didn't load. ${err.message}`);
  }
}

function confirmPresetDraft() {
  const d = state.presetDraft;
  if (!d) return;
  state.profile.conditions = d.conditions;
  state.profile.condition = d.conditions[0];
  state.profile.sensitivities = { ...d.sensitivities };
  state.profile.value_source = { ...d.source };
  state.profile.scale_version = SCALE_VERSION;
  state.presetDraft = null;
  saveProfile();
  updateHeaderPill();
  clearRoadmap();
  renderPreferencesPage();
  el("prefsSavedBar").classList.remove("hidden");
}

/* ==================== SCREEN 3: 2-LOCATION SINGAPORE MAP ==================== */
function renderMapSelection() {
  document.querySelectorAll(".map-pin").forEach((pin) => {
    pin.classList.toggle("active", pin.dataset.pin === state.selectedPinId);
  });

  const place = MAP_PLACES[state.selectedPinId] || MAP_PLACES.gardens_by_the_bay;
  el("mapPinCard").innerHTML = `
    <div>
      <span class="tier-tag">✓ Verified demo location</span>
      <h2 class="place-title" style="margin-top:8px">${escapeHtml(place.name)}</h2>
      <span class="group-sub">${escapeHtml(place.area)}, Singapore</span>
    </div>
    <p class="muted">${escapeHtml(place.blurb)}</p>
    <div class="pin-btn-row">
      <button id="openPinCheckBtn" class="btn-soft" type="button">Sensory check</button>
      <button id="openPinPlanBtn" class="btn-primary" type="button">Visit guide →</button>
    </div>
  `;

  el("openPinCheckBtn").addEventListener("click", () => {
    state.selectedVenueId = place.id;
    syncDefaultLiveZone(place.id);
    state.openVenueGroups.clear();
    clearRoadmap();
    setView("check");
  });

  el("openPinPlanBtn").addEventListener("click", async () => {
    state.selectedVenueId = place.id;
    syncDefaultLiveZone(place.id);
    clearRoadmap();
    await openFreeAndEasyPlan();
  });
}

/* ==================== SCREEN 4: VENUE CHECK ==================== */
function renderMiniVenueSwitch() {
  el("venueTabs").innerHTML = state.venues
    .map(
      (v) => `
      <button
        type="button"
        class="choice-chip"
        data-venue="${v.id}"
        aria-pressed="${v.id === state.selectedVenueId}"
        aria-label="${escapeHtml(v.name)}"
      >
        ${v.id === "gardens_by_the_bay" ? "Gardens" : "Northpoint"}
      </button>
    `
    )
    .join("");

  el("venueTabs")
    .querySelectorAll(".choice-chip")
    .forEach((btn) => {
      btn.addEventListener("click", async () => {
        state.selectedVenueId = btn.dataset.venue;
        state.selectedPinId = btn.dataset.venue;
        syncDefaultLiveZone(btn.dataset.venue);
        state.openVenueGroups.clear();
        renderMiniVenueSwitch();
        clearRoadmap();
        await refreshScore();
      });
    });
}

async function refreshScore() {
  const venue = getCurrentVenue();
  if (!venue) return;

  el("venueTitle").textContent = venue.name;
  el("venueArea").textContent = venue.area;

  try {
    const res = await fetch("/api/score", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        venue_id: venue.id,
        time_window: state.timeWindow,
        profile: buildProfilePayload(),
        community_reports: state.communityReports,
      }),
    });
    if (!res.ok) throw await apiError(res);
    state.scored = await res.json();
    renderScoredGroups();
  } catch (err) {
    el("overallHeadline").textContent = navigator.onLine
      ? "This check didn't load. Please try again."
      : "No signal. Your saved Visit guide still opens below.";
  }
}

/* Match what the person loves or seeks to zones by their tags (e.g. "Dinosaurs" -> Cloud Forest). */
function findLikesAtVenue(venue) {
  const loves = state.profile?.loves || [];
  const found = [];
  (venue?.zones || []).forEach((z) => {
    const tags = (z.tags || []).map((t) => t.replaceAll("_", " ").toLowerCase());
    loves.forEach((love) => {
      const l = love.toLowerCase();
      if (tags.some((t) => t.length > 3 && (l.includes(t) || t.includes(l)))) {
        if (!found.some((f) => f.love === love)) found.push({ love, zone: shortZoneName(z.name) });
      }
    });
  });
  return found.slice(0, 2);
}

function shortZoneName(name) {
  return String(name || "").replace(/\s*\(.*\)\s*$/, "");
}

function renderScoredGroups() {
  const s = state.scored;
  if (!s) return;

  el("overallStatus").innerHTML = statusPill(s.overall.color);
  el("overallHeadline").textContent = s.overall.headline;

  // Things they love at this place: one quiet line in the venue card
  const likes = findLikesAtVenue(getCurrentVenue());
  const likesEl = el("venueLikes");
  if (likes.length) {
    likesEl.innerHTML = likes
      .map((l) => `<span class="like-chip"><span aria-hidden="true">♡</span> ${escapeHtml(l.love)} <span class="like-where">· ${escapeHtml(l.zone)}</span></span>`)
      .join("");
    likesEl.classList.remove("hidden");
  } else {
    likesEl.classList.add("hidden");
  }

  el("venueGroupList").innerHTML = SENSORY_GROUPS.map((grp) => {
    const items = s.items.filter((it) => grp.senses.includes(it.sense_id));
    if (!items.length) return "";

    const redCount = items.filter((i) => i.impact.color === "red").length;
    const amberCount = items.filter((i) => i.impact.color === "amber").length;
    const greyCount = items.filter((i) => i.impact.color === "grey").length;
    const greenCount = items.filter((i) => i.impact.color === "green").length;

    // The group shows its most important status, with how many items have it
    let groupColor = "green";
    let badge = statusPill("green");
    if (redCount > 0) {
      groupColor = "red";
      badge = statusPill("red", redCount);
    } else if (amberCount > 0) {
      groupColor = "amber";
      badge = statusPill("amber", amberCount);
    } else if (greyCount > 0 && greenCount === 0) {
      groupColor = "grey";
      badge = statusPill("grey");
    } else if (greyCount > 0) {
      badge = statusPill("grey", greyCount);
    }

    const isOpen = state.openVenueGroups.has(grp.id);
    const itemsHtml = isOpen
      ? `
        <div class="group-items">
          ${items
            .map((item) => {
              const globalIdx = s.items.indexOf(item);
              const tier = item.tier || "unknown";
              // "Still checking" already says it isn't confirmed, so the source tag only shows for known items
              const tierTag = tier !== "unknown" ? `<span class="tier-tag">${TIER_LABELS[tier] || tier}</span>` : "";
              return `
                <button type="button" class="fact-item-btn" data-item-idx="${globalIdx}">
                  <span class="fact-item-main">
                    <span class="fact-item-title">${escapeHtml(item.short_label)}</span>
                    ${statusPill(item.impact.color)}
                  </span>
                  <span class="fact-item-side">
                    ${tierTag}
                    <span class="item-chevron" aria-hidden="true">›</span>
                  </span>
                </button>
              `;
            })
            .join("")}
        </div>
      `
      : "";

    return `
      <div class="group-card group-${groupColor} ${isOpen ? "open" : ""}">
        <button type="button" class="group-summary venue-group-toggle" data-group="${grp.id}" aria-expanded="${isOpen}">
          <div class="group-left">
            <span class="group-emoji" aria-hidden="true">${grp.emoji}</span>
            <span class="group-title">${escapeHtml(grp.title)}</span>
          </div>
          <div class="group-right">
            ${badge}
            <span class="expand-arrow" aria-hidden="true">▾</span>
          </div>
        </button>
        ${itemsHtml}
      </div>
    `;
  }).join("");

  el("venueGroupList")
    .querySelectorAll(".venue-group-toggle")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        const gid = btn.dataset.group;
        if (state.openVenueGroups.has(gid)) state.openVenueGroups.delete(gid);
        else state.openVenueGroups.add(gid);
        renderScoredGroups();
      });
    });

  el("venueGroupList")
    .querySelectorAll(".fact-item-btn")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        openSourceModal(s.items[Number(btn.dataset.itemIdx)]);
      });
    });
}

function openSourceModal(item) {
  const tier = item.tier || "unknown";
  const tierEl = el("sourceModalTier");
  tierEl.className = "tier-tag";
  tierEl.textContent = TIER_LABELS[tier] || tier;
  el("sourceModalTitle").textContent = item.short_label;
  state.pendingPhotoBase64 = null;
  state.pendingPhotoMime = null;

  let sourceHtml = "";
  if (tier === "verified") {
    sourceHtml = `
      <div class="proof-box">
        <div><strong>Official source:</strong> ${escapeHtml(item.source_title || "Official page")}</div>
        ${item.where_to_look ? `<div class="muted">${escapeHtml(item.where_to_look)}</div>` : ""}
        ${item.verified_date ? `<div class="muted">Checked ${escapeHtml(item.verified_date)}</div>` : ""}
        ${
          item.source_url
            ? `<a class="cited-link" href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>`
            : ""
        }
      </div>
    `;
  } else if (tier === "reported") {
    const bulletsHtml = item.report_bullets?.length
      ? `<ul class="review-bullets">${item.report_bullets.map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul>`
      : "";
    const photoHtml = item.photo_summary
      ? `<div class="photo-ai-note">📷 Photo summary: ${escapeHtml(item.photo_summary)}</div>`
      : "";
    sourceHtml = `
      <div class="proof-box">
        <div><strong>${item.is_user_contributed ? "Your visit note:" : "Caregiver visit notes:"}</strong></div>
        <div>${escapeHtml(item.reported_summary || "Shared by families who visited.")}</div>
        ${bulletsHtml}
        ${photoHtml}
        ${item.verified_date ? `<div class="muted">Logged ${escapeHtml(item.verified_date)}</div>` : ""}
      </div>
    `;
  } else if (tier === "ai_estimate") {
    sourceHtml = `
      <div class="proof-box">
        <div><strong>Why:</strong> ${escapeHtml(item.reason || "Typical time-of-day pattern.")}</div>
      </div>
    `;
  } else {
    sourceHtml = `
      <div class="proof-box">
        <div><strong>Not guessed.</strong> ${escapeHtml(item.next_step || "Ask venue staff.")}</div>
      </div>
    `;
  }

  // Supplemental community review attached to verified / reported / AI-estimated items
  let communityNoteHtml = "";
  if (item.community_note) {
    const cn = item.community_note;
    const cnBullets = cn.bullet_points?.length
      ? `<ul class="review-bullets">${cn.bullet_points.map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul>`
      : "";
    const cnPhoto = cn.photo_summary
      ? `<div class="photo-ai-note">📷 Photo summary: ${escapeHtml(cn.photo_summary)}</div>`
      : "";
    communityNoteHtml = `
      <div class="proof-box">
        <div><strong>👥 Community review added:</strong></div>
        <div>${escapeHtml(cn.short_summary || "")}</div>
        ${cnBullets}
        ${cnPhoto}
      </div>
    `;
  }

  // Review form available on ALL sensory variables (open by default on Not Confirmed; collapsible on others)
  const reviewFormInner = `
    <div class="review-form-box">
      <strong>Share a quick review to help other families</strong>
      <span class="muted" id="reviewLevelLabel">How strong was it when you visited?</span>
      <div class="scale-btn-row" id="reviewLevelBtns" role="group" aria-labelledby="reviewLevelLabel">
        <button type="button" class="scale-pill" data-present="no" data-int="0" aria-pressed="false">None</button>
        <button type="button" class="scale-pill is-selected" data-present="yes" data-int="2" aria-pressed="true">Some</button>
        <button type="button" class="scale-pill" data-present="yes" data-int="3" aria-pressed="false">A lot</button>
      </div>
      <label class="visually-hidden" for="reviewNoteInput">Short note</label>
      <textarea
        id="reviewNoteInput"
        class="review-textarea"
        rows="2"
        placeholder="A short note is fine"
      ></textarea>
      ${state.geminiConfigured ? `<div class="photo-upload-row">
        <label class="photo-pick-label" for="reviewPhotoInput">📷 Add photo</label>
        <input id="reviewPhotoInput" type="file" accept="image/*" class="hidden" />
        <img id="reviewPhotoPreview" class="photo-thumb hidden" alt="Your photo" />
        <span class="muted photo-note">We describe only light, noise and crowds. The photo isn't kept.</span>
      </div>` : ""}
      <button id="submitReviewBtn" class="btn-primary-full" type="button">
        Save my note
      </button>
      <p id="reviewStatusMsg" class="muted" role="status"></p>
    </div>
  `;

  const reviewSectionHtml =
    tier === "unknown"
      ? reviewFormInner
      : `
        <details class="quiet-disclosure">
          <summary>💬 ${item.community_note ? "Update your note" : "Add a note about this"}</summary>
          ${reviewFormInner}
        </details>
      `;

  el("sourceModalBody").innerHTML = `
    <div>${statusPill(item.impact.color)}</div>
    <p>${escapeHtml(item.detail)}</p>
    ${sourceHtml}
    ${communityNoteHtml}
    ${reviewSectionHtml}
  `;

  bindReviewFormEvents(item);
  el("sourceModal").classList.remove("hidden");
  el("closeSourceModal").focus();
}

function bindReviewFormEvents(item) {
  let chosenPresent = "yes";
  let chosenIntensity = 2;

  el("reviewLevelBtns")
    ?.querySelectorAll(".scale-pill")
    .forEach((btn) => {
      btn.addEventListener("click", () => {
        chosenPresent = btn.dataset.present;
        chosenIntensity = Number(btn.dataset.int);
        selectOnly(el("reviewLevelBtns").querySelectorAll(".scale-pill"), btn);
      });
    });

  el("reviewPhotoInput")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    shrinkPhoto(file)
      .then((dataUrl) => {
        state.pendingPhotoBase64 = dataUrl;
        state.pendingPhotoMime = "image/jpeg";
        const thumb = el("reviewPhotoPreview");
        thumb.src = dataUrl;
        thumb.classList.remove("hidden");
      })
      .catch(() => {
        state.pendingPhotoBase64 = null;
        el("reviewStatusMsg").textContent = "That photo could not be read. You can still send your note.";
      });
  });

  el("submitReviewBtn")?.addEventListener("click", async () => {
    const note = (el("reviewNoteInput")?.value || "").trim();
    const status = el("reviewStatusMsg");
    status.textContent = "Summarising…";

    try {
      const venue = getCurrentVenue();
      const res = await fetch("/api/review/summarize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          venue_id: venue.id,
          fact_id: item.fact_id,
          sense_label: item.short_label,
          user_note: note,
          present: chosenPresent,
          location_intensity: chosenIntensity,
          image_base64: state.pendingPhotoBase64,
          image_mime_type: state.pendingPhotoMime,
        }),
      });
      if (!res.ok) throw await apiError(res);
      const data = await res.json();

      state.communityReports[item.fact_id] = {
        present: data.present,
        location_intensity: data.location_intensity,
        short_summary: data.short_summary,
        bullet_points: data.bullet_points || [],
        photo_summary: data.photo_summary || null,
        date: new Date().toISOString().slice(0, 10),
      };
      saveReports();
      track("report_added", { venue_id: state.selectedVenueId });
      clearRoadmap();
      await refreshScore();

      // Re-open the updated item so the person sees their note added
      const updated = state.scored?.items?.find((i) => i.fact_id === item.fact_id);
      if (updated) openSourceModal(updated);
    } catch (err) {
      status.textContent = `Your note wasn't saved. ${err.message}`;
    }
  });
}

/* ==================== SCREEN 5: FREE & EASY PLAN ==================== */
function getCalmingSceneSvg(zoneId, timeWindow) {
  const isEve = timeWindow === "evening";
  if (zoneId === "gbtb_flower_dome") {
    return `
      <svg viewBox="0 0 420 130" class="step-scene-svg" aria-hidden="true">
        <rect width="420" height="130" fill="#FFF7E8"/>
        <circle cx="355" cy="34" r="22" fill="#FDE4B4"/>
        <path d="M75,112 C95,38 325,38 345,112 Z" fill="#E8F4EC" stroke="#BBDAC4" stroke-width="2.5"/>
        <path d="M135,112 C155,56 265,56 285,112" fill="none" stroke="#C9E3D0" stroke-width="2"/>
        <circle cx="150" cy="96" r="14" fill="#A9D4B5"/>
        <circle cx="182" cy="88" r="18" fill="#8CC49E"/>
        <circle cx="242" cy="94" r="16" fill="#F2B89B"/>
        <circle cx="272" cy="98" r="12" fill="#A9D4B5"/>
        <rect y="110" width="420" height="20" fill="#E9DFCE"/>
      </svg>`;
  }
  if (zoneId === "gbtb_cloud_forest") {
    return `
      <svg viewBox="0 0 420 130" class="step-scene-svg" aria-hidden="true">
        <rect width="420" height="130" fill="#EAF4F2"/>
        <path d="M90,115 Q165,24 235,115 Z" fill="#A8CEBE"/>
        <path d="M170,115 Q235,34 315,115 Z" fill="#8BBCA9"/>
        <rect x="196" y="54" width="16" height="60" rx="8" fill="#DFF3F4"/>
        <ellipse cx="204" cy="112" rx="34" ry="8" fill="#CFEAE9"/>
        <circle cx="120" cy="48" r="18" fill="#FFFFFF" opacity="0.65"/>
        <circle cx="144" cy="46" r="14" fill="#FFFFFF" opacity="0.65"/>
        <circle cx="305" cy="44" r="20" fill="#FFFFFF" opacity="0.6"/>
        <rect y="112" width="420" height="18" fill="#DCECE8"/>
      </svg>`;
  }
  if (zoneId === "gbtb_supertree_grove") {
    const sky = isEve ? "#363D52" : "#FBF2E4";
    const canopy = isEve ? "#E29578" : "#8CC49E";
    const trunk = isEve ? "#6D5D7B" : "#C99F84";
    const stars = isEve
      ? `<circle cx="70" cy="28" r="2" fill="#FDE6B8"/><circle cx="130" cy="20" r="2.5" fill="#FDE6B8"/><circle cx="340" cy="26" r="2" fill="#FDE6B8"/>`
      : `<circle cx="350" cy="30" r="18" fill="#FDE4B4"/>`;
    return `
      <svg viewBox="0 0 420 130" class="step-scene-svg" aria-hidden="true">
        <rect width="420" height="130" fill="${sky}"/>
        ${stars}
        <path d="M132,115 L140,62 L148,115 Z" fill="${trunk}"/>
        <ellipse cx="140" cy="58" rx="32" ry="12" fill="${canopy}"/>
        <path d="M210,115 L220,46 L230,115 Z" fill="${trunk}"/>
        <ellipse cx="220" cy="42" rx="42" ry="14" fill="${canopy}"/>
        <path d="M294,115 L302,64 L310,115 Z" fill="${trunk}"/>
        <ellipse cx="302" cy="60" rx="30" ry="11" fill="${canopy}"/>
        <rect y="112" width="420" height="18" fill="${isEve ? "#444C66" : "#E7DEC9"}"/>
      </svg>`;
  }
  if (zoneId === "quiet_break") {
    return `
      <svg viewBox="0 0 420 130" class="step-scene-svg" aria-hidden="true">
        <rect width="420" height="130" fill="#F1F7F1"/>
        <circle cx="340" cy="36" r="20" fill="#FDE9C4"/>
        <ellipse cx="210" cy="112" rx="150" ry="12" fill="#DCEBDC"/>
        <rect x="160" y="78" width="100" height="12" rx="6" fill="#C9A98A"/>
        <rect x="170" y="90" width="8" height="20" fill="#B8977A"/>
        <rect x="242" y="90" width="8" height="20" fill="#B8977A"/>
        <circle cx="105" cy="80" r="26" fill="#A9D4B5"/>
        <rect x="101" y="96" width="8" height="18" fill="#B8977A"/>
      </svg>`;
  }
  if (zoneId === "np_library_zone") {
    return `
      <svg viewBox="0 0 420 130" class="step-scene-svg" aria-hidden="true">
        <rect width="420" height="130" fill="#F4F8F2"/>
        <rect x="95" y="32" width="230" height="80" rx="12" fill="#FFFDF8" stroke="#D8E5D6" stroke-width="2"/>
        <rect x="115" y="50" width="16" height="44" rx="4" fill="#A9D4B5"/>
        <rect x="136" y="56" width="14" height="38" rx="4" fill="#F2C6A0"/>
        <rect x="155" y="48" width="18" height="46" rx="4" fill="#BFD9E5"/>
        <rect x="248" y="66" width="56" height="28" rx="10" fill="#E8D7C5"/>
        <circle cx="276" cy="54" r="11" fill="#F4DFC8"/>
        <rect y="112" width="420" height="18" fill="#E4ECE1"/>
      </svg>`;
  }
  return `
    <svg viewBox="0 0 420 130" class="step-scene-svg" aria-hidden="true">
      <rect width="420" height="130" fill="#FAF2E8"/>
      <rect x="85" y="34" width="250" height="78" rx="16" fill="#FFFFFF" stroke="#E5D7C6" stroke-width="2"/>
      <path d="M165,112 L165,70 A45,45 0 0 1 255,70 L255,112 Z" fill="#EDF5EE"/>
      <circle cx="122" cy="88" r="14" fill="#C4DEC8"/>
      <circle cx="298" cy="88" r="14" fill="#F3CFB8"/>
      <rect y="112" width="420" height="18" fill="#EAE0D1"/>
    </svg>`;
}

function shorten(text, maxLen = 88) {
  if (!text || text.length <= maxLen) return text || "";
  const cut = text.slice(0, maxLen);
  const sp = cut.lastIndexOf(" ");
  return `${cut.slice(0, sp > 30 ? sp : maxLen)}…`;
}

function saveLastGuide(venueId) {
  try {
    localStorage.setItem(
      LAST_GUIDE_STORAGE_KEY,
      JSON.stringify({
        venue_id: venueId,
        time_window: state.timeWindow,
        saved_at: Date.now(),
        result: state.roadmapResult,
      })
    );
  } catch (_) {
    /* storage full or blocked: the guide just won't be available offline */
  }
}

function loadLastGuide(venueId) {
  try {
    const saved = JSON.parse(localStorage.getItem(LAST_GUIDE_STORAGE_KEY) || "null");
    return saved && saved.venue_id === venueId && saved.result ? saved : null;
  } catch (_) {
    return null;
  }
}

function clearPersonalData() {
  [PROFILE_STORAGE_KEY, TRIPS_STORAGE_KEY, REPORTS_STORAGE_KEY, LAST_GUIDE_STORAGE_KEY].forEach((k) => {
    try {
      localStorage.removeItem(k);
    } catch (_) {
      /* storage unavailable: nothing saved to remove */
    }
  });
  state.profile = structuredClone(state.demoProfiles.ethan);
  state.trips = [];
  state.communityReports = {};
  state.presetDraft = null;
  state.showScaleNotice = false;
  state.openPrefGroups?.clear?.();
  state.pendingPhotoBase64 = null;
  clearRoadmap();
  updateHeaderPill();
}

function clearRoadmap() {
  state.roadmapResult = null;
  el("roadmapContent").classList.add("hidden");
}

function renderPlanHeader() {
  const venue = getCurrentVenue();
  const timeLabel = state.timeWindow.charAt(0).toUpperCase() + state.timeWindow.slice(1);
  el("planKicker").textContent = `${venue?.name || "Gardens by the Bay"} · ${timeLabel}`;
}

async function handleBuildRoadmap() {
  const venue = getCurrentVenue();
  if (!venue) return;

  renderPlanHeader();
  el("roadmapContent").classList.add("hidden");
  el("roadmapLoading").classList.remove("hidden");

  try {
    const res = await fetch("/api/roadmap", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        venue_id: venue.id,
        time_window: state.timeWindow,
        profile: buildProfilePayload(),
        community_reports: state.communityReports,
      }),
    });
    if (!res.ok) throw await apiError(res);
    state.roadmapResult = await res.json();
    saveLastGuide(venue.id);
    el("savedGuideNote").classList.add("hidden");
    renderRoadmap();
    track("guide_opened", placeContext());
  } catch (err) {
    const saved = loadLastGuide(venue.id);
    if (saved && !navigator.onLine) {
      state.roadmapResult = saved.result;
      const when = new Date(saved.saved_at).toLocaleDateString("en-SG", { day: "numeric", month: "short" });
      el("savedGuideNote").textContent = `No signal. This is the ${saved.time_window} guide you opened on ${when}.`;
      el("savedGuideNote").classList.remove("hidden");
      renderRoadmap();
    } else if (!navigator.onLine) {
      alert("No signal right now. Open the Visit guide once with signal and it will be saved for later.");
    } else {
      alert(`The Visit guide didn't load. ${err.message}`);
    }
  } finally {
    el("roadmapLoading").classList.add("hidden");
  }
}

/* ==================== VISIT GUIDE ====================
   One page with four sections and a sticky jump bar (no tabs, no Back/Next):
   Before you go · Key moments · Places · Break spots. */
const GUIDE_SECTIONS = ["guideBefore", "guideMoments", "guidePlaces", "guideBreaks"];
let guideObserver = null;

function jumpToSection(id) {
  const target = el(id);
  if (!target) return;
  target.scrollIntoView({ behavior: scrollBehaviour(), block: "start" });
  const heading = target.querySelector("h2");
  if (heading) {
    heading.setAttribute("tabindex", "-1");
    heading.focus({ preventScroll: true });
  }
  setActiveJump(id);
}

function setActiveJump(id) {
  document.querySelectorAll(".jump-link").forEach((l) => {
    if (l.dataset.jump === id) l.setAttribute("aria-current", "true");
    else l.removeAttribute("aria-current");
  });
}

function watchGuideSections() {
  guideObserver?.disconnect();
  if (!("IntersectionObserver" in window)) return;
  guideObserver = new IntersectionObserver(
    (entries) => {
      const visible = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible.length) setActiveJump(visible[0].target.id);
    },
    { rootMargin: "-200px 0px -55% 0px" }
  );
  GUIDE_SECTIONS.forEach((id) => el(id) && guideObserver.observe(el(id)));
}

/* "5-min cue: 'Next is X...'" -> { when: "5 min before", line: "Next is X..." } */
function splitCue(text) {
  const m = String(text || "").match(/^(\d+)-min cue:\s*['"‘“]?(.*?)['"’”]?$/);
  if (m) return { when: `${m[1]} min before`, line: m[2] };
  return { when: "", line: String(text || "") };
}

function zoneNameById(zoneId) {
  const z = getCurrentVenue()?.zones?.find((x) => x.id === zoneId);
  return z ? shortZoneName(z.name) : "";
}

function timeChip(hint) {
  return /\d/.test(hint || "") ? `<span class="chip"><span aria-hidden="true">🕒</span> ${escapeHtml(hint)}</span>` : "";
}

function renderRoadmap() {
  const data = state.roadmapResult;
  if (!data) return;
  const rm = data.roadmap || {};
  const steps = rm.steps || [];
  const sp = rm.support_plan || {};
  const isSelf = state.profile.mode === "self";
  const places = steps.filter((s) => s.step_type !== "break");
  const breaks = steps.filter((s) => s.step_type === "break");
  if (places[0]?.zone_id) state.activeZoneId = places[0].zone_id;

  /* ---- Before you go ---- */
  const rows = [];
  const bring = (rm.prep_checklist || []).filter(Boolean);
  if (bring.length) {
    rows.push(`<li><span class="info-label">Bring</span><span class="pill-wrap">${bring.map((b) => `<span class="chip">${escapeHtml(b)}</span>`).join("")}</span></li>`);
  }
  const plannedTxt = `${places.length} ${places.length === 1 ? "place" : "places"}${breaks.length ? `, ${breaks.length} planned ${breaks.length === 1 ? "break" : "breaks"}` : ""}`;
  rows.push(`<li><span class="info-label">Today</span><span>${plannedTxt}</span></li>`);
  const skipped = sp.skipped_for_comfort || [];
  if (skipped.length) {
    rows.push(`<li><span class="info-label">Left out</span><span class="left-out-row">${skipped
      .map((z) => `<span>${escapeHtml(shortZoneName(z.zone_name))}</span>${statusPill(z.zone_colour)}`)
      .join("")}<span class="muted">Left out today for comfort. Try another time.</span></span></li>`);
  }
  const note = rm.conflict_resolution || "";
  if (note && !/left out today/i.test(note)) {
    rows.push(`<li><span class="info-label">Good to know</span><span>${escapeHtml(note)}</span></li>`);
  }
  (rm.honest_gaps || []).forEach((g) => {
    const text = String(g).replace(/:\s*Not confirmed\.?\s*/i, ": ");
    rows.push(`<li><span class="info-label">${statusPill("grey")}</span><span>${escapeHtml(text)}</span></li>`);
  });
  el("guideBeforeBody").innerHTML = `<ul class="info-list">${rows.join("")}</ul>`;

  /* ---- Key moments: every change, in order ---- */
  let placeNo = 0;
  el("guideMomentsList").innerHTML = steps
    .map((s) => {
      const cue = splitCue(s.transition_warning);
      const sayLabel = isSelf ? "Remind yourself" : "Say";
      const cueHtml = cue.line
        ? `<div class="say-line"><span class="cue-label">${sayLabel}${cue.when ? `, ${escapeHtml(cue.when)}` : ""}</span>${escapeHtml(cue.line)}</div>`
        : "";
      if (s.step_type === "break") {
        const after = zoneNameById(s.zone_id);
        return `
          <li class="moment">
            <span class="moment-num" aria-hidden="true">☕</span>
            <div class="moment-body">
              <span class="moment-title">Quiet break${after ? ` after ${escapeHtml(after)}` : ""}</span>
              <div class="pill-wrap">${timeChip(s.timing_hint) || (s.timing_hint ? `<span class="chip">${escapeHtml(s.timing_hint)}</span>` : "")}</div>
              ${cueHtml}
              <span class="muted">Where: ${escapeHtml(s.escape_quiet_spot?.name || "nearest quiet spot")} (see Break spots)</span>
            </div>
          </li>`;
      }
      const name = shortZoneName(s.zone_name);
      placeNo += 1;
      const prep = s.prep_action || `Keep ${(state.profile.helpers?.[0] || "ear defenders").toLowerCase()} handy.`;
      return `
        <li class="moment">
          <span class="moment-num" aria-hidden="true">${placeNo}</span>
          <div class="moment-body">
            <span class="moment-title">${placeNo === 1 ? "Arriving at" : "Before"} ${escapeHtml(name)}</span>
            ${timeChip(s.timing_hint) ? `<div class="pill-wrap">${timeChip(s.timing_hint)}</div>` : ""}
            ${cueHtml}
            <div><span class="cue-label">Have ready</span>${escapeHtml(prep)}</div>
            ${s.support_tip ? `<div><span class="cue-label">Tip</span>${escapeHtml(s.support_tip)}</div>` : ""}
          </div>
        </li>`;
    })
    .join("");

  /* ---- Places ---- */
  el("guidePlacesList").innerHTML = places
    .map((s, i) => {
      const scene = getCalmingSceneSvg(s.zone_id, state.timeWindow);
      const pills = [
        s.zone_colour ? statusPill(s.zone_colour) : "",
        s.optional ? statusPill("optional") : "",
        timeChip(s.timing_hint),
      ].join("");
      const quiet = s.escape_quiet_spot;
      const quietHtml = quiet
        ? `<div class="quiet-card"><span class="quiet-card-title"><span aria-hidden="true">🌿</span> Nearest quiet spot</span>${escapeHtml(quiet.name)}${quiet.walk_estimate ? ` · ${escapeHtml(quiet.walk_estimate)}` : ""}</div>`
        : `<div class="quiet-card"><span class="quiet-card-title"><span aria-hidden="true">🌿</span> Nearest quiet spot</span>No quiet room is confirmed here. Step outside or ask staff.</div>`;
      const cited = (s.cited_sources || [])
        .filter((src) => src.tier === "verified" && src.source_url)
        .slice(0, 2)
        .map((src) => `<a class="cited-link" href="${escapeHtml(src.source_url)}" target="_blank" rel="noopener noreferrer">Source: ${escapeHtml(src.short_label)} ↗</a>`)
        .join("");
      return `
        <article class="place-card" aria-labelledby="place-${i}">
          <div class="place-scene">${scene}</div>
          <div class="place-body">
            <div class="place-head">
              <span class="place-num" aria-hidden="true">${i + 1}</span>
              <h3 id="place-${i}" class="place-title">${escapeHtml(s.zone_name)}</h3>
            </div>
            <div class="pill-wrap">${pills}</div>
            ${s.optional ? `<p class="muted">You can skip this one.</p>` : ""}
            <div><span class="cue-label">What it's like</span>${escapeHtml(s.what_to_expect)}</div>
            ${quietHtml}
            ${cited ? `<div class="cited-row">${cited}</div>` : ""}
          </div>
        </article>`;
    })
    .join("");

  /* ---- Break spots: each quiet spot once, with any planned break there ---- */
  const spots = new Map();
  steps.forEach((s) => {
    const q = s.escape_quiet_spot;
    if (!q?.id) return;
    if (!spots.has(q.id)) spots.set(q.id, { spot: q, near: [], planned: [] });
    const entry = spots.get(q.id);
    if (s.step_type === "break") entry.planned.push(s);
    else {
      const n = shortZoneName(s.zone_name);
      if (!entry.near.includes(n)) entry.near.push(n);
    }
  });
  el("guideBreaksList").innerHTML = spots.size
    ? Array.from(spots.values())
        .map(({ spot, near, planned }) => {
          const plannedHtml = planned
            .map((b) => {
              const after = zoneNameById(b.zone_id);
              return `<div><strong>Planned break${after ? ` after ${escapeHtml(after)}` : ""}</strong>${b.timing_hint ? ` · ${escapeHtml(b.timing_hint)}` : ""}</div>`;
            })
            .join("");
          const features = (spot.features || []).slice(0, 3).map((f) => `<span class="chip">${escapeHtml(f)}</span>`).join("");
          return `
            <div class="quiet-card">
              <span class="quiet-card-title"><span aria-hidden="true">🌿</span> ${escapeHtml(spot.name)}</span>
              ${plannedHtml}
              ${spot.exact_location ? `<div>${escapeHtml(spot.exact_location)}</div>` : ""}
              <div>${spot.walk_estimate ? `${escapeHtml(spot.walk_estimate)}` : ""}${near.length ? ` · Near ${escapeHtml(near.join(", "))}` : ""}</div>
              ${spot.hours ? `<div>Open ${escapeHtml(spot.hours)}</div>` : ""}
              <div class="pill-wrap" style="margin-top:6px"><span class="tier-tag">${TIER_LABELS[spot.tier] || spot.tier}</span>${features}</div>
            </div>`;
        })
        .join("")
    : `<div class="card">No quiet spot is recorded for this place yet. Step outside or ask staff.</div>`;

  el("jumpPlacesCount").textContent = places.length;
  el("jumpBreaksCount").textContent = spots.size || "";
  el("roadmapContent").classList.remove("hidden");
  setActiveJump("guideBefore");
  watchGuideSections();
}

/* ==================== SCREEN 6: CHECK-IN & CONTINUITY ==================== */
function renderCheckinSelect() {
  el("checkinSenseSelect").innerHTML = state.senses
    .map((s) => `<option value="${s.id}">${escapeHtml(s.label)}</option>`)
    .join("");
}

function renderCheckinView() {
  const venue = getCurrentVenue();
  const isSelf = state.profile.mode === "self";
  el("checkinFormWrap").classList.remove("hidden");
  el("checkinDoneWrap").classList.add("hidden");
  el("checkinVenueTag").textContent = `${venue?.name || "Outing"} · ${state.timeWindow}`;
  el("checkinTitle").textContent = isSelf
    ? "How did it feel?"
    : `How did ${state.profile.name} feel?`;

  state.checkinScaleVal = 0;
  state.checkinMemoryTags.clear();
  document.querySelectorAll("#checkinTagsGrid .mem-tag-btn").forEach((b) => {
    b.classList.remove("active");
    b.setAttribute("aria-pressed", "false");
  });
  const scaleBtns = document.querySelectorAll("#checkinScaleBtns .scale-pill");
  selectOnly(scaleBtns, Array.from(scaleBtns).find((b) => b.dataset.val === "0"));
}

function handleSaveCheckin() {
  const venue = getCurrentVenue();
  const chosenTags = Array.from(state.checkinMemoryTags);
  let updateNote = chosenTags.length ? chosenTags.slice(0, 2).join(" · ") : "Profile unchanged";

  if (state.checkinScaleVal > 0) {
    const senseId = el("checkinSenseSelect").value;
    setUserValue(senseId, state.checkinScaleVal);
    const scoreTxt = `${getSenseById(senseId).short_label} → ${state.checkinScaleVal}/5`;
    updateNote = chosenTags.length ? `${scoreTxt} · ${chosenTags[0]}` : scoreTxt;
  }

  // Persist survey memory on the profile so the next visit guide adapts
  if (!Array.isArray(state.profile.trip_memory)) state.profile.trip_memory = [];
  state.profile.trip_memory.unshift({
    venue: venue?.name || "Outing",
    mood: state.checkinMood,
    tags: chosenTags.length ? chosenTags : [`Last outing felt ${state.checkinMood}`],
  });
  state.profile.trip_memory = state.profile.trip_memory.slice(0, 5);
  saveProfile();

  state.trips.unshift({
    id: Date.now(),
    venueId: venue?.id || "gardens_by_the_bay",
    venueName: venue?.name || "Gardens by the Bay",
    timeWindow: state.timeWindow.charAt(0).toUpperCase() + state.timeWindow.slice(1),
    mood: state.checkinMood,
    note: updateNote,
  });
  state.trips = state.trips.slice(0, 8);
  saveTrips();

  const remembered = chosenTags.length || state.checkinScaleVal > 0;
  el("checkinDoneSummary").textContent = remembered
    ? `${venue?.name} (${state.timeWindow}) is saved. CalmOut will remember "${updateNote}" next time.`
    : `${venue?.name} (${state.timeWindow}) is saved.`;
  el("checkinFormWrap").classList.add("hidden");
  el("checkinDoneWrap").classList.remove("hidden");
  document.querySelectorAll("[data-would-use]").forEach((b) => {
    b.setAttribute("aria-pressed", "false");
    b.disabled = false;
  });
  el("wouldUseThanks").classList.add("hidden");
  track("checkin_done", placeContext());
}

/* ==================== ZERO-QUESTION LIVE "TOO MUCH" EMERGENCY STOP ==================== */
function openTooMuchModal(zoneId) {
  const venue = getCurrentVenue();
  if (!venue) return;

  const activeZone =
    venue.zones?.find((z) => z.id === zoneId) ||
    venue.zones?.find((z) => z.id === state.activeZoneId) ||
    venue.zones?.[0];

  const spotMap = Object.fromEntries((venue.quiet_spots || []).map((q) => [q.id, q]));
  let spot = activeZone?.nearest_quiet_zone_id
    ? spotMap[activeZone.nearest_quiet_zone_id]
    : null;
  if (!spot && venue.quiet_spots?.length) spot = venue.quiet_spots[0];

  // Zero questions asked — show active live location pill right away
  el("rescueLocationBadge").textContent = `📍 Live · ${activeZone?.name || venue.name}`;

  if (!spot) {
    el("rescueSpotCard").innerHTML = `
      <h3 class="quiet-spot-name">Step out to a quiet area</h3>
      <p class="quiet-spot-detail">No indoor quiet room is confirmed here. Head to the nearest shaded exit or ask staff.</p>
    `;
  } else {
    el("rescueSpotCard").innerHTML = `
      <span class="tier-tag">${TIER_LABELS[spot.tier] || spot.tier}</span>
      <h3 class="quiet-spot-name">${escapeHtml(spot.name)}</h3>
      <p class="quiet-spot-detail"><strong>${escapeHtml(spot.walk_estimate || "Short walk")}</strong> · ${escapeHtml(spot.exact_location)}</p>
      <p class="muted">Open: ${escapeHtml(spot.hours)}</p>
    `;
  }

  // Auto-open warm, larger, ultra-legible Quiet Card immediately (zero extra taps!)
  const isSelf = state.profile.mode === "self";
  const name = state.profile.name || "Ethan";
  const helpers = state.profile.helpers || ["Ear defenders", "5-min quiet break"];

  if (isSelf) {
    el("autoQuietCard").innerHTML = `
      <p class="quiet-card-message">
        I need a quiet space for a few minutes. Thank you for understanding.
      </p>
    `;
  } else {
    el("autoQuietCard").innerHTML = `
      <p class="quiet-card-message">
        ${escapeHtml(name)} needs a quiet space for a few minutes. Thank you.
      </p>
      <div class="pill-wrap" style="margin-top:12px">
        ${helpers.slice(0, 3).map((h) => `<span class="helper-chip-lg">✓ ${escapeHtml(h)}</span>`).join("")}
      </div>
    `;
  }

  el("tooMuchModal").classList.remove("hidden");
  track("too_much_pressed", { venue_id: state.selectedVenueId });
}

async function handleOnboardingDraft() {
  const text = el("onboardingInput").value.trim();
  if (text.length < 5) {
    el("onboardingStatus").textContent = "Type a short sentence first.";
    return;
  }
  el("onboardingStatus").textContent = "Filling profile…";
  try {
    const res = await fetch("/api/onboarding", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        description: text,
        mode: state.profile.mode,
        conditions: state.profile.conditions?.length ? state.profile.conditions : ["autism"],
      }),
    });
    const data = await res.json();
    if (data.draft) {
      state.profile.name = data.draft.name || state.profile.name;
      if (data.draft.support_level) state.profile.support_level = data.draft.support_level;
      state.profile.sensitivities = {
        ...state.profile.sensitivities,
        ...(data.draft.sensitivities || {}),
      };
      if (data.draft.helpers?.length) state.profile.helpers = data.draft.helpers;
      if (data.draft.loves?.length) state.profile.loves = data.draft.loves;
      el("prefsSavedBar").classList.add("hidden");
      renderPreferencesPage();
      el("onboardingStatus").textContent = "Filled in. Please check it, then tap Save profile.";
    }
  } catch (err) {
    el("onboardingStatus").textContent = `That didn't work. ${err.message}`;
  }
}

init();
