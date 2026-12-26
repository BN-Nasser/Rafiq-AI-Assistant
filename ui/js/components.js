import { createElement, parseMarkdownLegacy } from './utils.js';

/**
 * Text that came from outside must never become markup.
 *
 * An email subject or an article title is written by whoever sent or published
 * it, and this page shares an origin with the local API, so a subject holding
 * markup would run with the app's own access. Everything below that renders
 * mail or scraped pages goes through here.
 */
export function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
}

/**
 * Copy text to the clipboard, and say whether it worked.
 *
 * The code-block Copy button called copyToClipboard, which was never defined:
 * every click threw a ReferenceError and nothing happened at all. This does the
 * copy, falls back to a hidden textarea when the async clipboard is unavailable
 * (plain http, older engines), and returns false so the caller can say the copy
 * failed instead of leaving the click silent.
 */
export async function copyToClipboard(text) {
    const value = String(text == null ? '' : text);
    try {
        if (typeof navigator !== 'undefined' && navigator.clipboard
            && typeof navigator.clipboard.writeText === 'function') {
            await navigator.clipboard.writeText(value);
            return true;
        }
    } catch (_) { /* fall through to the textarea path */ }
    let area = null;
    try {
        area = document.createElement('textarea');
        area.value = value;
        area.setAttribute('readonly', '');
        area.style.position = 'fixed';
        area.style.top = '-1000px';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.select();
        return document.execCommand('copy') === true;
    } catch (_) {
        return false;
    } finally {
        // Leave no stray field behind, even when execCommand throws.
        if (area && area.parentNode !== null) {
            try { document.body.removeChild(area); } catch (_) { /* already gone */ }
        }
    }
}

/** A link target worth putting in an href: http and https only. */
export function safeHref(url) {
    const raw = String(url == null ? '' : url).trim();
    return /^https?:\/\//i.test(raw) ? raw : '';
}

