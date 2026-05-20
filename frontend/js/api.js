// ── API Base URL — configurable with sane defaults ─────────────────────────────
const _origin = window.location.hostname;
const _protocol = window.location.protocol;
const _port = window.location.port;
const _isNgrok = _origin.includes('ngrok');
const _isProxy = _port === '8080';
const _runtime = window.__EDUSPHERE_CONFIG__ || {};
const _backendPort = _runtime.backendPort || localStorage.getItem("backendPort") || "5000";
const API_BASE = _runtime.apiBaseUrl || ((_isNgrok || _isProxy)
  ? `${_protocol}//${_origin}${_port ? ':' + _port : ''}/api`
  : `${_protocol}//${_origin}:${_backendPort}/api`);
 
// ── Theme System (dark/light) ──────────────────────────────────────────────────
const THEME_KEY = "theme";
function getSystemTheme() {
  return window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}
function getTheme() {
  return localStorage.getItem(THEME_KEY) || getSystemTheme();
}
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
}
function setTheme(theme) {
  localStorage.setItem(THEME_KEY, theme);
  applyTheme(theme);
}
function toggleTheme() {
  const next = getTheme() === "light" ? "dark" : "light";
  setTheme(next);
  return next;
}
function ensureThemeToggle() {
  if (!document.body || document.body.dataset.themeToggle === "false") return;
  if (document.querySelector(".theme-toggle")) return;
  const btn = document.createElement("button");
  btn.className = "theme-toggle";
  btn.setAttribute("type", "button");
  btn.setAttribute("aria-label", "Toggle dark and light mode");
  btn.innerHTML = '<span class="theme-icon-dark">🌙</span><span class="theme-icon-light">☀️</span>';
  btn.addEventListener("click", () => {
    const active = toggleTheme();
    toast(`Switched to ${active} mode`, "info", 1800);
  });
  document.body.appendChild(btn);
}
function initTheme() {
  applyTheme(getTheme());
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ensureThemeToggle, { once: true });
  } else {
    ensureThemeToggle();
  }
}
initTheme();


function getToken() { return localStorage.getItem("token"); }
function getUser() {
  const u = localStorage.getItem("user");
  return u ? JSON.parse(u) : null;
}
function setAuth(token, user) {
  localStorage.setItem("token", token);
  localStorage.setItem("user", JSON.stringify(user));
}
function clearAuth() {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
}

async function apiCall(method, endpoint, body = null, isFormData = false) {
  const headers = { "Authorization": `Bearer ${getToken()}` };
  if (!isFormData && body) headers["Content-Type"] = "application/json";

  const opts = { method, headers };
  if (body) opts.body = isFormData ? body : JSON.stringify(body);

  try {
    const response = await fetch(`${API_BASE}${endpoint}`, opts);
    const data = await response.json().catch(() => ({}));
    
    if (!response.ok) {
      // Handle specific error codes
      if (response.status === 401) {
        clearAuth();
        window.location.href = "/login.html";
        throw new Error("Session expired. Please login again.");
      }
      if (response.status === 403) {
        throw new Error(data.error || "Access denied. You don't have permission for this action.");
      }
      if (response.status === 404) {
        throw new Error(data.error || "Resource not found.");
      }
      if (response.status === 413) {
        throw new Error("File too large. Please reduce file size and try again.");
      }
      if (response.status >= 500) {
        throw new Error(data.error || "Server error. Please try again later.");
      }
      throw new Error(data.error || `Request failed: ${response.statusText}`);
    }
    return data;
  } catch (error) {
    if (error instanceof TypeError && error.message.includes('fetch')) {
      throw new Error("Network error. Please check your connection and try again.");
    }
    throw error;
  }
}

// Convenience wrappers
const api = {
  get: (ep) => apiCall("GET", ep),
  post: (ep, body) => apiCall("POST", ep, body),
  put: (ep, body) => apiCall("PUT", ep, body),
  delete: (ep) => apiCall("DELETE", ep),
  upload: (ep, formData) => apiCall("POST", ep, formData, true),
};

// Toast notification system
function toast(message, type = "info", duration = 4000) {
  const container = document.getElementById("toast-container") || createToastContainer();
  const t = document.createElement("div");
  const icons = { success: "✅", error: "❌", info: "💡" };
  t.className = `toast ${type}`;
  t.innerHTML = `<span>${icons[type] || "ℹ️"}</span><span>${message}</span>`;
  container.appendChild(t);
  setTimeout(() => { t.style.opacity = "0"; t.style.transform = "translateX(100%)"; t.style.transition = "all .3s"; setTimeout(() => t.remove(), 300); }, duration);
}
function createToastContainer() {
  const el = document.createElement("div");
  el.id = "toast-container";
  el.className = "toast-container";
  document.body.appendChild(el);
  return el;
}

// Modal helpers
function openModal(id) { document.getElementById(id)?.classList.add("show"); }
function closeModal(id) { document.getElementById(id)?.classList.remove("show"); }

