import { api } from './api.js';
window.api = api;
import {
  addChatMessage,
  showTypingIndicator,
  removeTypingIndicator,
  showPipelineTracker,
  updatePipelineStep,
  updatePipelineTotalTime,
  removePipelineTracker,
  renderCodeExecutionResult,
  parseMarkdown,
  escapeHtml
} from './components.js';
import { trimLastExchange } from './utils.js';
import { renderBriefingDashboard } from './dashboards/briefing.js';
import { renderScoutDashboard } from './dashboards/scout.js';
import { renderReportDashboard } from './dashboards/report.js';
import { renderTaskPlan, showTaskInput } from './task_planner.js?v=1005';
import { InterestsManager } from './interests.js';
import { initConnections } from './connections.js';

// --- Session + History (GitHub-old behavior, fixed to avoid duplication) ---
let sessionId = sessionStorage.getItem('rafiq_session_id') || Math.random().toString(36).slice(2);
sessionStorage.setItem('rafiq_session_id', sessionId);
const SESSIONS_KEY = 'rafiq_sessions';
let sessions = {};

const state = {
  files: [],
  sessionId,
  isGenerating: false,
  activeEventSource: null,
  activeJobId: null
};
window.__rafiqComponents = { addChatMessage };
/**
 * Regenerate the last answer.
 *
 * The old version copied the last question into the box and sent it again, so
 * the question appeared twice in the chat and the answer being replaced stayed
 * above the new one. It also dropped any files attached to that question. Now
 * the question and its answer come off the conversation, the chat is redrawn
 * from what is left, and the question goes back once with its files.
 */
window.__rafiqRegenerate = () => {
  const input = byId('chat-input');
  if (!input || state.isGenerating) return;
  const s = sessions[sessionId];
  if (!s) return;
  const { keep, ask } = trimLastExchange(s.messages);
  if (!ask) return;
  s.messages = keep;
  saveSessions();
  loadSession(sessionId, { silent: true });
  state.files = Array.isArray(ask.files) ? ask.files.slice() : [];
  renderFilePreview();
  input.value = ask.text || '';
  sendMessage();
};
const HEADER_ICONS = {
  sun: `<svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"></path><circle cx="12" cy="12" r="4"></circle></svg>`,
  moon: `<svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3c0 5 4 9 9 9 .27 0 .53-.01.79-.03z"></path></svg>`,
  scout: `<svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"></circle><path d="m21 21-4.3-4.3"></path></svg>`,
  report: `<svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>`
};

const MODEL_META = {
  gemini: { 
    name: "Gemini 3.1 Flash Lite", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#8b5cf6" stroke-width="2"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
    type: "API",
    color: "#a855f7"
  },
  grok: { 
    name: "Llama 3.3 70B (Groq)", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#fff" stroke-width="2"><path d="M12 2L2 22M22 2L12 22M2 2h20M2 22h20"/></svg>`,
    type: "API",
    color: "#ffffff"
  },
  phi3: { 
    name: "Phi-3 3.8B (Local)", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20"><path fill="#f35022" d="M1 1h10v10H1z"/><path fill="#80bb03" d="M13 1h10v10H13z"/><path fill="#00a1f1" d="M1 13h10v10H1z"/><path fill="#ffbb00" d="M13 13h10v10H13z"/></svg>`,
    type: "Local",
    color: "#10b981"
  },
  gemma: { 
    name: "Gemma 2 4B (Local)", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#f59e0b" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 2v20M2 12h20"/></svg>`,
    type: "Local",
    color: "#10b981"
  },
  qwen: { 
    name: "Qwen 3 4B", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#10b981" stroke-width="2"><path d="M12 3l9 4.5v9L12 21l-9-4.5v-9L12 3z"/><path d="M12 12l9-4.5M12 12l-9-4.5M12 12v9"/></svg>`,
    type: "Local",
    color: "#10b981"
  },
  qwen3: { 
    name: "Qwen 2.5 3B (Instruct)", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#10b981" stroke-width="2"><path d="M12 3l9 4.5v9L12 21l-9-4.5v-9L12 3z"/><path d="M12 12l9-4.5M12 12l-9-4.5M12 12v9"/></svg>`,
    type: "Local",
    color: "#10b981"
  },
  qwen_coder: { 
    name: "Qwen 2.5 Coder 3B", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#10b981" stroke-width="2"><path d="M16 18l6-6-6-6M8 6l-6 6 6 6"/></svg>`,
    type: "Local",
    color: "#10b981"
  },
  granite4: { 
    name: "IBM Granite 3.0", 
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#6366f1" stroke-width="2"><path d="M4 4h16v16H4z"/><path d="M4 8h16M4 12h16M4 16h16"/></svg>`,
    type: "Local",
    color: "#10b981"
  },
  default: {
    name: "AI Model",
    icon: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>`,
    type: "Local",
    color: "#94a3b8"
  }
};

/**
 * Which model the server says it is running, and a label for it.
 *
 * The picker used to trust localStorage: it drew the saved model as current
 * and then fired the load in the background with the error swallowed, so a
 * refused switch still showed the new model's name next to answers coming from
 * the old one.
 */
async function readActiveModel() {
  try {
    const st = await (await fetch('/api/system/models/status')).json();
    return { model: st?.api_model || '', provider: st?.api_provider || 'api' };
  } catch {
    return null;
  }
}

function modelMetaFor(model) {
  const id = String(model || '').toLowerCase();
  let meta = MODEL_META.default;
  const keys = Object.keys(MODEL_META).sort((a, b) => b.length - a.length);
  for (const k of keys) {
    if (id === k || id.includes(k)) { meta = MODEL_META[k]; break; }
  }
  return meta;
}

async function initTopModelDropdown() {
  const modelTrigger = byId('model-select-trigger');
  const modelOptions = byId('model-select-options');
  const label = byId('current-model-label');
  const icon = byId('current-model-icon');
  if (!modelTrigger || !modelOptions || !label || !icon) return;

  // Set current provider/model from status or localStorage for persistence
  try {
    const savedModel = localStorage.getItem('rafiq_preferred_model');
    if (savedModel) {
        const meta = modelMetaFor(savedModel);
        label.textContent = meta.name;
        icon.innerHTML = meta.icon;
        // The chip must not claim a model the server refused to load: ask, and
        // show what is really running when the answer is no.
        let switched = false;
        try {
            const res = await api.loadModel(savedModel);
            switched = !!res && (res.status === 'success' || res.ok === true);
        } catch {
            switched = false;
        }
        if (!switched) {
            const active = await readActiveModel();
            if (active) {
                const real = modelMetaFor(active.model);
                label.textContent = real.name;
                icon.innerHTML = real.icon;
            } else {
                label.textContent = MODEL_META.default.name;
                icon.innerHTML = MODEL_META.default.icon;
            }
        }
    } else {
        const st = await (await fetch('/api/system/models/status')).json();
        const provider = st?.api_provider || 'api';
        const model = st?.api_model || '';
        
        const id = model.toLowerCase();
        let meta = MODEL_META.default;
        const sortedKeys = Object.keys(MODEL_META).sort((a, b) => b.length - a.length);
        for (const k of sortedKeys) {
            if (id === k || id.includes(k)) { meta = MODEL_META[k]; break; }
        }
        label.textContent = meta.name;
        icon.innerHTML = meta.icon;
    }
  } catch {
    // ignore
  }

  modelTrigger.addEventListener('click', (e) => {
    e.stopPropagation();
    modelOptions.classList.toggle('hidden');
  });
  document.addEventListener('click', () => modelOptions.classList.add('hidden'));

  try {
    const res = await api.getModels();
    const list = Array.isArray(res?.models) ? res.models : [];
    modelOptions.innerHTML = list
      .map((m) => {
        const id = String(m).toLowerCase();
        let meta = MODEL_META.default;
        
        // Sort keys by length descending to match more specific IDs first (e.g. qwen3 before qwen)
        const sortedKeys = Object.keys(MODEL_META).sort((a, b) => b.length - a.length);
        for (const k of sortedKeys) {
          if (id === k || id.includes(k)) {
            meta = MODEL_META[k];
            break;
          }
        }

        const typeColor = meta.type === 'API' ? '#a855f7' : '#10b981';
        
        return `
          <button class="model-option-btn" data-model="${m}" style="display:flex;align-items:center;gap:12px;width:100%;text-align:left;padding:12px;color:white;background:transparent;border:none;cursor:pointer;transition:background 0.2s;border-radius:8px;" onmouseover="this.style.background='rgba(255,255,255,0.05)'" onmouseout="this.style.background='transparent'">
            <span style="display:inline-flex;flex-shrink:0;">${meta.icon}</span>
            <div style="flex:1;display:flex;flex-direction:column;gap:2px;">
              <span style="font-size:0.95rem;font-weight:600;">${meta.name}</span>
              <span style="font-size:0.7rem;color:${typeColor};font-weight:800;letter-spacing:0.5px;text-transform:uppercase;">${meta.type}</span>
            </div>
          </button>`;
      })
      .join('');

    modelOptions.querySelectorAll('.model-option-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const m = btn.getAttribute('data-model') || '';
        const meta = modelMetaFor(m);
        const before = { label: label.textContent, icon: icon.innerHTML };
        const previous = localStorage.getItem('rafiq_preferred_model');

        // Show the choice while the server is asked, then keep it only if the
        // server says the switch happened.
        label.textContent = meta.name;
        icon.innerHTML = meta.icon;
        modelOptions.classList.add('hidden');

        let res = null;
        try {
          res = await api.loadModel(m);
        } catch (err) {
          console.error('Model switch request failed:', err);
        }
        const switched = !!res && (res.status === 'success' || res.ok === true);
        if (switched) {
          localStorage.setItem('rafiq_preferred_model', m);
          return;
        }
        label.textContent = before.label;
        icon.innerHTML = before.icon;
        if (previous) localStorage.setItem('rafiq_preferred_model', previous);
        if (res && (res.error || res.detail)) console.error('Model switch refused:', res.error || res.detail);
        showToast(`Rafiq could not switch to ${meta.name}. It is still using ${before.label}.`, 'error');
      });
    });
  } catch (e) {
    label.textContent = 'Models unavailable';
  }
}

// --- Email Agent (minimal, restores old behavior) ---
async function renderEmailList(container, items) {
  if (!container) return;
  if (!items?.length) {
    container.innerHTML = `<div style="padding:18px;color:var(--text-muted);text-align:center;">No emails found.</div>`;
    return;
  }
  container.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:10px;">
      ${items
        .map((m) => {
          // Everything here is written by whoever sent the mail, so it goes in
          // as text: this page shares an origin with the local API.
          const from = escapeHtml((m.from || m.sender || '').toString());
          const subject = escapeHtml((m.subject || '').toString()) || '(no subject)';
          const snippet = escapeHtml((m.snippet || '').toString());
          const date = escapeHtml((m.date || '').toString());
          const unread = m.is_unread ? '• ' : '';
          const id = escapeHtml((m.id || m.message_id || '').toString());
          return `
            <button class="email-item" data-id="${id}"
              style="text-align:left;background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.08);border-radius:14px;padding:12px 14px;cursor:pointer;color:white;">
              <div style="display:flex;justify-content:space-between;gap:10px;margin-bottom:6px;opacity:.9;">
                <span style="font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:70%;">${unread}${from}</span>
                <span style="font-size:.8rem;color:var(--text-muted);white-space:nowrap;">${date}</span>
              </div>
              <div style="font-weight:700;margin-bottom:6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${subject}</div>
              <div style="font-size:.9rem;color:rgba(255,255,255,0.75);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${snippet}</div>
            </button>
          `;
        })
        .join('')}
    </div>
  `;
}

/**
 * The email panel's read problem, or '' when the read worked.
 *
 * api.js hands back the parsed body whatever the HTTP status was, so a failed
 * read arrives as an object with detail/error instead of the list the caller
 * expects. The panel used to render that object as "No emails found." - a
 * false statement when the truth was "not connected" or "the read failed".
 */
const EMAIL_TECHNICAL = /^(internal server error|not found|bad request|unauthorized|forbidden|service unavailable|bad gateway|gateway time-?out|method not allowed)$/i;

export function emailReadProblem(data) {
  if (Array.isArray(data)) return '';
  if (!data || typeof data !== 'object') return '';
  for (const key of ['detail', 'error', 'message']) {
    const value = data[key];
    if (typeof value !== 'string' || !value.trim()) continue;
    const text = value.trim();
    // A status phrase or a stack trace is not a sentence for a person.
    const looksTechnical = EMAIL_TECHNICAL.test(text)
      || text.length > 200
      || text.includes('\n')
      || /File ".*", line \d+/.test(text)
      || /\bat\s+\S+\(.*:\d+\)/.test(text);
    if (looksTechnical) return 'The email service did not answer. Try again.';
    return text;
  }
  return '';
}

async function initEmailAgentUI() {
  const emailBtn = byId('email-btn');
  const panel = byId('email-panel');
  const overlay = byId('email-overlay');
  const closeBtn = byId('email-close-btn');
  const refreshBtn = byId('email-refresh-btn');
  const body = byId('email-panel-body');

  if (!emailBtn || !panel || !overlay || !body) return;

  let activeTab = 'inbox';

  const open = async () => {
    panel.classList.remove('hidden');
    overlay.classList.remove('hidden');
    await load(activeTab);
  };
  const close = () => {
    panel.classList.add('hidden');
    overlay.classList.add('hidden');
  };

  // Plain sentence in our words; the server's own text goes in as text, never HTML.
  const showNote = (text, bad = false) => {
    body.innerHTML = '';
    const note = document.createElement('div');
    note.style.padding = '18px';
    note.style.textAlign = 'center';
    note.style.color = bad ? 'var(--error)' : 'var(--text-muted)';
    note.textContent = text;
    body.appendChild(note);
  };

  const load = async (tab) => {
    activeTab = tab;
    body.innerHTML = `<div class="email-panel-skeleton">Loading…</div>`;
    try {
      // Keep it simple: map tabs to folders/queries.
      if (tab === 'today') {
        const data = await api.getEmailToday(20);
        const why = emailReadProblem(data);
        if (why) return showNote(why);
        await renderEmailList(body, data?.emails || data || []);
        return;
      }
      if (tab === 'drafts') {
        const data = await api.getPendingDrafts();
        const why = emailReadProblem(data);
        if (why) return showNote(why);
        await renderEmailList(body, data?.drafts || data || []);
        return;
      }
      const folder = tab === 'sent' ? 'sent' : tab === 'important' ? 'important' : tab === 'blocked' ? 'blocked' : 'inbox';
      const data = await api.listEmailMessages({ folder, limit: 25 });
      const why = emailReadProblem(data);
      if (why) return showNote(why);
      await renderEmailList(body, data?.messages || data || []);
    } catch (e) {
      // The browser's error text is not a sentence for a person.
      console.error('Email panel load failed:', e);
      showNote('The email list could not be loaded. Try again.', true);
    }
  };

  emailBtn.addEventListener('click', open);
  overlay.addEventListener('click', close);
  if (closeBtn) closeBtn.addEventListener('click', close);
  if (refreshBtn) refreshBtn.addEventListener('click', () => load(activeTab));

  // Tab clicks in left nav
  panel.querySelectorAll('[data-email-tab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      panel.querySelectorAll('[data-email-tab]').forEach((b) => b.classList.toggle('active', b === btn));
      load(btn.getAttribute('data-email-tab'));
    });
  });

  // Click message to view details
  panel.addEventListener('click', async (e) => {
    const btn = e.target?.closest?.('.email-item');
    const id = btn?.getAttribute?.('data-id');
    if (!id) return;
    body.innerHTML = `<div class="email-panel-skeleton">Loading…</div>`;
    try {
      const msg = await api.getEmailMessage(id);
      const why = emailReadProblem(msg);
      if (why) { showNote(why); return; }
      body.innerHTML = `
        <div style="padding:18px;">
          <button class="email-panel-btn" id="email-back-btn" style="margin-bottom:12px;">Back</button>
          <div style="font-weight:800;font-size:1.1rem;margin-bottom:6px;color:white;">${escapeHtml(msg?.subject) || '(no subject)'}</div>
          <div style="color:var(--text-muted);margin-bottom:14px;">${escapeHtml(msg?.from || msg?.sender || '')}</div>
          <div style="white-space:pre-wrap;line-height:1.6;color:rgba(255,255,255,0.85);">${escapeHtml(msg?.body || msg?.snippet || '')}</div>
        </div>
      `;
      const back = byId('email-back-btn');
      if (back) back.addEventListener('click', () => load(activeTab));
    } catch (err) {
      console.error('Email message load failed:', err);
      showNote('The message could not be opened. Try again.', true);
    }
  });
}

