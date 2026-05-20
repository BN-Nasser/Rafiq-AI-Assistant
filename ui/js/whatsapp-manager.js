/**
 * WhatsApp Whitelist Group Manager — Premium UI
 * Manages broadcast groups with per-group settings, contact/group search, and personalities.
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
};

class WhatsAppManager {
    constructor() {
        this.groups = [];
        this.waContacts = [];
        this.waGroups = [];
        this.contactsLoaded = false;
    }

    async loadData() {
        try {
            const resp = await fetch('/api/whatsapp/whitelist');
            const data = await resp.json();
            this.groups = data.groups || [];
        } catch (e) { console.error('WA whitelist load error:', e); }
    }

    async loadContacts() {
        if (this.contactsLoaded) return;
        try {
            const [cResp, gResp] = await Promise.all([
                fetch('/api/whatsapp/contacts'),
                fetch('/api/whatsapp/wa-groups')
            ]);
            const cData = await cResp.json();
            const gData = await gResp.json();
            this.waContacts = cData.contacts || [];
            this.waGroups = gData.groups || [];
            this.contactsLoaded = true;
        } catch (e) { console.error('WA contacts load error:', e); }
    }

    async render(container) {
        container.innerHTML = `<div style="color:var(--cc-text-muted);padding:20px;">Loading WhatsApp data...</div>`;
        await this.loadData();
        this._renderMain(container);
    }

    _renderMain(container) {
        const groupCards = this.groups.map((g, i) => this._groupCard(g, i)).join('');
        container.innerHTML = `
            <div style="display: flex; flex-direction: column; width: 100%; height: 100%; animation: waFadeIn 0.4s ease-out;">
                <div class="wa-mgr-header">
                    <div class="wa-mgr-title-row">
                        <div class="wa-mgr-icon">${WA_ICONS.wa}</div>
                        <div>
                            <div class="wa-mgr-title">WhatsApp Group Management</div>
                            <div class="wa-mgr-subtitle">Create custom broadcast groups and manage Rafiq replies for each group</div>
                        </div>
                    </div>
                    <button class="wa-btn wa-btn-primary" id="wa-create-group-btn">${WA_ICONS.add} Create New Group</button>
                </div>
                <div class="wa-groups-list" id="wa-groups-list">
                    ${groupCards || '<div class="wa-empty-state"><div class="wa-empty-icon">${WA_ICONS.group}</div><div>No groups yet — Create your first broadcast group</div></div>'}
                </div>
                <div id="wa-modal-overlay" class="wa-modal-overlay hidden"></div>
            </div>
        `;
        // fix empty state if no groups
        if (this.groups.length === 0) {
            document.getElementById('wa-groups-list').innerHTML = `
                <div class="wa-empty-state">
                    <div class="wa-empty-icon">${WA_ICONS.group}</div>
                    <div class="wa-empty-title">No Groups Yet</div>
                    <div class="wa-empty-subtitle">Create your first broadcast group to customize Rafiq's behavior for specific contacts.</div>
                </div>`;
        }

        document.getElementById('wa-create-group-btn').onclick = () => this._showCreateGroupModal(container);
        container.querySelectorAll('.wa-group-settings-btn').forEach(btn => {
            btn.onclick = () => this._showGroupSettings(container, parseInt(btn.dataset.idx));
        });
        container.querySelectorAll('.wa-group-add-btn').forEach(btn => {
            btn.onclick = () => this._showAddMemberModal(container, parseInt(btn.dataset.idx));
        });
        container.querySelectorAll('.wa-group-delete-btn').forEach(btn => {
            btn.onclick = () => this._deleteGroup(container, parseInt(btn.dataset.idx));
        });
        container.querySelectorAll('.wa-member-remove').forEach(btn => {
            btn.onclick = () => this._removeMember(container, parseInt(btn.dataset.gidx), parseInt(btn.dataset.midx));
        });
    }

    _groupCard(g, idx) {
        const memberChips = (g.members || []).map((m, mi) => `
            <div class="wa-member-chip ${m.type === 'wa_group' ? 'wa-chip-group' : ''}">
                <span class="wa-chip-icon">${m.type === 'wa_group' ? WA_ICONS.group : WA_ICONS.contact}</span>
                <span class="wa-chip-name">${m.name}</span>
                <button class="wa-chip-remove wa-member-remove" data-gidx="${idx}" data-midx="${mi}">${WA_ICONS.close}</button>
            </div>
        `).join('');
        const autoReply = g.auto_reply !== false;
        const displayName = g.display_name || 'Rafiq';
        const personality = g.personality || 'default';
        return `
        <div class="wa-group-card">
            <div class="wa-group-top">
                <div class="wa-group-name-row">
                    <div class="wa-group-badge">${WA_ICONS.group}</div>
                    <div class="wa-group-name">${g.name}</div>
                    <div class="wa-group-count">${(g.members||[]).length} members</div>
                </div>
                <div class="wa-group-actions">
                    <button class="wa-icon-btn wa-group-add-btn" data-idx="${idx}" title="Add Member">${WA_ICONS.add}</button>
                    <button class="wa-icon-btn wa-group-settings-btn" data-idx="${idx}" title="Group Settings">${WA_ICONS.settings}</button>
                    <button class="wa-icon-btn wa-icon-btn-danger wa-group-delete-btn" data-idx="${idx}" title="Delete Group">${WA_ICONS.trash}</button>
                </div>
            </div>
            <div class="wa-group-tags">
                <span class="wa-tag ${autoReply ? 'wa-tag-active' : 'wa-tag-muted'}">${WA_ICONS.reply} ${autoReply ? 'Auto Reply' : 'Send Only'}</span>
                <span class="wa-tag wa-tag-muted">${WA_ICONS.bot} ${displayName}</span>
                <span class="wa-tag wa-tag-muted">${WA_ICONS.edit} ${personality === 'default' ? 'Default Personality' : personality}</span>
            </div>
            <div class="wa-members-row">${memberChips || '<span style="color:var(--cc-text-muted);font-size:0.8rem;">No members yet</span>'}</div>
        </div>`;
    }

    // ── Create Group Modal ──────────────────────────
    _showCreateGroupModal(container) {
        const overlay = document.getElementById('wa-modal-overlay');
        overlay.innerHTML = `
        <div class="wa-modal">
            <div class="wa-modal-header">
                <div class="wa-modal-title">${WA_ICONS.add} Create New Group</div>
                <button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button>
            </div>
            <div class="wa-modal-body">
                <label class="wa-label">Group Name</label>
                <input type="text" id="wa-new-group-name" class="wa-input" placeholder="e.g. Family, Friends, Work..." autofocus>
            </div>
            <div class="wa-modal-footer">
                <button class="wa-btn wa-btn-secondary wa-modal-close">Cancel</button>
                <button class="wa-btn wa-btn-primary" id="wa-confirm-create">${WA_ICONS.check} Create</button>
            </div>
        </div>`;
        overlay.classList.remove('hidden');
        overlay.querySelectorAll('.wa-modal-close').forEach(b => b.onclick = () => overlay.classList.add('hidden'));
        document.getElementById('wa-confirm-create').onclick = async () => {
            const name = document.getElementById('wa-new-group-name').value.trim();
            if (!name) return;
            await fetch('/api/whatsapp/whitelist', {
                method: 'POST', headers: {'Content-Type':'application/json'},
                body: JSON.stringify({name, members: []})
            });
            overlay.classList.add('hidden');
            await this.loadData();
            this._renderMain(container);
        };
    }

    // ── Add Member Modal (Contact or WA Group picker with search) ──
    async _showAddMemberModal(container, groupIdx) {
        await this.loadContacts();
        const overlay = document.getElementById('wa-modal-overlay');
        overlay.innerHTML = `
        <div class="wa-modal wa-modal-lg">
            <div class="wa-modal-header">
                <div class="wa-modal-title">${WA_ICONS.add} Add Member</div>
                <button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button>
            </div>
            <div class="wa-modal-tabs">
                <button class="wa-tab-btn active" data-type="contact">${WA_ICONS.contact} Contacts</button>
                <button class="wa-tab-btn" data-type="wa_group">${WA_ICONS.group} WhatsApp Groups</button>
            </div>
            <div class="wa-modal-body" style="padding-top:0">
                <div class="wa-search-box">
                    ${WA_ICONS.search}
                    <input type="text" id="wa-member-search" class="wa-search-input" placeholder="Search by name...">
                </div>
                <div id="wa-picker-list" class="wa-picker-list"></div>
            </div>
        </div>`;
        overlay.classList.remove('hidden');
        overlay.querySelectorAll('.wa-modal-close').forEach(b => b.onclick = () => overlay.classList.add('hidden'));

        let currentType = 'contact';
        const existing = new Set((this.groups[groupIdx]?.members || []).map(m => m.id));

        const renderList = (type, query) => {
            const list = document.getElementById('wa-picker-list');
            let items = type === 'contact' ? this.waContacts : this.waGroups;
            if (query) {
                const q = query.toLowerCase();
                items = items.filter(i => (i.name || '').toLowerCase().includes(q));
            }
            if (items.length === 0) {
                list.innerHTML = `<div class="wa-empty-state" style="padding:30px"><div style="color:var(--cc-text-muted)">No results found</div></div>`;
                return;
            }
            list.innerHTML = items.map(item => {
                const isAdded = existing.has(item.id);
                return `<div class="wa-picker-item ${isAdded ? 'wa-picker-added' : ''}" data-id="${item.id}" data-name="${item.name}" data-type="${type}">
                    <div class="wa-picker-info">
                        <span class="wa-picker-icon">${type === 'contact' ? WA_ICONS.contact : WA_ICONS.group}</span>
                        <span class="wa-picker-name">${item.name}</span>
                        ${type === 'contact' && item.number ? `<span class="wa-picker-number">${item.number}</span>` : ''}
                        ${type === 'wa_group' && item.participantCount ? `<span class="wa-picker-number">${item.participantCount} members</span>` : ''}
                    </div>
                    <button class="wa-btn wa-btn-sm ${isAdded ? 'wa-btn-added' : 'wa-btn-primary'}" ${isAdded ? 'disabled' : ''}>${isAdded ? WA_ICONS.check + ' Added' : WA_ICONS.add + ' Add'}</button>
                </div>`;
            }).join('');
            list.querySelectorAll('.wa-picker-item:not(.wa-picker-added) .wa-btn').forEach(btn => {
                btn.onclick = async (e) => {
                    const row = btn.closest('.wa-picker-item');
                    const member = { id: row.dataset.id, name: row.dataset.name, type: row.dataset.type };
                    const g = this.groups[groupIdx];
                    g.members = g.members || [];
                    g.members.push(member);
                    existing.add(member.id);
                    await fetch(`/api/whatsapp/whitelist/${groupIdx}`, {
                        method: 'PUT', headers: {'Content-Type':'application/json'},
                        body: JSON.stringify({members: g.members})
                    });
                    renderList(currentType, document.getElementById('wa-member-search').value);
                    this._renderMain(container);
                };
            });
        };

        renderList('contact', '');
        document.getElementById('wa-member-search').oninput = (e) => renderList(currentType, e.target.value);
        overlay.querySelectorAll('.wa-tab-btn').forEach(tab => {
            tab.onclick = () => {
                overlay.querySelectorAll('.wa-tab-btn').forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                currentType = tab.dataset.type;
                document.getElementById('wa-member-search').value = '';
                renderList(currentType, '');
            };
        });
    }

    // ── Group Settings Modal ────────────────────────
    _showGroupSettings(container, idx) {
        const g = this.groups[idx];
        const overlay = document.getElementById('wa-modal-overlay');
        const autoReply = g.auto_reply !== false;
        overlay.innerHTML = `
        <div class="wa-modal">
            <div class="wa-modal-header">
                <div class="wa-modal-title">${WA_ICONS.settings} Settings: ${g.name}</div>
                <button class="wa-icon-btn wa-modal-close">${WA_ICONS.close}</button>
            </div>
            <div class="wa-modal-body">
                <label class="wa-label">Group Name</label>
                <input type="text" id="wa-s-name" class="wa-input" value="${g.name}">

                <label class="wa-label" style="margin-top:18px">Rafiq display name in messages</label>
                <input type="text" id="wa-s-display" class="wa-input" value="${g.display_name || 'Rafiq'}" placeholder="Leave empty to remove name">
                <div class="wa-hint">Name that appears with each message sent by Rafiq (e.g. [Rafiq])</div>

                <div class="wa-toggle-row" style="margin-top:18px">
                    <label class="wa-label" style="margin:0">Auto Reply</label>
                    <label class="wa-switch">
                        <input type="checkbox" id="wa-s-autoreply" ${autoReply ? 'checked' : ''}>
                        <span class="wa-slider"></span>
                    </label>
                </div>
                <div class="wa-hint">When active, Rafiq responds automatically to anyone in this group. When disabled, he only sends when prompted.</div>

                <label class="wa-label" style="margin-top:18px">Reply Personality</label>
                <select id="wa-s-personality" class="wa-input">
                    <option value="default" ${g.personality==='default'||!g.personality?'selected':''}>Default Personality</option>
                    <option value="professional" ${g.personality==='professional'?'selected':''}>Professional</option>
                    <option value="friendly" ${g.personality==='friendly'?'selected':''}>Friendly</option>
                    <option value="formal" ${g.personality==='formal'?'selected':''}>Formal</option>
                    <option value="custom" ${g.personality==='custom'?'selected':''}>Custom...</option>
                </select>

                <div id="wa-custom-prompt-wrap" class="${g.personality==='custom'?'':'hidden'}" style="margin-top:12px">
                    <label class="wa-label">Custom System Prompt</label>
                    <textarea id="wa-s-custom-prompt" class="wa-textarea" rows="4" placeholder="Write custom personality instructions here...">${g.custom_prompt || ''}</textarea>
                </div>
            </div>
            <div class="wa-modal-footer">
                <button class="wa-btn wa-btn-secondary wa-modal-close">Cancel</button>
                <button class="wa-btn wa-btn-primary" id="wa-save-settings">${WA_ICONS.check} Save Settings</button>
            </div>
        </div>`;
        overlay.classList.remove('hidden');
        overlay.querySelectorAll('.wa-modal-close').forEach(b => b.onclick = () => overlay.classList.add('hidden'));

        document.getElementById('wa-s-personality').onchange = (e) => {
            document.getElementById('wa-custom-prompt-wrap').classList.toggle('hidden', e.target.value !== 'custom');
        };

        document.getElementById('wa-save-settings').onclick = async () => {
            const name = document.getElementById('wa-s-name').value.trim();
            const display_name = document.getElementById('wa-s-display').value.trim();
            const auto_reply = document.getElementById('wa-s-autoreply').checked;
            const personality = document.getElementById('wa-s-personality').value;
            const custom_prompt = document.getElementById('wa-s-custom-prompt')?.value || '';
            const update = { name, members: g.members };
            // Merge settings into the group object
            Object.assign(this.groups[idx], { name, display_name, auto_reply, personality, custom_prompt });
            await fetch(`/api/whatsapp/whitelist/${idx}`, {
                method: 'PUT', headers: {'Content-Type':'application/json'},
                body: JSON.stringify(this.groups[idx])
            });
            overlay.classList.add('hidden');
            this._renderMain(container);
        };
    }

    async _deleteGroup(container, idx) {
        if (!confirm(`Are you sure you want to delete group "${this.groups[idx].name}"?`)) return;
        await fetch(`/api/whatsapp/whitelist/${idx}`, { method: 'DELETE' });
        await this.loadData();
        this._renderMain(container);
    }

    async _removeMember(container, gIdx, mIdx) {
        const g = this.groups[gIdx];
        g.members.splice(mIdx, 1);
        await fetch(`/api/whatsapp/whitelist/${gIdx}`, {
            method: 'PUT', headers: {'Content-Type':'application/json'},
            body: JSON.stringify({members: g.members})
        });
        this._renderMain(container);
    }
}

window.waManager = new WhatsAppManager();
