/**
 * What to tell the user after POST /api/integrations/save-config.
 *
 * The route answers 200 {status: 'error', message: 'The configuration was not
 * saved.'} when the credentials file cannot be written, and api.js hands that
 * body back instead of throwing, so the form used to announce
 * "<platform> connected successfully!" for a configuration that was never saved.
 */
function integrationSaveOutcome(res) {
    if (res && res.status === 'success') {
        const message = (typeof res.message === 'string' && res.message) ? res.message : 'Configuration saved.';
        return { ok: true, message };
    }
    const why = (res && typeof res.message === 'string' && res.message)
        ? res.message
        : 'The configuration was not saved. Try again.';
    return { ok: false, message: why };
}

class ControlCenter {
    constructor() {
        this.activeTab = 's-connections';
        this.connectors = [
            { 
                id: 'whatsapp', name: 'WhatsApp', category: 'Communication', 
                desc: 'Send messages and reports directly to your phone.', 
                icon: `<svg viewBox="0 0 24 24" width="32" height="32" fill="#25D366"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L0 24l6.335-1.662c1.72.94 3.659 1.437 5.634 1.437h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'telegram', name: 'Telegram', category: 'Communication', 
                desc: 'Secure bot connection for instant AI control.', 
                icon: `<svg viewBox="0 0 24 24" width="32" height="32" fill="#0088cc"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm4.64 6.8c-.15 1.58-.8 5.42-1.13 7.19-.14.75-.42 1-.68 1.03-.58.05-1.02-.38-1.58-.75-.88-.58-1.38-.94-2.23-1.5-.99-.65-.35-1.01.22-1.59.15-.15 2.71-2.48 2.76-2.69.01-.03.01-.14-.07-.2-.08-.06-.19-.04-.27-.02-.11.02-1.93 1.23-5.46 3.62-.51.35-.98.52-1.4.51-.46-.01-1.35-.26-2.01-.48-.81-.27-1.46-.42-1.4-.88.03-.24.36-.48.99-.74 3.84-1.67 6.39-2.77 7.64-3.3 3.64-1.53 4.4-1.79 4.89-1.8.11 0 .35.03.5.15.13.1.17.23.18.33 0 .07.01.22 0 .33z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'gmail', name: 'Google Gmail', category: 'Communication', 
                desc: 'Read, organize, and send emails directly through Rafiq.', 
                icon: `<svg viewBox="0 0 48 48" width="32" height="32">
                    <path fill="#4285F4" d="M45 44V12L24 28L3 12v32h13V26l8 6l8-6v18h13z"/>
                    <path fill="#34A853" d="M3 12l21 16l21-16v-2c0-2.2-1.8-4-4-4H7c-2.2 0-4 1.8-4 4v2z"/>
                    <path fill="#EA4335" d="M3 12l21 16l21-16l-21-6l-21 6z"/>
                </svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'calendar', name: 'Google Calendar', category: 'Productivity', 
                desc: 'Manage your schedule and agenda seamlessly.', 
                icon: `<svg viewBox="0 0 48 48" width="32" height="32">
                    <path fill="#4285F4" d="M38 44H10c-2.2 0-4-1.8-4-4V12h36v28c0 2.2-1.8 4-4 4z"/>
                    <path fill="#F4B400" d="M42 12H6V8c0-2.2 1.8-4 4-4h28c2.2 0 4 1.8 4 4v4z"/>
                    <path fill="#4285F4" d="M34 2v6h-4V2h-12v6h-4V2h-4v6H6v4h36V8h-4V2h-4z"/>
                    <text x="50%" y="34" fill="white" font-size="20" font-weight="bold" text-anchor="middle" font-family="Arial">31</text>
                </svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'drive', name: 'Google Drive', category: 'Storage', 
                desc: 'Access, upload, and search your cloud files.', 
                icon: `<svg viewBox="0 0 24 24" width="32" height="32"><path fill="#FFC107" d="M8.6 3l11.2 19.3-3.7 6.4L5 9.4z"/><path fill="#2196F3" d="M12 3L23.2 22.3h-7.5L4.5 3z"/><path fill="#4CAF50" d="M15.4 16h11.2l-3.7 6.3H4.2z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'docs', name: 'Google Docs & Sheets', category: 'Productivity', 
                desc: 'Create and edit documents and spreadsheets.', 
                icon: `<svg viewBox="0 0 24 24" width="32" height="32"><path fill="#4285F4" d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6z"/><path fill="white" d="M14 2v6h6l-6-6z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'spotify', name: 'Spotify', category: 'Entertainment', 
                desc: 'Control playback and discover music while you work.', 
                icon: `<svg viewBox="0 0 24 24" fill="#1DB954"><path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.503 17.306c-.216.354-.675.467-1.028.249-2.862-1.748-6.465-2.144-10.707-1.176-.404.092-.812-.163-.904-.567-.092-.404.163-.812.567-.904 4.647-1.064 8.623-.615 11.823 1.337.353.217.465.676.249 1.031zm1.47-3.253c-.272.441-.849.581-1.29.31-3.277-2.013-8.272-2.597-12.147-1.42-.497.151-1.024-.13-1.175-.627-.15-.497.13-1.024.627-1.175 4.433-1.346 9.939-.691 13.675 1.601.441.272.581.849.31 1.29zm.126-3.414c-3.929-2.333-10.407-2.548-14.183-1.402-.603.183-1.24-.162-1.423-.765-.183-.603.162-1.24.765-1.423 4.336-1.317 11.493-1.067 16.002 1.61.542.322.721 1.018.4 1.56-.322.542-1.018.721-1.561.4z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'mcp', name: 'MCP Gateway', category: 'Infrastructure', 
                desc: 'Universal tools via Model Context Protocol.', 
                icon: `<svg viewBox="0 0 24 24" fill="var(--cc-accent)"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`, 
                status: 'unknown',
                isMCP: true
            },
            { 
                id: 'github', name: 'GitHub', category: 'Development', 
                desc: 'Automate PRs, reviews, and code repository tasks.', 
                icon: `<svg viewBox="0 0 24 24" fill="white"><path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.042-1.416-4.042-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'notion', name: 'Notion', category: 'Productivity', 
                desc: 'Modern workspace integration via MCP.', 
                icon: `<svg viewBox="0 0 24 24" fill="white"><path d="M4.459 4.211c.192-.16.384-.24.576-.24.096 0 .176.016.24.048L19.261 7.82c.112.032.192.08.24.144.048.064.064.128.064.192v11.663c0 .192-.096.352-.288.48-.192.128-.384.192-.576.192a.593.593 0 01-.24-.048l-13.987-3.805a.433.433 0 01-.24-.144.382.382 0 01-.064-.192V4.691c0-.192.096-.352.288-.48zM5.9 5.587v11.311l12.441 3.385V8.972L5.9 5.587zM7.221 8.12l8.805 2.396v1.31l-8.805-2.396V8.12zm0 2.581l8.805 2.396v1.31L7.221 12.01v-1.31zm0 2.581l8.805 2.396v1.31l-8.805-2.396v-1.31z"/></svg>`, 
                status: 'unknown',
                isMCP: true
            },
            { 
                id: 'slack', name: 'Slack', category: 'Communication', 
                desc: 'Professional team messaging and automation.', 
                icon: `<svg viewBox="0 0 24 24" fill="#E01E5A"><path d="M5.042 15.165a2.528 2.528 0 0 1-2.52 2.523 2.528 2.528 0 0 1-2.522-2.523 2.528 2.528 0 0 1 2.522-2.52h2.52v2.52zm1.263 0a2.528 2.528 0 0 1 2.523-2.52 2.528 2.528 0 0 1 2.52 2.52v6.313A2.528 2.528 0 0 1 8.828 24a2.528 2.528 0 0 1-2.523-2.522v-6.313zM8.828 5.042a2.528 2.528 0 0 1-2.523-2.52A2.528 2.528 0 0 1 8.828 0a2.528 2.528 0 0 1 2.52 2.522v2.52H8.828zm0 1.263a2.528 2.528 0 0 1 2.52 2.523 2.528 2.528 0 0 1-2.52 2.52H2.515A2.528 2.528 0 0 1 0 8.828a2.528 2.528 0 0 1 2.515-2.523h6.313zm10.13 3.86a2.528 2.528 0 0 1 2.523-2.522 2.528 2.528 0 0 1 2.522 2.522 2.528 2.528 0 0 1-2.522 2.52h-2.523v-2.52zm-1.263 0a2.528 2.528 0 0 1-2.52 2.522 2.528 2.528 0 0 1-2.523-2.522V3.85a2.528 2.528 0 0 1 2.523-2.523 2.528 2.528 0 0 1 2.52 2.523v6.313zM15.172 18.96a2.528 2.528 0 0 1 2.52 2.522A2.528 2.528 0 0 1 15.172 24a2.528 2.528 0 0 1-2.522-2.518v-2.522h2.522zm0-1.263a2.528 2.528 0 0 1-2.522-2.52 2.528 2.528 0 0 1 2.522-2.523h6.313A2.528 2.528 0 0 1 24 15.177a2.528 2.528 0 0 1-2.515 2.52H15.172z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'discord', name: 'Discord', category: 'Communication', 
                desc: 'Secure community chat and bot automation.', 
                icon: `<svg viewBox="0 0 24 24" fill="#5865F2"><path d="M20.317 4.37a19.791 19.791 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 0 0-5.487 0 11.74 11.74 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057a.082.082 0 0 0 .031.057 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028 14.09 14.09 0 0 0 1.226-1.994.076.076 0 0 0-.041-.106 13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.03zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'homeassistant', name: 'Home Assistant', category: 'Smart Home', 
                desc: 'Control lights, AC, and devices via Rafiq.', 
                icon: `<svg viewBox="0 0 24 24" fill="#03A9F4"><path d="M12 3L2 12h3v8h14v-8h3L12 3zm0 14.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'airtable', name: 'Airtable', category: 'Productivity', 
                desc: 'Relational database and workflow automation.', 
                icon: `<svg viewBox="0 0 24 24" fill="#18BFFF"><path d="M12.5 12.5L20 8l-7.5-4.5L5 8l7.5 4.5zM5 11l7.5 4.5V20L5 15.5V11zm15 0l-7.5 4.5V20l7.5-4.5V11z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'linear', name: 'Linear', category: 'Development', 
                desc: 'Issue tracking and project management.', 
                icon: `<svg viewBox="0 0 24 24" fill="#5E6AD2"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm0 18a8 8 0 1 1 8-8 8 8 0 0 1-8 8z"/><path d="M12 6a6 6 0 0 0-6 6h12a6 6 0 0 0-6-6z"/></svg>`, 
                status: 'unknown' 
            },
            { 
                id: 'feishu', name: 'Feishu (Lark)', category: 'Productivity', 
                desc: 'Enterprise collaboration and document suite.', 
                icon: `<svg viewBox="0 0 24 24" fill="#3370FF"><path d="M12 2L2 19.5h20L12 2zm0 4.5L18.5 18H5.5L12 6.5z"/></svg>`, 
                status: 'unknown' 
            }
        ];
    }

