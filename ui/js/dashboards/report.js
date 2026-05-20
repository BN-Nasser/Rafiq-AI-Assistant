import { renderDownloads } from '../components.js';

export function renderReportDashboard(state, jobId, showDashboard) {
    showDashboard("Generated Report", "report", "Comprehensive analysis and documentation");
    
    const tabsContainer = document.getElementById('dashboard-tabs');
    if (tabsContainer) tabsContainer.classList.add('hidden'); // HIDE TABS FOR REPORT ONLY

    const reportTab = document.getElementById('tab-report');
    if (reportTab) {
        const wordPath = state.report_path_word;
        const pdfPath = state.report_path_pdf;
        renderDownloads(reportTab, wordPath ? `/api/download/${jobId}/word` : null, pdfPath ? `/api/download/${jobId}/pdf` : null);
    }
    
    // In report mode, we don't need tabs, but the tab-pane needs to be active
    const rPane = document.getElementById('tab-report');
    if (rPane) {
        document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
        rPane.classList.add('active');
    }
}