function byId(id) {
  return document.getElementById(id);
}

function showDashboard(title, iconKey = 'sun', subtitle = '') {
  const dash = byId('results-dashboard');
  const messages = byId('chat-messages');
  if (dash) {
    // Force visible and remove any hidden state
    dash.classList.remove('hidden');
    dash.style.display = 'flex';
    
    // Ensure tabs and body are also visible
    const tabs = byId('dashboard-tabs');
    const body = document.querySelector('.dashboard-body');
    if (tabs) {
        tabs.classList.remove('hidden');
        tabs.style.display = 'flex';
    }
    if (body) {
        body.classList.remove('hidden');
        body.style.display = 'block';
    }
    
    // Move to end of messages to ensure it's the latest thing seen
    if (messages) {
        messages.appendChild(dash);
        setTimeout(() => dash.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
    }
  }
  
  const greet = byId('briefing-greeting');
  const sub = byId('briefing-subtitle');
  const icon = byId('briefing-icon-svg');
  const dateEl = byId('briefing-date');
  
  if (greet) greet.textContent = title;
  if (sub) sub.textContent = subtitle || '';
  if (icon) {
    icon.innerHTML = HEADER_ICONS[iconKey] || HEADER_ICONS.sun;
    // Add glowing effect based on icon
    icon.className = `briefing-icon-glow ${iconKey}-glow`;
  }
  
  if (dateEl) {
    const now = new Date();
    dateEl.textContent = now.toLocaleString(undefined, {
      weekday: 'long',
      year: 'numeric',
      month: 'long',
      day: 'numeric'
    });
  }
}

function activateTab(targetId) {
  document.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
  document.querySelectorAll('.tab-pane').forEach((p) => p.classList.remove('active'));
  const btn = document.querySelector(`.tab-btn[data-target="${targetId}"]`);
  const pane = byId(targetId);
  if (btn) btn.classList.add('active');
  if (pane) pane.classList.add('active');
}

function ensureReportTabVisible() {
  const reportBtn = document.querySelector('.tab-btn[data-target="tab-report"]');
  if (reportBtn) reportBtn.style.display = '';
}

function setText(id, value) {
  const el = byId(id);
  if (el) el.textContent = value;
}

function formatPct(v) {
  const n = Number(v || 0);
  if (!Number.isFinite(n)) return '0%';
  return `${Math.max(0, Math.min(100, Math.round(n)))}%`;
}

async function refreshContextUsage() {
  // api.js hands back the error body instead of throwing, so a failed read used
  // to draw 0% used and 100% free - a claim about the context window rather
  // than an admission that it was not read.
  const unknown = () => {
    for (const id of ['context-usage-badge', 'ctx-system', 'ctx-facts', 'ctx-events', 'ctx-prefs', 'ctx-buffer', 'ctx-free']) {
      setText(id, '—');
    }
  };
  try {
    const st = await api.getMemoryStats();
    const usage = st?.context_usage || st?.usage || null;
    if (!usage && st?.total_context_pct == null) { unknown(); return; }
    const total = Number(usage?.total_pct ?? st?.total_context_pct ?? 0);
    setText('context-usage-badge', formatPct(total));
    setText('ctx-system', formatPct(usage?.system_prompt_pct ?? usage?.system ?? 0));
    setText('ctx-facts', formatPct(usage?.facts_memory_pct ?? usage?.facts ?? 0));
    setText('ctx-events', formatPct(usage?.events_memory_pct ?? usage?.events ?? 0));
    setText('ctx-prefs', formatPct(usage?.preferences_pct ?? usage?.preferences ?? 0));
    setText('ctx-buffer', formatPct(usage?.conversation_buffer_pct ?? usage?.buffer ?? 0));
    const free = Math.max(0, 100 - Math.round(total || 0));
    setText('ctx-free', `${free}%`);
  } catch (e) {
    console.error('Context usage could not be read:', e);
    unknown();
  }
}

function loadSessions() {
  try {
    const raw = localStorage.getItem(SESSIONS_KEY);
    sessions = raw ? JSON.parse(raw) : {};
    if (!sessions || typeof sessions !== 'object' || Array.isArray(sessions)) sessions = {};
  } catch {
    sessions = {};
  }
  if (!sessions[sessionId]) {
    sessions[sessionId] = { title: 'New Chat', messages: [], timestamp: Date.now() };
    saveSessions();
  }
}

function saveSessions() {
  localStorage.setItem(SESSIONS_KEY, JSON.stringify(sessions));
  renderSidebarHistory();
}

function renderSidebarHistory() {
  const list = byId('history-list');
  if (!list) return;

  const ids = Object.keys(sessions).sort((a, b) => (sessions[b]?.timestamp || 0) - (sessions[a]?.timestamp || 0));
  if (!ids.length) {
    list.innerHTML = '<p style="text-align: center; color: var(--text-muted); margin-top: 2rem;">No history yet</p>';
    return;
  }

  list.innerHTML = ids
    .map((id) => {
      const s = sessions[id] || {};
      const active = id === sessionId ? 'active' : '';
      return `
        <div class="history-item ${active}" data-id="${escapeHtml(id)}">
          <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:80%;pointer-events:none;">
            ${escapeHtml(s.title) || 'Chat'}
          </span>
          <button class="delete-history-btn" data-id="${escapeHtml(id)}" title="Delete">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" style="pointer-events:none;">
              <polyline points="3 6 5 6 21 6"></polyline>
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
            </svg>
          </button>
        </div>`;
    })
    .join('');

  list.querySelectorAll('.history-item').forEach((el) => {
    el.addEventListener('click', (e) => {
      const target = e.target;
      if (target?.classList?.contains('delete-history-btn')) return;
      const id = el.getAttribute('data-id');
      if (id) loadSession(id);
    });
  });
  list.querySelectorAll('.delete-history-btn').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const id = btn.getAttribute('data-id');
      if (!id) return;
      delete sessions[id];
      if (id === sessionId) {
        const remaining = Object.keys(sessions);
        sessionId = remaining[0] || Math.random().toString(36).slice(2);
        sessionStorage.setItem('rafiq_session_id', sessionId);
        state.sessionId = sessionId;
        if (!sessions[sessionId]) sessions[sessionId] = { title: 'New Chat', messages: [], timestamp: Date.now() };
      }
      saveSessions();
      loadSession(sessionId, { silent: true });
    });
  });
}

