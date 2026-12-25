import { api } from './api.js';

const TRENDING_TOPICS = [
    { name: "AI Agents", icon: "robot", category: "AI" },
    { name: "LLMs", icon: "brain", category: "AI" },
    { name: "Cloud Native", icon: "cloud", category: "DevOps" },
    { name: "Cybersecurity", icon: "shield", category: "Security" },
    { name: "Data Science", icon: "chart", category: "Data" },
    { name: "Web Development", icon: "globe", category: "Web" },
    { name: "Robotics", icon: "cpu", category: "Hardware" },
    { name: "MLOps", icon: "settings", category: "AI" },
    { name: "Blockchain", icon: "link", category: "Web3" },
    { name: "IoT", icon: "wifi", category: "Hardware" },
    { name: "DevOps", icon: "terminal", category: "DevOps" },
    { name: "Mobile Dev", icon: "smartphone", category: "Mobile" },
    { name: "Game Dev", icon: "gamepad", category: "Gaming" },
    { name: "AR/VR", icon: "glasses", category: "Hardware" },
    { name: "Quantum", icon: "atom", category: "Science" },
    { name: "FinTech", icon: "dollar", category: "Finance" },
];

const ICONS = {
    robot: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4M8 16v2M16 16v2"/></svg>',
    brain: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9.5 2A5 5 0 0 1 12 7a5 5 0 0 1 2.5-5 5 5 0 0 1 0 10A5 5 0 0 1 12 7a5 5 0 0 1-2.5 5 5 5 0 0 1 0-10zM12 12v10"/></svg>',
    cloud: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.5 19c.5 0 1-.5 1-1s-.5-1-1-1a3 3 0 0 0-3-3h-1.5a3 3 0 0 0-3 3c-.5 0-1 .5-1 1s.5 1 1 1h8z"/></svg>',
    shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 20V10M12 20V4M6 20v-6"/></svg>',
    globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
    cpu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 9h6v6H9zM9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 15h3M1 9h3M1 15h3"/></svg>',
    settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    link: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
    wifi: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12.55a11 11 0 0 1 14.08 0M1.42 9a16 16 0 0 1 21.16 0M8.59 16a5 5 0 0 1 6.82 0M12 20h.01"/></svg>',
    terminal: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>',
    smartphone: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="2" width="14" height="20" rx="2" ry="2"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>',
    gamepad: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="15.5" cy="10" r="1"/><circle cx="18.5" cy="10" r="1"/><circle cx="15.5" cy="13" r="1"/><circle cx="18.5" cy="13" r="1"/></svg>',
    glasses: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="7" cy="12" r="3"/><circle cx="17" cy="12" r="3"/><path d="M10 12h4M4 12V7h16v5"/></svg>',
    atom: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="1"/><path d="M19.07 4.93a10 10 0 0 0-14.14 0M4.93 19.07a10 10 0 0 0 14.14 0M14 12c0 1.1-.9 2-2 2s-2-.9-2-2 2-2 2-2 2 .9 2 2z"/></svg>',
    dollar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>',
};

export class InterestsManager {
    constructor() {
        this.selected = [];
        this.loadFailed = false;
        this.allInterests = TRENDING_TOPICS.map(t => t.name);
        
        // DOM Elements
        this.modal = document.getElementById('interests-modal');
        this.btn = document.getElementById('interests-btn');
        this.closeBtn = document.getElementById('close-interests');
        this.saveBtn = document.getElementById('save-interests');
        this.searchField = document.getElementById('interest-search');
        this.suggestionsList = document.getElementById('search-suggestions');
        this.tagsContainer = document.getElementById('selected-interests');
        this.topicsGrid = document.getElementById('trending-topics');
        this.badge = document.getElementById('interests-count');
        
        // Config Elements
        this.topicsCountSlider = document.getElementById('topics-count-slider');
        this.topicsCountValue = document.getElementById('topics-count-value');

        this.init();
    }

    async init() {
        this.bindEvents();
        this.renderTrending();
        await this.load();
    }

    bindEvents() {
        this.btn.onclick = () => this.open();
        this.closeBtn.onclick = () => this.close();
        this.saveBtn.onclick = () => this.save();
        
        // Slider logic
        this.topicsCountSlider.oninput = (e) => {
            this.topicsCountValue.textContent = e.target.value;
        };
        
        // Close on click outside
        this.modal.onclick = (e) => {
            if (e.target === this.modal) this.close();
        };

        // Search logic
        this.searchField.oninput = (e) => this.handleSearch(e.target.value);
        
        // Hide suggestions on click away
        document.addEventListener('click', (e) => {
            if (!this.searchField.contains(e.target) && !this.suggestionsList.contains(e.target)) {
                this.suggestionsList.classList.add('hidden');
            }
        });
    }

    async load() {
        this.loadFailed = false;
        try {
            const data = await api.getInterests();
            // api.js returns the parsed body whatever the status was, so a
            // failed read arrives as an object without an interests list. It
            // used to render as "No interests selected", which is a claim about
            // what the user saved.
            if (!data || typeof data !== 'object' || !Array.isArray(data.interests)) {
                this.loadFailed = true;
                if (data && (data.error || data.detail)) console.error('Interests read problem:', data.error || data.detail);
                this.selected = [];
                this.renderSelected();
                this.updateBadge();
                return;
            }
            this.selected = data.interests;
            this.topicsCountSlider.value = data.max_topics || 20;
            this.topicsCountValue.textContent = this.topicsCountSlider.value;

            this.renderSelected();
            this.updateBadge();
            this.updateTopicCards();
        } catch (err) {
            console.error("Failed to load interests", err);
            this.loadFailed = true;
            this.selected = [];
            this.renderSelected();
            this.updateBadge();
        }
    }