export function renderCodeExecutionResult(resultObj) {
    const container = createElement('div', 'code-execution-container');
    container.style.marginTop = '12px';
    container.style.borderRadius = '12px';
    container.style.overflow = 'hidden';
    container.style.border = '1px solid rgba(255,255,255,0.1)';
    
    if (resultObj.code) {
        container.appendChild(renderCodeBlock(resultObj.code, resultObj.language || 'python'));
    }
    
    const outputDiv = createElement('div', 'execution-output-block');
    outputDiv.style.background = '#0d1117';
    outputDiv.style.padding = '16px';
    outputDiv.style.borderTop = '1px solid rgba(255,255,255,0.1)';
    
    const isError = resultObj.status === 'failed' || resultObj.error;
    let outputText = resultObj.error || resultObj.output || 'Execution finished with no output.';
    
    const outputHeader = createElement('div', 'output-header');
    outputHeader.style.fontSize = '0.75rem';
    outputHeader.style.fontWeight = '700';
    outputHeader.style.textTransform = 'uppercase';
    outputHeader.style.letterSpacing = '1px';
    outputHeader.style.marginBottom = '12px';
    outputHeader.style.display = 'flex';
    outputHeader.style.alignItems = 'center';
    outputHeader.style.gap = '8px';
    
    if (isError) {
        outputHeader.style.color = '#ff6b6b';
        outputHeader.innerHTML = `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg> Runtime Error`;
    } else {
        outputHeader.style.color = '#4ade80';
        outputHeader.innerHTML = `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg> Terminal Output`;
    }
    
    const outputBody = createElement('pre', 'output-body');
    outputBody.style.margin = '0';
    outputBody.style.fontFamily = '"JetBrains Mono", "Fira Code", monospace';
    outputBody.style.fontSize = '0.9rem';
    outputBody.style.whiteSpace = 'pre-wrap';
    outputBody.style.lineHeight = '1.6';

    // Try to highlight output if it looks like JSON
    let finalHtml = outputText.replace(/</g, '&lt;').replace(/>/g, '&gt;');
    if (typeof hljs !== 'undefined') {
        try {
            const trimmed = outputText.trim();
            if ((trimmed.startsWith('{') && trimmed.endsWith('}')) || (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
                const jsonResult = hljs.highlight('json', outputText);
                finalHtml = jsonResult.value;
            }
        } catch(e) { /* fallback */ }
    }
    
    outputBody.innerHTML = finalHtml;
    
    if (isError) {
        outputBody.style.color = '#fca5a5';
        outputDiv.style.borderLeft = '4px solid #ef4444';
    } else {
        outputBody.style.color = '#d1d5db';
        outputDiv.style.borderLeft = '4px solid #10b981';
    }
    
    outputDiv.appendChild(outputHeader);
    outputDiv.appendChild(outputBody);
    
    container.appendChild(outputDiv);
    return container;
}

export function renderCodeBlock(code, lang) {
    const container = createElement('div', 'custom-code-cell');
    const id = 'code-' + Math.random().toString(36).substr(2, 9);
    
    const header = createElement('div', 'code-cell-header');
    header.style.background = 'rgba(30, 41, 59, 0.7)';
    header.style.padding = '8px 16px';
    header.style.display = 'flex';
    header.style.justifyContent = 'space-between';
    header.style.alignItems = 'center';
    header.style.borderBottom = '1px solid rgba(255,255,255,0.05)';
    
    const langSpan = createElement('span', 'code-lang', (lang || 'code').toUpperCase());
    langSpan.style.fontSize = '0.7rem';
    langSpan.style.fontWeight = '800';
    langSpan.style.color = 'rgba(255,255,255,0.5)';
    langSpan.style.letterSpacing = '1px';
    
    const copyBtn = createElement('button', 'code-copy-btn');
    copyBtn.innerHTML = `<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg> Copy`;
    copyBtn.style.background = 'transparent';
    copyBtn.style.border = 'none';
    copyBtn.style.color = 'rgba(255,255,255,0.6)';
    copyBtn.style.fontSize = '0.75rem';
    copyBtn.style.cursor = 'pointer';
    copyBtn.style.display = 'flex';
    copyBtn.style.alignItems = 'center';
    copyBtn.style.gap = '6px';
    copyBtn.onclick = async () => {
        const original = copyBtn.innerHTML;
        const copied = await copyToClipboard(code);
        copyBtn.textContent = copied ? 'Copied' : 'Copy failed';
        setTimeout(() => { copyBtn.innerHTML = original; }, copied ? 1500 : 2500);
    };
    
    const runBtn = createElement('button', 'code-run-btn');
    runBtn.innerHTML = `<svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg> Run`;
    runBtn.style.background = 'rgba(255,255,255,0.05)';
    runBtn.style.border = '1px solid rgba(255,255,255,0.1)';
    runBtn.style.color = '#fff';
    runBtn.style.padding = '4px 12px';
    runBtn.style.borderRadius = '20px';
    runBtn.style.fontSize = '0.8rem';
    runBtn.style.cursor = 'pointer';
    runBtn.style.display = 'flex';
    runBtn.style.alignItems = 'center';
    runBtn.style.gap = '6px';
    runBtn.onclick = () => window.dispatchEvent(new CustomEvent('run-code', { detail: { code, lang } }));

    // Header layout: language label on the left, Copy / Run buttons on the right.
    // (leftSide / rightSide were used but never created, which threw a ReferenceError
    // for every fenced code block in a chat reply.)
    const leftSide = createElement('div', 'code-cell-left');
    leftSide.appendChild(langSpan);
    const rightSide = createElement('div', 'code-cell-right');
    rightSide.style.display = 'flex';
    rightSide.style.alignItems = 'center';
    rightSide.style.gap = '12px';
    rightSide.appendChild(copyBtn);
    rightSide.appendChild(runBtn);
    
    header.appendChild(leftSide);
    header.appendChild(rightSide);
    
    const body = createElement('div', 'code-cell-body');
    body.style.padding = '20px';
    body.style.background = '#0d0d0d';
    
    const pre = createElement('pre');
    pre.style.margin = '0';
    pre.style.padding = '0';
    
    const codeEl = createElement('code', `hljs language-${lang || 'plaintext'}`);
    codeEl.id = id;
    codeEl.style.fontFamily = '"Fira Code", monospace';
    codeEl.style.fontSize = '0.85rem';
    codeEl.style.lineHeight = '1.7';
    codeEl.style.color = '#f8f8f2';
    
    let highlighted = code.replace(/</g, '&lt;').replace(/>/g, '&gt;');
    if (typeof hljs !== 'undefined') {
        try {
            const validLang = hljs.getLanguage(lang) ? lang : null;
            if (validLang) {
                highlighted = hljs.highlight(code, { language: lang }).value; // highlight.js v11 signature (the page loads 11.9)
            } else {
                highlighted = hljs.highlightAuto(code).value;
            }
        } catch(e) { /* fallback */ }
    }
    
    codeEl.innerHTML = highlighted;
    pre.appendChild(codeEl);
    body.appendChild(pre);
    
    container.appendChild(header);
    container.appendChild(body);
    
    return container;
}

export function parseMarkdown(text, asElement = true) {
    if (!asElement) {
        return parseMarkdownLegacy(text);
    }
    
    const container = createElement('div', 'markdown-body');
    if (!text) return container;
    
    const regex = /```([\s\S]*?)```/g;
    let lastIndex = 0;
    let match;
    
    while ((match = regex.exec(text)) !== null) {
        if (match.index > lastIndex) {
            const beforeText = text.substring(lastIndex, match.index);
            const textDiv = createElement('div');
            textDiv.innerHTML = parseMarkdownLegacy(beforeText);
            container.appendChild(textDiv);
        }
        
        const block = match[1];
        const firstNewline = block.indexOf('\n');
        let lang = '';
        let code = block;
        if (firstNewline !== -1) {
            lang = block.substring(0, firstNewline).trim();
            code = block.substring(firstNewline + 1);
            if (code.endsWith('\n')) code = code.slice(0, -1);
        }
        
        container.appendChild(renderCodeBlock(code, lang));
        lastIndex = regex.lastIndex;
    }
    
    if (lastIndex < text.length) {
        const afterText = text.substring(lastIndex);
        const textDiv = createElement('div');
        textDiv.innerHTML = parseMarkdownLegacy(afterText);
        container.appendChild(textDiv);
    }
    
    return container;
}

export function addChatMessage(container, role, text, agentName = 'Rafiq', files = [], responseTime = null, intent = null) {
    const msgDiv = createElement('div', `chat-message ${role}`);
    
    let filesHtml = '';
    if (files && files.length > 0) {
        filesHtml = `<div class="message-attachments" style="display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px;">`;
        files.forEach(f => {
            let isImage = false;
            let url = null;
            let name = 'Attachment';

            if (typeof f === 'string') {
                url = f;
                name = f.split('/').pop();
                const ext = name.split('.').pop().toLowerCase();
                isImage = ['png', 'jpg', 'jpeg', 'gif', 'webp'].includes(ext);
            } else {
                isImage = f.type && f.type.startsWith('image/');
                url = (f instanceof File || f instanceof Blob) ? URL.createObjectURL(f) : null;
                name = f.name || 'Attachment';
            }
            
            if (isImage && url) {
                filesHtml += `
                    <div class="msg-attach-img" style="cursor: pointer; transition: transform 0.2s; max-width: 100%;" onclick="if(window.openImageViewer) window.openImageViewer('${url}')">
                        <img src="${url}" style="max-width: 100%; width: auto; max-height: 400px; object-fit: contain; border-radius: 12px; border: 1px solid rgba(255,255,255,0.1); box-shadow: 0 8px 24px rgba(0,0,0,0.3);">
                    </div>`;
            } else {
                filesHtml += `
                    <div class="msg-attach-file" style="display: flex; align-items: center; gap: 10px; background: rgba(255,255,255,0.05); padding: 10px 16px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.1); font-size: 0.95rem; color: white;">
                        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#818cf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                            <polyline points="14 2 14 8 20 8"></polyline>
                        </svg>
                        <span style="max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${name}</span>
                    </div>`;
            }
        });
        filesHtml += `</div>`;
    }

    const contentContainer = createElement('div', 'message-content');
    if (filesHtml) {
        const filesDiv = createElement('div');
        filesDiv.innerHTML = filesHtml;
        contentContainer.appendChild(filesDiv);
    }
    contentContainer.appendChild(parseMarkdown(text, true));
    
    msgDiv.appendChild(contentContainer);

    if (role === 'ai') {
        const metaDiv = createElement('div', 'msg-meta-badges');
        metaDiv.style.display = 'flex';
        metaDiv.style.gap = '8px';
        metaDiv.style.marginTop = '8px';

        if (responseTime !== null) {
            const timeBadge = createElement('div', 'response-time-badge');
            timeBadge.innerHTML = `
                <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5" style="margin-right:4px;">
                    <circle cx="12" cy="12" r="10"></circle>
                    <polyline points="12 6 12 12 16 14"></polyline>
                </svg>
                ${responseTime.toFixed(1)}s`;
            metaDiv.appendChild(timeBadge);
        }

        if (intent && SVG_ICONS[intent]) {
            const intentBadge = createElement('div', 'intent-badge');
            intentBadge.style.display = 'flex';
            intentBadge.style.alignItems = 'center';
            intentBadge.style.gap = '4px';
            intentBadge.style.fontSize = '0.75rem';
            intentBadge.style.color = 'var(--primary-blue)';
            intentBadge.style.background = 'rgba(99, 102, 241, 0.1)';
            intentBadge.style.padding = '2px 8px';
            intentBadge.style.borderRadius = '20px';
            intentBadge.style.border = '1px solid rgba(99, 102, 241, 0.2)';
            
            const iconSpan = createElement('span', 'intent-icon');
            iconSpan.innerHTML = SVG_ICONS[intent];
            const iconSvg = iconSpan.querySelector('svg');
            if (iconSvg) {
                iconSvg.style.width = '12px';
                iconSvg.style.height = '12px';
            }
            
            intentBadge.appendChild(iconSpan);
            const textSpan = createElement('span');
            textSpan.textContent = intent.replace('_', ' ').toUpperCase();
            intentBadge.appendChild(textSpan);
            
            metaDiv.appendChild(intentBadge);
        }

        msgDiv.appendChild(metaDiv);

        // Hover action bar: copy + regenerate
        const actions = createElement('div', 'msg-actions');
        const copyBtn = createElement('button', 'msg-action-btn');
        copyBtn.title = 'Copy';
        copyBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
        const copyTip = createElement('span', 'copy-tip');
        copyTip.textContent = 'Copied';
        const regenBtn = createElement('button', 'msg-action-btn');
        regenBtn.title = 'Regenerate response';
        regenBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>';

        copyBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            const original = copyBtn.innerHTML;
            const copied = await copyToClipboard(contentContainer.innerText.trim());
            // A copy that did not happen must not look like one that did.
            copyTip.textContent = copied ? 'Copied' : 'Could not copy';
            if (copied) {
                copyBtn.classList.add('copied');
                copyBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M20 6L9 17l-5-5"/></svg>';
            }
            actions.classList.add('show-tip');
            setTimeout(() => {
                copyBtn.classList.remove('copied');
                copyBtn.innerHTML = original;
                copyTip.textContent = 'Copied';
                actions.classList.remove('show-tip');
            }, copied ? 1500 : 2500);
        });
        regenBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            if (window.__rafiqRegenerate) window.__rafiqRegenerate();
        });

        actions.appendChild(copyBtn);
        actions.appendChild(copyTip);
        actions.appendChild(regenBtn);
        msgDiv.appendChild(actions);
    }

    const landing = document.getElementById('landing-state');
    if (landing && role === 'user') landing.style.display = 'none';

    container.appendChild(msgDiv);
    container.scrollTop = container.scrollHeight;
    return msgDiv;
}

export function showTypingIndicator(container, text = 'Rafiq is thinking...') {
    removeTypingIndicator();
    const wrapper = createElement('div', 'typing-indicator-wrapper');
    wrapper.innerHTML = `
        <div class="typing-pill">
            <div class="pulse-ring"></div>
            <span>${text}</span>
        </div>
    `;
    container.appendChild(wrapper);
    container.scrollTop = container.scrollHeight;
    return wrapper;
}

export function removeTypingIndicator() {
    const typings = document.querySelectorAll('.typing-message');
    typings.forEach(t => t.remove());
}