function clearChatUi() {
  const chatHistory = byId('chat-messages');
  if (!chatHistory) return;
  // Keep dashboard node in place; just clear chat messages.
  chatHistory.querySelectorAll('.chat-message').forEach((n) => n.remove());
  removePipelineTracker();
  
  // Clear attached files and preview
  state.files = [];
  renderFilePreview();
  
  // Reset input height
  const chatInput = byId('chat-input');
  if (chatInput) chatInput.style.height = 'auto';
}

function loadSession(id, { silent = false } = {}) {
  sessionId = id;
  sessionStorage.setItem('rafiq_session_id', sessionId);
  state.sessionId = sessionId;
  if (!sessions[sessionId]) sessions[sessionId] = { title: 'New Chat', messages: [], timestamp: Date.now() };

  clearChatUi();

  const chatHistory = byId('chat-messages');
  const s = sessions[sessionId];
  if (chatHistory && s?.messages?.length) {
    s.messages.forEach((m) => {
      addChatMessage(chatHistory, m.role, m.text || '', m.role === 'user' ? 'You' : 'Rafiq', m.files || []);
    });
  }
  renderSidebarHistory();
  const dash = byId('results-dashboard');
  const d = s?.dashboard;
  if (dash && d?.type && d?.state) {
    dash.classList.remove('hidden');
    ensureReportTabVisible();
    const jobId = d.jobId || '';
    if (d.type === 'briefing') {
      renderBriefingDashboard(d.state, jobId, showDashboard);
      activateTab('tab-tasks');
    } else if (d.type === 'scout') {
      renderScoutDashboard(d.state, jobId, showDashboard);
    } else if (d.type === 'report') {
      renderReportDashboard(d.state, jobId, showDashboard);
    }
  } else if (!silent && dash) {
    dash.classList.add('hidden');
  }
}

function recordMessage(role, text, files = []) {
  const s = sessions[sessionId];
  if (!s) return;
  s.messages = Array.isArray(s.messages) ? s.messages : [];
  s.messages.push({ role, text, files, at: Date.now() });
  s.timestamp = Date.now();
  if (!s.title || s.title === 'New Chat') {
    if (role === 'user' && text?.trim()) s.title = text.trim().slice(0, 40);
  }
  saveSessions();
}

function recordDashboard(type, dashState, jobId = '') {
  const s = sessions[sessionId];
  if (!s) return;
  s.dashboard = { type, state: dashState || {}, jobId: jobId || '' };
  s.timestamp = Date.now();
  saveSessions();
}

function renderFilePreview() {
  const box = byId('input-files-preview');
  if (!box) return;
  if (!state.files.length) {
    box.innerHTML = '';
    box.style.padding = '0';
    return;
  }
  
  box.style.padding = '10px 0';
  box.innerHTML = state.files
    .map((f, i) => {
      const isImg = f.type && f.type.startsWith('image/');
      if (isImg) {
        const url = URL.createObjectURL(f);
        return `
          <div class="file-preview-card" style="position:relative; display:inline-block; margin-right:12px; animation: scaleIn 0.3s ease;">
            <img src="${url}" style="width:60px; height:60px; object-fit:cover; border-radius:12px; border:2px solid var(--primary-blue); box-shadow: 0 4px 12px rgba(0,0,0,0.3);">
            <button data-rm="${i}" style="position:absolute; top:-8px; right:-8px; width:20px; height:20px; border-radius:50%; background:#ef4444; color:white; border:none; cursor:pointer; display:flex; align-items:center; justify-content:center; font-size:12px; box-shadow:0 2px 6px rgba(0,0,0,0.4);">×</button>
          </div>
        `;
      }
      return `
        <div class="file-preview-card" style="position:relative; display:inline-flex; align-items:center; gap:8px; padding:8px 12px; background:rgba(99, 102, 241, 0.15); border:1px solid rgba(99, 102, 241, 0.3); border-radius:10px; margin-right:12px; animation: scaleIn 0.3s ease;">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="var(--primary-blue)" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
          <span style="font-size:0.85rem; color:white; max-width:120px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${escapeHtml(f.name)}</span>
          <button data-rm="${i}" style="margin-left:4px; color:rgba(255,255,255,0.5); background:none; border:none; cursor:pointer; font-size:14px;">×</button>
        </div>
      `;
    })
    .join('');

  box.querySelectorAll('button[data-rm]').forEach((b) => {
    b.addEventListener('click', (e) => {
      e.stopPropagation();
      const idx = Number(b.getAttribute('data-rm'));
      state.files.splice(idx, 1);
      renderFilePreview();
    });
  });
}

function openImageViewer(url) {
  const modal = byId('image-viewer-modal');
  const img = byId('viewer-img');
  if (!modal || !img) return;
  img.src = url;
  modal.classList.remove('hidden');
}

function closeImageViewer() {
  const modal = byId('image-viewer-modal');
  const img = byId('viewer-img');
  if (!modal || !img) return;
  modal.classList.add('hidden');
  img.src = '';
}

window.openImageViewer = openImageViewer;

function updateSendButtonState(isGenerating) {
  const sendBtn = byId('send-btn');
  if (!sendBtn) return;
  
  if (isGenerating) {
    sendBtn.innerHTML = `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <rect x="5" y="5" width="14" height="14" rx="2" ry="2" fill="currentColor"></rect>
      </svg>
    `;
    sendBtn.title = "Stop Generating";
    sendBtn.classList.add('generating');
  } else {
    sendBtn.innerHTML = `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <line x1="12" y1="19" x2="12" y2="5"></line>
          <polyline points="5 12 12 5 19 12"></polyline>
      </svg>
    `;
    sendBtn.title = "Send Message";
    sendBtn.classList.remove('generating');
  }
}