    async save() {
        try {
            this.saveBtn.disabled = true;
            this.saveBtn.textContent = 'Saving...';

            const res = await api.saveInterests(this.selected, parseInt(this.topicsCountSlider.value));
            // The route answers 500 with a sentence when the file was not
            // written. api.js hands that body back instead of throwing, so the
            // panel used to say "Saved!" and close on a failed write.
            const saved = !!res && res.status === 'success' && !res.error;
            if (!saved) {
                if (res && (res.error || res.detail)) console.error('Interests save refused:', res.error || res.detail);
                showToast(
                    (res && typeof res.error === 'string' && res.error) ? res.error : 'Your interests were not saved. Try again.',
                    'error'
                );
                this.saveBtn.disabled = false;
                this.saveBtn.textContent = 'Save Interests';
                return;
            }

            this.saveBtn.textContent = 'Saved! ✓';
            setTimeout(() => {
                this.saveBtn.disabled = false;
                this.saveBtn.textContent = 'Save Interests';
                this.close();
            }, 800);

            this.updateBadge();
        } catch (err) {
            console.error('Interests save failed:', err);
            showToast("Your interests were not saved. Try again.", 'error');
            this.saveBtn.disabled = false;
            this.saveBtn.textContent = 'Save Interests';
        }
    }

    open() {
        this.modal.classList.remove('hidden');
        this.searchField.value = '';
        this.renderSelected();
        this.updateTopicCards();
    }

    close() {
        this.modal.classList.add('hidden');
    }

    handleSearch(query) {
        if (!query.trim()) {
            this.suggestionsList.classList.add('hidden');
            return;
        }

        const filtered = this.allInterests.filter(i => 
            i.toLowerCase().includes(query.toLowerCase()) && 
            !this.selected.includes(i)
        );

        if (filtered.length > 0) {
            this.suggestionsList.innerHTML = filtered.map(f => `
                <div class="suggestion-item" data-value="${f}">${f}</div>
            `).join('');
            
            this.suggestionsList.classList.remove('hidden');
            
            // Add click events to suggestions
            this.suggestionsList.querySelectorAll('.suggestion-item').forEach(item => {
                item.onclick = () => {
                    this.addInterest(item.dataset.value);
                    this.searchField.value = '';
                    this.suggestionsList.classList.add('hidden');
                };
            });
        } else {
            // Allow adding custom topic
            this.suggestionsList.innerHTML = `
                <div class="suggestion-item custom-topic" data-value="${query}">
                    Add custom topic: "<b>${query}</b>"
                </div>
            `;
            this.suggestionsList.classList.remove('hidden');
            this.suggestionsList.querySelector('.custom-topic').onclick = () => {
                this.addInterest(query);
                this.searchField.value = '';
                this.suggestionsList.classList.add('hidden');
            };
        }
    }

    addInterest(name) {
        const val = name.trim();
        if (val && !this.selected.includes(val)) {
            this.selected.push(val);
            this.renderSelected();
            this.updateTopicCards();
        }
    }

    removeInterest(name) {
        this.selected = this.selected.filter(i => i !== name);
        this.renderSelected();
        this.updateTopicCards();
    }

    renderSelected() {
        if (this.loadFailed) {
            this.tagsContainer.innerHTML = '<div class="empty-tags">Your interests could not be checked just now.</div>';
            return;
        }
        if (this.selected.length === 0) {
            this.tagsContainer.innerHTML = '<div class="empty-tags">No interests selected. Defaulting to AI.</div>';
            return;
        }

        this.tagsContainer.innerHTML = this.selected.map(s => `
            <div class="interest-tag">
                <span>${s}</span>
                <span class="remove-tag" data-value="${s}">×</span>
            </div>
        `).join('');

        this.tagsContainer.querySelectorAll('.remove-tag').forEach(btn => {
            btn.onclick = () => this.removeInterest(btn.dataset.value);
        });
    }

    renderTrending() {
        this.topicsGrid.innerHTML = TRENDING_TOPICS.map(t => `
            <div class="topic-card" data-name="${t.name}">
                <div class="topic-check">✓</div>
                <div class="topic-icon">${ICONS[t.icon] || ICONS.robot}</div>
                <div class="topic-name">${t.name}</div>
            </div>
        `).join('');

        this.topicsGrid.querySelectorAll('.topic-card').forEach(card => {
            card.onclick = () => {
                const name = card.dataset.name;
                if (this.selected.includes(name)) {
                    this.removeInterest(name);
                } else {
                    this.addInterest(name);
                }
            };
        });
    }

    updateTopicCards() {
        this.topicsGrid.querySelectorAll('.topic-card').forEach(card => {
            if (this.selected.includes(card.dataset.name)) {
                card.classList.add('selected');
            } else {
                card.classList.remove('selected');
            }
        });
    }

    updateBadge() {
        if (this.loadFailed) { this.badge.classList.add('hidden'); return; }
        const count = this.selected.length;
        if (count > 0) {
            this.badge.textContent = count;
            this.badge.classList.remove('hidden');
        } else {
            this.badge.classList.add('hidden');
        }
    }
}
