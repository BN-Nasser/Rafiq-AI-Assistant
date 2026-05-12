import { renderNewsArticles, renderDownloads, renderBriefingEmails, renderTasksSuite } from '../components.js';
import { parseMarkdownLegacy as parseMarkdown } from '../utils.js';

export function renderBriefingDashboard(state, jobId, showDashboard) {
    const now = new Date();
    const hour = now.getHours();
    let greeting = "Good Evening!";
    let iconKey = "moon";
    if (hour >= 5 && hour < 12) { greeting = "Good Morning!"; iconKey = "sun"; }
    else if (hour >= 12 && hour < 17) { greeting = "Good Afternoon!"; iconKey = "sun"; }

    showDashboard(greeting, iconKey, "Your personalized daily briefing from Rafiq");
    
    const tabsContainer = document.getElementById('dashboard-tabs');
    if (tabsContainer) tabsContainer.classList.remove('hidden');

    const tasksTab = document.getElementById('tab-tasks');
    if (tasksTab) {
        if (state.briefing_tasks_structured && state.briefing_tasks_structured.length > 0) {
            renderTasksSuite(tasksTab, state.briefing_tasks_structured);
        } else {
            tasksTab.innerHTML = parseMarkdown(state.briefing_tasks || state.briefing_content || 'No tasks found.');
        }
    }

    const newsTab = document.getElementById('tab-news');
    if (newsTab) {
        if (state.briefing_news && state.briefing_news.length > 0) renderNewsArticles(newsTab, state.briefing_news);
        else if (state.articles && state.articles.length > 0) renderNewsArticles(newsTab, state.articles);
        else newsTab.innerHTML = '<div style="padding: 20px; color: var(--text-muted);">No news available.</div>';
    }

    const reportTab = document.getElementById('tab-report');
    if (reportTab) {
        const wordPath = state.briefing_report_word || state.report_path_word;
        const pdfPath = state.briefing_report_pdf || state.report_path_pdf;
        renderDownloads(reportTab, wordPath ? `/api/download/${jobId}/word` : null, pdfPath ? `/api/download/${jobId}/pdf` : null);
    }

    const gmailTab = document.getElementById('tab-gmail');
    if (gmailTab) {
        if (state.briefing_emails && state.briefing_emails.length > 0) {
            renderBriefingEmails(gmailTab, state.briefing_emails);
        } else {
            gmailTab.innerHTML = '<div style="padding: 20px; color: var(--text-muted); text-align: center;">No new important emails found.</div>';
        }
    }

    const tabBtn = document.querySelector('.briefing-tabs [data-target="tab-tasks"]');
    if (tabBtn) tabBtn.click();
}