function stopGeneration() {
  if (!state.isGenerating) return;
  
  if (state.activeEventSource) {
    try {
      state.activeEventSource.close();
    } catch (e) {
      console.warn("Error closing EventSource:", e);
    }
    state.activeEventSource = null;
  }
  
  state.isGenerating = false;
  state.activeJobId = null;
  
  removeTypingIndicator();
  updateSendButtonState(false);
  
  const messages = byId('chat-messages');
  if (messages) {
    const trackers = messages.querySelectorAll('.pipeline-tracker-modern');
    if (trackers.length > 0) {
      const lastTracker = trackers[trackers.length - 1];
      const statusText = lastTracker.querySelector('.pill-status-text');
      const statusIcon = lastTracker.querySelector('.pill-status-icon');
      if (statusText) statusText.textContent = "Thought process stopped by user.";
      if (statusIcon) {
        statusIcon.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>`;
      }
    }
    
    addChatMessage(messages, 'ai', "⚠️ تم إيقاف توليد الرد من قبل المستخدم.", 'Rafiq');
  }
}

/**
 * Close the thought-process pill and say how it ended.
 *
 * The success path used to collapse the pill with a green tick; a run that threw
 * left it spinning with an active step and no verdict, so a failed answer looked
 * like one still in progress.
 */
function markPipelineFinished(tracker, ok, seconds) {
  if (!tracker || !tracker.wrapper) return;
  const dropdown = tracker.wrapper.querySelector('.pipeline-dropdown');
  const arrow = tracker.wrapper.querySelector('.header-toggle-btn svg');
  if (dropdown) dropdown.style.maxHeight = '0px';
  if (arrow) arrow.style.transform = 'rotate(0deg)';
  tracker.wrapper.classList.remove('expanded');

  const statusIcon = tracker.wrapper.querySelector('.pill-status-icon');
  const statusText = tracker.wrapper.querySelector('.pill-status-text');
  if (statusIcon) {
    statusIcon.innerHTML = ok
      ? `<svg viewBox="0 0 24 24" fill="none" stroke="#10b981" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`
      : `<svg viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>`;
  }
  if (statusText) {
    statusText.textContent = ok
      ? `Rafiq thought process (${Number(seconds || 0).toFixed(1)}s)`
      : 'Rafiq thought process (stopped)';
  }
}

async function sendMessage() {
  if (state.isGenerating) {
    stopGeneration();
    return;
  }

  const input = byId('chat-input');
  const messages = byId('chat-messages');
  if (!input || !messages) return;

  const text = (input.value || '').trim();
  if (!text && state.files.length === 0) return;

  const dash = byId('results-dashboard');
  if (dash) dash.classList.add('hidden');

  if (text) {
    addChatMessage(messages, 'user', text, 'You', state.files);
    recordMessage('user', text, state.files);
  }
  input.value = '';

  const fd = new FormData();
  fd.append('title', text);
  fd.append('session_id', state.sessionId);
  state.files.forEach((f) => fd.append('files', f));
  state.files = [];
  renderFilePreview();
  const tracker = showPipelineTracker(messages, 'Rafiq thought process');
  const startedAt = Date.now();
  let aiMsg = null;

  try {
    const res = await api.sendMessage(fd);
    let finalPayload = res || {};
    if (!res || (!res.job_id && !res.reply && !res.chat_reply)) {
      // No run started and nothing came back: say so instead of drawing an empty
      // answer with a green tick under it.
      throw new Error('no_run_started');
    }

    if (res?.job_id) {
      state.isGenerating = true;
      state.activeJobId = res.job_id;
      updateSendButtonState(true);

      let activeNode = null;
      const seenNodes = new Set();
      const timer = setInterval(() => {
        tracker.updateTotalTime((Date.now() - startedAt) / 1000);
      }, 100);

      const agentTimers = {}; 
      let currentNodeStart = startedAt;

      finalPayload = await new Promise((resolve, reject) => {
        const source = api.listenToProgress(
          res.job_id,
          (evt) => {
            const node = evt?.node || evt?.step || 'processing';
            const action = evt?.current_action || evt?.step || 'Processing...';
            const now = Date.now();
            const totalElapsed = (now - startedAt) / 1000;

            if (activeNode && activeNode !== node) {
              if (agentTimers[activeNode]) {
                clearInterval(agentTimers[activeNode]);
                delete agentTimers[activeNode];
              }
              const nodeElapsed = (now - currentNodeStart) / 1000;
              tracker.updateStep(activeNode, 'done', nodeElapsed);
              currentNodeStart = now;
            }
            
            if (!seenNodes.has(node)) {
                seenNodes.add(node);
                const agentStart = Date.now();
                agentTimers[node] = setInterval(() => {
                    const elapsed = (Date.now() - agentStart) / 1000;
                    const stepEl = tracker.wrapper.querySelector(`[data-agent="${node}"]`);
                    const timeEl = stepEl ? stepEl.querySelector('.step-block-timer') : null;
                    if (timeEl) timeEl.textContent = elapsed.toFixed(1) + 's';
                }, 100);
            }
            activeNode = node;
            
            const currentElapsed = (now - currentNodeStart) / 1000;
            tracker.updateStep(node, 'active', currentElapsed, action);
            tracker.updateTotalTime(totalElapsed);
          },
          (data) => {
            clearInterval(timer);
            Object.values(agentTimers).forEach(clearInterval);
            
            const now = Date.now();
            const totalElapsed = (now - startedAt) / 1000;
            const nodeElapsed = (now - currentNodeStart) / 1000;
            
            if (activeNode) tracker.updateStep(activeNode, 'done', nodeElapsed);
            tracker.updateTotalTime(totalElapsed);
            resolve(data || {});
          },
          (errMsg) => {
            clearInterval(timer);
            Object.values(agentTimers).forEach(clearInterval);
            if (activeNode) tracker.updateStep(activeNode, 'error', (Date.now() - startedAt) / 1000, errMsg || 'Failed');
            reject(new Error(errMsg || 'stream error'));
          }
        );
        state.activeEventSource = source;
      });
    }

    removeTypingIndicator();

    const reply = String(finalPayload.reply || finalPayload.chat_reply || '').trim();
    const attachments = finalPayload.attachments || [];

    // Create the final AI message bubble AFTER the thinking process
    aiMsg = addChatMessage(messages, 'ai', reply || (finalPayload.code_execution_result ? '' : 'No response received.'), 'Rafiq', attachments);
    recordMessage('ai', reply, attachments);

    if (finalPayload.code_execution_result) {
        const codeResultEl = renderCodeExecutionResult(finalPayload.code_execution_result);
        aiMsg.appendChild(codeResultEl);
    }
    
    // Automatically collapse pipeline after finishing
    setTimeout(() => {
        markPipelineFinished(tracker, true, (Date.now() - startedAt) / 1000);
    }, 2000);

    const st = finalPayload.state || {};
    console.log("DEBUG: Final Payload received:", finalPayload);

    // PRIORITY: Show task input widget if requested
    if (finalPayload.show_task_input || st.show_task_input) {
      console.log("!!! SIGNAL RECEIVED !!!", finalPayload);
      
      showTaskInput(messages);
    }
    
    if (st.briefing_content || st.briefing_tasks || st.briefing_news) {
      ensureReportTabVisible();
      renderBriefingDashboard(st, jobId, showDashboard);
      recordDashboard('briefing', st, jobId);
      activateTab('tab-tasks');
    } else if (st.articles || st.scout_articles) {
      ensureReportTabVisible();
      renderScoutDashboard(st, jobId, showDashboard);
      recordDashboard('scout', st, jobId);
    } else if (st.report_path_word || st.report_path_pdf) {
      ensureReportTabVisible();
      renderReportDashboard(st, jobId, showDashboard);
      recordDashboard('report', st, jobId);
    } else if (finalPayload.pending_task_plan || st.pending_task_plan) {
      const filepath = finalPayload.pending_task_plan || st.pending_task_plan;
      const tasks = finalPayload.tasks || st.tasks || [];
      console.log("DEBUG: Rendering Task Plan. Tasks:", tasks.length);
      if (aiMsg && tasks.length > 0) {
          const container = document.createElement('div');
          container.style.marginTop = '15px';
          aiMsg.querySelector('.message-content').appendChild(container);
          renderTaskPlan(container, tasks, filepath, messages);
      }
    } else if (
        (finalPayload.presentation_result && finalPayload.presentation_result.status === 'awaiting_user_confirmation') || 
        (st.presentation_result && st.presentation_result.status === 'awaiting_user_confirmation')
    ) {
      const presResult = finalPayload.presentation_result || st.presentation_result;
      if (aiMsg) {
          const contentDiv = aiMsg.querySelector('.message-content');
          contentDiv.innerHTML = '';
          renderPresentationBuilder(contentDiv, presResult);
      }
    }
    
    state.isGenerating = false;
    state.activeEventSource = null;
    state.activeJobId = null;
    updateSendButtonState(false);
  } catch (e) {
    state.isGenerating = false;
    state.activeEventSource = null;
    state.activeJobId = null;
    updateSendButtonState(false);
    
    removeTypingIndicator();
    markPipelineFinished(tracker, false, (Date.now() - startedAt) / 1000);
    // The browser's own error text is not a sentence for a person; the stream's
    // one sentence about a lost connection is.
    const known = e && e.message === 'Connection to server lost while waiting for response.';
    const noRun = e && e.message === 'no_run_started';
    const errTxt = known
        ? e.message
        : (noRun ? 'Rafiq did not start a run. Try again.' : 'Rafiq could not answer that. Check the connection and try again.');
    if (!known && !noRun) console.error('Chat send failed:', e);
    if (aiMsg) {
        const contentDiv = aiMsg.querySelector('.message-content');
        if (contentDiv) contentDiv.textContent = errTxt;
    } else {
        addChatMessage(messages, 'ai', errTxt);
    }
    recordMessage('ai', errTxt);
  }
}

function bindInputButton(btnId, inputId) {
  const btn = byId(btnId);
  const input = byId(inputId);
  if (!btn || !input) return;
  btn.addEventListener('click', () => input.click());
  input.addEventListener('change', () => {
    const files = Array.from(input.files || []);
    if (files.length) state.files.push(...files);
    input.value = '';
    renderFilePreview();
  });
}

function init() {
  loadSessions();
  renderSidebarHistory();
  loadSession(sessionId, { silent: true });

  const showWelcome = () => {
    // Welcome message is now handled via HTML/CSS in landing-state
  };

  showWelcome();

  bindInputButton('attach-btn', 'attach-input');
  bindInputButton('image-btn', 'image-input');
  bindInputButton('audio-btn', 'audio-input');

  // Enable Interests icon/modal (was not initialized before).
  try {
    new InterestsManager();
  } catch (e) {
    console.warn('InterestsManager init failed:', e);
  }

  // Enable Connections Center inside Settings modal.
  try {
    initConnections(document.getElementById('connections-grid'));
  } catch (e) {
    console.warn('Connections init failed:', e);
  }

  const sendBtn = byId('send-btn');
  const newChatBtn = byId('new-chat-btn');
  const chatInput = byId('chat-input');
  const contextBtn = byId('context-btn');
  const contextPanel = byId('context-panel');
  const settingsBtn = byId('main-settings-btn');
  const settingsModal = byId('settings-modal');
  const closeSettings = byId('close-settings');
  const closeImage = byId('close-image-viewer');
  const imageOverlay = byId('image-viewer-overlay');

  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => activateTab(btn.dataset.target));
  });

  if (sendBtn) sendBtn.addEventListener('click', sendMessage);

  // Landing quick-start chips: fill the input and send on tap.
  document.querySelectorAll('.suggestion-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const input = byId('chat-input');
      if (!input) return;
      input.value = chip.dataset.prompt || chip.textContent.trim();
      input.dispatchEvent(new Event('input'));
      sendMessage();
    });
  });
  if (newChatBtn) {
    newChatBtn.addEventListener('click', () => {
      const messages = byId('chat-messages');
      if (messages) messages.querySelectorAll('.chat-message').forEach((n) => n.remove());
      removePipelineTracker();
      const dash = byId('results-dashboard');
      if (dash) dash.classList.add('hidden');
      sessionId = Math.random().toString(36).slice(2);
      sessionStorage.setItem('rafiq_session_id', sessionId);
      state.sessionId = sessionId;
      sessions[sessionId] = { title: 'New Chat', messages: [], timestamp: Date.now() };
      saveSessions();
      loadSession(sessionId, { silent: true });
      const landing = byId('landing-state');
      if (landing) landing.style.display = 'flex';
      showWelcome(); // Show welcome message for new chat immediately
    });
  }
  const adjustInputHeight = () => {
    if (!chatInput) return;
    chatInput.style.height = 'auto';
    chatInput.style.height = (chatInput.scrollHeight) + 'px';
  };

  if (chatInput) {
    chatInput.addEventListener('input', adjustInputHeight);
    chatInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
        chatInput.style.height = 'auto';
      }
    });
    // Add Paste support
    chatInput.addEventListener('paste', (e) => {
        const clipboardData = e.clipboardData || window.clipboardData;
        const items = clipboardData.items;
        let hasFiles = false;

        for (const item of items) {
            if (item.kind === 'file') {
                const blob = item.getAsFile();
                if (blob) {
                    state.files.push(blob);
                    renderFilePreview();
                    hasFiles = true;
                }
            }
        }

        // If files were pasted, prevent the default behavior (pasting file paths as text)
        if (hasFiles) {
            e.preventDefault();
        }
    });
  }

  // Email Agent UI
  try {
    initEmailAgentUI();
  } catch (e) {
    console.warn('Email Agent UI init failed:', e);
  }

  if (contextBtn && contextPanel) {
    contextBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      contextPanel.classList.toggle('show');
      contextPanel.classList.toggle('active');
    });
    document.addEventListener('click', (e) => {
      if (!contextPanel.contains(e.target) && !contextBtn.contains(e.target)) {
        contextPanel.classList.remove('show');
        contextPanel.classList.remove('active');
      }
    });
  }

  const compactNowBtn = byId('compact-now-btn');
  const autoCompactToggle = byId('ctx-autocompact-toggle');
  if (autoCompactToggle) {
    const saved = localStorage.getItem('rafiq_autocompact');
    autoCompactToggle.checked = saved == null ? true : saved === '1';
    autoCompactToggle.addEventListener('change', () => {
      localStorage.setItem('rafiq_autocompact', autoCompactToggle.checked ? '1' : '0');
    });
  }
  if (compactNowBtn) {
    compactNowBtn.addEventListener('click', async () => {
      const oldTxt = compactNowBtn.textContent;
      compactNowBtn.textContent = 'Compacting...';
      try {
        await api.compactMemory();
        await refreshContextUsage();
      } catch (_) {
        // Keep UI responsive; no throw.
      } finally {
        compactNowBtn.textContent = oldTxt || 'Compact Now';
      }
    });
  }
  refreshContextUsage();
  setInterval(refreshContextUsage, 12000);

  // Modern Control Center initialization
  if (settingsBtn && settingsModal) {
    settingsBtn.addEventListener('click', () => {
      settingsModal.classList.remove('hidden');
      if (window.controlCenter) {
        window.controlCenter.renderActiveTab();
      }
    });
  }
  if (closeSettings && settingsModal) {
    closeSettings.addEventListener('click', () => settingsModal.classList.add('hidden'));
  }

  // Initialize top model dropdown (models + icons)
  initTopModelDropdown();

  if (closeImage) closeImage.addEventListener('click', closeImageViewer);
  if (imageOverlay) {
    imageOverlay.addEventListener('click', (e) => {
      if (e.target.id === 'image-viewer-overlay') closeImageViewer();
    });
  }

  // Hooks used by dynamic cards in components.js
  window.triggerIntent = (intent) => {
    const input = byId('chat-input');
    if (!input) return;
    input.value = intent;
    adjustInputHeight();
    sendMessage();
  };
  window.selectTarget = (target) => {
    const input = byId('chat-input');
    if (!input) return;
    input.value = target;
    adjustInputHeight();
  };
  window.runEDA = (target) => {
    const input = byId('chat-input');
    if (!input) return;
    input.value = `run eda on ${target}`;
    adjustInputHeight();
    sendMessage();
  };

  // ── Voice Input & Advanced Continuous Voice Call Mode ──
  const micBtn = byId('mic-btn');
  const callBtn = byId('call-btn');
  const callOverlay = byId('voice-call-overlay');
  const endCallBtn = byId('end-call-btn');
  const muteCallBtn = byId('mute-call-btn');
  const langArBtn = byId('call-lang-ar');
  const langEnBtn = byId('call-lang-en');
  const callStatusTitle = callOverlay?.querySelector('.call-status-title');
  const callVisualizer = callOverlay?.querySelector('.call-visualizer');
  const callUserTranscript = byId('call-transcript-user');
  const callRafiqTranscript = byId('call-transcript-rafiq');
  let isMuted = false;
  let voiceLang = 'ar-EG';
  let currentVoiceProfile = 'edge_male';
  let isSpeakingOrThinking = false;

  let recognition = null;
  let isRecordingMic = false;
  let isCalling = false;
  let callSpeechSynth = window.speechSynthesis;
  let currentUtterance = null;
  let chromeResumeInterval = null; // Chrome workaround: periodic resume()

  // Pre-load voices (Chrome loads them async)
  if (callSpeechSynth) {
    callSpeechSynth.getVoices();
    if (callSpeechSynth.onvoiceschanged !== undefined) {
      callSpeechSynth.onvoiceschanged = () => { callSpeechSynth.getVoices(); };
    }
  }

  // Initialize Speech Recognition API
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.lang = 'ar-EG'; // Set to Arabic as primary, falls back safely
  }

  // ── 1. WhatsApp-Style Voice Recording (MediaRecorder) ──
  const voiceRecordBar = byId('voice-record-bar');
  const recTimerEl = byId('rec-timer');
  const recDot = voiceRecordBar?.querySelector('.rec-dot');
  const recWaveform = byId('rec-waveform');
  const recWaveBars = recWaveform ? Array.from(recWaveform.querySelectorAll('.rec-wave-bar')) : [];
  const recDeleteBtn = byId('rec-delete-btn');
  const recPauseBtn = byId('rec-pause-btn');
  const recSendBtn = byId('rec-send-btn');
  const inputTopArea = micBtn?.closest('.input-top-area');

  let mediaRecorder = null;
  let audioChunks = [];
  let recStream = null;
  let recStartTime = 0;
  let recElapsed = 0;
  let recTimerInterval = null;
  let recIsPaused = false;
  let recAnalyser = null;
  let recAnimFrame = null;

  function formatRecTime(totalSec) {
    const m = Math.floor(totalSec / 60).toString().padStart(2, '0');
    const s = Math.floor(totalSec % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  }

  function startRecTimer() {
    recStartTime = Date.now() - (recElapsed * 1000);
    recTimerInterval = setInterval(() => {
      recElapsed = (Date.now() - recStartTime) / 1000;
      if (recTimerEl) recTimerEl.textContent = formatRecTime(recElapsed);
    }, 100);
  }

  function stopRecTimer() {
    clearInterval(recTimerInterval);
    recTimerInterval = null;
  }

  function showRecordingUI() {
    if (!voiceRecordBar || !inputTopArea) return;
    inputTopArea.classList.add('is-recording');
    voiceRecordBar.classList.remove('hidden');
  }

  function hideRecordingUI() {
    if (!voiceRecordBar || !inputTopArea) return;
    inputTopArea.classList.remove('is-recording');
    voiceRecordBar.classList.add('hidden');
    // Reset pause state
    recIsPaused = false;
    if (recPauseBtn) {
      recPauseBtn.classList.remove('is-paused');
      const pauseIcon = recPauseBtn.querySelector('.pause-icon');
      const resumeIcon = recPauseBtn.querySelector('.resume-icon');
      if (pauseIcon) pauseIcon.classList.remove('hidden');
      if (resumeIcon) resumeIcon.classList.add('hidden');
    }
    if (recDot) recDot.classList.remove('paused');
    if (recTimerEl) { recTimerEl.classList.remove('paused'); recTimerEl.textContent = '00:00'; }
    if (recWaveform) recWaveform.classList.remove('paused');
    recElapsed = 0;
    // Reset waveform bars
    recWaveBars.forEach(bar => bar.style.height = '4px');
  }

  function visualizeWaveform() {
    if (!recAnalyser || !recWaveBars.length) return;
    const bufferLength = recAnalyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    function draw() {
      if (!mediaRecorder || mediaRecorder.state === 'inactive') return;
      recAnimFrame = requestAnimationFrame(draw);
      if (recIsPaused) return;
      recAnalyser.getByteFrequencyData(dataArray);
      const step = Math.floor(bufferLength / recWaveBars.length);
      for (let i = 0; i < recWaveBars.length; i++) {
        const val = dataArray[i * step] || 0;
        const h = Math.max(4, (val / 255) * 36);
        recWaveBars[i].style.height = h + 'px';
      }
    }
    draw();
  }

  async function startRecording() {
    try {
      recStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const source = audioCtx.createMediaStreamSource(recStream);
      recAnalyser = audioCtx.createAnalyser();
      recAnalyser.fftSize = 128;
      source.connect(recAnalyser);

      mediaRecorder = new MediaRecorder(recStream, { mimeType: 'audio/webm;codecs=opus' });
      audioChunks = [];
      mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunks.push(e.data); };
      mediaRecorder.start(250);

      showRecordingUI();
      startRecTimer();
      visualizeWaveform();
    } catch (err) {
      console.error('[Rafiq] Mic access denied or error:', err);
      showToast('Could not access microphone. Please allow mic permissions.', 'error');
    }
  }

  function cancelRecording() {
    stopRecTimer();
    cancelAnimationFrame(recAnimFrame);
    if (mediaRecorder && mediaRecorder.state !== 'inactive') {
      mediaRecorder.stop();
    }
    if (recStream) {
      recStream.getTracks().forEach(t => t.stop());
      recStream = null;
    }
    mediaRecorder = null;
    audioChunks = [];
    hideRecordingUI();
  }

  function pauseRecording() {
    if (!mediaRecorder || mediaRecorder.state !== 'recording') return;
    mediaRecorder.pause();
    recIsPaused = true;
    stopRecTimer();
    if (recPauseBtn) {
      recPauseBtn.classList.add('is-paused');
      const pauseIcon = recPauseBtn.querySelector('.pause-icon');
      const resumeIcon = recPauseBtn.querySelector('.resume-icon');
      if (pauseIcon) pauseIcon.classList.add('hidden');
      if (resumeIcon) resumeIcon.classList.remove('hidden');
      recPauseBtn.title = 'Resume Recording';
    }
    if (recDot) recDot.classList.add('paused');
    if (recTimerEl) recTimerEl.classList.add('paused');
    if (recWaveform) recWaveform.classList.add('paused');
  }

  function resumeRecording() {
    if (!mediaRecorder || mediaRecorder.state !== 'paused') return;
    mediaRecorder.resume();
    recIsPaused = false;
    startRecTimer();
    if (recPauseBtn) {
      recPauseBtn.classList.remove('is-paused');
      const pauseIcon = recPauseBtn.querySelector('.pause-icon');
      const resumeIcon = recPauseBtn.querySelector('.resume-icon');
      if (pauseIcon) pauseIcon.classList.remove('hidden');
      if (resumeIcon) resumeIcon.classList.add('hidden');
      recPauseBtn.title = 'Pause Recording';
    }
    if (recDot) recDot.classList.remove('paused');
    if (recTimerEl) recTimerEl.classList.remove('paused');
    if (recWaveform) recWaveform.classList.remove('paused');
  }

  function finishAndSendRecording() {
    if (!mediaRecorder || mediaRecorder.state === 'inactive') return;
    stopRecTimer();
    cancelAnimationFrame(recAnimFrame);

    mediaRecorder.onstop = () => {
      const blob = new Blob(audioChunks, { type: 'audio/webm' });
      const duration = formatRecTime(recElapsed);
      const file = new File([blob], `voice_${Date.now()}.webm`, { type: 'audio/webm' });
      state.files.push(file);
      renderFilePreview();

      if (recStream) {
        recStream.getTracks().forEach(t => t.stop());
        recStream = null;
      }
      mediaRecorder = null;
      audioChunks = [];
      hideRecordingUI();

      // Auto-send
      if (chatInput) {
        if (!chatInput.value.trim()) {
          chatInput.value = `🎙️ Voice message (${duration})`;
        }
      }
      sendMessage();
    };

    mediaRecorder.stop();
  }

  // Bind mic button to start recording
  if (micBtn) {
    micBtn.addEventListener('click', () => {
      if (mediaRecorder && mediaRecorder.state !== 'inactive') {
        cancelRecording();
        return;
      }
      startRecording();
    });
  }

  // Bind recording controls
  if (recDeleteBtn) recDeleteBtn.addEventListener('click', cancelRecording);
  if (recPauseBtn) recPauseBtn.addEventListener('click', () => {
    if (recIsPaused) resumeRecording();
    else pauseRecording();
  });
  if (recSendBtn) recSendBtn.addEventListener('click', finishAndSendRecording);

  // ── 2. Continuous Voice Mode (Advanced Call Mode) ──
  let currentAudioPlayback = null;
  let interruptRecognition = null;
  let lastSpokenText = null;
  let lastSpokenCallback = null;

  const speakText = async (text, onEndCallback, voiceProfile = "default") => {
    console.log('[Rafiq Voice] speakText called with:', (text || '').substring(0, 80) + '...', 'voice:', voiceProfile);
    if (!text?.trim()) { if (onEndCallback) onEndCallback(); return; }

    lastSpokenText = text;
    lastSpokenCallback = onEndCallback;

    if (recognition) { try { recognition.abort(); } catch (_) {} }
    isSpeakingOrThinking = true;

    const cleanText = text
      .replace(/[*#`_\-]/g, '')
      .replace(/[\u{1F600}-\u{1F64F}\u{1F300}-\u{1F5FF}\u{1F680}-\u{1F6FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}\u{1F900}-\u{1F9FF}\u{1F1E0}-\u{1F1FF}]/gu, '')
      .trim();

    if (!cleanText) { isSpeakingOrThinking = false; if (onEndCallback) onEndCallback(); return; }

    const arabicRatio = (cleanText.match(/[\u0600-\u06FF]/g) || []).length / cleanText.length;
    const lang = arabicRatio > 0.3 ? 'ar' : 'en';

    if (callStatusTitle) callStatusTitle.textContent = lang === 'ar' ? 'رفيق يتحدث...' : 'Speaking...';
    if (callVisualizer) callVisualizer.classList.remove('hidden');

    try {
      const resp = await fetch('/api/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: cleanText, lang, voice_profile: voiceProfile })
      });
      if (!resp.ok) throw new Error(`TTS ${resp.status}`);
      if (!isCalling) { isSpeakingOrThinking = false; return; }

      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      currentAudioPlayback = audio;
      let interrupted = false;

      // Start interrupt listener so user can barge in
      if (SpeechRecognition) {
        interruptRecognition = new SpeechRecognition();
        interruptRecognition.continuous = false;
        interruptRecognition.interimResults = false;
        interruptRecognition.lang = voiceLang;
        interruptRecognition.onresult = (ev) => {
          interrupted = true;
          audio.pause(); audio.currentTime = 0;
          let inp = '';
          for (let i = 0; i < ev.results.length; i++) inp += ev.results[i][0].transcript;
          inp = inp.trim();
          console.log('[Rafiq Voice] INTERRUPTED by user:', inp);
          isSpeakingOrThinking = false;
          if (callVisualizer) callVisualizer.classList.add('hidden');
          URL.revokeObjectURL(url);
          currentAudioPlayback = null;
          if (inp && isCalling) {
            processVoiceInput(inp);
          } else if (onEndCallback) { onEndCallback(); }
        };
        interruptRecognition.onerror = () => {};
        interruptRecognition.onend = () => {
          if (!interrupted && audio && !audio.paused && isCalling) {
            try { interruptRecognition.start(); } catch (_) {}
          }
        };
      }

      audio.onended = () => {
        if (interruptRecognition) { try { interruptRecognition.stop(); } catch (_) {} interruptRecognition = null; }
        isSpeakingOrThinking = false;
        if (callVisualizer) callVisualizer.classList.add('hidden');
        URL.revokeObjectURL(url);
        currentAudioPlayback = null;
        if (!interrupted && onEndCallback) onEndCallback();
      };
      audio.onerror = () => {
        if (interruptRecognition) { try { interruptRecognition.stop(); } catch (_) {} interruptRecognition = null; }
        isSpeakingOrThinking = false;
        if (callVisualizer) callVisualizer.classList.add('hidden');
        URL.revokeObjectURL(url);
        currentAudioPlayback = null;
        if (!interrupted && onEndCallback) onEndCallback();
      };

      await audio.play();
      // Start interrupt listening 500ms after playback begins
      if (interruptRecognition) {
        setTimeout(() => { try { interruptRecognition.start(); } catch (_) {} }, 500);
      }
    } catch (err) {
      console.error('[Rafiq Voice] Server TTS failed, using browser fallback:', err);
      // Browser fallback for when server TTS is unavailable
      if (callSpeechSynth) {
        try { callSpeechSynth.cancel(); } catch (_) {}
        setTimeout(() => {
          if (!isCalling) { isSpeakingOrThinking = false; return; }
          const utt = new SpeechSynthesisUtterance(cleanText);
          utt.lang = lang === 'ar' ? 'ar-SA' : 'en-US';
          utt.rate = 1.05;
          utt.onend = () => { isSpeakingOrThinking = false; if (callVisualizer) callVisualizer.classList.add('hidden'); if (onEndCallback) onEndCallback(); };
          utt.onerror = () => { isSpeakingOrThinking = false; if (callVisualizer) callVisualizer.classList.add('hidden'); if (onEndCallback) onEndCallback(); };
          callSpeechSynth.speak(utt);
        }, 100);
      } else {
        isSpeakingOrThinking = false;
        if (callVisualizer) callVisualizer.classList.add('hidden');
        if (onEndCallback) onEndCallback();
      }
    }
  };

  const processVoiceInput = async (userInput) => {
    if (!userInput || !isCalling) { isSpeakingOrThinking = false; startCallCycle(); return; }

    isSpeakingOrThinking = true;
    if (callUserTranscript) callUserTranscript.textContent = `You: "${userInput}"`;
    if (callStatusTitle) callStatusTitle.textContent = voiceLang === 'en-US' ? "Rafiq is thinking..." : "رفيق يفكر...";

    const isInputEnglish = /[a-zA-Z]/.test(userInput);
    let modifiedInput = userInput;
    if (isInputEnglish || voiceLang === 'en-US') {
      modifiedInput += "\n\n(Voice call — reply in English, short and concise, NO emojis, NO markdown.)";
    } else {
      modifiedInput += "\n\n(مكالمة صوتية — رد بالعربي، مختصر وواضح، بدون إيموجي، بدون ماركداون.)";
    }

    const fd = new FormData();
    fd.append('title', modifiedInput);
    fd.append('session_id', state.sessionId);
    fd.append('is_voice_call', 'true');
    fd.append('preferred_voice', currentVoiceProfile);

    try {
      const res = await api.sendMessage(fd);
      let finalPayload = res || {};

      if (res?.job_id) {
        finalPayload = await new Promise((resolve, reject) => {
          api.listenToProgress(
            res.job_id,
            (evt) => {
              const action = evt?.current_action || evt?.step || 'Thinking...';
              if (callStatusTitle) callStatusTitle.textContent = `Rafiq: ${action}`;
            },
            (data) => resolve(data || {}),
            (errMsg) => reject(new Error(errMsg || 'stream error'))
          );
        });
      }

      const reply = String(finalPayload.reply || finalPayload.chat_reply || 'لا يوجد رد متاح حالياً.').trim();
      if (callRafiqTranscript) callRafiqTranscript.textContent = `Rafiq: "${reply}"`;
      const prefVoice = finalPayload?.state?.preferred_voice || currentVoiceProfile;
      currentVoiceProfile = prefVoice; // Keep UI in sync with backend state

      speakText(reply, () => { if (isCalling) startCallCycle(); }, prefVoice);
    } catch (err) {
      console.error("Call message dispatch failed:", err);
      speakText("عذراً، حدث خطأ. سأستمع إليك مجدداً.", () => { if (isCalling) startCallCycle(); }, currentVoiceProfile);
    }
  };

  const startCallCycle = () => {
    if (!isCalling || !recognition || isMuted || isSpeakingOrThinking) return;

    recognition.lang = voiceLang;
    if (callStatusTitle) {
      callStatusTitle.textContent = voiceLang === 'en-US' ? "Listening to you..." : "أنا أستمع إليك...";
    }
    if (callVisualizer) callVisualizer.classList.add('hidden');

    recognition.onresult = async (event) => {
      isSpeakingOrThinking = true;
      try { recognition.stop(); } catch (_) {}

      let userInput = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal || event.results[i][0].transcript) {
          userInput += event.results[i][0].transcript;
        }
      }
      userInput = userInput.trim();

      if (!userInput) { isSpeakingOrThinking = false; startCallCycle(); return; }
      processVoiceInput(userInput);
    };

    recognition.onerror = (e) => {
      console.warn("Call speech error:", e.error);
      // Permission and service errors cannot fix themselves: stop retrying and tell the user.
      // (Before, these retried every second forever with no message.)
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed' || e.error === 'audio-capture' || e.error === 'network') {
        isCalling = false; // also stops the onend auto-restart below
        if (callStatusTitle) {
          callStatusTitle.textContent = e.error === 'network'
            ? "Speech service is unreachable. Check your connection, then press End and call again."
            : "Microphone is blocked or missing. Allow mic access, then press End and call again.";
        }
        return;
      }
      if (isCalling && !isSpeakingOrThinking) setTimeout(startCallCycle, 1000);
    };

    recognition.onend = () => {
      if (isCalling && !isSpeakingOrThinking) {
        try { recognition.start(); } catch (_) {}
      }
    };

    try { recognition.start(); } catch (_) {}
  };

  // The call button used to be wired ONLY when the browser has SpeechRecognition, so in Firefox,
  // Electron and some Safari builds it silently did nothing. It is now always wired; without speech
  // recognition the call panel opens and says why, and End Call closes it.
  if (callBtn) {
    callBtn.addEventListener('click', () => {
      if (!recognition) {
        isCalling = false;
        if (callOverlay) callOverlay.classList.remove('hidden');
        if (callStatusTitle) callStatusTitle.textContent = "Voice calls need speech recognition (Chrome or Edge). It is not available in this browser.";
        if (callUserTranscript) callUserTranscript.textContent = "";
        if (callRafiqTranscript) callRafiqTranscript.textContent = "";
        if (callVisualizer) callVisualizer.classList.add('hidden');
        return;
      }
      isCalling = true;
      isMuted = false;
      voiceLang = 'ar-EG';
      if (langArBtn) langArBtn.classList.add('active');
      if (langEnBtn) langEnBtn.classList.remove('active');
      if (muteCallBtn) {
        muteCallBtn.classList.remove('muted');
        muteCallBtn.title = "Mute Microphone";
        const iconOn = muteCallBtn.querySelector('.mute-icon-on');
        const iconOff = muteCallBtn.querySelector('.mute-icon-off');
        if (iconOn) iconOn.classList.add('hidden');
        if (iconOff) iconOff.classList.remove('hidden');
      }
      if (callOverlay) callOverlay.classList.remove('hidden');
      if (callStatusTitle) callStatusTitle.textContent = "Connecting to Rafiq...";
      if (callUserTranscript) callUserTranscript.textContent = "";
      if (callRafiqTranscript) callRafiqTranscript.textContent = "";
      if (callVisualizer) callVisualizer.classList.add('hidden');

      setTimeout(() => {
        if (!isCalling) return;
        speakText("مرحباً بك يا محمد. أنا رفيق، جاهز للحديث معك. كيف يمكنني مساعدتك؟", () => {
          if (isCalling) startCallCycle();
        }, currentVoiceProfile);
      }, 800);
    });
  }

  if (endCallBtn) {
    endCallBtn.addEventListener('click', () => {
      isCalling = false;
      isMuted = false;
      isSpeakingOrThinking = false;
      voiceLang = 'ar-EG';
      if (langArBtn) langArBtn.classList.add('active');
      if (langEnBtn) langEnBtn.classList.remove('active');
      if (muteCallBtn) {
        muteCallBtn.classList.remove('muted');
        const iconOn = muteCallBtn.querySelector('.mute-icon-on');
        const iconOff = muteCallBtn.querySelector('.mute-icon-off');
        if (iconOn) iconOn.classList.add('hidden');
        if (iconOff) iconOff.classList.remove('hidden');
      }
      // Stop server TTS audio playback
      if (currentAudioPlayback) {
        try { currentAudioPlayback.pause(); currentAudioPlayback.currentTime = 0; } catch (_) {}
        currentAudioPlayback = null;
      }
      if (interruptRecognition) {
        try { interruptRecognition.stop(); } catch (_) {}
        interruptRecognition = null;
      }
      // Stop browser fallback TTS
      if (callSpeechSynth) { try { callSpeechSynth.cancel(); } catch (_) {} }
      if (recognition) {
        recognition.onresult = null;
        recognition.onerror = null;
        recognition.onend = null;
        try { recognition.stop(); } catch (_) {}
      }
      if (callOverlay) callOverlay.classList.add('hidden');
    });
  }

  if (muteCallBtn) {
    muteCallBtn.addEventListener('click', () => {
      if (!isCalling) return;
      isMuted = !isMuted;
      const iconOn = muteCallBtn.querySelector('.mute-icon-on');
      const iconOff = muteCallBtn.querySelector('.mute-icon-off');
      if (isMuted) {
        muteCallBtn.classList.add('muted');
        muteCallBtn.title = "Unmute Microphone";
        if (iconOn) iconOn.classList.remove('hidden');
        if (iconOff) iconOff.classList.add('hidden');
        if (callStatusTitle) callStatusTitle.textContent = "Microphone Paused";
        if (recognition) { try { recognition.stop(); } catch (_) {} }
      } else {
        muteCallBtn.classList.remove('muted');
        muteCallBtn.title = "Mute Microphone";
        if (iconOn) iconOn.classList.add('hidden');
        if (iconOff) iconOff.classList.remove('hidden');
        if (callStatusTitle) callStatusTitle.textContent = "Listening to you...";
        startCallCycle();
      }
    });
  }

  if (langArBtn && langEnBtn) {
    langArBtn.addEventListener('click', () => {
      voiceLang = 'ar-EG';
      langArBtn.classList.add('active');
      langEnBtn.classList.remove('active');
      if (recognition) {
        recognition.lang = 'ar-EG';
        if (callStatusTitle) callStatusTitle.textContent = "أنا أستمع إليك...";
        if (isCalling && !isMuted && !isSpeakingOrThinking) {
          try { recognition.stop(); } catch (_) {}
        }
      }
    });
    langEnBtn.addEventListener('click', () => {
      voiceLang = 'en-US';
      langEnBtn.classList.add('active');
      langArBtn.classList.remove('active');
      if (recognition) {
        recognition.lang = 'en-US';
        if (callStatusTitle) callStatusTitle.textContent = "Listening to you...";
        if (isCalling && !isMuted && !isSpeakingOrThinking) {
          try { recognition.stop(); } catch (_) {}
        }
      }
    });
  }

  const voicePills = callOverlay ? callOverlay.querySelectorAll('.voice-pill') : [];
  if (voicePills.length) {
    voicePills.forEach(pill => {
      pill.addEventListener('click', () => {
        const newVoice = pill.dataset.voice;
        if (newVoice === currentVoiceProfile) return;
        currentVoiceProfile = newVoice;
        voicePills.forEach(p => p.classList.remove('active'));
        pill.classList.add('active');

        // If currently speaking, stop and re-synthesize with new voice
        if (currentAudioPlayback && !currentAudioPlayback.paused) {
          try { currentAudioPlayback.pause(); currentAudioPlayback.currentTime = 0; } catch (_) {}
          if (interruptRecognition) { try { interruptRecognition.stop(); } catch (_) {} interruptRecognition = null; }
          const savedUrl = currentAudioPlayback.src;
          currentAudioPlayback = null;
          isSpeakingOrThinking = false;
          if (savedUrl) try { URL.revokeObjectURL(savedUrl); } catch (_) {}
          if (lastSpokenText) {
            speakText(lastSpokenText, lastSpokenCallback, newVoice);
          }
        }
      });
    });
  }
}