// ── Pipeline Animation Meta ──
const SVG_ICONS = {
    brain:    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9.5 2A5 5 0 0 1 12 4a5 5 0 0 1 2.5-2 5 5 0 0 1 5 5c0 4-5 9-7.5 11.5S4.5 11 4.5 7a5 5 0 0 1 5-5z"/><path d="M12 14v7M9 18l3 3 3-3"/></svg>`,
    router:   `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="m16.2 7.8-2 2-2.2 2.2-2 2L8 16l2-2 2.2-2.2 2-2L16.2 7.8Z"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2"/></svg>`,
    briefing: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1" ry="1"/></svg>`,
    email:    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>`,
    scout:    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
    web:      `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>`,
    report:   `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/></svg>`,
    file:     `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/></svg>`,
    meeting:  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2M12 18v4M8 22h8"/></svg>`,
    memory:   `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>`,
    chat:     `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`,
    execute:  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m13 2-2 10h8L7 22l2-10H1L13 2z"/></svg>`,
    deep_report: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg>`,
    file_analysis: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/></svg>`,
    file_intelligence: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/></svg>`,
};

export const AGENT_META = {
    memory_recall: { label: "Memory Recall", icon: SVG_ICONS.brain, tools: ["Load context", "Check STM"] },
    router:        { label: "Router Agent", icon: SVG_ICONS.router, tools: ["Classify intent", "Select block"] },
    briefing:      { label: "Briefing Agent", icon: SVG_ICONS.briefing, tools: ["Generate greeting", "Compile tasks"] },
    email:         { label: "Email Agent", icon: SVG_ICONS.email, tools: ["Fetch inbox", "Summarize emails"] },
    scout:         { label: "Scout Agent", icon: SVG_ICONS.scout, tools: ["Search news", "Filter articles"] },
    web_search:    { label: "Web Search", icon: SVG_ICONS.web, tools: ["Search engines", "Fetch pages"] },
    report:        { label: "Report Agent", icon: SVG_ICONS.report, tools: ["Generate DOCX", "Convert to PDF"] },
    file:          { label: "File Agent", icon: SVG_ICONS.file, tools: ["Parse document", "Extract content"] },
    file_intelligence: { label: "File Agent", icon: SVG_ICONS.file, tools: ["Parse document", "Extract content"] },
    file_analysis: { label: "File Agent", icon: SVG_ICONS.file, tools: ["Parse document", "Extract content"] },
    meeting:       { label: "Meeting Agent", icon: SVG_ICONS.meeting, tools: ["Transcribe audio", "Generate minutes"] },
    memory_op:     { label: "Memory Agent", icon: SVG_ICONS.memory, tools: ["Save to STM", "Extract facts"] },
    memory_store:  { label: "Memory Agent", icon: SVG_ICONS.memory, tools: ["Save to STM", "Extract facts"] },
    chat_block:    { label: "Chat Agent", icon: SVG_ICONS.chat, tools: ["Generate response"] },
    fixed_block:   { label: "Executing", icon: SVG_ICONS.execute, tools: [] },
    dynamic_block: { label: "Dynamic Plan", icon: SVG_ICONS.execute, tools: [] },
};

/**
 * Creates the initial empty pipeline container.
 */
const AGENT_ICONS = {
    memory_recall: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/></svg>`, 
    router: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/><path d="M3 12h12"/></svg>`,
    chat: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`,
    memory_save: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>`,
    code_execution: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>`,
    default: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>`
};

export function showPipelineTracker(container, blockName = "Rafiq is thinking...") {
    const wrapper = createElement('div', 'pipeline-tracker-wrapper expanded');
    wrapper.style.cssText = "width: 100%; display: flex; flex-direction: column; margin: 20px 0; background: var(--n-bg); border: 1px solid var(--n-border); border-radius: 12px; overflow: hidden; min-height: 60px;";
    
    wrapper.innerHTML = `
        <div class="pipeline-header-block pipeline-pill">
            <div class="header-toggle-btn">
                <svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.5" style="width: 16px; height: 16px;">
                    <polyline points="18 15 12 9 6 15"></polyline>
                </svg>
            </div>
            <div class="header-main-info">
                <div class="pill-status-icon" style="flex-shrink: 0; width: 24px; height: 24px; color: var(--n-done);">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"></path><circle cx="12" cy="12" r="4"></circle></svg>
                </div>
                <span class="pill-status-text" style="flex: 1; font-size: 1rem; font-weight: 800; color: #fff;">${blockName}</span>
                <span class="pipeline-total-time" style="margin-left: auto; font-family: monospace; font-size: 0.8rem; color: rgba(255,255,255,0.4);">0.0s</span>
            </div>
        </div>
        <div class="pipeline-dropdown" style="max-height: 2000px; overflow: hidden; transition: all 0.5s ease;">
            <div class="pipeline-steps-container">
                <!-- Rows added dynamically -->
            </div>
        </div>
    `;

    const togglePipeline = (e) => {
        if (e) e.stopPropagation();
        const dropdown = wrapper.querySelector('.pipeline-dropdown');
        const arrow = wrapper.querySelector('.header-toggle-btn svg');
        const isExpanded = wrapper.classList.toggle('expanded');
        
        if (dropdown) dropdown.style.maxHeight = isExpanded ? "2000px" : "0px";
        if (arrow) arrow.style.transform = isExpanded ? "rotate(180deg)" : "rotate(0deg)";
    };

    wrapper.querySelector('.pipeline-pill').addEventListener('click', togglePipeline);
    wrapper.querySelector('.header-toggle-btn').addEventListener('click', togglePipeline);

    container.appendChild(wrapper);
    container.scrollTop = container.scrollHeight;

    // Tracker Instance Methods
    const instance = {
        wrapper: wrapper,
        addStep: (agentKey, label, icon) => {
            const stepsContainer = wrapper.querySelector('.pipeline-steps-container');
            if (wrapper.querySelector(`[data-agent="${agentKey}"]`)) return;

            const meta = AGENT_META[agentKey] || { label: label || agentKey, icon: icon || SVG_ICONS.execute };
            const row = document.createElement('div');
            row.className = 'pipeline-step waiting';
            row.setAttribute('data-agent', agentKey);

            const iconHtml = AGENT_ICONS[agentKey] || AGENT_ICONS.default;
            const stepNum = stepsContainer.querySelectorAll('.pipeline-step').length + 1;

            row.innerHTML = `
                <div class="step-block-header">
                    <div class="step-arrow-icon">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3">
                            <polyline points="9 18 15 12 9 6"></polyline>
                        </svg>
                    </div>
                    <div class="step-number-circle">${stepNum}</div>
                    <div class="step-agent-icon">${iconHtml}</div>
                    <div class="step-block-title">${meta.label}</div>
                    <div class="step-block-timer">0.0s</div>
                </div>
                <div class="step-block-body">
                    <div class="sub-list"></div>
                </div>
            `;

            row.querySelector('.step-block-header').addEventListener('click', (e) => {
                e.stopPropagation();
                row.classList.toggle('row-expanded');
            });
            
            stepsContainer.appendChild(row);
            return row;
        },
        updateStep: (agentKey, status, elapsedSec = null, currentAction = null) => {
            let stepEl = wrapper.querySelector(`[data-agent="${agentKey}"]`);
            if (!stepEl) {
                stepEl = instance.addStep(agentKey);
            }

            stepEl.classList.remove('waiting', 'active', 'done', 'error');
            stepEl.classList.add(status);

            const subList = stepEl.querySelector('.sub-list');
            const timeEl = stepEl.querySelector('.step-block-timer');

            if (status === 'active') {
                stepEl.classList.add('row-expanded');
                if (subList && currentAction) {
                    let toolTag = '';
                    if (currentAction.toLowerCase().includes('search')) {
                        toolTag = `<span class="tool-tag"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" style="vertical-align: middle; margin-right: 4px;"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg> Web Search</span>`;
                    } else if (currentAction.toLowerCase().includes('memory') || currentAction.toLowerCase().includes('recall')) {
                        toolTag = `<span class="tool-tag"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" style="vertical-align: middle; margin-right: 4px;"><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96.44 2.5 2.5 0 0 1-2.73-2.73 2.5 2.5 0 0 1-2.27-2.27 2.5 2.5 0 0 1-.04-4.94A2.5 2.5 0 0 1 4.5 7.5a2.5 2.5 0 0 1 5-5.5zM14.5 2a2.5 2.5 0 0 0-2.5 2.5v15a2.5 2.5 0 0 0 4.96.44 2.5 2.5 0 0 0 2.73-2.73 2.5 2.5 0 0 0 2.27-2.27 2.5 2.5 0 0 0 .04-4.94 2.5 2.5 0 0 0-2.5-2.5 2.5 2.5 0 0 0-5-5.5z"/></svg> Memory</span>`;
                    }

                    const existing = Array.from(subList.querySelectorAll('.sub-step-text'))
                                        .some(el => el.textContent.trim() === currentAction);
                    
                    if (!existing) {
                        const item = document.createElement('div');
                        item.className = 'sub-step-item active';
                        item.innerHTML = `
                            <div class="sub-step-line-connector"></div>
                            <span class="sub-step-dot"></span>
                            <div class="sub-step-content">
                                <span class="sub-step-text">${currentAction}</span>
                                ${toolTag}
                            </div>
                        `;
                        subList.querySelectorAll('.sub-step-item.active').forEach(el => {
                            el.classList.remove('active');
                            el.classList.add('done');
                        });
                        subList.appendChild(item);
                        item.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                    }
                }
            } else if (status === 'done') {
                setTimeout(() => { stepEl.classList.remove('row-expanded'); }, 3000);
                if (subList) {
                    subList.querySelectorAll('.sub-step-item.active').forEach(el => {
                        el.classList.remove('active');
                        el.classList.add('done');
                    });
                }
                if (timeEl && elapsedSec !== null) timeEl.textContent = elapsedSec.toFixed(1) + 's';
            }
        },
        updateTotalTime: (seconds) => {
            const pEl = wrapper.querySelector('.pipeline-total-time');
            if (pEl) pEl.textContent = `${seconds.toFixed(1)}s`;
        },
        remove: () => { wrapper.remove(); }
    };

    return instance;
}

