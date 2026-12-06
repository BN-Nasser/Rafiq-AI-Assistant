/**
 * Connections Center — Managed Integrations Dashboard
 */

const ICONS = {
    google: '<svg viewBox="0 0 24 24" width="24" height="24"><path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/><path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/><path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/><path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/></svg>',
    notion: '<svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor"><path d="M4.459 4.208c.532.062.964.125 1.296.188.332.063.598.156.797.281s.365.25.5.375.232.25.298.375.099.313.099.563v12.285c0 .344-.083.579-.249.703a1.5 1.5 0 01-.614.282c-.266.062-.598.11-.996.141-.399.032-.798.047-1.196.047H4.36V4.208h.099zm14.35 0c.531.062.963.125 1.295.188.332.063.598.156.797.281s.366.25.5.375.233.25.299.375.1.313.1.563v13.567c0 .187-.033.328-.1.422a.5.5 0 01-.299.187c-.199.031-.399.047-.598.047-.199 0-.465-.016-.797-.047s-.664-.094-.996-.188c-.332-.094-.63-.187-.896-.281a3.5 3.5 0 01-.698-.375c-.199-.125-.365-.297-.498-.516s-.2-.484-.2-.797V6.459l-8.006 12.38c-.133.219-.299.391-.498.516s-.432.203-.698.234c-.266.031-.598.047-.996.047-.399 0-.764-.016-1.096-.047l-.996-.141-.698-.281V4.208h1.295c.532.062.964.125 1.296.188.332.063.598.156.797.281s.365.25.5.375.232.25.298.375.099.313.099.563v10.154l8.072-11.974c.166-.25.365-.438.598-.563a1.5 1.5 0 01.797-.188h1.096z"/></svg>',
    telegram: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z"/></svg>',
    whatsapp: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 1 1-7.6-11.7 8.38 8.38 0 0 1 3.8.9L21 3.5l-1 5.5z"/></svg>',
    calendar: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
    github: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"></path></svg>',
    external: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3"/></svg>',
    settings: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    desktop: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="3" width="20" height="14" rx="2" ry="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>',
};

export async function initConnections(gridContainer) {
    if (!gridContainer) return;
    
    // Initial Load
    refresh(gridContainer);

    // Refresh button
    const refreshBtn = document.getElementById('refresh-connections-btn');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', () => {
            refreshBtn.classList.add('spinning');
            refresh(gridContainer).finally(() => {
                setTimeout(() => refreshBtn.classList.remove('spinning'), 1000);
            });
        });
    }
}

async function refresh(container) {
    try {
        const resp = await fetch('/api/integrations/status');
        const status = await resp.json();
        render(container, status);
    } catch (e) {
        container.innerHTML = `<div class="error-msg">Failed to load system status: ${e.message}</div>`;
    }
}