document.addEventListener('DOMContentLoaded', init);

function renderPresentationBuilder(container, payload) {
    let slidesJson = payload.slides_json;
    let selectedTemplate = payload.available_templates[0] || 'dark';

    const wrapper = document.createElement('div');
    wrapper.className = 'presentation-builder glass-panel';
    wrapper.style.display = 'flex';
    wrapper.style.flexDirection = 'column';
    wrapper.style.gap = '20px';
    wrapper.style.padding = '20px';
    wrapper.style.width = '100%';

    wrapper.innerHTML = `
        <h3 style="margin:0; color:var(--text-primary)">Presentation Builder</h3>
        
        <div class="template-picker" style="display:flex; gap:10px; overflow-x:auto;">
            ${payload.available_templates.map(t => `
                <div class="template-card ${t === selectedTemplate ? 'active' : ''}" data-template="${t}" style="flex:1; min-width:100px; padding:10px; border: 2px solid ${t === selectedTemplate ? 'var(--primary-blue)' : 'var(--border-color)'}; border-radius:8px; cursor:pointer; text-align:center;">
                    <div style="height:40px; border-radius:4px; margin-bottom:8px; background: ${t === 'dark' || t === 'professional' ? '#222' : '#f5f5f5'};"></div>
                    <span style="font-size:0.85rem; text-transform:capitalize">${t}</span>
                </div>
            `).join('')}
        </div>

        <div style="display:flex; gap:20px;">
            <div class="slides-editor" style="flex:1; display:flex; flex-direction:column; gap:15px; max-height:400px; overflow-y:auto; padding-right:10px;">
                <div id="slides-list" style="display:flex; flex-direction:column; gap:15px;"></div>
                <button id="add-slide-btn" class="secondary-btn" style="width:100%">+ Add Slide</button>
            </div>
            <div class="preview-panel" style="flex:1; border:1px solid var(--border-color); border-radius:8px; overflow:hidden; background:#fff">
                <iframe id="presentation-preview-iframe" style="width:100%; height:400px; border:none;"></iframe>
            </div>
        </div>

        <div class="export-controls" style="display:flex; gap:10px; justify-content:flex-end;">
            <button class="export-btn primary-btn" data-format="html">Export HTML</button>
            <button class="export-btn primary-btn" data-format="pptx">Export PPTX</button>
            <button class="export-btn primary-btn" data-format="pdf">Export PDF</button>
        </div>
    `;

    container.appendChild(wrapper);

    const slidesList = wrapper.querySelector('#slides-list');
    const iframe = wrapper.querySelector('#presentation-preview-iframe');

    function renderEditor() {
        slidesList.innerHTML = '';
        slidesJson.slides.forEach((slide, idx) => {
            const card = document.createElement('div');
            card.className = 'slide-card';
            card.style.border = '1px solid var(--border-color)';
            card.style.padding = '15px';
            card.style.borderRadius = '8px';
            card.style.display = 'flex';
            card.style.flexDirection = 'column';
            card.style.gap = '10px';

            card.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center">
                    <h4 style="margin:0">Slide ${idx + 1}</h4>
                    <button class="del-slide-btn" data-idx="${idx}" style="background:none; border:none; color:red; cursor:pointer">✕</button>
                </div>
                <input type="text" class="slide-title-input" data-idx="${idx}" value="${escapeHtml(slide.title)}" style="width:100%; padding:8px; background:var(--bg-secondary); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary)">
                <textarea class="slide-content-input" data-idx="${idx}" rows="3" style="width:100%; padding:8px; background:var(--bg-secondary); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary); resize:vertical">${escapeHtml((slide.content || []).join('\n'))}</textarea>
            `;
            slidesList.appendChild(card);
        });
    }

    let debounceTimer;
    function updatePreview() {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            const html = buildRevealHTML(slidesJson, selectedTemplate);
            iframe.srcdoc = html;
        }, 500);
    }

    renderEditor();
    updatePreview();

    wrapper.addEventListener('input', (e) => {
        if (e.target.classList.contains('slide-title-input')) {
            const idx = e.target.getAttribute('data-idx');
            slidesJson.slides[idx].title = e.target.value;
            updatePreview();
        } else if (e.target.classList.contains('slide-content-input')) {
            const idx = e.target.getAttribute('data-idx');
            slidesJson.slides[idx].content = e.target.value.split('\n').filter(l => l.trim() !== '');
            updatePreview();
        }
    });

    wrapper.addEventListener('click', (e) => {
        const templateCard = e.target.closest('.template-card');
        if (templateCard) {
            wrapper.querySelectorAll('.template-card').forEach(c => {
                c.style.borderColor = 'var(--border-color)';
                c.classList.remove('active');
            });
            templateCard.style.borderColor = 'var(--primary-blue)';
            templateCard.classList.add('active');
            selectedTemplate = templateCard.getAttribute('data-template');
            updatePreview();
        }

        if (e.target.closest('#add-slide-btn')) {
            slidesJson.slides.push({ title: "New Slide", content: ["Point 1"], slide_type: "content" });
            renderEditor();
            updatePreview();
        }

        if (e.target.closest('.del-slide-btn')) {
            const idx = e.target.closest('.del-slide-btn').getAttribute('data-idx');
            slidesJson.slides.splice(idx, 1);
            renderEditor();
            updatePreview();
        }

        if (e.target.closest('.export-btn')) {
            const format = e.target.closest('.export-btn').getAttribute('data-format');
            const btns = wrapper.querySelectorAll('.export-btn');
            btns.forEach(b => b.disabled = true);
            e.target.closest('.export-btn').textContent = 'Exporting...';

            const sayExportFailed = (sentence) => {
                if (typeof showToast === 'function') showToast(sentence, 'error');
            };

            fetch('/api/presentation/render', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    slides_json: slidesJson,
                    template: selectedTemplate,
                    export_format: format
                })
            }).then(async (res) => {
                let data = null;
                try { data = await res.json(); } catch (_) { data = null; }
                // Without this the button re-enabled and nothing else happened:
                // a failed export looked like a click that did nothing.
                const problem = presentationExportProblem(res.ok, data);
                if (problem) {
                    if (data && (data.error || data.detail)) console.error('Presentation export failed:', data.error || data.detail);
                    sayExportFailed(problem);
                    return;
                }
                const a = document.createElement('a');
                a.href = data.download_url;
                a.download = '';
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
            }).catch((err) => {
                // The browser's network text is not a sentence for a person.
                console.error('Presentation export failed:', err);
                sayExportFailed(presentationExportProblem(false, null));
            })
            .finally(() => {
                btns.forEach(b => b.disabled = false);
                e.target.closest('.export-btn').textContent = `Export ${format.toUpperCase()}`;
            });
        }
    });
}

/**
 * Why a presentation export did not produce a file, or '' when it did.
 *
 * The route answers 500 with a sentence when it could not render, and can also
 * answer 200 without a download_url. The export button used to re-enable itself
 * and do nothing at all in both cases.
 */
export function presentationExportProblem(ok, data) {
  if (ok && data && data.download_url) return '';
  const generic = 'The file could not be made. Try again.';
  const raw = data && (data.error || data.detail);
  const sentence = (typeof raw === 'string') ? raw.trim() : '';
  if (!sentence) return generic;
  // A status phrase or a stack trace is not a sentence for a person.
  const technical = /^(internal server error|not found|bad request|unauthorized|forbidden|service unavailable|bad gateway|gateway time-?out|method not allowed)$/i.test(sentence)
    || sentence.length > 200
    || sentence.includes('\n');
  return technical ? generic : sentence;
}

function buildRevealHTML(slidesJson, template) {
    const themeMap = {
        dark: 'black',
        professional: 'moon',
        light: 'white',
        minimal: 'simple'
    };
    const theme = themeMap[template] || 'black';

    let slidesHtml = '';
    slidesJson.slides.forEach(slide => {
        let contentHtml = '';
        if (slide.content && slide.content.length > 0) {
            contentHtml = '<ul>' + slide.content.map(p => `<li>${p}</li>`).join('') + '</ul>';
        }
        slidesHtml += `
            <section>
                <h2>${slide.title}</h2>
                ${contentHtml}
            </section>
        `;
    });

    return `<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>${slidesJson.title}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/reveal.js/5.0.4/reset.min.css">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/reveal.js/5.0.4/reveal.min.css">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/reveal.js/5.0.4/theme/${theme}.min.css" id="theme">
</head>
<body>
    <div class="reveal">
        <div class="slides">
            <section>
                <h1>${slidesJson.title}</h1>
            </section>
            ${slidesHtml}
        </div>
    </div>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/reveal.js/5.0.4/reveal.js"></script>
    <script>
        Reveal.initialize({
            controls: true,
            progress: true,
            center: true,
            hash: true,
            transition: 'slide'
        });
    </script>
</body>
</html>`;
}