    render() {
        // Now using existing HTML structure
        this.renderActiveTab();
        this.setupEventListeners();
    }

    setupEventListeners() {
        const modal = document.querySelector('.rafiq-control-center');
        if (!modal) return;
        modal.querySelectorAll('.cc-nav-item').forEach(item => {
            item.addEventListener('click', () => {
                this.activeTab = item.dataset.tab;
                modal.querySelectorAll('.cc-nav-item').forEach(i => i.classList.remove('active'));
                item.classList.add('active');
                
                modal.querySelectorAll('.cc-tab-pane').forEach(p => p.classList.add('hidden'));
                const activePane = modal.querySelector(`#${this.activeTab}`);
                if (activePane) activePane.classList.remove('hidden');
                
                this.renderActiveTab();
            });
        });
    }

    renderActiveTab() {
        if (this.activeTab === 's-connections') this.renderConnectors();
        if (this.activeTab === 's-whatsapp') this.renderWhatsApp();
        if (this.activeTab === 's-intelligence') this.renderIntelligence();
        if (this.activeTab === 's-memory') this.renderMemory();
        if (this.activeTab === 's-personality') this.renderPersonality();
        if (this.activeTab === 's-projects') this.renderProjects();
        if (this.activeTab === 's-gamification') this.renderGamification();
    }

