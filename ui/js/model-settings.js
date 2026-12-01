/**
 * Rafiq Model Settings Logic
 * Handles model routing, API testing, and mode switching.
 */

const MODEL_LISTS = {
    groq: ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768", "gemma2-9b-it"],
    gemini: ["gemini-1.5-flash", "gemini-1.5-pro", "gemini-2.0-flash-exp"],
    openai: ["gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo"],
    anthropic: ["claude-3-5-sonnet-latest", "claude-3-opus-20240229", "claude-3-haiku-20240307"]
};

document.addEventListener('DOMContentLoaded', () => {
    const panel = document.getElementById('model-settings-panel');
    const overlay = document.getElementById('panel-overlay');
    const trigger = document.getElementById('model-settings-btn');
    const closeBtn = document.getElementById('close-panel-btn');
    const saveBtn = document.getElementById('save-model-config-btn');
    const testBtn = document.getElementById('test-api-btn');
    const modeBtns = document.querySelectorAll('.mode-btn');
    const providerTabs = document.querySelectorAll('.provider-tab');
    const apiModelSelect = document.getElementById('api-model-select');
    const localModelSelect = document.getElementById('local-model-select');
    const toggleKeyBtn = document.getElementById('toggle-key-visibility');
    const apiKeyInput = document.getElementById('api-key-input');

    // Legacy panel: its markup is no longer in index.html, so there is nothing to wire up.
    if (!panel) return;
    
    let currentProvider = 'groq';
    let currentConfig = null;

    // --- Panel Control ---
    const openPanel = async () => {
        panel.classList.remove('hidden');
        overlay.classList.remove('hidden');
        await loadConfig();
        await loadLocalModels();
    };

    const closePanel = () => {
        panel.classList.add('hidden');
        overlay.classList.add('hidden');
    };

    if (trigger) trigger.addEventListener('click', openPanel);
    if (closeBtn) closeBtn.addEventListener('click', closePanel);
    if (overlay) overlay.addEventListener('click', closePanel);

    // --- Load Data ---
    async function loadConfig() {
        try {
            const res = await fetch('/api/models/status');
            currentConfig = await res.json();
            renderConfig(currentConfig);
        } catch (err) {
            console.error("Failed to load model config:", err);
        }
    }

    async function loadLocalModels() {
        try {
            const res = await fetch('/api/models/local');
            const data = await res.json();
            if (data.models) {
                localModelSelect.innerHTML = data.models.map(m => 
                    `<option value="${m}" ${currentConfig?.local_model === m ? 'selected' : ''}>${m}</option>`
                ).join('');
            }
        } catch (err) {
            localModelSelect.innerHTML = '<option>Error loading models</option>';
        }
    }

    function renderConfig(config) {
        if (!config) return;

        // Mode
        modeBtns.forEach(btn => {
            btn.classList.toggle('active', btn.dataset.mode === config.mode);
        });
        updateSectionsVisibility(config.mode);

        // API
        currentProvider = config.api_provider || 'groq';
        updateProviderTabs();
        updateApiModelList();
        apiModelSelect.value = config.api_model;
        apiKeyInput.value = config.api_key || '';

        // Routing
        if (config.task_routing) {
            Object.entries(config.task_routing).forEach(([task, value]) => {
                setActiveToggle(task, value);
            });
        }
        
        // Badge in sidebar
        const badge = document.getElementById('model-mode-badge');
        if (badge) {
            badge.textContent = config.mode === 'local_only' ? 'LOC' : (config.mode === 'hybrid' ? 'HYB' : 'API');
            badge.classList.remove('hidden');
        }
    }

    // --- UI Interactions ---

    // Mode Switching
    modeBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            modeBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            updateSectionsVisibility(btn.dataset.mode);
        });
    });

    function updateSectionsVisibility(mode) {
        const routingSec = document.getElementById('task-routing-section');
        const apiSec = document.getElementById('api-model-section');
        const localSec = document.getElementById('local-model-section');

        if (mode === 'local_only') {
            routingSec.classList.add('hidden');
            apiSec.classList.add('hidden');
            localSec.classList.remove('hidden');
        } else if (mode === 'api_only') {
            routingSec.classList.add('hidden');
            apiSec.classList.remove('hidden');
            localSec.classList.add('hidden');
        } else {
            routingSec.classList.remove('hidden');
            apiSec.classList.remove('hidden');
            localSec.classList.remove('hidden');
        }
    }

    // Provider Tabs
    providerTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            currentProvider = tab.dataset.provider;
            updateProviderTabs();
            updateApiModelList();
        });
    });

    function updateProviderTabs() {
        providerTabs.forEach(t => {
            t.classList.toggle('active', t.dataset.provider === currentProvider);
        });
    }

    function updateApiModelList() {
        const models = MODEL_LISTS[currentProvider] || [];
        apiModelSelect.innerHTML = models.map(m => `<option value="${m}">${m}</option>`).join('');
    }

    // Task Toggles
    document.querySelectorAll('.toggle-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            setActiveToggle(btn.dataset.task, btn.dataset.value);
        });
    });

    function setActiveToggle(task, value) {
        document.querySelectorAll(`.toggle-btn[data-task="${task}"]`).forEach(b => b.classList.remove('active'));
        const targetBtn = document.querySelector(`.toggle-btn[data-task="${task}"][data-value="${value}"]`);
        if (targetBtn) targetBtn.classList.add('active');
    }

    // API Key Visibility
    if (toggleKeyBtn) {
        toggleKeyBtn.addEventListener('click', () => {
            const type = apiKeyInput.type === 'password' ? 'text' : 'password';
            apiKeyInput.type = type;
        });
    }

    // --- Actions ---

    // Test API
    if (testBtn) {
        testBtn.addEventListener('click', async () => {
            const testResult = document.getElementById('test-result');
            testResult.classList.remove('hidden', 'success', 'error');
            testResult.innerHTML = 'جارٍ الاختبار...';
            
            const payload = {
                provider: currentProvider,
                model: apiModelSelect.value,
                api_key: apiKeyInput.value
            };

            try {
                const res = await fetch('/api/models/test-api', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                const data = await res.json();
                
                if (data.success) {
                    testResult.classList.add('success');
                    testResult.innerHTML = `✅ متصل بنجاح! <br> الاستجابة: "${data.response}" <br> التأخير: ${data.latency_ms}ms`;
                } else {
                    testResult.classList.add('error');
                    testResult.innerHTML = `❌ فشل الاتصال: ${data.error}`;
                }
            } catch (err) {
                testResult.classList.add('error');
                testResult.innerHTML = `❌ حدث خطأ أثناء الاختبار.`;
            }
        });
    }

    // Save Config
    if (saveBtn) {
        saveBtn.addEventListener('click', async () => {
            saveBtn.disabled = true;
            saveBtn.innerHTML = 'جارٍ الحفظ...';

            const activeMode = document.querySelector('.mode-btn.active').dataset.mode;
            const taskRouting = {};
            document.querySelectorAll('.toggle-btn.active').forEach(btn => {
                taskRouting[btn.dataset.task] = btn.dataset.value;
            });

            const config = {
                mode: activeMode,
                local_model: localModelSelect.value,
                api_provider: currentProvider,
                api_model: apiModelSelect.value,
                api_key: apiKeyInput.value,
                task_routing: taskRouting
            };

            try {
                const res = await fetch('/api/models/config', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(config)
                });
                const data = await res.json();
                if (data.success) {
                    saveBtn.innerHTML = '✅ تم الحفظ';
                    setTimeout(() => {
                        saveBtn.disabled = false;
                        saveBtn.innerHTML = 'حفظ الإعدادات';
                        closePanel();
                        // Update Sidebar Badge
                        const badge = document.getElementById('model-mode-badge');
                        if (badge) {
                            badge.textContent = activeMode === 'local_only' ? 'LOC' : (activeMode === 'hybrid' ? 'HYB' : 'API');
                        }
                        // Refresh context stats with new model's context window
                        if (typeof refreshContextStats === 'function') refreshContextStats();
                    }, 1000);
                }
            } catch (err) {
                alert("Failed to save configuration");
                saveBtn.disabled = false;
                saveBtn.innerHTML = 'حفظ الإعدادات';
            }
        });
    }

    // Initial Load for Badge
    loadConfig();
});
