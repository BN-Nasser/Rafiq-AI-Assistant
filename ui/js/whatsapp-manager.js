/**
 * WhatsApp section: contacts directory, groups with permissions, sync, send to group.
 * Every control calls a real /api/whatsapp route. Sending always needs a reviewed approval.
 */

const WA_ICONS = {
    group: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
    contact: `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`,
    add: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>`,
    trash: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>`,
    settings: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`,
    send: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>`,
    search: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>`,
    wa: `<svg viewBox="0 0 24 24" width="28" height="28" fill="#25D366"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L0 24l6.335-1.662c1.72.94 3.659 1.437 5.634 1.437h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/></svg>`,
    reply: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 17 4 12 9 7"/><path d="M20 18v-2a4 4 0 0 0-4-4H4"/></svg>`,
    edit: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>`,
    bot: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/><circle cx="8" cy="16" r="1" fill="currentColor"/><circle cx="16" cy="16" r="1" fill="currentColor"/></svg>`,
    close: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`,
    check: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>`,
    sync: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>`,
};

// ── helpers ──────────────────────────────────────
const wxEsc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const wxInitials = (name) => {
    const parts = String(name || '?').replace(/^\+/, '').trim().split(/\s+/).filter(Boolean);
    const a = (parts[0] || '?')[0] || '?';
    const b = parts.length > 1 ? parts[parts.length - 1][0] : '';
    return (a + b).toUpperCase();
};
const wxHue = (seed) => {
    let h = 0;
    for (const ch of String(seed)) h = (h * 31 + ch.codePointAt(0)) % 360;
    return 252 + (h % 24);   // purple family only
};
const wxAvatar = (name, seed, cls = '') =>
    `<div class="wx-avatar ${cls}" style="--h:${wxHue(seed || name)}" aria-hidden="true">${wxEsc(wxInitials(name))}</div>`;
const wxDigits = (v) => String(v || '').split('@')[0].replace(/\D/g, '');
const wxNum = (n) => { const d = wxDigits(n); return d ? '+' + d : ''; };
const wxMark = (text, q) => {
    const t = String(text ?? '');
    const k = (q || '').trim().toLowerCase();
    if (!k) return wxEsc(t);
    const at = t.toLowerCase().indexOf(k);
    if (at < 0) return wxEsc(t);
    return wxEsc(t.slice(0, at)) + '<mark>' + wxEsc(t.slice(at, at + k.length)) + '</mark>' + wxEsc(t.slice(at + k.length));
};
const WX_ERRORS = {
    bridge_unreachable: 'WhatsApp is not connected. Start the WhatsApp bridge, or import a .vcf contacts file instead.',
    empty_vcf: 'Choose a .vcf file first.',
    send_not_allowed: 'Sending to this group is turned off.',
    token_expired: 'The approval expired. Review the message again.',
    approval_mismatch: 'The message or the members changed after the review. Review it again.',
    bad_token: 'The approval is not valid. Review the message again.',
    empty_message: 'Write a message first.',
    empty_group: 'This group has no members.',
    bridge_http: 'WhatsApp did not answer properly. Try again in a moment.',
    bridge_bad_json: 'WhatsApp sent an answer Rafiq could not read. Try again.',
    bridge_bad_contacts: 'WhatsApp sent a contact list Rafiq could not read. Try again.',
};

class WhatsAppManager {
    constructor() {
        this.groups = [];
        this.contacts = [];
        this.total = 0;
        this.query = '';
        this.tab = 'contacts';
        this.root = null;
        this.waGroups = null;
        this._timer = null;
        this._seq = 0;
    }

    // ── api ─────────────────────────────────────
    async _api(path, opts = {}) {
        try {
            const init = { method: opts.method || 'GET' };
            if (opts.body !== undefined) {
                init.headers = { 'Content-Type': 'application/json' };
                init.body = JSON.stringify(opts.body);
            }
            const resp = await fetch('/api/whatsapp' + path, init);
            let data = null;
            try { data = await resp.json(); } catch (_) { data = null; }
            const detail = data && typeof data.detail === 'string' ? data.detail : '';
            // The server answers with a code, a plain sentence, or a code with the
            // exception name appended ("bridge_unreachable: ConnectionError"). Show the
            // sentence for the code, pass a sentence through, and never show the raw
            // code or an exception name.
            const code = detail.split(':')[0].trim();
            const plain = WX_ERRORS[detail] || WX_ERRORS[code]
                || (/^bridge_http_\d+$/.test(code) ? WX_ERRORS.bridge_http : '');
            return { ok: resp.ok, status: resp.status, data, error: resp.ok ? '' : (plain || (code === detail ? detail : '') || 'Something went wrong. Try again.') };
        } catch (e) {
            return { ok: false, status: 0, data: null, error: 'Could not reach the server.' };
        }
    }

    // A read that failed is not an empty account: each loader remembers it so
    // the tab can say "could not be checked" instead of showing zero.
    async loadGroups() {
        const r = await this._api('/whitelist');
        this.groupsFailed = !r.ok;
        this.groups = (r.ok && r.data && r.data.groups) || [];
    }

    async loadContacts() {
        const seq = ++this._seq;
        const r = await this._api('/directory?q=' + encodeURIComponent(this.query));
        if (seq !== this._seq) return;
        this.contactsFailed = !r.ok;
        this.contacts = (r.ok && r.data && r.data.contacts) || [];
        this.total = (r.ok && r.data && r.data.total) || 0;
    }

    async loadSettings() {
        const r = await this._api('/settings');
        this.settingsFailed = !r.ok;
        this.paused = !!(r.ok && r.data && r.data.paused);
    }

    async _togglePause(input) {
        const want = input.checked;
        const r = await this._api('/settings', { method: 'PUT', body: { paused: want } });
        if (!r.ok) { input.checked = !want; this._toast(r.error, true); return; }
        this.paused = !!r.data.paused;
        this._renderShell();
        this._toast(this.paused ? 'Replies paused. Rafiq will not answer anyone.' : 'Replies are on again.');
    }

    async _saveGroup(idx, patch) {
        return this._api('/whitelist/' + idx, { method: 'PUT', body: patch });
    }

    _toast(text, bad = false) {
        const root = this.root;
        if (!root) return;
        let t = root.querySelector('.wx-toast');
        if (!t) { t = document.createElement('div'); t.className = 'wx-toast'; t.setAttribute('role', 'status'); root.appendChild(t); }
        t.textContent = text;
        t.classList.toggle('wx-toast-bad', bad);
        t.classList.add('show');
        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => t.classList.remove('show'), 3200);
    }

    // ── shell ───────────────────────────────────
    async render(container) {
        this.root = container;
        container.innerHTML = '<div class="wx-loading">Loading WhatsApp…</div>';
        await Promise.all([this.loadGroups(), this.loadContacts(), this.loadSettings()]);
        this._renderShell();
    }

    async _renderMain(container) {   // kept for older callers
        this.root = container || this.root;
        await this.loadGroups();
        this._renderShell();
    }

    _renderShell() {
        const root = this.root;
        root.innerHTML = `
        <div class="wx">
            <header class="wx-hero">
                <div class="wx-hero-icon">${WA_ICONS.wa}</div>
                <div class="wx-hero-text">
                    <h2>WhatsApp</h2>
                    <p>Your contacts, your groups, and who Rafiq may talk to.</p>
                </div>
                <div class="wx-stats">
                    <div><b id="wx-stat-c">${this.contactsFailed ? '–' : this.total}</b><span>contacts</span></div>
                    <div><b id="wx-stat-g">${this.groupsFailed ? '–' : this.groups.length}</b><span>groups</span></div>
                </div>
                <label class="wx-pause" title="Stops every automatic reply. Group permissions still decide who may be answered when replies are on.">
                    <span class="wa-switch"><input type="checkbox" id="wx-pause" ${this.paused ? 'checked' : ''} ${this.settingsFailed ? 'disabled' : ''}><span class="wa-slider"></span></span>
                    <span class="wx-pause-t"><b>Pause replies</b><small>${this.settingsFailed ? 'Status unknown: could not be checked just now' : (this.paused ? 'Paused: no automatic replies' : 'Off: replies follow group permissions')}</small></span>
                </label>
            </header>
            ${this.paused && !this.settingsFailed ? '<div class="wx-paused-banner" role="status">Replies are paused. Rafiq is not answering anyone on WhatsApp until you switch this off.</div>' : ''}
            ${(this.contactsFailed || this.groupsFailed || this.settingsFailed) ? '<div class="wx-hint-line" role="status">Some WhatsApp status could not be checked just now.</div>' : ''}
            <nav class="wx-tabs" role="tablist">
                <button class="wx-tab ${this.tab === 'contacts' ? 'active' : ''}" role="tab" data-tab="contacts">${WA_ICONS.contact} Contacts</button>
                <button class="wx-tab ${this.tab === 'groups' ? 'active' : ''}" role="tab" data-tab="groups">${WA_ICONS.group} Groups</button>
            </nav>
            <section id="wx-body" class="wx-body"></section>
            <div id="wa-modal-overlay" class="wa-modal-overlay hidden"></div>
        </div>`;
        const pz = root.querySelector('#wx-pause'); if (pz) pz.onchange = () => this._togglePause(pz);
        root.querySelectorAll('.wx-tab').forEach((b) => {
            b.onclick = () => { this.tab = b.dataset.tab; this._renderShell(); };
        });
        if (this.tab === 'contacts') this._renderContacts(); else this._renderGroups();
    }

    _stats() {
        const c = this.root.querySelector('#wx-stat-c'); if (c) c.textContent = this.contactsFailed ? '–' : this.total;
        const g = this.root.querySelector('#wx-stat-g'); if (g) g.textContent = this.groupsFailed ? '–' : this.groups.length;
    }

    _overlay() { return this.root.querySelector('#wa-modal-overlay'); }
    _closeOverlay() { this._overlay().classList.add('hidden'); this._overlay().innerHTML = ''; }
    _openOverlay(html) {
        const o = this._overlay();
        o.innerHTML = html;
        o.classList.remove('hidden');
        o.querySelectorAll('.wa-modal-close').forEach((b) => { b.onclick = () => this._closeOverlay(); });
        o.onclick = (e) => { if (e.target === o) this._closeOverlay(); };
        return o;
    }

    // ── contacts tab ────────────────────────────
    _renderContacts() {
        const body = this.root.querySelector('#wx-body');
        body.innerHTML = `
            <div class="wx-toolbar">
                <label class="wx-search">
                    ${WA_ICONS.search}
                    <input id="wx-q" type="search" autocomplete="off" spellcheck="false" placeholder="Search by name or number" value="${wxEsc(this.query)}" aria-label="Search contacts">
                    <span class="wx-count" id="wx-count"></span>
                </label>
                <button class="wx-btn wx-btn-primary" id="wx-sync">${WA_ICONS.sync} Sync contacts</button>
            </div>
            <div id="wx-grid" class="wx-grid"></div>`;
        const q = body.querySelector('#wx-q');
        q.oninput = () => {
            this.query = q.value;
            clearTimeout(this._timer);
            this._timer = setTimeout(async () => { await this.loadContacts(); this._paintGrid(); }, 140);
        };
        body.querySelector('#wx-sync').onclick = () => this._showSync();
        this._paintGrid();
    }

    _paintGrid() {
        const grid = this.root.querySelector('#wx-grid');
        if (!grid) return;
        this._stats();
        const count = this.root.querySelector('#wx-count');
        if (count) count.textContent = this.contactsFailed ? '' : (this.query ? `${this.contacts.length} of ${this.total}` : (this.total ? `${this.total}` : ''));
        if (!this.contacts.length) {
            grid.innerHTML = this.contactsFailed
                ? `<div class="wx-empty"><div class="wx-empty-icon">${WA_ICONS.contact}</div><h3>Contacts could not be loaded just now</h3><p>The directory did not answer. Reopen this window to try again.</p></div>`
                : (this.total === 0
                    ? `<div class="wx-empty"><div class="wx-empty-icon">${WA_ICONS.contact}</div><h3>No contacts saved yet</h3><p>Sync to bring in your WhatsApp contacts, or import a .vcf file.</p><button class="wx-btn wx-btn-primary" id="wx-empty-sync">${WA_ICONS.sync} Sync contacts</button></div>`
                    : `<div class="wx-empty"><div class="wx-empty-icon">${WA_ICONS.search}</div><h3>No match</h3><p>Nothing matches "${wxEsc(this.query)}".</p></div>`);
            const b = grid.querySelector('#wx-empty-sync'); if (b) b.onclick = () => this._showSync();
            return;
        }
        grid.innerHTML = this.contacts.map((c, i) => `
            <article class="wx-card" style="--i:${Math.min(i, 12)}">
                ${wxAvatar(c.name, c.number)}
                <div class="wx-card-main">
                    <div class="wx-name">${wxMark(c.name, this.query)}</div>
                    <div class="wx-num">${wxMark(wxNum(c.number), wxDigits(this.query))}</div>
                    <div class="wx-chips">${(c.groups || []).length
                        ? c.groups.map((g) => `<span class="wx-chip">${wxEsc(g)}</span>`).join('')
                        : '<span class="wx-chip wx-chip-empty">No group</span>'}</div>
                </div>
                <button class="wx-icon wx-addgroup" data-i="${i}" title="Add to a group" aria-label="Add ${wxEsc(c.name)} to a group">${WA_ICONS.add}</button>
            </article>`).join('');
        grid.querySelectorAll('.wx-addgroup').forEach((b) => { b.onclick = () => this._showAddToGroup(this.contacts[+b.dataset.i]); });
    }

    _showAddToGroup(c) {
        if (!this.groups.length) {
            this._openOverlay(`<div class="wa-modal"><div class="wa-modal-header"><div class="wa-modal-title">Add to a group</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div>
                <div class="wa-modal-body"><p class="wx-muted">You have no groups yet. Create one first.</p></div>
                <div class="wa-modal-footer"><button class="wx-btn wx-btn-primary" id="wx-go-groups">Go to Groups</button></div></div>`);
            this._overlay().querySelector('#wx-go-groups').onclick = () => { this.tab = 'groups'; this._renderShell(); };
            return;
        }
        const id = wxDigits(c.number) + '@c.us';
        const rows = () => this.groups.map((g, gi) => {
            const has = (g.members || []).some((m) => wxDigits(m.id) === wxDigits(c.number));
            return `<button class="wx-pick ${has ? 'is-in' : ''}" data-gi="${gi}" ${has ? 'disabled' : ''}>
                <span class="wx-pick-badge">${WA_ICONS.group}</span><span class="wx-pick-name">${wxEsc(g.name)}</span>
                <span class="wx-pick-state">${has ? WA_ICONS.check + ' In group' : 'Add'}</span></button>`;
        }).join('');
        const o = this._openOverlay(`<div class="wa-modal"><div class="wa-modal-header"><div class="wa-modal-title">Add ${wxEsc(c.name)} to a group</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div>
            <div class="wa-modal-body"><div class="wx-picklist" id="wx-picklist">${rows()}</div></div></div>`);
        const wire = () => o.querySelectorAll('.wx-pick:not(.is-in)').forEach((b) => {
            b.onclick = async () => {
                const gi = +b.dataset.gi; const g = this.groups[gi];
                const members = [...(g.members || []), { id, name: c.name, type: 'contact' }];
                const r = await this._saveGroup(gi, { members });
                if (!r.ok) { this._toast(r.error, true); return; }
                g.members = members;
                o.querySelector('#wx-picklist').innerHTML = rows(); wire();
                this._toast(`Added to ${g.name}`);
                await this.loadContacts(); this._paintGrid();
            };
        });
        wire();
    }

    // ── sync ────────────────────────────────────
    _showSync() {
        const st = { source: 'bridge', vcf: '', cc: '', found: null, busy: false };
        const o = this._openOverlay(`<div class="wa-modal wa-modal-lg wx-sync"><div class="wa-modal-header"><div class="wa-modal-title">${WA_ICONS.sync} Sync contacts</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div><div class="wa-modal-body" id="wx-sync-body"></div><div class="wa-modal-footer" id="wx-sync-foot"></div></div>`);
        const body = o.querySelector('#wx-sync-body');
        const foot = o.querySelector('#wx-sync-foot');
        const paint = (msg = '', bad = false) => {
            const f = st.found;
            body.innerHTML = `
                <div class="wx-seg" role="tablist">
                    <button class="${st.source === 'bridge' ? 'active' : ''}" data-s="bridge">WhatsApp contacts</button>
                    <button class="${st.source === 'vcf' ? 'active' : ''}" data-s="vcf">Contacts file (.vcf)</button>
                </div>
                ${st.source === 'vcf' ? `<div class="wx-vcf"><input type="file" id="wx-vcf-file" accept=".vcf,text/vcard,text/x-vcard">
                    <label class="wa-label">Country code for numbers that start with 0 <span class="wx-muted">(optional, e.g. 20)</span></label>
                    <input class="wa-input" id="wx-cc" inputmode="numeric" maxlength="4" placeholder="20" value="${wxEsc(st.cc)}"></div>` : `<p class="wx-muted">Checks your connected WhatsApp for contacts that are not saved here yet.</p>`}
                ${msg ? `<div class="wx-note ${bad ? 'bad' : ''}">${wxEsc(msg)}</div>` : ''}
                ${f ? `<div class="wx-found"><div class="wx-found-top"><b>${f.new_count} new</b><span>${f.already_saved} already saved</span>
                    ${f.new_count ? '<label class="wx-all"><input type="checkbox" id="wx-all" checked> All</label>' : ''}</div>
                    <div class="wx-found-list">${f.new.map((c) => `<label class="wx-found-row">
                        <input type="checkbox" class="wx-pickc" value="${wxEsc(c.number)}" checked>${wxAvatar(c.name, c.number, 'sm')}
                        <span class="wx-found-name">${wxEsc(c.name)}</span><span class="wx-found-num">${wxEsc(wxNum(c.number))}</span></label>`).join('') || '<div class="wx-muted" style="padding:14px">Everything is already saved.</div>'}</div></div>` : ''}`;
            body.querySelectorAll('.wx-seg button').forEach((b) => { b.onclick = () => { st.source = b.dataset.s; st.found = null; paint(); }; });
            const file = body.querySelector('#wx-vcf-file');
            if (file) file.onchange = () => { const fl = file.files[0]; if (!fl) return; const rd = new FileReader(); rd.onload = () => { st.vcf = String(rd.result || ''); }; rd.readAsText(fl); };
            const cc = body.querySelector('#wx-cc'); if (cc) cc.oninput = () => { st.cc = cc.value.replace(/\D/g, ''); };
            const all = body.querySelector('#wx-all');
            if (all) all.onchange = () => body.querySelectorAll('.wx-pickc').forEach((x) => { x.checked = all.checked; });
            body.querySelectorAll('.wx-pickc').forEach((x) => { x.onchange = () => { foot.querySelector('#wx-import').textContent = `Import ${body.querySelectorAll('.wx-pickc:checked').length}`; }; });
            foot.innerHTML = `<button class="wx-btn wx-btn-ghost wa-modal-close">Close</button>
                <button class="wx-btn ${f && f.new_count ? 'wx-btn-ghost' : 'wx-btn-primary'}" id="wx-check">${f ? 'Check again' : 'Check for new contacts'}</button>
                ${f && f.new_count ? `<button class="wx-btn wx-btn-primary" id="wx-import">Import ${f.new_count}</button>` : ''}`;
            foot.querySelectorAll('.wa-modal-close').forEach((b) => { b.onclick = () => this._closeOverlay(); });
            foot.querySelector('#wx-check').onclick = check;
            const imp = foot.querySelector('#wx-import'); if (imp) imp.onclick = apply;
        };
        const payload = () => ({ source: st.source, vcf: st.source === 'vcf' ? st.vcf : null, default_country_code: st.cc });
        const check = async () => {
            if (st.busy) return; st.busy = true;
            const r = await this._api('/directory/sync-preview', { method: 'POST', body: payload() });
            st.busy = false;
            if (!r.ok) { st.found = null; paint(r.error, true); return; }
            st.found = r.data; paint();
        };
        const apply = async () => {
            if (st.busy) return;
            const numbers = [...body.querySelectorAll('.wx-pickc:checked')].map((x) => x.value);
            if (!numbers.length) { paint('Pick at least one contact.', true); return; }
            st.busy = true;
            const r = await this._api('/directory/sync-apply', { method: 'POST', body: { ...payload(), numbers } });
            st.busy = false;
            if (!r.ok) { paint(r.error, true); return; }
            this._toast(`Imported ${r.data.added_count} contact${r.data.added_count === 1 ? '' : 's'}`);
            this._closeOverlay();
            await this.loadContacts(); this._renderShell();
        };
        paint();
    }

    // ── groups tab ──────────────────────────────
    _renderGroups() {
        const body = this.root.querySelector('#wx-body');
        body.innerHTML = `
            <div class="wx-toolbar"><div class="wx-hint-line">Two switches decide what Rafiq may do with each group. Both are off until you turn them on.</div>
            <button class="wx-btn wx-btn-primary" id="wx-new">${WA_ICONS.add} New group</button></div>
            <div id="wx-groups" class="wx-groups"></div>`;
        body.querySelector('#wx-new').onclick = () => this._showCreate();
        const list = body.querySelector('#wx-groups');
        if (!this.groups.length) {
            list.innerHTML = this.groupsFailed
                ? `<div class="wx-empty"><div class="wx-empty-icon">${WA_ICONS.group}</div><h3>Groups could not be loaded just now</h3><p>The groups list did not answer. Reopen this window to try again.</p></div>`
                : `<div class="wx-empty"><div class="wx-empty-icon">${WA_ICONS.group}</div><h3>No groups yet</h3><p>Make a group, add people from your contacts, then choose who Rafiq may reply to or send to.</p></div>`;
            return;
        }
        list.innerHTML = this.groups.map((g, i) => this._groupCard(g, i)).join('');
        list.querySelectorAll('.wx-sw').forEach((sw) => { sw.onchange = () => this._togglePerm(+sw.dataset.i, sw.dataset.k, sw); });
        list.querySelectorAll('[data-act]').forEach((b) => {
            const i = +b.dataset.i;
            b.onclick = () => ({ add: () => this._showAddMembers(i), msg: () => this._showCompose(i), set: () => this._showSettings(i), del: () => this._deleteGroup(i) }[b.dataset.act])();
        });
        list.querySelectorAll('.wx-rm').forEach((b) => { b.onclick = () => this._removeMember(+b.dataset.g, +b.dataset.m); });
    }

    _groupCard(g, i) {
        const members = g.members || [];
        const people = members.filter((m) => m.type !== 'wa_group').length;
        const chips = members.map((m, mi) => `<span class="wx-member ${m.type === 'wa_group' ? 'is-group' : ''}">${m.type === 'wa_group' ? `<span class="wx-pick-badge sm">${WA_ICONS.group}</span>` : wxAvatar(m.name, m.id, 'xs')}<span>${wxEsc(m.name)}</span><button class="wx-rm" data-g="${i}" data-m="${mi}" aria-label="Remove ${wxEsc(m.name)}">${WA_ICONS.close}</button></span>`).join('');
        return `<article class="wx-group" style="--i:${Math.min(i, 8)}">
            <div class="wx-group-top">
                <div class="wx-group-badge">${WA_ICONS.group}</div>
                <div class="wx-group-title"><h3>${wxEsc(g.name)}</h3><span>${people} ${people === 1 ? 'person' : 'people'}${members.length > people ? ` · ${members.length - people} WhatsApp group${members.length - people === 1 ? '' : 's'}` : ''}</span></div>
                <div class="wx-group-actions">
                    <button class="wx-icon" data-act="add" data-i="${i}" title="Add members" aria-label="Add members">${WA_ICONS.add}</button>
                    <button class="wx-icon" data-act="set" data-i="${i}" title="Group settings" aria-label="Group settings">${WA_ICONS.settings}</button>
                    <button class="wx-icon wx-danger" data-act="del" data-i="${i}" title="Delete group" aria-label="Delete group">${WA_ICONS.trash}</button>
                </div>
            </div>
            <div class="wx-perms">
                <label class="wx-perm"><span class="wx-perm-ico">${WA_ICONS.reply}</span><span class="wx-perm-text"><b>Rafiq may reply to them</b><small>Messages from these people get an answer. Everyone else stays ignored.</small></span>
                    <span class="wa-switch"><input type="checkbox" class="wx-sw" data-i="${i}" data-k="allow_reply" ${g.allow_reply ? 'checked' : ''}><span class="wa-slider"></span></span></label>
                <label class="wx-perm"><span class="wx-perm-ico">${WA_ICONS.send}</span><span class="wx-perm-text"><b>Rafiq may send to them</b><small>Lets Rafiq prepare a message to this group. You approve the exact text first.</small></span>
                    <span class="wa-switch"><input type="checkbox" class="wx-sw" data-i="${i}" data-k="allow_send" ${g.allow_send ? 'checked' : ''}><span class="wa-slider"></span></span></label>
            </div>
            <div class="wx-members">${chips || '<span class="wx-muted">No members yet. Add people from your contacts.</span>'}</div>
            <div class="wx-group-foot"><button class="wx-btn ${g.allow_send ? 'wx-btn-primary' : 'wx-btn-ghost'}" data-act="msg" data-i="${i}" ${g.allow_send && members.length ? '' : 'disabled'} title="${g.allow_send ? (members.length ? 'Write a message to this group' : 'Add members first') : 'Turn on "Rafiq may send to them" first'}">${WA_ICONS.send} Message group</button></div>
        </article>`;
    }

    async _togglePerm(i, key, input) {
        const g = this.groups[i];
        const value = input.checked;
        const r = await this._saveGroup(i, { [key]: value });
        if (!r.ok) { input.checked = !value; this._toast(r.error, true); return; }
        g[key] = value;
        this._toast(key === 'allow_reply'
            ? (value ? `Rafiq will now reply to people in ${g.name}` : `Rafiq will stop replying to ${g.name}`)
            : (value ? `Rafiq may now prepare messages to ${g.name}` : `Sending to ${g.name} is off`));
        this._renderGroups();
    }

    _showCreate() {
        const o = this._openOverlay(`<div class="wa-modal"><div class="wa-modal-header"><div class="wa-modal-title">${WA_ICONS.add} New group</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div>
            <div class="wa-modal-body"><label class="wa-label">Group name</label><input id="wx-gname" class="wa-input" placeholder="Family, Work, Friends" maxlength="60" autofocus></div>
            <div class="wa-modal-footer"><button class="wx-btn wx-btn-ghost wa-modal-close">Cancel</button><button class="wx-btn wx-btn-primary" id="wx-gcreate">Create</button></div></div>`);
        const go = async () => {
            const name = o.querySelector('#wx-gname').value.trim();
            if (!name) return;
            const r = await this._api('/whitelist', { method: 'POST', body: { name, members: [] } });
            if (!r.ok) { this._toast(r.error, true); return; }
            this._closeOverlay(); await this.loadGroups(); this._renderShell();
        };
        o.querySelector('#wx-gcreate').onclick = go;
        o.querySelector('#wx-gname').onkeydown = (e) => { if (e.key === 'Enter') go(); };
    }

    async _deleteGroup(i) {
        const g = this.groups[i];
        if (!confirm(`Delete the group "${g.name}"? The contacts stay saved.`)) return;
        const r = await this._api('/whitelist/' + i, { method: 'DELETE' });
        if (!r.ok) { this._toast(r.error, true); return; }
        await this.loadGroups(); await this.loadContacts(); this._renderShell();
    }

    async _removeMember(gi, mi) {
        const g = this.groups[gi];
        const members = (g.members || []).filter((_, k) => k !== mi);
        const r = await this._saveGroup(gi, { members });
        if (!r.ok) { this._toast(r.error, true); return; }
        g.members = members; this._renderGroups();
    }

    // ── add members picker ──────────────────────
    async _showAddMembers(gi) {
        const g = this.groups[gi];
        let mode = 'contact';
        let q = '';
        let list = [];
        const o = this._openOverlay(`<div class="wa-modal wa-modal-lg"><div class="wa-modal-header"><div class="wa-modal-title">${WA_ICONS.add} Add to ${wxEsc(g.name)}</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div>
            <div class="wx-seg wx-seg-pad"><button class="active" data-m="contact">Contacts</button><button data-m="wa_group">WhatsApp groups</button></div>
            <div class="wa-modal-body" style="padding-top:0"><label class="wx-search wx-search-modal">${WA_ICONS.search}<input id="wx-mq" type="search" autocomplete="off" placeholder="Search by name or number"></label><div id="wx-mlist" class="wx-picklist"></div></div></div>`);
        const box = o.querySelector('#wx-mlist');
        const have = () => new Set((g.members || []).map((m) => (m.type === 'wa_group' ? m.id : wxDigits(m.id))));
        const paint = () => {
            const h = have();
            if (!list.length) {
                box.innerHTML = mode === 'contact' && this.total === 0
                    ? `<div class="wx-empty sm"><p>No saved contacts yet.</p><button class="wx-btn wx-btn-primary" id="wx-m-sync">${WA_ICONS.sync} Sync contacts</button></div>`
                    : `<div class="wx-empty sm"><p>No results.</p></div>`;
                const b = box.querySelector('#wx-m-sync'); if (b) b.onclick = () => this._showSync();
                return;
            }
            box.innerHTML = list.map((it, k) => {
                const isG = mode === 'wa_group';
                const key = isG ? it.id : wxDigits(it.number || it.id);
                const inn = h.has(key);
                return `<button class="wx-pick ${inn ? 'is-in' : ''}" data-k="${k}" ${inn ? 'disabled' : ''}>
                    ${isG ? `<span class="wx-pick-badge">${WA_ICONS.group}</span>` : wxAvatar(it.name, it.number, 'sm')}
                    <span class="wx-pick-name">${wxEsc(it.name || '')}<small>${isG ? (it.participantCount ? it.participantCount + ' members' : '') : wxEsc(wxNum(it.number || it.id))}</small></span>
                    <span class="wx-pick-state">${inn ? WA_ICONS.check + ' Added' : 'Add'}</span></button>`;
            }).join('');
            box.querySelectorAll('.wx-pick:not(.is-in)').forEach((b) => {
                b.onclick = async () => {
                    const it = list[+b.dataset.k];
                    const member = mode === 'wa_group' ? { id: it.id, name: it.name, type: 'wa_group' } : { id: wxDigits(it.number || it.id) + '@c.us', name: it.name, type: 'contact' };
                    const members = [...(g.members || []), member];
                    const r = await this._saveGroup(gi, { members });
                    if (!r.ok) { this._toast(r.error, true); return; }
                    g.members = members; paint();
                };
            });
        };
        const load = async () => {
            if (mode === 'contact') {
                const r = await this._api('/directory?q=' + encodeURIComponent(q));
                list = (r.data && r.data.contacts) || []; this.total = (r.data && r.data.total) || this.total;
            } else {
                if (this.waGroups === null) { const r = await this._api('/wa-groups'); this.waGroups = (r.data && r.data.groups) || []; }
                const k = q.trim().toLowerCase();
                list = this.waGroups.filter((x) => !k || (x.name || '').toLowerCase().includes(k));
            }
            paint();
        };
        let t = null;
        o.querySelector('#wx-mq').oninput = (e) => { q = e.target.value; clearTimeout(t); t = setTimeout(load, 140); };
        o.querySelectorAll('.wx-seg button').forEach((b) => { b.onclick = () => { o.querySelectorAll('.wx-seg button').forEach((x) => x.classList.remove('active')); b.classList.add('active'); mode = b.dataset.m; o.querySelector('#wx-mq').value = ''; q = ''; load(); }; });
        const closeBtns = o.querySelectorAll('.wa-modal-close');
        closeBtns.forEach((b) => { b.onclick = async () => { this._closeOverlay(); await this.loadContacts(); this._renderShell(); }; });
        await load();
    }

    // ── send to group (always reviewed and approved first) ──
    _showCompose(gi, draft = '') {
        const g = this.groups[gi];
        const o = this._openOverlay(`<div class="wa-modal wa-modal-lg"><div class="wa-modal-header"><div class="wa-modal-title">${WA_ICONS.send} Message ${wxEsc(g.name)}</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div>
            <div class="wa-modal-body"><label class="wa-label">Message</label><textarea id="wx-msg" class="wa-textarea" rows="5" placeholder="Write the message">${wxEsc(draft)}</textarea>
            <div id="wx-prev"></div></div>
            <div class="wa-modal-footer" id="wx-msg-foot"><button class="wx-btn wx-btn-ghost wa-modal-close">Cancel</button><button class="wx-btn wx-btn-primary" id="wx-review">Review</button></div></div>`);
        const prev = o.querySelector('#wx-prev');
        const foot = o.querySelector('#wx-msg-foot');
        const ta = o.querySelector('#wx-msg');
        const wireCancel = () => foot.querySelectorAll('.wa-modal-close').forEach((b) => { b.onclick = () => this._closeOverlay(); });
        const review = async () => {
            const message = ta.value.trim();
            const r = await this._api('/groups/send-preview', { method: 'POST', body: { group: g.id, message } });
            if (!r.ok) { prev.innerHTML = `<div class="wx-note bad">${wxEsc(r.error)}</div>`; return; }
            const p = r.data;
            ta.readOnly = true;
            prev.innerHTML = `<div class="wx-review"><div class="wx-review-h">Review before it goes out</div>
                <div class="wx-review-to"><span>To ${p.recipient_count} ${p.recipient_count === 1 ? 'recipient' : 'recipients'}</span>
                <div>${p.recipients.map((x) => `<span class="wx-member">${x.type === 'wa_group' ? `<span class="wx-pick-badge sm">${WA_ICONS.group}</span>` : wxAvatar(x.name, x.id, 'xs')}<span>${wxEsc(x.name || wxNum(x.id))}</span></span>`).join('')}</div></div>
                <div class="wx-bubble">${wxEsc(p.message)}</div></div>`;
            foot.innerHTML = `<button class="wx-btn wx-btn-ghost" id="wx-edit">Edit</button><button class="wx-btn wx-btn-primary" id="wx-approve">${WA_ICONS.check} Approve and send</button>`;
            foot.querySelector('#wx-edit').onclick = () => this._showCompose(gi, ta.value);
            foot.querySelector('#wx-approve').onclick = async () => {
                const btn = foot.querySelector('#wx-approve'); btn.disabled = true; btn.textContent = 'Sending…';
                const s = await this._api('/groups/send', { method: 'POST', body: { group: g.id, message: p.message, approval_token: p.approval_token } });
                if (!s.ok) { btn.disabled = false; btn.innerHTML = WA_ICONS.check + ' Approve and send'; prev.insertAdjacentHTML('beforeend', `<div class="wx-note bad">${wxEsc(s.error)}</div>`); return; }
                const batchId = s.data && s.data.batchId;
                this._closeOverlay();
                // The bridge sends in the background: say "sending", then report what really happened.
                this._toast(`Sending to ${p.recipient_count} ${p.recipient_count === 1 ? 'recipient' : 'recipients'} in ${g.name}…`);
                if (batchId) this._watchBatch(batchId, g.name);
            };
        };
        o.querySelector('#wx-review').onclick = review;
        wireCancel();
    }

    async _watchBatch(batchId, groupName) {
        for (let i = 0; i < 60; i++) {
            await new Promise(r => setTimeout(r, 2000));
            const r = await this._api(`/groups/send-status/${encodeURIComponent(batchId)}`, { method: 'GET' });
            if (!r.ok || !r.data) continue;
            if (r.data.status !== 'done') continue;
            const sent = r.data.sent || 0, failed = r.data.failed || 0;
            if (failed === 0) {
                this._toast(`Sent to ${sent} ${sent === 1 ? 'recipient' : 'recipients'} in ${groupName}`);
            } else {
                const first = (r.data.errors && r.data.errors[0] && r.data.errors[0].error) || 'unknown error';
                this._toast(`Only ${sent} of ${sent + failed} went out in ${groupName}. ${failed} failed (${first})`);
            }
            return;
        }
        this._toast(`Still sending to ${groupName}. Check the group to confirm what arrived.`);
    }

    // ── settings (name, display name, personality) ──
    _showSettings(idx) {
        const g = this.groups[idx];
        const o = this._openOverlay(`<div class="wa-modal"><div class="wa-modal-header"><div class="wa-modal-title">${WA_ICONS.settings} ${wxEsc(g.name)}</div><button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button></div>
            <div class="wa-modal-body">
                <label class="wa-label">Group name</label><input id="wa-s-name" class="wa-input" value="${wxEsc(g.name)}">
                <label class="wa-label" style="margin-top:18px">Name Rafiq uses in messages</label>
                <input id="wa-s-display" class="wa-input" value="${wxEsc(g.display_name || 'Rafiq')}" placeholder="Leave empty to remove the name">
                <label class="wa-label" style="margin-top:18px">Reply personality</label>
                <select id="wa-s-personality" class="wa-input">${['default', 'professional', 'friendly', 'formal', 'custom'].map((p) => `<option value="${p}" ${(g.personality || 'default') === p ? 'selected' : ''}>${p === 'default' ? 'Default personality' : p[0].toUpperCase() + p.slice(1)}</option>`).join('')}</select>
                <div id="wa-custom-prompt-wrap" class="${g.personality === 'custom' ? '' : 'hidden'}" style="margin-top:12px"><label class="wa-label">Custom instructions</label>
                <textarea id="wa-s-custom-prompt" class="wa-textarea" rows="4">${wxEsc(g.custom_prompt || '')}</textarea></div>
            </div>
            <div class="wa-modal-footer"><button class="wx-btn wx-btn-ghost wa-modal-close">Cancel</button><button class="wx-btn wx-btn-primary" id="wa-save-settings">${WA_ICONS.check} Save</button></div></div>`);
        o.querySelector('#wa-s-personality').onchange = (e) => o.querySelector('#wa-custom-prompt-wrap').classList.toggle('hidden', e.target.value !== 'custom');
        o.querySelector('#wa-save-settings').onclick = async () => {
            const name = o.querySelector('#wa-s-name').value.trim() || g.name;
            const patch = { name, display_name: o.querySelector('#wa-s-display').value.trim(), personality: o.querySelector('#wa-s-personality').value, custom_prompt: o.querySelector('#wa-s-custom-prompt').value };
            const r = await this._saveGroup(idx, patch);
            if (!r.ok) { this._toast(r.error, true); return; }
            Object.assign(g, patch); this._closeOverlay(); this._renderShell();
        };
    }
}

window.waManager = new WhatsAppManager();