    // What the server said about one card: 'connected', 'disconnected', or
    // 'unknown' when it did not answer for that card. A card is never connected
    // by default; only a real answer makes it green.
    connectorState(id, doc) {
        if (!doc || typeof doc !== 'object') return 'unknown';
        const fromBool = (v) => (v === true ? 'connected' : (v === false ? 'disconnected' : 'unknown'));
        const google = doc.google;
        if (id === 'gmail' || id === 'calendar' || id === 'drive' || id === 'docs') {
            if (!google || typeof google !== 'object') return 'unknown';
            if (id === 'gmail') return fromBool(google.connected);
            if (id === 'calendar') {
                if (typeof google.has_calendar === 'boolean') return fromBool(google.has_calendar);
                return fromBool(google.connected);
            }
            const scopes = Array.isArray(google.scopes) ? google.scopes : null;
            if (!scopes) return 'unknown';
            const has = (word) => scopes.some((sc) => String(sc).includes(word));
            if (id === 'drive') return has('drive') ? 'connected' : 'disconnected';
            return has('documents') || has('spreadsheets') ? 'connected' : 'disconnected';
        }
        const entry = doc[id];
        if (entry && typeof entry === 'object') return fromBool(entry.connected);
        return 'unknown';
    }

    // Every button does something: the Google cards open Google's own consent
    // page, the rest open their settings dialog, and MCP has nothing to connect.
    connectorAction(id) {
        if (id === 'gmail' || id === 'calendar' || id === 'drive' || id === 'docs') {
            window.location.href = '/api/integrations/google/login';
            return;
        }
        if (id === 'mcp') {
            showToast('MCP runs inside Rafiq. There is nothing to connect.', 'info');
            return;
        }
        this.openConnectionModal(id);
    }

