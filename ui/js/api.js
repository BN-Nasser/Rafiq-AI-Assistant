const API_BASE = '/api';

export const api = {
    async getConfig() {
        const res = await fetch(`${API_BASE}/config`);
        return res.json();
    },

    async getModels() {
        const res = await fetch(`${API_BASE}/models`);
        return res.json();
    },

    async loadModel(modelName) {
        const res = await fetch(`${API_BASE}/models/load`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ model: modelName })
        });
        return res.json();
    },

    async sendMessage(formData) {
        const res = await fetch(`${API_BASE}/chat`, {
            method: 'POST',
            body: formData
        });
        if (!res.ok) throw new Error('Failed to send message');
        return res.json();
    },
    // ── Email Center ──
    async getEmailToday(limit = 10) {
        const res = await fetch(`${API_BASE}/email/today?limit=${encodeURIComponent(limit)}`);
        return res.json();
    },

    async getPendingDrafts() {
        const res = await fetch(`${API_BASE}/email/drafts/pending`);
        return res.json();
    },

    async sendDraft(draftId, editedBody = null) {
        const res = await fetch(`${API_BASE}/email/drafts/${encodeURIComponent(draftId)}/send`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ edited_body: editedBody })
        });
        return res.json();
    },

    async rejectDraft(draftId) {
        const res = await fetch(`${API_BASE}/email/drafts/${encodeURIComponent(draftId)}/reject`, {
            method: 'POST'
        });
        return res.json();
    },

    async listEmailLabels() {
        const res = await fetch(`${API_BASE}/email/labels`);
        return res.json();
    },

    async listEmailMessages({ folder = 'inbox', q = '', limit = 25, pageToken = null } = {}) {
        const params = new URLSearchParams();
        params.set('folder', folder);
        if (q) params.set('q', q);
        if (limit) params.set('limit', limit);
        if (pageToken) params.set('page_token', pageToken);
        const res = await fetch(`${API_BASE}/email/messages?${params.toString()}`);
        return res.json();
    },

    async getEmailMessage(messageId) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}`);
        return res.json();
    },

    async markEmailRead(messageId) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}/read`, { method: 'POST' });
        return res.json();
    },

    async markEmailUnread(messageId) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}/unread`, { method: 'POST' });
        return res.json();
    },

    async setEmailStar(messageId, starred = true) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}/star?starred=${encodeURIComponent(starred)}`, { method: 'POST' });
        return res.json();
    },

    async setEmailImportant(messageId, important = true) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}/important?important=${encodeURIComponent(important)}`, { method: 'POST' });
        return res.json();
    },

    async trashEmail(messageId) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}/trash`, { method: 'POST' });
        return res.json();
    },

    async untrashEmail(messageId) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}/untrash`, { method: 'POST' });
        return res.json();
    },

    async deleteEmail(messageId) {
        const res = await fetch(`${API_BASE}/email/messages/${encodeURIComponent(messageId)}`, { method: 'DELETE' });
        return res.json();
    },

    async sendEmail(payload) {
        const res = await fetch(`${API_BASE}/email/send`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        return res.json();
    },

    async replyEmail(payload) {
        const res = await fetch(`${API_BASE}/email/reply`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        return res.json();
    },

    async listEmailContacts({ q = '', limit = 200 } = {}) {
        const params = new URLSearchParams();
        if (q) params.set('q', q);
        if (limit) params.set('limit', limit);
        const res = await fetch(`${API_BASE}/email/contacts?${params.toString()}`);
        return res.json();
    },

    async upsertEmailContact(payload) {
        const res = await fetch(`${API_BASE}/email/contacts`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        return res.json();
    },

    async deleteEmailContact(contactId) {
        const res = await fetch(`${API_BASE}/email/contacts/${encodeURIComponent(contactId)}`, { method: 'DELETE' });
        return res.json();
    },

    async listEmailKnowledge({ q = '', limit = 50 } = {}) {
        const params = new URLSearchParams();
        if (q) params.set('q', q);
        if (limit) params.set('limit', limit);
        const res = await fetch(`${API_BASE}/email/knowledge?${params.toString()}`);
        return res.json();
    },

    async addEmailKnowledge(payload) {
        const res = await fetch(`${API_BASE}/email/knowledge`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        return res.json();
    },

    async uploadEmailKnowledge(file) {
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch(`${API_BASE}/email/knowledge/upload`, {
            method: 'POST',
            body: formData
        });
        return res.json();
    },

    async deleteEmailKnowledge(docId) {
        const res = await fetch(`${API_BASE}/email/knowledge/${encodeURIComponent(docId)}`, { method: 'DELETE' });
        return res.json();
    },

    async getEmailSettings() {
        const res = await fetch(`${API_BASE}/email/settings`);
        return res.json();
    },

    async saveEmailSettings(payload) {
        const res = await fetch(`${API_BASE}/email/settings`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        return res.json();
    },

    // ── Blocked Senders ──
    async listBlocked() {
        const res = await fetch(`${API_BASE}/email/blocked`);
        return res.json();
    },
    async blockSender(email, reason = '') {
        const res = await fetch(`${API_BASE}/email/block`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, reason })
        });
        return res.json();
    },
    async unblockSender(email) {
        const res = await fetch(`${API_BASE}/email/unblock`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email })
        });
        return res.json();
    },

    // ── AI Rules ──
    async listRules() {
        const res = await fetch(`${API_BASE}/email/rules`);
        return res.json();
    },
    async addRule(payload) {
        const res = await fetch(`${API_BASE}/email/rules`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        return res.json();
    },
    async deleteRule(ruleId) {
        const res = await fetch(`${API_BASE}/email/rules/${encodeURIComponent(ruleId)}`, { method: 'DELETE' });
        return res.json();
    },

    // ── Stats ──
    async getEmailStats() {
        const res = await fetch(`${API_BASE}/email/stats`);
        return res.json();
    },

    listenToProgress(jobId, onProgress, onComplete, onError) {
        const source = new EventSource(`${API_BASE}/status/${jobId}`);
        
        source.addEventListener('progress', (e) => {
            const data = JSON.parse(e.data);
            onProgress(data);
        });
        
        source.addEventListener('done', (e) => {
            const data = JSON.parse(e.data);
            source.close();
            onComplete(data);
        });
        
        source.addEventListener('error', (e) => {
            let message = 'Connection to server lost while waiting for response.';
            try {
                if (e?.data) {
                    const data = JSON.parse(e.data);
                    message = data?.message || message;
                }
            } catch (_) {
                // Keep default message if payload is not valid JSON.
            }
            source.close();
            onError(message);
        });

        return source;
    },

    async getHistory(sessionId) {
        const res = await fetch(`${API_BASE}/memory/history/${sessionId}`);
        return res.json();
    },

    async getInterests() {
        const res = await fetch(`${API_BASE}/interests`);
        return res.json();
    },

    async saveInterests(interests, maxTopics) {
        const res = await fetch(`${API_BASE}/interests`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ interests, max_topics: maxTopics })
        });
        return res.json();
    },

    async getMemoryStats() {
        const res = await fetch(`${API_BASE}/memory/stats`);
        return res.json();
    },

    async compactMemory() {
        const res = await fetch(`${API_BASE}/memory/compact`, { method: 'POST' });
        return res.json();
    },

    async getChannels() {
        const res = await fetch(`${API_BASE}/config/channels`);
        return res.json();
    },

    async updateChannels(channels) {
        const res = await fetch(`${API_BASE}/config/channels`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ channels })
        });
        return res.json();
    },

    async getOnboardingStatus() {
        const res = await fetch(`${API_BASE}/onboarding/status`);
        return res.json();
    },

    async completeOnboarding() {
        const res = await fetch(`${API_BASE}/onboarding/complete`, { method: 'POST' });
        return res.json();
    },
    
    // ── Integration Status ──
    async getIntegrationStatus() {
        const res = await fetch(`${API_BASE}/integrations/status`);
        return res.json();
    },

    async resetWhatsApp() {
        const res = await fetch(`${API_BASE}/integrations/whatsapp/reset`, { method: 'POST' });
        return res.json();
    },
    
    async saveIntegrationConfig(platform, config) {
        const res = await fetch(`${API_BASE}/integrations/save-config`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ platform, config })
        });
        return res.json();
    },
    
    async authenticateGoogle() {
        const res = await fetch(`${API_BASE}/integrations/google/login`, { method: 'POST' });
        return res.json();
    },
    
    async getCalendarEvents() {
        const res = await fetch(`${API_BASE}/integrations/calendar/events`);
        return res.json();
    }
};