function render(container, data) {
    if (!data) {
        container.innerHTML = '<div class="error-msg">No status data received from server.</div>';
        return;
    }
    
    container.innerHTML = '';
    
    // Helper to safely get nested properties
    const get = (obj, path, fallback = false) => {
        const parts = path.split('.');
        let current = obj;
        for (const part of parts) {
            if (current === undefined || current === null) return fallback;
            current = current[part];
        }
        return current !== undefined ? current : fallback;
    };

    const googleConnected = get(data, 'google.connected', false);
    const notionConnected = get(data, 'notion.connected', false);
    const tgConnected = get(data, 'telegram.connected', false);
    const waConnected = get(data, 'whatsapp.connected', false);
    const githubConnected = get(data, 'github.connected', false);

    // 0. Desktop Companion Widget (Primary System Card)
    const companionStatus = get(data, 'companion', { connected: false, autostart: false });
    const companionConnected = companionStatus.connected;
    const companionAutostart = companionStatus.autostart;

    renderCard(container, {
        id: 'companion',
        name: 'مرافق سطح المكتب (رفيق)',
        type: 'System Widget',
        icon: 'desktop',
        description: 'Interactive avatar widget overlaying your desktop. Supports voice commands and status notifications.',
        connected: companionConnected,
        meta: [
            { label: 'Autostart', value: companionAutostart ? 'Enabled (تلقائي)' : 'Disabled (معطل)' }
        ],
        actionText: companionConnected ? 'Stop Companion' : 'Start Companion',
        actionId: 'toggle-companion-btn',
        autostartText: companionAutostart ? 'Disable Autostart' : 'Enable Autostart',
        autostartId: 'toggle-companion-autostart-btn'
    });

    // 1. Google (Gmail)
    renderCard(container, {
        id: 'google',
        name: 'Google Gmail',
        type: 'Communication',
        icon: 'google',
        description: 'Read, organize, and send emails directly through Rafiq.',
        connected: googleConnected,
        meta: googleConnected ? [
            { label: 'Status', value: 'Syncing Active' },
            { label: 'Permissions', value: `${get(data, 'google.scopes', []).length} Scopes` }
        ] : [],
        actionText: googleConnected ? 'Manage Access' : 'Connect Account',
        actionId: 'login-google-btn'
    });

    // 2. Google Calendar
    const hasCalendar = get(data, 'google.has_calendar', false);
    renderCard(container, {
        id: 'calendar',
        name: 'Google Calendar',
        type: 'Productivity',
        icon: 'calendar',
        description: 'Manage your schedule, events, and reminders across all devices.',
        connected: googleConnected && hasCalendar,
        warning: googleConnected && !hasCalendar,
        statusLabel: googleConnected && !hasCalendar ? 'Limited' : null,
        descriptionOverride: googleConnected && !hasCalendar ? 
            'Connected but needs additional permissions for Calendar access.' : null,
        meta: googleConnected && hasCalendar ? [
            { label: 'Status', value: 'Schedule Linked' }
        ] : [],
        actionText: googleConnected && hasCalendar ? 'View Schedule' : 'Re-authenticate',
        actionId: 'login-google-calendar-btn'
    });

    // 3. Notion
    renderCard(container, {
        id: 'notion',
        name: 'Notion Workspace',
        type: 'Knowledge Base',
        icon: 'notion',
        description: 'Sync tasks and documentation with your central Notion database.',
        connected: notionConnected,
        meta: notionConnected ? [
            { label: 'Database', value: get(data, 'notion.database', 'Task Management') }
        ] : [],
        actionText: notionConnected ? 'Settings' : 'Link Notion',
        actionId: 'link-notion-btn'
    });

    // 4. Telegram
    renderCard(container, {
        id: 'telegram',
        name: 'Telegram Bot',
        type: 'Messaging',
        icon: 'telegram',
        description: 'Control Rafiq via encrypted messages from any of your devices.',
        connected: tgConnected,
        actionText: tgConnected ? 'Stop Service' : 'Start Bot',
        actionId: 'toggle-tg-btn'
    });

    // 5. WhatsApp
    renderCard(container, {
        id: 'whatsapp',
        name: 'WhatsApp Bridge',
        type: 'Messaging',
        icon: 'whatsapp',
        description: 'Seamlessly interact with Rafiq directly through WhatsApp chats.',
        connected: waConnected,
        actionText: waConnected ? 'Manage Bridge' : 'Connect WA',
        actionId: 'connect-wa-btn'
    });

    // 6. GitHub
    renderCard(container, {
        id: 'github',
        name: 'GitHub Repository',
        type: 'Development',
        icon: 'github',
        description: 'Grant access to your code for automated analysis and deployments.',
        connected: githubConnected,
        actionText: githubConnected ? 'Manage Access' : 'Setup GitHub',
        actionId: 'setup-github-btn'
    });
}

