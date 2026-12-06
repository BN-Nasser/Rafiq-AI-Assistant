/**
 * SettingsManager - Handles the consolidated Rafiq Settings Dashboard.
 */
class SettingsManager {
    constructor() {
        this.modal = document.getElementById('settings-modal');
        this.navButtons = document.querySelectorAll('.s-nav-btn');
        this.tabPanes = document.querySelectorAll('.s-tab-pane');
        this.closeBtn = document.getElementById('close-settings');
        this.triggerBtn = document.getElementById('main-settings-btn');
        
        this.init();
    }

    init() {
        // Open/Close
        // Each element is optional: the markup may not contain every control.
        if (this.triggerBtn) this.triggerBtn.addEventListener('click', () => this.open());
        if (this.closeBtn) this.closeBtn.addEventListener('click', () => this.close());
        
        // Tab switching
        this.navButtons.forEach(btn => {
            btn.addEventListener('click', () => this.switchTab(btn.dataset.tab));
        });

        // Google Login
        const googleLoginBtn = document.getElementById('login-google-btn');
        if (googleLoginBtn) {
            googleLoginBtn.addEventListener('click', () => this.startGoogleLogin());
        }
        
        // Memory Clear
        const clearMemoryBtn = document.getElementById('clear-memory-btn');
        if (clearMemoryBtn) {
            clearMemoryBtn.addEventListener('click', () => this.clearMemory());
        }
        
        // Onboarding Reset
        const resetOnboardBtn = document.getElementById('reset-onboarding-btn');
        if (resetOnboardBtn) {
            resetOnboardBtn.addEventListener('click', () => this.resetOnboarding());
        }

        // Load Initial Data
        this.loadIntegrations();
    }

    open() {
        this.modal.classList.remove('hidden');
        this.updateMemoryStats();
        this.injectIntelligenceControls();
    }

    close() {
        this.modal.classList.add('hidden');
    }

    switchTab(tabId) {
        this.navButtons.forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
        this.tabPanes.forEach(p => p.classList.toggle('active', p.id === tabId));
    }

    async loadIntegrations() {
        try {
            const res = await fetch('/api/integrations/status');
            const status = await res.json();
            
            // Utility to update card
            const updateCard = (cardIdx, key, color, activeText, subText) => {
                const card = document.querySelectorAll('.integration-card')[cardIdx];
                if (!card) return;
                
                const badge = card.querySelector('.int-status-badge');
                const content = card.querySelector('.int-content');
                const info = status[key];

                if (!info.enabled) {
                    if (badge) {
                        badge.textContent = 'Disabled';
                        badge.className = 'int-status-badge standby';
                    }
                    if (content) {
                        content.innerHTML = `
                            <div style="padding: 20px; text-align: center; color: var(--text-muted);">
                                This integration is currently disabled in your profile. 
                            </div>
                        `;
                    }
                    card.style.opacity = '0.6';
                    return;
                }

                card.style.opacity = '1';
                if (info.status === 'connected') {
                    if (badge) {
                        badge.textContent = 'Connected';
                        badge.className = 'int-status-badge connected';
                    }
                    if (content) {
                        content.innerHTML = `
                            <div style="display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 20px 0;">
                                <div style="width: 48px; height: 48px; border-radius: 50%; background: ${color}1a; display: flex; align-items: center; justify-content: center; margin-bottom: 12px;">
                                    <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="${color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>
                                </div>
                                <span style="color: white; font-weight: 500; font-size: 1.05rem; margin-bottom: 4px;">${activeText}</span>
                                <span style="color: var(--text-muted); font-size: 0.85rem;">${subText}</span>
                            </div>
                        `;
                    }
                } else {
                    if (badge) {
                        badge.textContent = key === 'whatsapp' ? 'Awaiting Link' : 'Disconnected';
                        badge.className = 'int-status-badge disconnected';
                    }
                    // Don't overwrite content for WhatsApp or GitHub, let their specific UI handle it
                    if (key !== 'whatsapp' && key !== 'github' && content) {
                        content.innerHTML = `
                            <div style="padding: 20px; text-align: center; color: var(--text-muted);">
                                Click below to link your account.
                            </div>
                        `;
                    }
                }
            };

            updateCard(0, 'email', '#4285F4', 'Successfully Linked', 'Your Gmail account is actively syncing.');
            updateCard(1, 'telegram', '#00d2ff', 'Bot Active', 'Telegram bot is running and listening.');
            updateCard(2, 'whatsapp', '#25D366', 'Bridge Active', 'WhatsApp is securely connected.');
            updateCard(3, 'github', '#ffffff', 'Access Granted', 'Rafiq can access your GitHub repositories.');
            
            // Start WhatsApp Polling if needed
            if (status?.whatsapp?.enabled && status.whatsapp.status !== 'connected') {
                this.pollWhatsAppStatus();
            }

            const resetWaBtn = document.getElementById('reset-wa-btn');
            if (resetWaBtn) {
                resetWaBtn.onclick = () => this.resetWhatsAppSession();
            }
            
        } catch (e) {
            console.error("Failed to load integrations status", e);
        }
    }

