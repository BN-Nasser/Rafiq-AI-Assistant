export function show(elementId) {
    const el = document.getElementById(elementId);
    if (el) el.classList.remove('hidden');
}

export function hide(elementId) {
    const el = document.getElementById(elementId);
    if (el) el.classList.add('hidden');
}

export function getScoreClass(score) {
    if (score >= 85) return 'score-high';
    if (score >= 60) return 'score-medium';
    return 'score-low';
}

let isMarkedConfigured = false;
window.copyCode = function(id, btn) {
    const el = document.getElementById(id + '-raw');
    if(el) {
        navigator.clipboard.writeText(el.textContent || el.innerText).then(() => {
            if (btn) {
                const oldHtml = btn.innerHTML;
                btn.innerHTML = `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"></polyline></svg> Copied`;
                setTimeout(() => btn.innerHTML = oldHtml, 2000);
            }
        });
    }
};

export function parseMarkdownLegacy(text) {
    if (!text) return '';
    if (typeof marked !== 'undefined') {
        if (!isMarkedConfigured) {
            const renderer = new marked.Renderer();
            renderer.code = function(code, language) {
                const lang = language || 'text';
                const id = 'code-' + Math.random().toString(36).substr(2, 9);
                let highlighted = code.replace(/</g, '&lt;').replace(/>/g, '&gt;');
                if (typeof hljs !== 'undefined') {
                    const validLang = hljs.getLanguage(lang) ? lang : 'plaintext';
                    highlighted = hljs.highlight(validLang, code).value;
                }
                
                return `
<div class="custom-code-cell">
    <div class="code-cell-header">
        <span class="code-lang">${lang}</span>
        <button class="code-copy-btn" onclick="window.copyCode('${id}', this)">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
            Copy
        </button>
    </div>
    <div class="code-cell-body">
        <pre><code id="${id}" class="hljs language-${lang}">${highlighted}</code></pre>
    </div>
    <div style="display:none;" id="${id}-raw">${code.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')}</div>
</div>`;
            };
            marked.use({ renderer });
            isMarkedConfigured = true;
        }
        return marked.parse(text);
    }
    // Fallback simple parser
    return text
        .replace(/^### (.*$)/gim, '<h3>$1</h3>')
        .replace(/^## (.*$)/gim, '<h2>$1</h2>')
        .replace(/^# (.*$)/gim, '<h1>$1</h1>')
        .replace(/\*\*(.*)\*\*/gim, '<strong>$1</strong>')
        .replace(/\*(.*)\*/gim, '<em>$1</em>')
        .replace(/\n/gim, '<br>');
}

export function setHTML(elementId, html) {
    const el = document.getElementById(elementId);
    if (el) el.innerHTML = html;
}

export function createElement(tag, className, innerHTML = '') {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (innerHTML) el.innerHTML = innerHTML;
    return el;
}