function renderCard(container, config) {
    const card = document.createElement('div');
    card.className = `conn-card ${config.id}`;
    
    const statusClass = config.warning ? 'warning' : (config.connected ? 'connected' : 'disconnected');
    const statusText = config.statusLabel || (config.connected ? 'Connected' : 'Disconnected');

    card.innerHTML = `
        <div class="conn-header">
            <div class="conn-brand">
                <div class="conn-icon-wrapper icon-${config.icon}">
                    ${ICONS[config.icon]}
                </div>
                <div class="conn-name-group">
                    <span class="conn-name">${config.name}</span>
                    <span class="conn-type">${config.type}</span>
                </div>
            </div>
            <div class="conn-status-pill ${statusClass}">
                <span class="status-indicator"></span>
                ${statusText}
            </div>
        </div>
        
        <div class="conn-body">
            <p class="conn-description">${config.descriptionOverride || config.description}</p>
            <div class="conn-meta">
                ${(config.meta || []).map(m => `
                    <div class="meta-item">
                        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
                            <circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>
                        </svg>
                        <span>${m.label}: <strong>${m.value}</strong></span>
                    </div>
                `).join('')}
            </div>
        </div>
        
        <div class="conn-footer">
            ${config.id === 'companion' ? `
                <button class="conn-action-btn conn-btn-primary" id="${config.actionId}" style="flex: 1; min-width: 130px;">
                    ${ICONS.settings}
                    ${config.actionText}
                </button>
                <button class="conn-action-btn conn-btn-outline" id="${config.autostartId}" style="padding: 0 12px; font-size: 0.8rem; flex: 1;">
                    ${config.autostartText}
                </button>
            ` : `
                <button class="conn-action-btn conn-btn-primary" id="${config.actionId}">
                    ${config.connected ? ICONS.settings : (config.warning ? ICONS.calendar : ICONS.external)}
                    ${config.actionText}
                </button>
                ${config.connected ? `
                    <button class="conn-action-btn conn-btn-outline" title="Refresh Connection">
                        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M23 4v6h-6M1 20v-6h6M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>
                    </button>
                ` : ''}
            `}
        </div>
    `;
    
    // Add event listeners
    const btn = card.querySelector(`#${config.actionId}`);
    if (btn) {
        btn.addEventListener('click', () => handleAction(config.id, config.actionId));
    }

    // The circular-arrows icon on a connected card ("Refresh Connection") had no handler.
    // It now re-reads the live status of every integration.
    const refreshIcon = card.querySelector('button[title="Refresh Connection"]');
    if (refreshIcon) {
        refreshIcon.addEventListener('click', () => {
            refreshIcon.classList.add('spinning');
            refresh(container);
        });
    }

    if (config.id === 'companion') {
        const autostartBtn = card.querySelector(`#${config.autostartId}`);
        if (autostartBtn) {
            autostartBtn.addEventListener('click', () => handleCompanionAutostartToggle());
        }
    }

    container.appendChild(card);
}

/* ------------------------------------------------------------------ */
/* Toast notifications (replaces native alert())                       */
/* ------------------------------------------------------------------ */

function showToast(message, type = 'info') {
    let holder = document.querySelector('.cm-toast-holder');
    if (!holder) {
        holder = document.createElement('div');
        holder.className = 'cm-toast-holder';
        document.body.appendChild(holder);
    }
    const toast = document.createElement('div');
    toast.className = `cm-toast ${type}`;
    toast.textContent = message;
    holder.appendChild(toast);
    requestAnimationFrame(() => toast.classList.add('show'));
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 3600);
}

/* ------------------------------------------------------------------ */
/* Connect modal (replaces native prompt() for credentials)            */
/* ------------------------------------------------------------------ */

const CONNECT_FIELDS = {
    notion: {
        title: 'Connect Notion',
        icon: '\u{1F4CB}',
        subtitle: 'Link your workspace so Rafiq can read and write pages.',
        fields: [
            { key: 'apiKey', label: 'Integration Token', type: 'password', placeholder: 'ntn_...', hint: 'From notion.so/my-integrations → Internal Integration Token' },
            { key: 'databaseId', label: 'Database ID', type: 'text', placeholder: '32-character database ID', hint: 'The part after the workspace name in your database URL' },
        ],
    },
    telegram: {
        title: 'Connect Telegram',
        icon: '\u{2708}\u{FE0F}',
        subtitle: 'Control Rafiq from any of your devices through your own bot.',
        fields: [
            { key: 'botToken', label: 'Bot Token', type: 'password', placeholder: '123456:ABC-DEF...', hint: 'From @BotFather on Telegram' },
        ],
    },
    github: {
        title: 'Connect GitHub',
        icon: '\u{1F419}',
        subtitle: 'Grant access to your code for automated analysis and deployments.',
        fields: [
            { key: 'token', label: 'Personal Access Token', type: 'password', placeholder: 'ghp_... or github_pat_...', hint: 'Classic or fine-grained, from github.com/settings/tokens' },
        ],
    },
};

/**
 * Open the glass connect modal for a service.
 * Resolves to the entered credentials object, or null when dismissed.
 */
