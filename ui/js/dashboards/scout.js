import { renderNewsArticles, renderDownloads } from '../components.js';

export function renderScoutDashboard(state, jobId, showDashboard) {
    showDashboard("Scout Results", "scout", "Real-time discovery and trend analysis");
    
    const tabsContainer = document.getElementById('dashboard-tabs');
    if (tabsContainer) tabsContainer.classList.remove('hidden');

    const newsTab = document.getElementById('tab-news');
    if (newsTab) renderNewsArticles(newsTab, state.articles || state.scout_articles || []);

    const reportTab = document.getElementById('tab-report');
    if (reportTab) {
        const wordPath = state.report_path_word;
        const pdfPath = state.report_path_pdf;
        renderDownloads(reportTab, wordPath ? `/api/download/${jobId}/word` : null, pdfPath ? `/api/download/${jobId}/pdf` : null);
    }

    const tabBtn = document.querySelector('.briefing-tabs [data-target="tab-news"]');
    if (tabBtn) tabBtn.click();
}
