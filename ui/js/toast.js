/**
 * Shared glass toast notifications (replaces native alert()).
 * Exported for ES modules and exposed as window.showToast for classic scripts.
 * Styles live in css/styles.css (.cm-toast-holder / .cm-toast).
 */

export function showToast(message, type = 'info') {
    let holder = document.querySelector('.cm-toast-holder');
    if (!holder) {
        holder = document.createElement('div');
        holder.className = 'cm-toast-holder';
        document.body.appendChild(holder);
    }
    const toast = document.createElement('div');
    toast.className = `cm-toast ${type}`;
    toast.textContent = message;
    holder.appendChild(toast);
    requestAnimationFrame(() => toast.classList.add('show'));
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 3600);
}

window.showToast = showToast;
