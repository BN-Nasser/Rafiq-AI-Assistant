import { parseMarkdownLegacy as parseMarkdown } from '../utils.js';

export function renderFileIntelDashboard(state, dashboard) {
    if (dashboard) dashboard.classList.add('hidden');
    const c = document.getElementById('tab-files');
    if (c) c.innerHTML = parseMarkdown(state.file_content || '');
}