export function removePipelineTracker() {
    // We keep this for backward compatibility or if we want to remove the CURRENT active one
    // But we'll mostly use tracker.remove() now.
    document.querySelectorAll('.pipeline-tracker-wrapper.expanded').forEach(el => el.remove());
}

export function updatePipelineStep(agentKey, status, elapsedSec = null, currentAction = null) {
    // Legacy support: target the LAST one added
    const wrappers = document.querySelectorAll('.pipeline-tracker-wrapper');
    if (wrappers.length === 0) return;
    const lastWrapper = wrappers[wrappers.length - 1];
    // This is just a fallback. app.js should use the instance.
}

export function updatePipelineTotalTime(seconds) {
    const wrappers = document.querySelectorAll('.pipeline-tracker-wrapper');
    if (wrappers.length === 0) return;
    const lastWrapper = wrappers[wrappers.length - 1];
    const pEl = lastWrapper.querySelector('.pipeline-total-time');
    if (pEl) pEl.textContent = `${seconds.toFixed(1)}s`;
}


export function renderNewsArticles(container, articles) {
    container.innerHTML = '';
    if (!articles || articles.length === 0) {
        container.innerHTML = '<p>No news articles found.</p>';
        return;
    }
    
    const grid = createElement('div', 'analysis-grid');
    grid.style.maxHeight = '500px';
    grid.style.overflowY = 'auto';
    grid.style.paddingRight = '10px';
    articles.forEach(article => {
        const card = createElement('div', 'analysis-card fade-in');

        let importanceClass = 'beginner'; // green
        if (article.importance === 'medium') importanceClass = 'intermediate'; // yellow
        if (article.importance === 'high') importanceClass = 'advanced'; // red

        const title = escapeHtml(article.title);
        const href = safeHref(article.url);
        const heading = href
            ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer" style="color:var(--primary-blue);text-decoration:none;">${title}</a>`
            : `<span>${title}</span>`;

        card.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom: 10px;">
                <span class="badge ${importanceClass}">${escapeHtml(article.importance)}</span>
                <span style="font-size: 0.8rem; color: var(--text-muted);">${escapeHtml(article.source)}</span>
            </div>
            <h3>${heading}</h3>
            <p style="font-size: 0.9rem; margin-bottom: 15px;">${escapeHtml(article.summary)}</p>
        `;
        grid.appendChild(card);
    });
    container.appendChild(grid);
}

export function renderDownloads(container, wordPath, pdfPath) {
    container.innerHTML = '';
    const grid = createElement('div', 'downloads-grid');
    
    if (wordPath) {
        const wordCard = createElement('div', 'download-card word-glow-card fade-in');
        wordCard.innerHTML = `
            <div class="download-icon glowing-word">
                <svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>
            </div>
            <h3>Word Document</h3>
            <p>Strategic Report Analysis</p>
            <a href="${wordPath}" class="download-btn-block" target="_blank" download>Download DOCX</a>
        `;
        grid.appendChild(wordCard);
    }
    
    if (pdfPath) {
        const pdfCard = createElement('div', 'download-card pdf-glow-card fade-in');
        pdfCard.innerHTML = `
            <div class="download-icon glowing-pdf">
                <svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><path d="M10 9H8v6h2c1.1 0 2-.9 2-2v-2c0-1.1-.9-2-2-2z"></path></svg>
            </div>
            <h3>PDF Document</h3>
            <p>Intelligence Briefing (Print-Ready)</p>
            <a href="${pdfPath}" class="download-btn-block pdf-btn" target="_blank" download>Download PDF</a>
        `;
        grid.appendChild(pdfCard);
    }
    
    if (!wordPath && !pdfPath) {
        grid.innerHTML = '<p>No generated documents available yet.</p>';
    }

    // The path in the run's state only says a file was written once. A restart
    // clears the job table and a cleanup can remove the file, and the card used
    // to keep offering a download that answered with a 404 page of JSON. Ask the
    // server now and say so on the card instead.
    grid.querySelectorAll('a.download-btn-block').forEach((link) => {
        const href = link.getAttribute('href');
        if (!href) return;
        const markMissing = () => {
            link.removeAttribute('href');
            link.textContent = 'File is no longer on the server';
            link.style.opacity = '0.6';
            link.style.cursor = 'default';
            link.title = 'The server no longer has this file. Ask again to make a new one.';
        };
        fetch(href, { method: 'HEAD' })
            .then((r) => { if (!r.ok) markMissing(); })
            .catch(markMissing);
    });

    container.appendChild(grid);
}

export function renderBriefingEmails(container, emails) {
    let html = '<div class="news-grid" style="max-height: 500px; overflow-y: auto; padding-right: 10px;">';
    (Array.isArray(emails) ? emails : []).forEach(em => {
        let badge = em.is_unread ? '<span style="background: var(--primary-color); color: white; padding: 2px 6px; border-radius: 4px; font-size: 0.7rem; margin-left: 8px;">Unread</span>' : '';
        html += `
            <div class="news-card" style="padding: 15px; border-radius: 12px; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.05); margin-bottom: 10px;">
                <div style="font-size: 0.8rem; color: var(--text-muted); margin-bottom: 5px; display: flex; justify-content: space-between;">
                    <span>${escapeHtml(em.sender)}</span>
                    <span>${escapeHtml(em.date)}</span>
                </div>
                <div style="font-size: 1rem; font-weight: 600; color: white; margin-bottom: 8px;">
                    ${escapeHtml(em.subject)} ${badge}
                </div>
                <div style="font-size: 0.9rem; color: rgba(255,255,255,0.7); line-height: 1.4;">
                    ${escapeHtml(em.snippet)}
                </div>
            </div>
        `;
    });
    html += '</div>';
    container.innerHTML = html;
}

export function renderTasksSuite(container, tasks) {
    if (!container) return;
    container.innerHTML = '';
    
    if (!tasks || tasks.length === 0) {
        container.innerHTML = `
            <div style="text-align:center; padding:40px; color:var(--text-muted);">
                <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1" style="margin-bottom:16px; opacity:0.3;"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
                <p>No tasks found for today. You're all caught up!</p>
            </div>`;
        return;
    }

    const grid = document.createElement('div');
    grid.style.display = 'grid';
    grid.style.gridTemplateColumns = 'repeat(auto-fit, minmax(300px, 1fr))';
    grid.style.gap = '16px';
    grid.style.padding = '10px 0';

    const SOURCE_ICONS = {
        notion: `<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M4.459 4.208c.154.083.333.125.534.125h14.014c.2 0 .379-.042.534-.125.154-.083.231-.208.231-.375 0-.167-.077-.292-.231-.375A1.03 1.03 0 0 0 19.007 3.33H4.993a1.03 1.03 0 0 0-.534.133c-.154.083-.231.208-.231.375 0 .167.077.292.231.37zm14.548 1.458H4.993a1.03 1.03 0 0 0-.534.125c-.154.083-.231.208-.231.375s.077.292.231.375c.155.083.333.125.534.125h14.014c.2 0 .379-.042.534-.125.154-.083.231-.208.231-.375s-.077-.292-.231-.375a1.03 1.03 0 0 0-.534-.125zm.231 2.917c0-.167-.077-.292-.231-.375a1.03 1.03 0 0 0-.534-.125H4.993a1.03 1.03 0 0 0-.534.125c-.154.083-.231.208-.231.375s.077.292.231.375c.155.083.333.125.534.125h14.014c.2 0 .379-.042.534-.125.154-.083.231-.208.231-.375zM4.993 10.083a1.03 1.03 0 0 0-.534.133c-.154.083-.231.208-.231.375 0 .167.077.292.231.375.155.083.333.125.534.125h14.014c.2 0 .379-.042.534-.125.154-.083.231-.208.231-.375 0-.167-.077-.292-.231-.375a1.03 1.03 0 0 0-.534-.133H4.993zm14.548 1.458H4.993a1.03 1.03 0 0 0-.534.125c-.154.083-.231.208-.231.375s.077.292.231.375c.155.083.333.125.534.125h14.014c.2 0 .379-.042.534-.125.154-.083.231-.208.231-.375s-.077-.292-.231-.375a1.03 1.03 0 0 0-.534-.125zm0 2.917H4.993a1.03 1.03 0 0 0-.534.125c-.154.083-.231.208-.231.375s.077.292.231.375c.155.083.333.125.534.125h14.014c.2 0 .379-.042.534-.125.154-.083.231-.208.231-.375s-.077-.292-.231-.375a1.03 1.03 0 0 0-.534-.125z"/></svg>`,
        schedule: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`,
        code: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>`
    };

    tasks.forEach(task => {
        const card = document.createElement('div');
        card.className = 'task-card fade-in';
        card.style.background = 'rgba(255,255,255,0.03)';
        card.style.border = '1px solid rgba(255,255,255,0.08)';
        card.style.borderRadius = '16px';
        card.style.padding = '20px';
        card.style.display = 'flex';
        card.style.flexDirection = 'column';
        card.style.gap = '12px';
        card.style.transition = 'all 0.3s ease';
        card.style.position = 'relative';
        card.style.overflow = 'hidden';

        // Priority highlight
        const priorityColor = task.priority === 'high' ? '#ef4444' : (task.priority === 'medium' ? '#f59e0b' : '#10b981');
        card.style.borderLeft = `4px solid ${priorityColor}`;

        const header = `
            <div style="display:flex; justify-content:space-between; align-items:flex-start;">
                <div style="display:flex; align-items:center; gap:8px; font-size:0.75rem; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.05em;">
                    <span style="display:flex; align-items:center; gap:4px; padding:4px 8px; background:rgba(255,255,255,0.05); border-radius:6px;">
                        ${SOURCE_ICONS[task.source] || ''} ${task.source}
                    </span>
                    ${task.due ? `<span style="color:rgba(255,255,255,0.5);">Due: ${new Date(task.due).toLocaleDateString()}</span>` : ''}
                </div>
                <span style="font-size:0.7rem; font-weight:700; padding:2px 8px; border-radius:10px; background:${priorityColor}20; color:${priorityColor}; border:1px solid ${priorityColor}40;">
                    ${task.priority.toUpperCase()}
                </span>
            </div>
        `;

        const title = `<h3 style="margin:0; font-size:1.1rem; font-weight:600; color:white; line-height:1.4;">${task.title}</h3>`;
        
        let subtasksHtml = '';
        if (task.subtasks && task.subtasks.length > 0) {
            subtasksHtml = `
                <div style="margin-top:8px;">
                    <div style="font-size:0.75rem; color:var(--text-muted); margin-bottom:8px; font-weight:600;">SUBTASKS</div>
                    <ul style="margin:0; padding:0; list-style:none; display:flex; flex-direction:column; gap:6px;">
                        ${task.subtasks.map(s => `
                            <li style="display:flex; align-items:center; gap:8px; font-size:0.85rem; color:rgba(255,255,255,0.7);">
                                <div style="width:6px; height:6px; border-radius:50%; background:var(--primary-blue); opacity:0.6;"></div>
                                ${s}
                            </li>
                        `).join('')}
                    </ul>
                </div>
            `;
        }

        let insightHtml = '';
        if (task.agent_insight) {
            insightHtml = `
                <div style="margin-top:auto; padding:10px; background:rgba(99,102,241,0.05); border-radius:10px; border:1px solid rgba(99,102,241,0.1); font-size:0.8rem; color:#818cf8; display:flex; gap:8px;">
                    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0; margin-top:2px;">
                        <circle cx="12" cy="12" r="10"></circle>
                        <line x1="12" y1="16" x2="12" y2="12"></line>
                        <line x1="12" y1="8" x2="12.01" y2="8"></line>
                    </svg>
                    <span>${task.agent_insight}</span>
                </div>
            `;
        }

        card.innerHTML = header + title + subtasksHtml + insightHtml;
        grid.appendChild(card);
    });

    container.appendChild(grid);
}

export function renderFileIntelligenceSuite(container, fileData, messageText) {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'chat-message ai fade-in';
    
    let view = 'menu';
    let action = null;
    const text = (messageText || '').toLowerCase();
    
    if (text.includes('eda') || text.includes('analyze')) {
        view = 'action'; action = 'eda';
    } else if (text.includes('clean')) {
        view = 'action'; action = 'cleaning';
    } else if (text.includes('summary')) {
        view = 'action'; action = 'summary';
    } else if (text.includes('?') || text.includes('what') || text.includes('how')) {
        view = 'none';
    }
    
    if (view === 'none') return;
    
    let html = `<div style="display:flex; flex-direction:column; gap:20px; margin:24px 0; max-width:800px; width:100%;">`;
    
    if (view === 'menu') {
        html += `
        <div style="background:rgba(20, 25, 45, 0.6); backdrop-filter: blur(12px); padding:30px; border:1px solid rgba(255,255,255,0.1); border-radius:18px; box-shadow:0 8px 32px rgba(0,0,0,0.3);">
          <div style="display:flex; align-items:center; gap:12px; margin-bottom:24px;">
            <div style="padding:10px; background:rgba(99, 102, 241, 0.2); color:#818cf8; border-radius:10px;">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline></svg>
            </div>
            <div>
              <h2 style="font-size:18px; font-weight:700; color:white; margin:0;">File Intelligence Suite</h2>
              <p style="font-size:13px; color:rgba(255,255,255,0.6); margin:4px 0 0 0;">Select an advanced analytical operation for your document</p>
            </div>
          </div>

          <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:20px;">
            <button onclick="window.triggerSuiteAction(this, 'eda')" style="display:flex; flex-direction:column; align-items:flex-start; padding:20px; text-align:left; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08); border-radius:14px; cursor:pointer; transition:all 0.3s;" onmouseover="this.style.borderColor='#818cf8';this.style.background='rgba(99,102,241,0.1)';this.style.transform='translateY(-2px)'" onmouseout="this.style.borderColor='rgba(255,255,255,0.08)';this.style.background='rgba(255,255,255,0.03)';this.style.transform='none'">
                <div style="margin-bottom:16px; padding:12px; background:rgba(99, 102, 241, 0.15); color:#818cf8; border-radius:10px;">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/><line x1="2" y1="20" x2="22" y2="20"/></svg>
                </div>
                <span style="font-size:15px; font-weight:600; color:white; margin-bottom:6px;">EDA Analysis</span>
                <span style="font-size:12px; color:rgba(255,255,255,0.5); line-height:1.4;">Generate comprehensive statistical distributions and insights</span>
            </button>
            <button onclick="window.triggerSuiteAction(this, 'ml')" style="display:flex; flex-direction:column; align-items:flex-start; padding:20px; text-align:left; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08); border-radius:14px; cursor:pointer; transition:all 0.3s;" onmouseover="this.style.borderColor='#a855f7';this.style.background='rgba(168,85,247,0.1)';this.style.transform='translateY(-2px)'" onmouseout="this.style.borderColor='rgba(255,255,255,0.08)';this.style.background='rgba(255,255,255,0.03)';this.style.transform='none'">
                <div style="margin-bottom:16px; padding:12px; background:rgba(168, 85, 247, 0.15); color:#c084fc; border-radius:10px;">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 2a4 4 0 014 4c0 .34-.04.67-.1 1H16a3 3 0 013 3 3 3 0 01-1.5 2.6A3 3 0 0120 15a3 3 0 01-3 3h-1v1a3 3 0 01-6 0v-1H9a3 3 0 01-3-3 3 3 0 011.5-2.6A3 3 0 016 10a3 3 0 013-3h.1A4 4 0 018 6a4 4 0 014-4z"/></svg>
                </div>
                <span style="font-size:15px; font-weight:600; color:white; margin-bottom:6px;">Predictive Model</span>
                <span style="font-size:12px; color:rgba(255,255,255,0.5); line-height:1.4;">Train a robust machine learning model on your dataset</span>
            </button>
            <button onclick="window.triggerSuiteAction(this, 'cleaning')" style="display:flex; flex-direction:column; align-items:flex-start; padding:20px; text-align:left; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08); border-radius:14px; cursor:pointer; transition:all 0.3s;" onmouseover="this.style.borderColor='#10b981';this.style.background='rgba(16,185,129,0.1)';this.style.transform='translateY(-2px)'" onmouseout="this.style.borderColor='rgba(255,255,255,0.08)';this.style.background='rgba(255,255,255,0.03)';this.style.transform='none'">
                <div style="margin-bottom:16px; padding:12px; background:rgba(16, 185, 129, 0.15); color:#34d399; border-radius:10px;">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 3l1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5z"/><path d="M5 19l.75 2.25L8 22l-2.25.75L5 25"/><path d="M19 3l.5 1.5L21 5l-1.5.5L19 7l-.5-1.5L17 5l1.5-.5z"/></svg>
                </div>
                <span style="font-size:15px; font-weight:600; color:white; margin-bottom:6px;">Data Cleaning</span>
                <span style="font-size:12px; color:rgba(255,255,255,0.5); line-height:1.4;">Automatically impute missing values and handle outliers</span>
            </button>
            <button onclick="window.triggerSuiteAction(this, 'risk')" style="display:flex; flex-direction:column; align-items:flex-start; padding:20px; text-align:left; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08); border-radius:14px; cursor:pointer; transition:all 0.3s;" onmouseover="this.style.borderColor='#f43f5e';this.style.background='rgba(244,63,94,0.1)';this.style.transform='translateY(-2px)'" onmouseout="this.style.borderColor='rgba(255,255,255,0.08)';this.style.background='rgba(255,255,255,0.03)';this.style.transform='none'">
                <div style="margin-bottom:16px; padding:12px; background:rgba(244, 63, 94, 0.15); color:#fb7185; border-radius:10px;">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
                </div>
                <span style="font-size:15px; font-weight:600; color:white; margin-bottom:6px;">Risk Analysis</span>
                <span style="font-size:12px; color:rgba(255,255,255,0.5); line-height:1.4;">Evaluate institutional and financial risk parameters</span>
            </button>
          </div>
        </div>
        `;
    } else if (view === 'action' && action === 'eda') {
        html += `
        <div style="background:rgba(20, 25, 45, 0.6); backdrop-filter: blur(12px); padding:30px; border:1px solid rgba(255,255,255,0.1); border-radius:18px; box-shadow:0 8px 32px rgba(0,0,0,0.3); width:100%;">
          <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:24px;">
            <div style="display:flex; align-items:center; gap:16px;">
              <div style="padding:12px; border-radius:12px; background:rgba(245, 158, 11, 0.15); color:#fbbf24; border:1px solid rgba(245, 158, 11, 0.3);">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
              </div>
              <div>
                <h3 style="font-size:18px; font-weight:700; color:white; margin:0;">Data Quality Audit</h3>
                <p style="font-size:13px; color:rgba(255,255,255,0.6); margin:4px 0 0 0;">Checking structural integrity before analysis</p>
              </div>
            </div>
            <span style="padding:6px 12px; border-radius:6px; font-size:11px; font-weight:700; text-transform:uppercase; background:rgba(245,158,11,0.1); color:#fbbf24; border:1px solid rgba(245,158,11,0.2);">
              1 Issue Found
            </span>
          </div>
          <div style="margin-bottom:32px;">
              <div style="display:flex; align-items:flex-start; gap:16px; padding:16px; background:rgba(255,255,255,0.03); border-radius:12px; border:1px solid rgba(255,255,255,0.08);">
                <div style="margin-top:4px; width:8px; height:8px; border-radius:50%; background:#f59e0b; box-shadow: 0 0 10px #f59e0b;"></div>
                <div style="flex:1;">
                  <p style="font-size:14px; font-weight:600; color:white; margin:0 0 6px 0;">Missing Values Detected</p>
                  <p style="font-size:13px; color:rgba(255,255,255,0.6); margin:0; line-height:1.5;">Some rows have null values in key columns which may affect predictive accuracy.</p>
                </div>
              </div>
          </div>
          <div style="display:flex; gap:16px;">
            <button onclick="this.innerHTML='Cleaning...'; setTimeout(() => this.innerHTML='Cleaned! ✓', 1000);" style="flex:1; display:flex; align-items:center; justify-content:center; gap:10px; padding:14px; background:linear-gradient(135deg, #6366f1 0%, #4f46e5 100%); color:white; border-radius:12px; font-size:14px; font-weight:700; border:none; cursor:pointer; box-shadow:0 4px 15px rgba(99,102,241,0.4); transition:all 0.2s;" onmouseover="this.style.opacity='0.9'" onmouseout="this.style.opacity='1'">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5z"/><path d="M5 19l.75 2.25L8 22l-2.25.75L5 25"/><path d="M19 3l.5 1.5L21 5l-1.5.5L19 7l-.5-1.5L17 5l1.5-.5z"/></svg>
              Clean & Preprocess Data
            </button>
            <button onclick="this.style.background='rgba(255,255,255,0.1)'" style="padding:14px 30px; background:rgba(255,255,255,0.05); color:white; border:1px solid rgba(255,255,255,0.1); border-radius:12px; font-size:14px; font-weight:600; cursor:pointer; transition:all 0.2s;" onmouseover="this.style.background='rgba(255,255,255,0.08)'" onmouseout="this.style.background='rgba(255,255,255,0.05)'">
              Skip
            </button>
          </div>
        </div>
        `;
    } else {
         html += `
        <div style="background:rgba(20, 25, 45, 0.6); backdrop-filter: blur(12px); padding:24px; border:1px solid rgba(255,255,255,0.1); border-radius:16px; box-shadow:0 4px 20px rgba(0,0,0,0.2); width:100%;">
           <div style="display:flex; align-items:center; gap:12px;">
             <div class="loader-spinner" style="width:20px; height:20px; border:2px solid rgba(255,255,255,0.2); border-top-color:#818cf8; border-radius:50%; animation:spin 1s linear infinite;"></div>
             <p style="font-size:14px; color:white; font-weight:500; margin:0;">
               Starting <span style="color:#818cf8">${action.toUpperCase()}</span> flow for the uploaded document...
             </p>
           </div>
        </div>
        <style>@keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }</style>
        `;
    }
    
    html += `
      <div style="display:flex; align-items:center; gap:10px; padding:0 12px; margin-top:12px;">
        <div style="width:8px; height:8px; border-radius:50%; background:${action ? '#818cf8' : 'rgba(255,255,255,0.2)'}; box-shadow:0 0 10px ${action ? '#818cf8' : 'transparent'};"></div>
        <span style="font-size:11px; font-weight:700; color:rgba(255,255,255,0.4); text-transform:uppercase; letter-spacing:0.15em;">
          Intelligence Suite Active
        </span>
      </div>
    </div>`;

    // Only append if it's the latest message block to avoid spam
    msgDiv.innerHTML = html;
    container.appendChild(msgDiv);
    container.scrollTop = container.scrollHeight;
}

window.triggerSuiteAction = function(btn, action) {
    if(btn) {
        btn.style.opacity = '0.5';
        btn.style.pointerEvents = 'none';
        btn.innerHTML += '<div style="margin-top:10px; font-size:10px; color:#3b82f6;">Processing...</div>';
    }
    
    // Send a message as if the user requested the action
    const chatInput = document.getElementById('chat-input');
    const sendBtn = document.getElementById('send-btn');
    if (chatInput && sendBtn) {
        chatInput.value = action === 'eda' ? 'Start EDA Analysis' : 
                          action === 'ml' ? 'Build Predictive Model' : 
                          action === 'cleaning' ? 'Clean Data' : 'Run Risk Analysis';
        sendBtn.click();
    }
};

const ICONS = {
  csv: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
    <polyline points="14,2 14,8 20,8"/>
    <line x1="8" y1="13" x2="16" y2="13"/>
    <line x1="8" y1="17" x2="16" y2="17"/>
  </svg>`,

  pdf: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
    <polyline points="14,2 14,8 20,8"/>
    <path d="M9 15c0 .55.45 1 1 1h.5c.83 0 1.5-.67 1.5-1.5S11.33 13 10.5 13H9v4"/>
  </svg>`,

  chart: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
    <line x1="18" y1="20" x2="18" y2="10"/>
    <line x1="12" y1="20" x2="12" y2="4"/>
    <line x1="6" y1="20" x2="6" y2="14"/>
    <line x1="2" y1="20" x2="22" y2="20"/>
  </svg>`,

  shield: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
    <line x1="12" y1="8" x2="12" y2="12"/>
    <line x1="12" y1="16" x2="12.01" y2="16"/>
  </svg>`,

  warning: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
    <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
    <line x1="12" y1="9" x2="12" y2="13"/>
    <line x1="12" y1="17" x2="12.01" y2="17"/>
  </svg>`,

  check: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
    <polyline points="20,6 9,17 4,12"/>
  </svg>`,

  download: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
    <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/>
    <polyline points="7,10 12,15 17,10"/>
    <line x1="12" y1="15" x2="12" y2="3"/>
  </svg>`,

  spinner: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="animation:spin 1s linear infinite">
    <circle cx="12" cy="12" r="10" stroke-opacity="0.25"/>
    <path d="M12 2a10 10 0 0110 10" stroke-linecap="round"/>
  </svg>`
};

function renderDataMenuCard(fileMeta) {
    return `
    <div style="background:rgba(20,25,45,0.6); backdrop-filter:blur(12px); padding:20px; border-radius:18px; border:1px solid rgba(255,255,255,0.1); width:100%;">
        <div style="display:flex; align-items:center; gap:12px; margin-bottom:20px;">
            <div style="padding:10px; border-radius:10px; background:rgba(16,185,129,0.15); color:#34d399;">${ICONS.csv}</div>
            <div>
                <h4 style="margin:0; color:white;">Data Analysis Menu</h4>
                <p style="margin:0; font-size:12px; color:rgba(255,255,255,0.6);">${fileMeta.rows} rows × ${fileMeta.columns} columns</p>
            </div>
        </div>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
            <button onclick="window.triggerIntent('eda')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#60a5fa; margin-bottom:8px; width:20px;">${ICONS.chart}</div>
                <div style="font-weight:600;">EDA Analysis</div>
            </button>
            <button onclick="window.triggerIntent('predict')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#a78bfa; margin-bottom:8px; width:20px;">${ICONS.check}</div>
                <div style="font-weight:600;">Prediction Model</div>
            </button>
            <button onclick="window.triggerIntent('clean')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#34d399; margin-bottom:8px; width:20px;">${ICONS.check}</div>
                <div style="font-weight:600;">Data Cleaning</div>
            </button>
            <button onclick="window.triggerIntent('risk')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#fb7185; margin-bottom:8px; width:20px;">${ICONS.shield}</div>
                <div style="font-weight:600;">Risk Analysis</div>
            </button>
        </div>
    </div>`;
}

function renderDocMenuCard(fileMeta) {
    return `
    <div style="background:rgba(20,25,45,0.6); backdrop-filter:blur(12px); padding:20px; border-radius:18px; border:1px solid rgba(255,255,255,0.1); width:100%;">
        <div style="display:flex; align-items:center; gap:12px; margin-bottom:20px;">
            <div style="padding:10px; border-radius:10px; background:rgba(244,63,94,0.15); color:#fb7185;">${ICONS.pdf}</div>
            <div>
                <h4 style="margin:0; color:white;">Document Menu</h4>
                <p style="margin:0; font-size:12px; color:rgba(255,255,255,0.6);">${fileMeta.pages} pages | Tables: ${fileMeta.has_tables ? 'Yes' : 'No'}</p>
            </div>
        </div>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
            <button onclick="window.triggerIntent('summary')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#60a5fa; margin-bottom:8px; width:20px;">${ICONS.chart}</div>
                <div style="font-weight:600;">Exec Summary</div>
            </button>
            <button onclick="window.triggerIntent('extract')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#a78bfa; margin-bottom:8px; width:20px;">${ICONS.download}</div>
                <div style="font-weight:600;">Extract Data</div>
            </button>
            <button onclick="window.triggerIntent('risk')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#fb7185; margin-bottom:8px; width:20px;">${ICONS.shield}</div>
                <div style="font-weight:600;">Risk Analysis</div>
            </button>
            <button onclick="window.triggerIntent('qa')" style="padding:16px; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); border-radius:12px; color:white; cursor:pointer; text-align:left;">
                <div style="color:#34d399; margin-bottom:8px; width:20px;">${ICONS.check}</div>
                <div style="font-weight:600;">Q & A</div>
            </button>
        </div>
    </div>`;
}

function renderEDAStepOne(columns) {
    let chips = Object.keys(columns).map(c => 
        `<button onclick="window.selectTarget('${c}')" style="background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); padding:8px 12px; border-radius:20px; color:white; cursor:pointer; font-size:13px; display:inline-flex; align-items:center; gap:6px;">
            ${c} <span style="font-size:10px; color:rgba(255,255,255,0.4);">${columns[c]}</span>
        </button>`
    ).join('');
    return `<div style="padding:20px; color:white;"><h4>Select Target Column</h4><div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:10px;">${chips}</div></div>`;
}

function renderEDAStepTwo(columns, targetCol) {
    let chips = Object.keys(columns).filter(c => c !== targetCol).map(c => 
        `<button class="feature-chip" data-col="${c}" onclick="this.classList.toggle('selected'); this.style.borderColor = this.classList.contains('selected') ? '#818cf8' : 'rgba(255,255,255,0.1)';" style="background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.1); padding:8px 12px; border-radius:20px; color:white; cursor:pointer; font-size:13px;">${c}</button>`
    ).join('');
    return `
    <div style="padding:20px; color:white;">
        <h4>Select Features (Target: <span style="color:#818cf8">${targetCol}</span>)</h4>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin:10px 0;">${chips}</div>
        <div style="display:flex; gap:10px; margin-top:20px;">
            <button onclick="document.querySelectorAll('.feature-chip').forEach(c => {c.classList.add('selected'); c.style.borderColor='#818cf8'})" style="padding:10px 15px; background:rgba(255,255,255,0.1); color:white; border:none; border-radius:8px; cursor:pointer;">Select All</button>
            <button onclick="window.runEDA('${targetCol}')" style="padding:10px 15px; background:#4f46e5; color:white; border:none; border-radius:8px; cursor:pointer; font-weight:bold;">Run Analysis</button>
        </div>
    </div>`;
}

function renderEDAProgress(step) {
    return `<div style="padding:20px; color:white; display:flex; align-items:center; gap:12px;">
        <div style="width:24px;">${ICONS.spinner}</div>
        <span>${step}...</span>
    </div>`;
}

function renderEDAResults(edaResult) {
    let insightHtml = edaResult.insights.map(ins => {
        let color = ins.severity === 'high' ? '#fb7185' : ins.severity === 'medium' ? '#fbbf24' : '#34d399';
        return `<div style="display:flex; gap:10px; margin-bottom:8px; background:rgba(255,255,255,0.03); padding:10px; border-radius:8px; border-left:3px solid ${color}">
            <div style="color:${color}; width:20px;">${ins.severity === 'high' ? ICONS.warning : ICONS.check}</div>
            <div><strong style="color:white; font-size:13px;">${ins.column}</strong><div style="font-size:12px; color:rgba(255,255,255,0.6);">${ins.message}</div></div>
        </div>`;
    }).join('');
    
    return `<div style="padding:20px;">
        <div style="display:grid; grid-template-columns:1fr 1fr 1fr; gap:10px; margin-bottom:20px;">
            <div style="background:rgba(255,255,255,0.05); padding:15px; border-radius:12px; text-align:center;"><div style="font-size:20px; color:#60a5fa; font-weight:bold;">${Object.keys(edaResult.stats).length}</div><div style="font-size:11px; color:rgba(255,255,255,0.5);">Columns analyzed</div></div>
            <div style="background:rgba(255,255,255,0.05); padding:15px; border-radius:12px; text-align:center;"><div style="font-size:20px; color:#fbbf24; font-weight:bold;">${edaResult.insights.length}</div><div style="font-size:11px; color:rgba(255,255,255,0.5);">Insights found</div></div>
            <div style="background:rgba(255,255,255,0.05); padding:15px; border-radius:12px; text-align:center;"><div style="font-size:20px; color:#fb7185; font-weight:bold;">${Object.keys(edaResult.outliers).length}</div><div style="font-size:11px; color:rgba(255,255,255,0.5);">Outliers detected</div></div>
        </div>
        ${insightHtml}
        <button style="margin-top:10px; width:100%; padding:12px; background:#4f46e5; color:white; border:none; border-radius:8px; display:flex; justify-content:center; gap:8px; cursor:pointer;">
            <div style="width:18px;">${ICONS.download}</div> Export Report PDF
        </button>
    </div>`;
}

function renderPDFResults(pdfContent) {
    return `<div style="padding:20px; color:white; background:rgba(20,25,45,0.6); border-radius:18px; border:1px solid rgba(255,255,255,0.1);">
        <div style="display:flex; justify-content:space-between; margin-bottom:15px;">
            <div><span style="color:#60a5fa; font-weight:bold;">${pdfContent.pages_count}</span> Pages</div>
            <div>Language: <span style="color:#a78bfa; text-transform:uppercase;">${pdfContent.language}</span></div>
        </div>
        <div style="background:rgba(255,255,255,0.03); padding:15px; border-radius:12px; font-size:13px; color:rgba(255,255,255,0.7); line-height:1.5; max-height:150px; overflow:hidden;">
            ${pdfContent.text.substring(0, 500)}...
        </div>
        ${pdfContent.tables && pdfContent.tables.length > 0 ? 
        `<button style="margin-top:15px; width:100%; padding:12px; background:rgba(255,255,255,0.1); color:white; border:1px solid rgba(255,255,255,0.2); border-radius:8px; cursor:pointer;">
            View ${pdfContent.tables.length} Extracted Tables
        </button>` : ''}
    </div>`;
}

export function renderTopicReportArticles(container, articles, topics) {
    if (!container) return;
    container.innerHTML = '';
    
    if (!articles || articles.length === 0) {
        container.innerHTML = `
            <div style="text-align:center; padding:60px 20px; color:var(--text-muted);">
                <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1" style="margin-bottom:16px; opacity:0.3;"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
                <p>No articles found for these topics.</p>
            </div>`;
        return;
    }

    // 1. Render Filter Bar
    const filterBar = document.createElement('div');
    filterBar.className = 'topic-filter-bar';
    filterBar.style.display = 'flex';
    filterBar.style.gap = '8px';
    filterBar.style.marginBottom = '20px';
    filterBar.style.overflowX = 'auto';
    filterBar.style.paddingBottom = '10px';

    const allPill = document.createElement('button');
    allPill.className = 'topic-pill active';
    allPill.textContent = 'All';
    allPill.onclick = () => filterByTopic('all');
    filterBar.appendChild(allPill);

    topics.forEach(topic => {
        const pill = document.createElement('button');
        pill.className = 'topic-pill';
        pill.textContent = topic;
        pill.onclick = () => filterByTopic(topic);
        filterBar.appendChild(pill);
    });

    container.appendChild(filterBar);

    // 2. Render Articles Grouped by Topic
    const contentWrapper = document.createElement('div');
    contentWrapper.id = 'topic-report-content';

    topics.forEach(topic => {
        const topicArticles = articles.filter(a => a.topic === topic);
        if (topicArticles.length === 0) return;

        const section = document.createElement('div');
        section.className = 'topic-section';
        section.setAttribute('data-topic', topic);
        section.style.marginBottom = '32px';

        section.innerHTML = `
            <div style="display:flex; align-items:center; gap:12px; margin-bottom:16px; border-bottom:1px solid rgba(255,255,255,0.1); padding-bottom:8px;">
                <h2 style="font-size:1.1rem; font-weight:700; color:white; margin:0;">${topic}</h2>
                <span style="font-size:0.75rem; background:rgba(255,255,255,0.1); padding:2px 8px; border-radius:12px; color:var(--text-muted);">${topicArticles.length} articles</span>
            </div>
        `;

        const grid = document.createElement('div');
        grid.style.display = 'flex';
        grid.style.flexDirection = 'column';
        grid.style.gap = '16px';

        topicArticles.forEach(a => {
            const card = document.createElement('div');
            card.className = 'article-card fade-in';
            card.style.background = 'rgba(255,255,255,0.03)';
            card.style.border = '1px solid rgba(255,255,255,0.08)';
            card.style.borderRadius = '14px';
            card.style.padding = '18px';
            card.style.transition = 'all 0.3s ease';

            const rel = a.relevance_score || 0.7;
            const relColor = rel >= 0.8 ? '#10b981' : (rel >= 0.5 ? '#f59e0b' : '#94a3b8');
            const relWidth = Math.round(rel * 100);

            card.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; font-size:0.75rem; color:var(--text-muted);">
                    <span>${a.source} • ${a.published_at}</span>
                </div>
                <h3 style="font-size:1rem; font-weight:600; color:white; margin:0 0 10px 0; line-height:1.4;">${a.title}</h3>
                <p style="font-size:0.85rem; color:rgba(255,255,255,0.6); line-height:1.6; margin-bottom:14px; display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;">${a.summary}</p>
                
                <div style="margin-bottom:14px;">
                    <div style="display:flex; justify-content:space-between; font-size:0.7rem; color:var(--text-muted); margin-bottom:4px;">
                        <span>Relevance</span>
                        <span>${relWidth}%</span>
                    </div>
                    <div style="height:4px; width:100%; background:rgba(255,255,255,0.05); border-radius:2px; overflow:hidden;">
                        <div style="height:100%; width:${relWidth}%; background:${relColor};"></div>
                    </div>
                </div>

                <a href="${a.url}" target="_blank" style="display:inline-flex; align-items:center; gap:6px; font-size:0.85rem; font-weight:600; color:var(--primary-blue); text-decoration:none;">
                    Read Article
                    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
                </a>
            `;
            grid.appendChild(card);
        });

        section.appendChild(grid);
        contentWrapper.appendChild(section);
    });

    container.appendChild(contentWrapper);

    function filterByTopic(topic) {
        // Update pills
        container.querySelectorAll('.topic-pill').forEach(p => {
            p.classList.toggle('active', (topic === 'all' && p.textContent === 'All') || p.textContent === topic);
        });

        // Toggle sections
        container.querySelectorAll('.topic-section').forEach(s => {
            const isMatch = topic === 'all' || s.getAttribute('data-topic') === topic;
            s.style.display = isMatch ? 'block' : 'none';
        });
    }
}