// Tab system
function initTabs() {
  document.querySelectorAll(".tab").forEach(tab => {
    tab.addEventListener("click", () => {
      const group = tab.dataset.tabGroup || "default";
      const target = tab.dataset.tab;
      document.querySelectorAll(`[data-tab-group="${group}"] .tab`).forEach(t => t.classList.remove("active"));
      document.querySelectorAll(`[data-tab-group="${group}"] .tab-content`).forEach(c => c.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(target)?.classList.add("active");
    });
  });
}

// Auth guard — redirect if no token
function requireAuth(allowedRoles = []) {
  const token = getToken();
  const user = getUser();
  if (!token || !user) { window.location.href = "/login.html"; return null; }
  if (allowedRoles.length && !allowedRoles.includes(user.role)) {
    window.location.href = "/login.html";
    return null;
  }
  return user;
}

// Render user info in sidebar
function renderSidebarUser() {
  const user = getUser();
  if (!user) return;
  const nameEl = document.getElementById("user-name");
  const roleEl = document.getElementById("user-role");
  const avatarEl = document.getElementById("user-avatar");
  if (nameEl) nameEl.textContent = user.name;
  if (roleEl) roleEl.textContent = user.role;
  if (avatarEl) avatarEl.textContent = user.name.charAt(0).toUpperCase();
}

// Logout
function logout() {
  clearAuth();
  window.location.href = "/index.html";
}

// Format date
function fmtDate(d) {
  return d ? new Date(d).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";
}
function fmtTime(d) {
  return d ? new Date(d).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : "";
}

// Loading state helpers
function setLoading(btnId, loading) {
  const btn = document.getElementById(btnId);
  if (!btn) return;
  btn.disabled = loading;
  btn.classList.toggle("loading", loading);
}

// Enhanced API methods for EduSphere platform
const API = {
  // Authentication
  register: async (data) => {
    const res = await api.post("/auth/register", data);
    if (res.token) setAuth(res.token, res.user);
    return res;
  },
  
  login: async (email, password) => {
    const res = await api.post("/auth/login", { email, password });
    if (res.token) setAuth(res.token, res.user);
    return res;
  },
  
  getProfile: () => api.get("/auth/me"),
  
  // Textbooks
  getTextbooks: () => api.get("/textbook/list"),
  getTextbook: (id) => api.get(`/textbook/${id}`),
  uploadTextbook: (formData) => api.upload("/textbook/upload", formData),
  updateTextbook: (id, data) => api.put(`/textbook/${id}`, data),
  getTextbookContent: (id) => api.get(`/textbook/${id}/content`),
  
  // Quizzes
  getQuizzes: () => api.get("/quiz/list"),
  getQuiz: (id) => api.get(`/quiz/${id}`),
  generateQuiz: (data) => api.post("/quiz/generate", data),
  attemptQuiz: (quizId, answers) => api.post("/quiz/attempt", { quiz_id: quizId, answers }),
  assignQuiz: (quizId, classroomId) => api.post(`/quiz/${quizId}/assign`, { classroom_id: classroomId }),
  getQuizResults: (quizId) => api.get(`/quiz/results/${quizId}`),
  
  // Worksheets
  generateWorksheet: (data) => api.post("/worksheet/generate", data),
  
  // Flashcards
  generateFlashcards: (data) => api.post("/flashcard/generate", data),
  
  // AI Tutor
  tutorChat: async (message, sessionId = null, textbookId = null) => {
    return await api.post("/tutor/chat", {
      message,
      session_id: sessionId,
      textbook_id: textbookId
    });
  },
  getTutorSessions: () => api.get("/tutor/sessions"),
  getTutorSession: (sessionId) => api.get(`/tutor/sessions/${sessionId}`),
  deleteTutorSession: (sessionId) => api.delete(`/tutor/sessions/${sessionId}`),
  
  // 3D Models
  get3DModels: () => api.get("/3d/list"),  // Returns all enabled models (admin uploads + pre-loaded)
  upload3DModel: (formData) => api.upload("/3d/upload", formData),
  update3DModel: (id, data) => api.put(`/3d/${id}`, data),
  delete3DModel: (id) => api.delete(`/3d/${id}`),
  log3DUsage: (modelId, timeSpent, interactions = 0) =>
    api.post("/3d/track-usage", { model_id: modelId, time_spent: timeSpent, interactions }),
  
  // Classrooms
  getClassrooms: () => api.get("/classroom/list"),
  createClassroom: (data) => api.post("/classroom/create", data),
  getClassroom: (id) => api.get(`/classroom/${id}`),
  enrollStudent: (id, studentId) => api.post(`/classroom/${id}/enroll`, { student_id: studentId }),
  removeStudent: (id, studentId) => api.delete(`/classroom/${id}/remove/${studentId}`),
  
  // Analytics
  getTeacherAnalytics: () => api.get("/analytics/teacher"),
  getStudentAnalytics: () => api.get("/analytics/student"),
  getAdminAnalytics: () => api.get("/analytics/admin"),
};

// Export for module systems (if needed)
if (typeof module !== 'undefined' && module.exports) {
  module.exports = { API, api, getToken, getUser, setAuth, clearAuth, getTheme, setTheme, toggleTheme };
}