    async renderConnectors() {
        const grid = document.getElementById('connections-grid');
        grid.innerHTML = '<div style="color:var(--cc-text-muted); padding:20px;">Checking status...</div>';

        let realStatus = null;
        try {
            realStatus = await window.api.getIntegrationStatus();
            if (!realStatus || typeof realStatus !== 'object') realStatus = null;
        } catch (e) {
            realStatus = null;
        }
        this.connectors.forEach(c => {
            c.status = this.connectorState(c.id, realStatus);
        });

        const unchecked = realStatus === null
            ? '<div style="grid-column: 1 / -1; color: var(--cc-text-muted); font-size: 0.85rem;">Status could not be checked just now.</div>'
            : '';

        grid.innerHTML = unchecked + this.connectors.map(c => `
            <div class="cc-card connector-card ${c.status === 'connected' ? 'connected' : ''}" data-id="${c.id}">
                <div class="cc-card-header">
                    <div class="cc-card-info">
                        <div class="cc-card-icon">${c.icon}</div>
                        <div>
                            <div class="cc-card-title">
                                ${c.name}
                                ${c.isMCP ? '<span class="cc-mcp-badge">MCP</span>' : ''}
                            </div>
                            <div class="cc-card-category">${c.category}</div>
                        </div>
                    </div>
                    <div class="cc-status-pill ${c.status === 'connected' ? 'connected' : 'limited'}"
                         style="${c.status === 'unknown' ? 'background:rgba(255,255,255,0.05); color:var(--cc-text-muted)' : ''}">
                        <span style="width:6px;height:6px;border-radius:50%;background:currentColor"></span>
                        ${c.status === 'connected' ? 'Connected' : (c.status === 'disconnected' ? 'Disconnected' : 'Not checked')}
                    </div>
                </div>
                <div class="cc-card-desc">${c.desc}</div>
                <div class="cc-card-actions">
                    <button class="cc-btn ${c.status === 'disconnected' ? 'cc-btn-primary' : 'cc-btn-secondary'} connector-action-btn" data-id="${c.id}">
                        ${c.status === 'disconnected' ? 'Connect Now' : 'Manage'}
                    </button>
                    <button class="cc-btn cc-btn-secondary" onclick="window.controlCenter.renderConnectors()">
                        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5" style="vertical-align: middle;">
                            <path d="M23 4v6h-6"></path>
                            <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path>
                        </svg>
                    </button>
                </div>
            </div>
        `).join('');

        // Attach listeners
        grid.querySelectorAll('.connector-action-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                this.connectorAction(btn.dataset.id);
            });
        });
    }

    openConnectionModal(platform) {
        const modal = document.getElementById('conn-modal');
        const header = document.getElementById('conn-modal-header');
        const body = document.getElementById('conn-modal-body');
        const saveBtn = document.getElementById('conn-save-btn');
        const cancelBtn = document.getElementById('conn-cancel-btn');

        header.textContent = `Connect ${platform.charAt(0).toUpperCase() + platform.slice(1)}`;
        body.innerHTML = '';

        const fields = [];
        if (platform === 'spotify') {
            fields.push({ label: 'Client ID', key: 'SPOTIFY_CLIENT_ID' });
            fields.push({ label: 'Client Secret', key: 'SPOTIFY_CLIENT_SECRET' });
        } else if (platform === 'github') {
            fields.push({ label: 'Personal Access Token', key: 'GITHUB_TOKEN' });
        } else if (platform === 'notion') {
            fields.push({ label: 'API Key', key: 'NOTION_API_KEY' });
            fields.push({ label: 'Database ID (Optional)', key: 'NOTION_DATABASE_ID' });
        } else if (platform === 'telegram') {
            fields.push({ label: 'Bot Token', key: 'TELEGRAM_BOT_TOKEN' });
        } else if (platform === 'slack') {
            fields.push({ label: 'Bot Token', key: 'SLACK_BOT_TOKEN' });
        } else if (platform === 'discord') {
            fields.push({ label: 'Bot Token', key: 'DISCORD_BOT_TOKEN' });
        } else if (platform === 'homeassistant') {
            fields.push({ label: 'Home Assistant URL', key: 'HASS_URL' });
            fields.push({ label: 'Long-Lived Access Token', key: 'HASS_TOKEN' });
        } else if (platform === 'airtable') {
            fields.push({ label: 'Personal Access Token', key: 'AIRTABLE_TOKEN' });
            fields.push({ label: 'Base ID', key: 'AIRTABLE_BASE_ID' });
        } else if (platform === 'linear') {
            fields.push({ label: 'API Key', key: 'LINEAR_API_KEY' });
        } else if (platform === 'feishu') {
            fields.push({ label: 'App ID', key: 'FEISHU_APP_ID' });
            fields.push({ label: 'App Secret', key: 'FEISHU_APP_SECRET' });
        }

        fields.forEach(f => {
            const group = document.createElement('div');
            group.className = 'cc-input-group';
            group.innerHTML = `
                <label class="cc-label">${f.label}</label>
                <input type="password" class="cc-form-input" data-key="${f.key}">
            `;
            body.appendChild(group);
        });

        modal.classList.remove('hidden');

        // SPECIAL HANDLING FOR WHATSAPP (QR CODE)
        const qrContainer = document.getElementById('conn-qr-container');
        if (platform === 'whatsapp') {
            saveBtn.textContent = 'Done / Linked';
            qrContainer.classList.remove('hidden');
            body.classList.add('hidden');
            
            const qrImg = document.getElementById('conn-qr-img');
            const refreshQr = () => {
                qrImg.src = `img/whatsapp_qr.png?t=${Date.now()}`;
            };
            refreshQr();
            const qrInterval = setInterval(refreshQr, 5000);
            
            const refreshLink = document.getElementById('refresh-qr-link');
            if (refreshLink) refreshLink.onclick = refreshQr;

            // Cleanup interval when modal closes
            const originalCancel = cancelBtn.onclick;
            cancelBtn.onclick = () => {
                clearInterval(qrInterval);
                modal.classList.add('hidden');
                qrContainer.classList.add('hidden');
                body.classList.remove('hidden');
            };
        } else {
            qrContainer.classList.add('hidden');
            body.classList.remove('hidden');
            saveBtn.textContent = 'Save & Connect';
        }

        const saveHandler = async () => {
            const config = {};
            body.querySelectorAll('input').forEach(input => {
                config[input.dataset.key] = input.value;
            });

            if (platform === 'whatsapp') {
                modal.classList.add('hidden');
                this.renderConnectors();
                return;
            }
            
            saveBtn.textContent = 'Saving...';
            let res = null;
            try {
                res = await window.api.saveIntegrationConfig(platform, config);
            } catch (e) {
                console.error('Integration config request failed:', e);
            }
            const outcome = integrationSaveOutcome(res);
            if (!outcome.ok) {
                showToast(outcome.message, 'error');
                saveBtn.textContent = 'Save & Connect';
                return; // keep the form open so it can be retried
            }
            modal.classList.add('hidden');
            showToast(outcome.message, 'success');
            this.renderConnectors();
            saveBtn.textContent = 'Save & Connect';
        };

        saveBtn.onclick = saveHandler;
        cancelBtn.onclick = () => modal.classList.add('hidden');
    }

    async renderWhatsApp() {
        const grid = document.getElementById('whatsapp-grid');
        if (window.waManager) {
            await window.waManager.render(grid);
        } else {
            grid.innerHTML = '<div style="color:var(--cc-text-muted);padding:20px;">WhatsApp Manager loading...</div>';
        }
    }

    // Three states, same colours as the Connections tab: green only when the
    // check said available, amber when it said no, grey when it could not tell.
    _runtimeCard(name, desc, icon, state, value) {
        const pill = state === 'available'
            ? '<div class="cc-status-pill connected"><span style="width:6px;height:6px;border-radius:50%;background:currentColor"></span>Available</div>'
            : state === 'unavailable'
                ? '<div class="cc-status-pill limited"><span style="width:6px;height:6px;border-radius:50%;background:currentColor"></span>Unavailable</div>'
                : '<div class="cc-status-pill limited" style="background:rgba(255,255,255,0.05); color:var(--cc-text-muted)"><span style="width:6px;height:6px;border-radius:50%;background:currentColor"></span>Unknown</div>';
        return `
            <div class="cc-card">
                <div class="cc-card-header">
                    <div class="cc-card-info">
                        <div class="cc-card-icon">${icon}</div>
                        <div class="cc-card-title">${name}</div>
                    </div>
                    ${pill}
                </div>
                <div class="cc-card-desc">${desc}</div>
                <div style="font-size:0.85rem; color:var(--cc-text-muted);">${value}</div>
            </div>
        `;
    }

    async renderIntelligence() {
        const grid = document.getElementById('intelligence-grid');
        grid.innerHTML = '<div style="color:var(--cc-text-muted); padding:20px;">Checking...</div>';

        let models = null;
        let runtime = null;
        try {
            const r = await fetch('/api/system/models/status');
            if (r.ok) models = await r.json();
        } catch (e) { models = null; }
        try {
            const r = await fetch('/api/system/runtime');
            if (r.ok) runtime = await r.json();
        } catch (e) { runtime = null; }

        const brainIcon = `<svg viewBox="0 0 24 24" fill="var(--cc-accent)"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm0 18a8 8 0 1 1 8-8 8 8 0 0 1-8 8z"/><path d="M12 6a6 6 0 1 0 6 6 6 6 0 0 0-6-6zm0 10a4 4 0 1 1 4-4 4 4 0 0 1-4 4z"/></svg>`;
        let brainState = 'unknown';
        let brainValue = 'Could not be checked just now.';
        if (models && typeof models === 'object') {
            const localOnly = String(models.mode || '').indexOf('local') === 0;
            const model = (localOnly ? models.local_model : models.api_model) || models.api_model || models.local_model || '';
            const provider = localOnly ? 'local' : (models.api_provider || '');
            if (model) {
                brainState = 'available';
                brainValue = provider ? provider + ' · ' + model : model;
            } else {
                brainValue = 'No model is set.';
            }
        }

        const dockerIcon = `<svg viewBox="0 0 24 24" fill="#38bdf8"><path d="M22 7.6L12 2 2 7.6v8.8L12 22l10-5.6V7.6zM12 4.1l7.8 4.4L12 12.9 4.2 8.5 12 4.1zm-7.8 12.3V9.7L12 14.1v7.1l-7.8-4.4z"/></svg>`;
        const screenIcon = `<svg viewBox="0 0 24 24" fill="#fbbf24"><path d="M20 18c1.1 0 1.99-.9 1.99-2L22 6c0-1.1-.9-2-2-2H4c-1.1 0-2 .9-2 2v10c0 1.1.9 2 2 2H0v2h24v-2h-4zM4 6h16v10H4V6z"/></svg>`;
        const browserIcon = `<svg viewBox="0 0 24 24" fill="#34d399"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/></svg>`;

        const docker = (runtime && runtime.docker) || null;
        const dockerState = docker && docker.state ? docker.state : 'unknown';
        const dockerValue = dockerState === 'available'
            ? 'Backend: ' + (docker.backend || 'docker')
            : (dockerState === 'unavailable' ? 'Not available on this machine.' : 'Could not be checked.');
        const screen = (runtime && runtime.screen) || null;
        const screenState = screen && screen.state ? screen.state : 'unknown';
        const screenValue = screenState === 'available' ? 'Screen capture can run.'
            : (screenState === 'unavailable' ? 'Not available on this machine.' : 'Could not be checked.');
        const browser = (runtime && runtime.browser) || null;
        const browserState = browser && browser.state ? browser.state : 'unknown';
        const browserValue = browserState === 'available' ? 'A browser is ready.'
            : (browserState === 'unavailable' ? 'Not available on this machine.' : 'Could not be checked.');

        grid.innerHTML = this._runtimeCard('Brain Engine', 'The model Rafiq is set to use right now.', brainIcon, brainState, brainValue)
            + this._runtimeCard('Docker Sandbox', 'Secure environment for code execution.', dockerIcon, dockerState, dockerValue)
            + this._runtimeCard('Computer Use', 'Screen vision and input control.', screenIcon, screenState, screenValue)
            + this._runtimeCard('Browser Control', 'Autonomous web navigation.', browserIcon, browserState, browserValue);
    }

    async renderPersonality() {
        const grid = document.getElementById('personality-grid');
        grid.innerHTML = '<div style="color:var(--cc-text-muted); padding:20px;">Fetching identity data...</div>';
        
        try {
            const resp = await fetch('/api/personalities');
            const data = await resp.json();
            
            grid.innerHTML = `
                <div class="cc-card" style="grid-column: 1 / -1;">
                    <div class="cc-card-title">Identify Your Assistant</div>
                    <div class="cc-card-desc">Rafiq adapts its tone and behavior based on your profile.</div>
                    
                    <div style="margin-top:20px; display:flex; flex-direction:column; gap:15px;">
                        <div class="cc-field">
                            <label style="display:block; font-size:0.8rem; color:var(--cc-text-muted); margin-bottom:5px;">Your Nickname</label>
                            <input type="text" id="user-nickname" class="cc-input" value="${(data.nickname || '').replace(/"/g, '&quot;')}" placeholder="Not set" style="width:100%; background:rgba(0,0,0,0.2); border:1px solid var(--cc-border); padding:10px; border-radius:8px; color:white;">
                        </div>
                        
                        <div class="cc-field">
                            <label style="display:block; font-size:0.8rem; color:var(--cc-text-muted); margin-bottom:5px;">Rafiq's Persona</label>
                            <select id="rafiq-persona" class="cc-input" style="width:100%; background:rgba(0,0,0,0.2); border:1px solid var(--cc-border); padding:10px; border-radius:8px; color:white;">
                                ${data.personalities.map(p => `<option value="${p}" ${p === data.current ? 'selected' : ''}>${p.charAt(0).toUpperCase() + p.slice(1)}</option>`).join('')}
                            </select>
                        </div>
                        
                        <button class="cc-btn cc-btn-primary" id="save-personality-btn" style="margin-top:10px;">Update Identity</button>
                    </div>
                </div>
            `;
            
            document.getElementById('save-personality-btn').addEventListener('click', async () => {
                const nickname = document.getElementById('user-nickname').value.trim();
                const personality = document.getElementById('rafiq-persona').value;

                // Only send a nickname he actually typed: an empty field must not
                // save a placeholder as his name.
                const body = nickname
                    ? `nickname=${encodeURIComponent(nickname)}&personality=${encodeURIComponent(personality)}`
                    : `personality=${encodeURIComponent(personality)}`;

                const saveResp = await fetch('/api/profile/update', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body
                });
                
                if (saveResp.ok) {
                    showToast('Rafiq identity updated successfully!', 'success');
                    this.renderPersonality();
                } else {
                    showToast('The identity was not saved. Try again.', 'error');
                }
            });
            
        } catch (e) {
            grid.innerHTML = `<div class="error-msg">The identity settings could not be loaded just now. Try again.</div>`;
        }
    }
    
    renderMemory() {
        const grid = document.getElementById('memory-grid');
        grid.innerHTML = `
            <div class="cc-card" style="grid-column: 1 / -1; background: linear-gradient(135deg, #151921 0%, #1a1f29 100%);">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:20px;">
                    <div>
                        <div class="cc-card-title" style="font-size:1.2rem">Memory Graph</div>
                        <div class="cc-card-desc" id="mg-sub">Loading your memory…</div>
                    </div>
                    <div class="cc-status-pill" id="mg-pill">…</div>
                </div>
                <div id="mg-stage" style="height:340px; background:rgba(0,0,0,.2); border-radius:12px; border:1px solid var(--cc-border); position:relative; overflow:hidden"></div>
                <div id="mg-legend" style="display:flex; flex-wrap:wrap; gap:14px; margin-top:14px; font-size:.82rem; color:var(--cc-text-muted,#9aa3b2)"></div>
                <div id="mg-detail" style="margin-top:12px; min-height:44px; padding:12px 14px; border-radius:12px; background:rgba(124,77,255,.07); border:1px solid rgba(124,77,255,.2); font-size:.9rem; line-height:1.5">Tap a dot to read it.</div>
                <div style="display:grid; grid-template-columns: repeat(3, 1fr); gap:15px; margin-top:20px;">
                    <button class="cc-btn cc-btn-secondary" id="mm-purge" style="justify-content:center">Purge Old Memories</button>
                    <button class="cc-btn cc-btn-secondary" id="mm-refresh" style="justify-content:center">Refresh Graph</button>
                    <button class="cc-btn cc-btn-primary" id="mm-compact" style="justify-content:center">Compact (merge similar)</button>
                </div>
            </div>
        `;
        document.getElementById('mm-refresh').addEventListener('click', () => this.loadMemoryGraph());
        document.getElementById('mm-purge').addEventListener('click', () => this.memMaintain('purge'));
        document.getElementById('mm-compact').addEventListener('click', () => this.memMaintain('compact'));
        this.loadMemoryGraph();
    }

    // Purge / Compact: always preview the numbers first, delete only after a confirm.
    async memMaintain(action) {
        const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
        const label = action === 'purge' ? 'Purge Old Memories' : 'Compact Memory';
        const what = action === 'purge' ? 'Removes memories that are old or not important.' : 'Merges memories that say the same thing. Keeps the best one of each.';
        const layerName = { semantic: 'Facts', episodic: 'Events', preferences: 'Preferences', working: 'Working' };
        const old = document.getElementById('mm-modal');
        if (old) old.remove();
        const box = document.createElement('div');
        box.id = 'mm-modal';
        box.setAttribute('role', 'dialog');
        box.setAttribute('aria-modal', 'true');
        box.style.cssText = 'position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px;background:rgba(8,6,16,.72);backdrop-filter:blur(6px)';
        document.body.appendChild(box);
        const close = () => box.remove();
        const card = (inner) => {
            box.innerHTML = `<div style="width:100%;max-width:460px;max-height:90vh;overflow:auto;background:#14111f;border:1px solid rgba(124,77,255,.35);border-radius:18px;padding:24px;box-shadow:0 24px 80px rgba(124,77,255,.25);color:#f1eefb">${inner}</div>`;
        };
        card(`<div style="font-size:1.15rem;font-weight:700">${label}</div><div style="margin-top:10px;color:#9aa3b2">Checking what would change…</div>`);
        box.addEventListener('click', (e) => { if (e.target === box) close(); });
        let p;
        try {
            const r = await fetch('/api/memory/maintenance/preview', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }) });
            p = await r.json();
            if (!r.ok) throw new Error(p.detail || p.error || 'failed');
        } catch (e) {
            card(`<div style="font-size:1.15rem;font-weight:700">${label}</div><div style="margin-top:10px;color:#9aa3b2">Memory is not available right now.<br>${esc(e.message)}</div><div style="margin-top:20px"><button class="cc-btn cc-btn-secondary" id="mm-x" style="width:100%;justify-content:center">Close</button></div>`);
            document.getElementById('mm-x').onclick = close;
            return;
        }
        const rows = Object.keys(p.per_layer || {}).filter((k) => p.per_layer[k] > 0)
            .map((k) => `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.06)"><span>${esc(layerName[k] || k)}</span><b style="color:#b79cff">${p.per_layer[k]}</b></div>`).join('');
        const stays = Object.keys(p.stays || {}).map((k) => `${esc(layerName[k] || k)} ${p.stays[k]}`).join(' · ');
        if (!p.total) {
            card(`<div style="font-size:1.15rem;font-weight:700">${label}</div><div style="margin-top:14px;font-size:1.05rem">Nothing to remove.</div><div style="margin-top:6px;color:#9aa3b2">Your memory is already tidy.</div><div style="margin-top:20px"><button class="cc-btn cc-btn-secondary" id="mm-x" style="width:100%;justify-content:center">Close</button></div>`);
            document.getElementById('mm-x').onclick = close;
            return;
        }
        const samples = (p.samples || []).map((s) => `<div style="padding:8px 10px;margin-top:6px;border-radius:10px;background:rgba(124,77,255,.08);font-size:.85rem"><div>${esc(s.text)}</div><div style="color:#9aa3b2;font-size:.75rem;margin-top:2px">${esc(layerName[s.layer] || s.layer)} · ${esc(s.reason)}</div></div>`).join('');
        card(`<div style="font-size:1.15rem;font-weight:700">${label}</div>
            <div style="margin-top:6px;color:#9aa3b2;font-size:.9rem">${what}</div>
            <div style="margin-top:16px;font-size:2rem;font-weight:800;color:#b79cff">${p.total}<span style="font-size:.95rem;font-weight:500;color:#f1eefb"> will be deleted</span></div>
            <div style="margin-top:8px">${rows}</div>
            <div style="margin-top:14px;font-size:.8rem;color:#9aa3b2">Examples</div>${samples}
            <div style="margin-top:14px;font-size:.85rem;color:#9aa3b2">Stays: ${stays}</div>
            <div style="margin-top:6px;font-size:.8rem;color:#ff8a8a">This cannot be undone.</div>
            <div style="display:flex;gap:12px;margin-top:20px"><button class="cc-btn cc-btn-secondary" id="mm-cancel" style="flex:1;justify-content:center">Cancel</button><button class="cc-btn cc-btn-primary" id="mm-go" style="flex:1;justify-content:center">Delete ${p.total}</button></div>`);
        document.getElementById('mm-cancel').onclick = close;
        document.getElementById('mm-go').onclick = async () => {
            const go = document.getElementById('mm-go');
            go.disabled = true;
            go.textContent = 'Deleting…';
            try {
                const r = await fetch('/api/memory/maintenance/run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, token: p.token }) });
                const d = await r.json();
                if (!r.ok) throw new Error(r.status === 409 ? 'Memory changed. Try again.' : (d.detail || d.error || 'failed'));
                card(`<div style="font-size:1.15rem;font-weight:700">Done</div><div style="margin-top:12px;font-size:1.05rem"><b style="color:#b79cff">${d.removed}</b> memories deleted.</div><div style="margin-top:20px"><button class="cc-btn cc-btn-primary" id="mm-x" style="width:100%;justify-content:center">Close</button></div>`);
                document.getElementById('mm-x').onclick = close;
                this.loadMemoryGraph();
            } catch (e) {
                card(`<div style="font-size:1.15rem;font-weight:700">Not deleted</div><div style="margin-top:10px;color:#9aa3b2">${esc(e.message)}</div><div style="margin-top:20px"><button class="cc-btn cc-btn-secondary" id="mm-x" style="width:100%;justify-content:center">Close</button></div>`);
                document.getElementById('mm-x').onclick = close;
            }
        };
    }

    async loadMemoryGraph() {
        const $ = (id) => document.getElementById(id);
        const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
        const stage = $('mg-stage');
        if (!stage) return;
        let data;
        try {
            const r = await fetch('/api/memory/graph?limit=24');
            data = await r.json();
        } catch (e) {
            data = { live: false, error: 'server not reachable' };
        }
        if (!$('mg-stage')) return; // tab changed while loading
        if (!data.live) {
            $('mg-pill').textContent = 'Offline';
            $('mg-sub').textContent = 'The memory store is not running, so there is nothing to draw.';
            stage.innerHTML = `<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;padding:24px;color:var(--cc-text-muted,#9aa3b2)">Memory is not available right now.<br>${esc(data.error || '')}</div>`;
            return;
        }
        if (!data.total) {
            $('mg-pill').textContent = 'Live';
            $('mg-sub').textContent = 'Memory is running and empty. Chat with Rafiq and it fills up.';
            stage.innerHTML = '<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--cc-text-muted,#9aa3b2)">No memories yet.</div>';
            return;
        }
        $('mg-pill').textContent = 'Live';
        $('mg-sub').textContent = `${data.total} memories in ${Object.keys(data.counts).length} layers` + (data.truncated ? `, showing ${data.shown}` : '');
        // radial layout: you in the middle, layers on a ring, memories around their layer
        const W = 800, H = 340, cx = W / 2, cy = H / 2;
        const hubs = data.nodes.filter((n) => n.kind === 'hub');
        const pos = { you: { x: cx, y: cy } };
        const R1 = 74, R2 = 54;
        const hue = { semantic: 262, episodic: 276, preferences: 252, working: 268 };
        hubs.forEach((h, i) => {
            const a = (-Math.PI / 2) + (i * 2 * Math.PI) / hubs.length;
            pos[h.id] = { x: cx + Math.cos(a) * R1 * 3.3, y: cy + Math.sin(a) * R1, a };
        });
        hubs.forEach((h) => {
            const kids = data.nodes.filter((n) => n.kind === 'item' && n.layer === h.layer);
            kids.forEach((k, j) => {
                const a = pos[h.id].a + ((j + 1) / (kids.length + 1) - 0.5) * 2.4;
                const rr = R2 + (j % 3) * 12;
                pos[k.id] = { x: pos[h.id].x + Math.cos(a) * rr, y: pos[h.id].y + Math.sin(a) * rr };
            });
        });
        const clampP = (p) => ({ x: Math.max(14, Math.min(W - 14, p.x)), y: Math.max(14, Math.min(H - 14, p.y)) });
        Object.keys(pos).forEach((k) => { pos[k] = clampP(pos[k]); });
        const col = (layer) => `hsl(${hue[layer] || 262} 90% 68%)`;
        const lines = data.edges.filter((e) => pos[e.from] && pos[e.to]).map((e) => {
            const a = pos[e.from], b = pos[e.to];
            const dash = e.kind === 'related' ? ' stroke-dasharray="3 4" stroke-opacity=".55"' : ' stroke-opacity=".28"';
            return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${e.kind === 'related' ? '#c4b5fd' : '#7c4dff'}" stroke-width="1"${dash}/>`;
        }).join('');
        const dots = data.nodes.filter((n) => pos[n.id]).map((n) => {
            const p = pos[n.id];
            if (n.kind === 'root') return `<circle cx="${p.x}" cy="${p.y}" r="16" fill="#7c4dff"/><text x="${p.x}" y="${p.y + 4}" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">You</text>`;
            if (n.kind === 'hub') return `<g data-id="${esc(n.id)}" style="cursor:pointer"><circle cx="${p.x}" cy="${p.y}" r="13" fill="${col(n.layer)}" fill-opacity=".25" stroke="${col(n.layer)}" stroke-width="1.5"/><text x="${p.x}" y="${p.y + 28}" text-anchor="middle" font-size="13" font-weight="600" fill="#e6e1ff">${esc(n.label)} · ${n.count}</text></g>`;
            const r = 4 + Math.min(4, Math.max(0, (n.importance || 0) - 1));
            return `<circle data-id="${esc(n.id)}" cx="${p.x}" cy="${p.y}" r="${r}" fill="${col(n.layer)}" style="cursor:pointer"><title>${esc(n.label)}</title></circle>`;
        }).join('');
        stage.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:${H}px;display:block" width="100%" height="${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Memory graph">${lines}${dots}</svg>`;
        $('mg-legend').innerHTML = hubs.map((h) => `<span><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${col(h.layer)};margin-right:6px"></span>${esc(h.label)} ${h.count}</span>`).join('') + '<span>Dashed line: related memories</span>';
        const byId = {}; data.nodes.forEach((n) => { byId[n.id] = n; });
        stage.querySelectorAll('[data-id]').forEach((el) => {
            el.addEventListener('click', () => {
                const n = byId[el.getAttribute('data-id')];
                if (!n) return;
                $('mg-detail').innerHTML = n.kind === 'item'
                    ? `<b>${esc(n.layer)}</b><br>${esc(n.text)}`
                    : `<b>${esc(n.label)}</b><br>${n.count} memories in this layer.`;
            });
        });
    }

    renderProjects() {
        const container = document.getElementById('kanban-container');
        container.innerHTML = `
            <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-top:10px;">
                <!-- Column 1 -->
                <div style="background: rgba(255,255,255,0.02); padding: 20px; border-radius: 12px; border: 1px solid var(--cc-border);">
                    <div style="display:flex; align-items:center; gap:8px; margin-bottom:20px; font-weight:700; color:var(--cc-text-muted)">
                        <span style="width:8px; height:8px; background:#6b7280; border-radius:50%"></span> TODO
                    </div>
                    <div class="cc-card" style="padding:15px; margin-bottom:12px; border-left: 3px solid #6b7280;">
                        <div style="font-weight:600; margin-bottom:5px;">Setup Docker Cluster</div>
                        <div style="font-size:0.75rem; color:var(--cc-text-muted)">Priority: High</div>
                    </div>
                    <div class="cc-card" style="padding:15px; margin-bottom:12px; border-left: 3px solid #6b7280;">
                        <div style="font-weight:600; margin-bottom:5px;">Optimize SQLite Indexes</div>
                        <div style="font-size:0.75rem; color:var(--cc-text-muted)">Priority: Medium</div>
                    </div>
                </div>
                <!-- Column 2 -->
                <div style="background: rgba(124, 77, 255, 0.03); padding: 20px; border-radius: 12px; border: 1px solid rgba(124, 77, 255, 0.1);">
                    <div style="display:flex; align-items:center; gap:8px; margin-bottom:20px; font-weight:700; color:var(--cc-accent)">
                        <span style="width:8px; height:8px; background:var(--cc-accent); border-radius:50%"></span> IN PROGRESS
                    </div>
                    <div class="cc-card" style="padding:15px; margin-bottom:12px; border-left: 3px solid var(--cc-accent); background:rgba(124, 77, 255, 0.05)">
                        <div style="font-weight:600; margin-bottom:5px;">Improving UI Aesthetics</div>
                        <div style="font-size:0.75rem; color:var(--cc-text-muted)">Task: UI Redesign</div>
                    </div>
                </div>
                <!-- Column 3 -->
                <div style="background: rgba(0, 200, 83, 0.03); padding: 20px; border-radius: 12px; border: 1px solid rgba(0, 200, 83, 0.1);">
                    <div style="display:flex; align-items:center; gap:8px; margin-bottom:20px; font-weight:700; color:var(--cc-success)">
                        <span style="width:8px; height:8px; background:var(--cc-success); border-radius:50%"></span> COMPLETED
                    </div>
                    <div class="cc-card" style="padding:15px; margin-bottom:12px; border-left: 3px solid var(--cc-success);">
                        <div style="font-weight:600; margin-bottom:5px;">Connect WhatsApp API</div>
                        <div style="font-size:0.75rem; color:var(--cc-text-muted)">Status: Verified</div>
                    </div>
                    <div class="cc-card" style="padding:15px; margin-bottom:12px; border-left: 3px solid var(--cc-success);">
                        <div style="font-weight:600; margin-bottom:5px;">Integrate Spotify SDK</div>
                        <div style="font-size:0.75rem; color:var(--cc-text-muted)">Status: Verified</div>
                    </div>
                </div>
            </div>
        `;
    }

    async renderGamification() {
        const grid = document.getElementById('gamification-grid');
        grid.innerHTML = '<div style="color:var(--cc-text-muted); padding:20px;">Checking...</div>';

        let data = null;
        try {
            const r = await fetch('/api/gamification/status');
            if (r.ok) data = await r.json();
        } catch (e) { data = null; }

        if (!data || typeof data !== 'object') {
            grid.innerHTML = `
                <div class="cc-card">
                    <div class="cc-card-header">
                        <div class="cc-card-title">Progress</div>
                        <div class="cc-status-pill limited" style="background:rgba(255,255,255,0.05); color:var(--cc-text-muted)">
                            <span style="width:6px;height:6px;border-radius:50%;background:currentColor"></span>Unknown
                        </div>
                    </div>
                    <div class="cc-card-desc">Could not be checked just now.</div>
                </div>`;
            return;
        }

        const level = Number(data.level) || 1;
        const into = Number(data.xp_into_level) || 0;
        const perLevel = Number(data.xp_per_level) || 0;
        // The bar is arithmetic on the engine's own numbers, never a stored
        // percentage, so it cannot disagree with the level beside it.
        const pct = perLevel > 0 ? Math.max(0, Math.min(100, Math.round((into / perLevel) * 100))) : 0;
        const messages = Number(data.messages) || 0;
        const achievements = (data.achievements && Number(data.achievements.count)) || 0;
        const warning = typeof data.storage_warning === 'string' ? data.storage_warning : '';

        grid.innerHTML = `
            <div class="cc-card" style="background: linear-gradient(135deg, #151921 0%, #1f2530 100%);">
                <div style="display:flex; align-items:center; gap:20px; margin-bottom:20px;">
                    <div style="width:80px; height:80px; background:rgba(251, 191, 36, 0.1); border-radius:50%; display:flex; align-items:center; justify-content:center; border: 2px solid #fbbf24;">
                        <svg viewBox="0 0 24 24" width="40" height="40" fill="#fbbf24"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>
                    </div>
                    <div>
                        <div class="cc-card-title" style="font-size:1.5rem">Level ${level}</div>
                        <div class="cc-card-desc">Earned from the messages Rafiq has answered.</div>
                    </div>
                </div>
                <div style="margin-bottom:20px;">
                    <div style="display:flex; justify-content:space-between; font-size:0.8rem; margin-bottom:8px; color:var(--cc-text-muted)">
                        <span>Progress to Level ${level + 1}</span>
                        <span>${into} / ${perLevel} XP</span>
                    </div>
                    <div style="width:100%; height:10px; background:#1e2530; border-radius:5px; overflow:hidden;">
                        <div style="width:${pct}%; height:100%; background:linear-gradient(90deg, var(--cc-accent), #fbbf24); border-radius:5px;"></div>
                    </div>
                </div>
                <div style="display:grid; grid-template-columns: repeat(2, 1fr); gap:10px;">
                    <div style="background:rgba(255,255,255,0.03); padding:10px; border-radius:8px; text-align:center;">
                        <div style="font-size:0.7rem; color:var(--cc-text-muted)">Messages answered</div>
                        <div style="font-weight:700; color:white;">${messages}</div>
                    </div>
                    <div style="background:rgba(255,255,255,0.03); padding:10px; border-radius:8px; text-align:center;">
                        <div style="font-size:0.7rem; color:var(--cc-text-muted)">Achievements</div>
                        <div style="font-weight:700; color:white;">${achievements}</div>
                    </div>
                </div>
                ${warning ? `<div style="margin-top:14px; font-size:0.8rem; color:var(--cc-warning);">${warning}</div>` : ''}
            </div>
        `;
    }
}

// Global instance
window.controlCenter = new ControlCenter();
document.addEventListener('DOMContentLoaded', () => window.controlCenter.render());