    async startGoogleLogin() {
        try {
            const btn = document.getElementById('login-google-btn');
            const originalText = btn.innerHTML;
            btn.innerHTML = 'Opening Browser...';
            btn.disabled = true;

            const res = await fetch('/api/integrations/google/login', { method: 'POST' });
            const data = await res.json();
            
            if (data.status === 'started') {
                showToast(data.message, 'info'); // "Google Login flow started. Please check the browser window that just opened."
            }

            // Restore button after a few seconds assuming user is doing the auth flow
            setTimeout(() => {
                btn.innerHTML = originalText;
                btn.disabled = false;
            }, 5000);

        } catch (e) {
            showToast("Error starting Google Login: " + e.message, 'error');
        }
    }

    async updateMemoryStats() {
        try {
            const res = await fetch('/api/memory/stats');
            const stats = await res.json();
            const factsEl = document.getElementById('stat-facts');
            const interestsEl = document.getElementById('stat-interests');
            if (factsEl) factsEl.textContent = stats.facts || 0;
            if (interestsEl) interestsEl.textContent = stats.interests || 0;
        } catch (e) {
            console.error("Memory stats error", e);
        }
    }



    async pollWhatsAppStatus() {
        if (this.waPolling) return;
        this.waPolling = true;

        const qrContainer = document.getElementById('wa-qr-container');
        const initMsg = document.getElementById('wa-init-msg');
        const qrPlaceholder = document.getElementById('wa-qr-img-placeholder');
        const badge = document.getElementById('wa-status-badge');

        const poll = async () => {
            try {
                const res = await fetch('/api/integrations/whatsapp/qr');
                const data = await res.json();

                if (data.status === 'ready') {
                    badge.textContent = 'Connected';
                    badge.className = 'int-status-badge connected';
                    this.loadIntegrations(); // Refresh UI
                    this.waPolling = false;
                    return;
                }

                if (data.status === 'qr' && data.qr) {
                    initMsg.classList.add('hidden');
                    qrContainer.classList.remove('hidden');
                    
                    // Render QR if changed
                    if (this.lastWaQr !== data.qr) {
                        this.lastWaQr = data.qr;
                        qrPlaceholder.innerHTML = '';
                        const canvas = document.createElement('canvas');
                        qrPlaceholder.appendChild(canvas);
                        QRCode.toCanvas(canvas, data.qr, { width: 180, margin: 0 });
                    }
                }
                
                if (this.waPolling) setTimeout(poll, 3000);
            } catch (err) {
                console.error("WA Poll Error", err);
                if (this.waPolling) setTimeout(poll, 5000);
            }
        };

        poll();
    }

    async resetWhatsAppSession() {
        if (!confirm("This will wipe your WhatsApp session and require a fresh scan. Continue?")) return;
        try {
            const res = await fetch('/api/integrations/whatsapp/reset', { method: 'POST' });
            const data = await res.json();
            if (data.status === 'success') {
                showToast("Session wiped! Please restart Rafiq (stop and start the 'run' command) to generate a new code.", 'success');
                window.location.reload();
            }
        } catch (e) {
            showToast("Error: " + e.message, 'error');
        }
    }

    async clearMemory() {
        if (!confirm("Are you sure you want to clear ALL Rafiq's memory? This cannot be undone.")) return;
        
        try {
            const res = await fetch('/api/memory/clear/all', { method: 'DELETE' });
            const data = await res.json();
            if (data.status === 'success') {
                showToast(`Memory cleared! ${data.deleted_count} items forgotten.`, 'success');
                this.updateMemoryStats();
            }
        } catch (e) {
            showToast("Error clearing memory: " + e.message, 'error');
        }
    }

    async resetOnboarding() {
        if (!confirm("This will let you re-configure your connected services. Continue?")) return;
        
        try {
            // We need a specific endpoint to reset the ui_complete flag, 
            // but for now I'll just add it to complete_onboarding if we pass a reset=true?
            // Or better, add a new endpoint.
            const res = await fetch('/api/onboarding/reset', { method: 'POST' });
            const data = await res.json();
            if (data.status === 'success') {
                window.location.reload();
            }
        } catch (e) {
            showToast("Error resetting onboarding: " + e.message, 'error');
        }
    }

    injectIntelligenceControls() {
        const container = document.getElementById('intelligence-settings-container');
        const originalPanel = document.getElementById('model-settings-panel');
        
        if (originalPanel && container.children.length <= 1) {
            // Move model settings into the dashboard if not already there
            // Note: We might need to adjust classes to fit the new layout
            const content = originalPanel.cloneNode(true);
            content.classList.remove('hidden', 'settings-panel');
            content.style.position = 'relative';
            content.style.boxShadow = 'none';
            content.style.width = '100%';
            content.style.right = 'auto';
            content.style.top = 'auto';
            
            // Remove the header from the clone
            const header = content.querySelector('.panel-header');
            if (header) header.remove();

            container.innerHTML = '';
            container.appendChild(content);
            
            // Re-bind events for the cloned content if needed, 
            // or better yet, use event delegation in model-settings.js
            if (window.initializeModelSettings) {
                window.initializeModelSettings(container);
            }
        }
    }
}

// Global instance
window.settingsManager = new SettingsManager();