export function openConnectModal(service) {
    const cfg = CONNECT_FIELDS[service];
    if (!cfg) return Promise.resolve(null);

    return new Promise((resolve) => {
        const overlay = document.createElement('div');
        overlay.className = 'connect-modal-overlay';
        overlay.innerHTML = `
            <div class="connect-modal" role="dialog" aria-modal="true" aria-label="${cfg.title}">
                <h3><span class="cm-icon">${cfg.icon}</span> ${cfg.title}</h3>
                <p class="cm-sub">${cfg.subtitle}</p>
                <form class="cm-form" novalidate>
                    ${cfg.fields.map((f, i) => `
                        <label for="cm-field-${i}">${f.label}</label>
                        <input id="cm-field-${i}" data-key="${f.key}" type="${f.type}" placeholder="${f.placeholder}" autocomplete="off">
                        <div class="cm-hint">${f.hint}</div>
                    `).join('')}
                    <div class="cm-actions">
                        <button type="button" class="cm-btn cm-cancel">Cancel</button>
                        <button type="submit" class="cm-btn cm-save">Connect</button>
                    </div>
                </form>
            </div>
        `;
        document.body.appendChild(overlay);

        const onKey = (e) => { if (e.key === 'Escape') close(null); };
        const close = (value) => {
            document.removeEventListener('keydown', onKey);
            overlay.remove();
            resolve(value);
        };

        document.addEventListener('keydown', onKey);
        overlay.addEventListener('click', (e) => { if (e.target === overlay) close(null); });
        overlay.querySelector('.cm-cancel').addEventListener('click', () => close(null));
        overlay.querySelector('.cm-form').addEventListener('submit', (e) => {
            e.preventDefault();
            const values = {};
            let valid = true;
            overlay.querySelectorAll('input[data-key]').forEach((inp) => {
                const v = inp.value.trim();
                inp.classList.toggle('cm-invalid', !v);
                if (!v) valid = false;
                values[inp.dataset.key] = v;
            });
            if (valid) close(values);
        });

        const first = overlay.querySelector('input');
        if (first) first.focus();
    });
}

async function handleAction(serviceId, btnId) {
    console.log(`Action triggered for ${serviceId}: ${btnId}`);
    
    if (serviceId === 'companion') {
        const btn = document.getElementById(btnId);
        if (btn) btn.disabled = true;
        try {
            const resp = await fetch('/api/system/companion/toggle', { method: 'POST' });
            const result = await resp.json();
            if (result.status === 'success') {
                // Refresh grid
                const grid = document.getElementById('connections-grid');
                if (grid) refresh(grid);
            } else {
                showToast(`Error: ${result.message}`, 'error');
            }
        } catch (e) {
            showToast(`Action failed: ${e.message}`, 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
        return;
    }

    if (serviceId === 'google' || serviceId === 'calendar') {
        window.location.href = '/api/gmail/auth';
        return;
    }

    if (serviceId === 'notion' || serviceId === 'telegram' || serviceId === 'github') {
        const credentials = await openConnectModal(serviceId);
        if (!credentials) return;
        await saveSetup(serviceId, credentials);
    } else if (serviceId === 'whatsapp') {
        // Trigger WA QR logic
        const waBtn = document.getElementById('connect-wa-btn');
        if (waBtn) waBtn.click();
    }
}

async function handleCompanionAutostartToggle() {
    try {
        const resp = await fetch('/api/system/companion/toggle-autostart', { method: 'POST' });
        const result = await resp.json();
        if (result.status === 'success') {
            showToast(result.message, 'success');
            // Refresh grid
            const grid = document.getElementById('connections-grid');
            if (grid) refresh(grid);
        } else {
            showToast(`Error: ${result.message}`, 'error');
        }
    } catch (e) {
        showToast(`Failed to toggle autostart: ${e.message}`, 'error');
    }
}

async function saveSetup(service, credentials) {
    try {
        const resp = await fetch('/api/integrations/setup', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ service, credentials })
        });
        const result = await resp.json();
        if (result.status === 'success') {
            showToast(`${service} integration updated! Refreshing status...`, 'success');
            // Refresh the grid
            const grid = document.getElementById('connections-grid');
            if (grid) refresh(grid);
        } else {
            showToast(`Error: ${result.error || 'Failed to update'}`, 'error');
        }
    } catch (e) {
        showToast(`Setup failed: ${e.message}`, 'error');
    }
}
