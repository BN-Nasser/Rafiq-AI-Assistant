/**
 * Task Planner — Interactive UI Component for /task command
 * Renders inline in the chat as a rich task-building widget.
 */

console.log('task_planner.js loaded (version: v4)');

const ICONS = {
    clipboard: '<svg viewBox="0 0 24 24"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"></path><rect x="8" y="2" width="8" height="4" rx="1" ry="1"></rect></svg>',
    attach: '<svg viewBox="0 0 24 24"><path d="M21.44 11.05l-8.49 8.49a5 5 0 0 1-7.07-7.07l8.49-8.49a3 3 0 0 1 4.24 4.24l-8.49 8.49a1 1 0 0 1-1.41-1.41l7.78-7.78"></path></svg>',
    plus: '<svg viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>',
    edit: '<svg viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path></svg>',
    trash: '<svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>',
    play: '<svg viewBox="0 0 24 24"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>',
    save: '<svg viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline></svg>',
    check: '<svg viewBox="0 0 24 24"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>',
    zap: '<svg viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>',
};

let activeTaskDragCard = null;
let activeSubtaskDrag = null;
let dragAllowCrossTask = false; // false = same-level only, true = allow moving subtasks across tasks
let autosaveEnabled = true;
let _autosaveTimer = null;
const collapsedSubtasks = new WeakMap();
const collapsedTreeNodes = new WeakMap();

function debounce(fn, wait) {
    let t = null;
    return (...args) => {
        if (t) clearTimeout(t);
        t = setTimeout(() => fn(...args), wait);
    };
}

function autosizeField(field) {
    if (!field) return;
    field.style.height = 'auto';
    field.style.height = `${field.scrollHeight}px`;
}

function wireAutosizeField(field) {
    if (!field) return;
    const apply = () => autosizeField(field);
    field.addEventListener('input', apply);
    field.addEventListener('focus', apply);
    requestAnimationFrame(apply);
}

function createNodeId(prefix = 'tp-node') {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
        return `${prefix}-${window.crypto.randomUUID()}`;
    }
    return `${prefix}-${Math.random().toString(36).slice(2)}-${Date.now()}`;
}

function ensureNodeShape(node, parentId = '') {
    if (!node || typeof node !== 'object') return node;
    if (!node.id) node.id = createNodeId();
    node.parentId = parentId || node.parentId || '';
    if (!Array.isArray(node.children)) node.children = [];
    if (!Array.isArray(node.attachments)) node.attachments = [];
    return node;
}

async function saveTasksNow(filepath, tasks, indicatorEl) {
    try {
        if (!filepath) return;
        if (indicatorEl) indicatorEl.textContent = 'Saving...';
        const resp = await fetch('/api/tasks/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filepath, tasks })
        });
        // "Saved" is a claim about the file on disk: only make it when the
        // write was accepted. A rejected write used to read "Saved" too.
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        if (indicatorEl) indicatorEl.textContent = 'Saved';
        setTimeout(() => { if (indicatorEl) indicatorEl.textContent = ''; }, 1200);
    } catch (e) {
        console.error('Autosave failed:', e);
        if (indicatorEl) indicatorEl.textContent = 'Save failed';
        setTimeout(() => { if (indicatorEl) indicatorEl.textContent = ''; }, 2000);
    }
}

const debouncedSaveTasks = debounce(saveTasksNow, 700);

/**
 * Shows the hierarchical task tree builder in the chat.
 */
export function showTaskInput(chatHistory) {
    const wrapper = document.createElement('div');
    wrapper.className = 'chat-message ai';
    
    // Initial data structure: one empty task
    let taskTree = [ensureNodeShape({ title: '', children: [], attachments: [] })];

    const ensureAttachmentArray = (node) => {
        if (!node || !Array.isArray(node.attachments)) node.attachments = [];
        return node.attachments;
    };

    const toAttachmentMeta = (file, source = 'file', owner = null) => {
        const now = Date.now();
        const ext = (file?.name || '').split('.').pop() || '';
        return {
            name: file?.name || `pasted-${now}${ext ? `.${ext}` : ''}`,
            size: Number(file?.size || 0),
            type: String(file?.type || 'application/octet-stream'),
            source,
            ownerId: owner?.id || '',
            ownerPath: owner?.path || '',
            createdAt: now,
            key: `${file?.name || `pasted-${now}`}:${Number(file?.size || 0)}:${Number(file?.lastModified || now)}:${source}`
        };
    };

    const uploadFileToServer = async (file, node) => {
        try {
            const form = new FormData();
            form.append('file', file, file.name);
            form.append('project_id', (node.projectId || 'default'));
            form.append('task_id', (node.id || 'unassigned'));

            const resp = await fetch('/api/tasks/upload', { method: 'POST', body: form });
            if (!resp.ok) throw new Error('Upload failed');
            const data = await resp.json();
            return data;
        } catch (e) {
            console.error('Upload error', e);
            return null;
        }
    };

    const addAttachmentsToNode = (node, files, source = 'file') => {
        const list = ensureAttachmentArray(node);
        const incomingFiles = Array.from(files || []);
        incomingFiles.forEach((f) => {
            const meta = toAttachmentMeta(f, source, node);
            if (!list.some((x) => x.key === meta.key)) list.push(meta);
            // If the incoming item is a real File, upload it in background and patch meta
            if (f instanceof File) {
                (async () => {
                    const result = await uploadFileToServer(f, node);
                    const idx = list.findIndex((x) => x.key === meta.key);
                    if (result && result.stored_path) {
                        // Find and merge by key
                        if (idx > -1) {
                            list[idx] = Object.assign({}, list[idx], {
                                stored_path: result.stored_path,
                                url: result.url,
                                filename: result.filename
                            });
                            // trigger a UI update for attachments
                            renderTree();
                        }
                        return;
                    }
                    // The chip was drawn before the upload finished. Say the file
                    // never reached the server instead of showing it as attached.
                    if (idx > -1) {
                        list[idx] = Object.assign({}, list[idx], { upload_failed: true });
                        renderTree();
                    }
                    showToast(`"${f.name}" could not be attached. Try again.`, 'error');
                })();
            }
        });
    };

    const collectClipboardFiles = (event) => {
        const items = Array.from(event?.clipboardData?.items || []);
        return items
            .filter((it) => it.kind === 'file')
            .map((it) => it.getAsFile())
            .filter(Boolean);
    };

    const renderAttachmentChips = (node, hostEl, onChange) => {
        const list = ensureAttachmentArray(node);
        if (!hostEl) return;
        if (!list.length) {
            hostEl.innerHTML = '';
            hostEl.style.display = 'none';
            return;
        }

        hostEl.style.display = 'flex';
        hostEl.innerHTML = list.map((att, idx) => {
            const { kind, name: safeName } = attachmentChipLabel(att);
            const ownerTag = node.id ? `Task ${node.path || node.id}` : 'Task';
            return `
                <span class="tp-attach-chip" title="${ownerTag}: ${safeName}">
                    <span class="tp-attach-kind">${kind}</span>
                    <span class="tp-attach-name">${safeName}</span>
                    <button class="tp-attach-remove" data-att-idx="${idx}" type="button" aria-label="Remove attachment">×</button>
                </span>
            `;
        }).join('');

        hostEl.querySelectorAll('.tp-attach-remove').forEach((btn) => {
            btn.addEventListener('click', () => {
                const idx = Number(btn.dataset.attIdx);
                if (Number.isNaN(idx)) return;
                const arr = ensureAttachmentArray(node);
                arr.splice(idx, 1);
                renderAttachmentChips(node, hostEl, onChange);
                if (onChange) onChange(arr.length);
            });
        });
    };

    wrapper.innerHTML = `
        <div class="task-planner-input tp-surface" id="task-planner-widget">
            <div class="tp-header">
                <div class="tp-header-main">
                    <span class="tp-header-icon">${ICONS.clipboard}</span>
                    <div>
                        <h3>Project Architect</h3>
                        <p class="tp-desc">Build your project hierarchy with phases, tasks, and sub-tasks.</p>
                    </div>
                </div>
                <button class="tp-btn tp-btn-ghost tp-size-toggle" id="tp-size-toggle" type="button">Expand</button>
            </div>
            <div class="tp-meta-row">
                <span class="tp-meta-chip">Tasks <strong id="tp-root-count">1</strong></span>
                <span class="tp-meta-chip">Sub-tasks <strong id="tp-subtask-count">0</strong></span>
                <span class="tp-meta-chip">Tip: add, duplicate, or delete as needed</span>
                <label class="tp-meta-chip" style="display:flex;align-items:center;gap:6px;">
                    <input id="tp-parse-numbered" type="checkbox" />
                    <span>Parse numbered title into steps</span>
                </label>
            </div>
            
            <div class="tp-tree-container" id="tree-root"></div>
            
            <button class="tp-btn-add-root" id="add-project-btn" type="button">
                ${ICONS.plus} Add New Project/Phase
            </button>

            <div class="tp-actions">
                <button class="tp-btn tp-btn-ghost" id="tp-cancel-btn" type="button">Cancel</button>
                <button class="tp-btn tp-btn-primary" id="tp-generate-btn" type="button">
                    ${ICONS.zap} Generate Deep Plan
                </button>
            </div>
        </div>
    `;
    chatHistory.appendChild(wrapper);
    chatHistory.scrollTop = chatHistory.scrollHeight;

    const treeContainer = wrapper.querySelector('#tree-root');
    const rootCountEl = wrapper.querySelector('#tp-root-count');
    const subtaskCountEl = wrapper.querySelector('#tp-subtask-count');
    const plannerSurface = wrapper.querySelector('#task-planner-widget');
    const sizeToggleBtn = wrapper.querySelector('#tp-size-toggle');
    const backdrop = document.createElement('div');
    backdrop.className = 'tp-backdrop';
    backdrop.style.display = 'none';
    wrapper.insertBefore(backdrop, wrapper.firstChild);

    let activeTreeDragNode = null;
    let activeTreeDragChild = null;

    const updateSummary = () => {
        const rootCount = taskTree.length;
        let subtaskCount = 0;
        const walk = (nodes) => {
            nodes.forEach((node) => {
                subtaskCount += (node.children || []).length;
                if (node.children && node.children.length) walk(node.children);
            });
        };
        walk(taskTree);
        if (rootCountEl) rootCountEl.textContent = String(rootCount);
        if (subtaskCountEl) subtaskCountEl.textContent = String(subtaskCount);
    };

    const setFullscreen = (enabled) => {
        const next = typeof enabled === 'boolean' ? enabled : !plannerSurface.classList.contains('tp-expanded');
        plannerSurface.classList.toggle('tp-expanded', next);
        backdrop.style.display = next ? 'block' : 'none';
        document.body.classList.toggle('tp-no-scroll', next);
        if (sizeToggleBtn) sizeToggleBtn.textContent = next ? 'Collapse' : 'Expand';
        try { localStorage.setItem('rafiq_task_planner_expanded', next ? '1' : '0'); } catch (e) { /* ignore */ }
    };

    // restore persisted expanded state
    try {
        const persisted = localStorage.getItem('rafiq_task_planner_expanded');
        if (persisted === '1') setFullscreen(true);
    } catch (e) { /* ignore */ }
    const renderTree = () => {
        treeContainer.innerHTML = '';
        if (taskTree.length === 0) taskTree.push(ensureNodeShape({ title: '', children: [], attachments: [] }));
        taskTree.forEach((node, i) => {
            ensureNodeShape(node, '');
            node.path = String(i + 1);
            renderNode(treeContainer, node, `${i + 1}`, taskTree);
        });
        updateSummary();
    };

    const renderNode = (container, node, index, parentArray) => {
        ensureNodeShape(node);
        const nodeEl = document.createElement('div');
        nodeEl.className = 'tp-node';
        nodeEl.draggable = true;
        nodeEl.dataset.nodeIndex = index;
        nodeEl.dataset.nodeId = node.id;
        const isCollapsed = collapsedTreeNodes.get(node) === true;
        nodeEl.innerHTML = `
            <div class="tp-node-header">
                <button class="tp-drag-handle" type="button" title="Drag to reorder" aria-label="Drag to reorder">⋮⋮</button>
                <span class="tp-node-num">${index}</span>
                <textarea class="tp-node-input" rows="1" placeholder="Task title...">${escHtml(node.title)}</textarea>
                <div class="tp-node-actions">
                    <button class="tp-icon-btn attach-task" title="Attach files/images to this task" type="button">
                        ${ICONS.attach}
                    </button>
                    <button class="tp-icon-btn collapse-toggle" title="Collapse / Expand Subtasks" type="button">
                        ${ICONS.zap}
                    </button>
                    <button class="tp-icon-btn add-child" title="Add Sub-task" type="button">
                        ${ICONS.plus}
                    </button>
                    <button class="tp-icon-btn duplicate" title="Duplicate" type="button">
                        ${ICONS.clipboard}
                    </button>
                    <button class="tp-icon-btn delete" title="Remove" type="button">
                        ${ICONS.trash}
                    </button>
                </div>
            </div>
            <input class="tp-node-file-input" type="file" multiple style="display:none" accept="image/*,.pdf,.doc,.docx,.txt,.md,.csv,.xlsx,.json,.zip,.rar,.ppt,.pptx">
            <div class="tp-node-attachments"></div>
            <div class="tp-node-children"></div>
        `;

        const input = nodeEl.querySelector('.tp-node-input');
        const attachBtn = nodeEl.querySelector('.attach-task');
        const fileInput = nodeEl.querySelector('.tp-node-file-input');
        const attachmentHost = nodeEl.querySelector('.tp-node-attachments');
        const collapseBtn = nodeEl.querySelector('.collapse-toggle');
        const childrenContainer = nodeEl.querySelector('.tp-node-children');

        const updateAttachmentUI = (count = ensureAttachmentArray(node).length) => {
            if (attachBtn) {
                attachBtn.title = count > 0
                    ? `Attachments (${count}) - click to add more`
                    : 'Attach files/images to this task';
                attachBtn.setAttribute('aria-label', attachBtn.title);
                attachBtn.classList.toggle('has-attachments', count > 0);
            }
            renderAttachmentChips(node, attachmentHost, updateAttachmentUI);
        };

        const syncCollapseState = () => {
            const collapsed = collapsedTreeNodes.get(node) === true;
            nodeEl.classList.toggle('is-collapsed', collapsed);
            if (childrenContainer) childrenContainer.style.display = collapsed ? 'none' : '';
            if (collapseBtn) {
                const label = collapsed ? 'Expand Subtasks' : 'Collapse Subtasks';
                collapseBtn.textContent = collapsed ? 'Expand' : 'Collapse';
                collapseBtn.title = label;
                collapseBtn.setAttribute('aria-label', label);
            }
        };

        if (isCollapsed) nodeEl.classList.add('is-collapsed');
        syncCollapseState();
        updateAttachmentUI();

        input.addEventListener('input', (e) => node.title = e.target.value);
        wireAutosizeField(input);
        input.addEventListener('paste', (event) => {
            const files = collectClipboardFiles(event);
            if (!files.length) return;
            addAttachmentsToNode(node, files, 'paste');
            updateAttachmentUI();
        });

        if (attachBtn && fileInput) {
            attachBtn.addEventListener('click', () => fileInput.click());
            fileInput.addEventListener('change', () => {
                if (!fileInput.files || !fileInput.files.length) return;
                addAttachmentsToNode(node, fileInput.files, 'file');
                fileInput.value = '';
                updateAttachmentUI();
            });
        }

        if (collapseBtn) {
            collapseBtn.addEventListener('click', () => {
                const next = !nodeEl.classList.contains('is-collapsed');
                collapsedTreeNodes.set(node, next);
                syncCollapseState();
            });
        }

        nodeEl.addEventListener('dragstart', (event) => {
            if (event.target.closest('.tp-node-children')) return;
            activeTreeDragNode = nodeEl;
            nodeEl.classList.add('is-dragging');
            event.dataTransfer.effectAllowed = 'move';
        });

        nodeEl.addEventListener('dragend', () => {
            nodeEl.classList.remove('is-dragging');
            activeTreeDragNode = null;
            treeContainer.querySelectorAll('.tp-node').forEach((el) => el.classList.remove('drop-target'));
        });

        nodeEl.addEventListener('dragover', (event) => {
            event.preventDefault();
            if (activeTreeDragNode && activeTreeDragNode !== nodeEl) nodeEl.classList.add('drop-target');
        });

        nodeEl.addEventListener('dragleave', () => nodeEl.classList.remove('drop-target'));

        nodeEl.addEventListener('drop', (event) => {
            event.preventDefault();
            nodeEl.classList.remove('drop-target');
            if (!activeTreeDragNode || activeTreeDragNode === nodeEl) return;

            const fromIdx = Number(activeTreeDragNode.dataset.nodeIndex.split('.')[0]) - 1;
            const toIdx = Number(nodeEl.dataset.nodeIndex.split('.')[0]) - 1;
            if (Number.isNaN(fromIdx) || Number.isNaN(toIdx) || fromIdx === toIdx) return;

            const moved = taskTree.splice(fromIdx, 1)[0];
            if (!moved) return;
            taskTree.splice(toIdx, 0, moved);
            renderTree();
        });
        
        // Add child
        nodeEl.querySelector('.add-child').addEventListener('click', () => {
            node.children = node.children || [];
            node.children.push(ensureNodeShape({ title: '', children: [], attachments: [] }, node.id));
            renderTree();
        });

        // Duplicate node
        nodeEl.querySelector('.duplicate').addEventListener('click', () => {
            const idx = parentArray.indexOf(node);
            if (idx === -1) return;
            const copy = JSON.parse(JSON.stringify(node));
            parentArray.splice(idx + 1, 0, copy);
            renderTree();
        });

        // Delete
        nodeEl.querySelector('.delete').addEventListener('click', () => {
            const shouldDelete = window.confirm('Delete this task? This action cannot be undone.');
            if (!shouldDelete) return;
            if (parentArray.length === 1) {
                node.title = '';
                node.children = [];
                node.attachments = [];
            } else {
                const idx = parentArray.indexOf(node);
                if (idx > -1) parentArray.splice(idx, 1);
            }
            renderTree();
        });

        if (node.children && node.children.length > 0) {
            node.children.forEach((child, j) => {
                renderChildNode(childrenContainer, child, `${index}.${j + 1}`, node.children);
            });
        }

        container.appendChild(nodeEl);
    };

    const renderChildNode = (container, node, index, parentArray) => {
        ensureNodeShape(node, parentArray?.id || '');
        const nodeEl = document.createElement('div');
        nodeEl.className = 'tp-node tp-node-child';
        nodeEl.draggable = true;
        nodeEl.dataset.nodeIndex = index;
        nodeEl.dataset.nodeId = node.id;
        const isCollapsed = collapsedTreeNodes.get(node) === true;
        nodeEl.innerHTML = `
            <div class="tp-node-header">
                <button class="tp-drag-handle tp-drag-handle-sub" type="button" title="Drag to reorder" aria-label="Drag to reorder">⋮⋮</button>
                <span class="tp-node-num">${index}</span>
                <textarea class="tp-node-input" rows="1" placeholder="Sub-task title...">${escHtml(node.title)}</textarea>
                <div class="tp-node-actions">
                    <button class="tp-icon-btn attach-task" title="Attach files/images to this task" type="button">
                        ${ICONS.attach}
                    </button>
                    <button class="tp-icon-btn collapse-toggle" title="Collapse / Expand Subtasks" type="button">
                        ${ICONS.zap}
                    </button>
                    <button class="tp-icon-btn add-child" title="Add Nested Sub-task" type="button">
                        ${ICONS.plus}
                    </button>
                    <button class="tp-icon-btn duplicate" title="Duplicate" type="button">
                        ${ICONS.clipboard}
                    </button>
                    <button class="tp-icon-btn delete" title="Remove" type="button">
                        ${ICONS.trash}
                    </button>
                </div>
            </div>
            <input class="tp-node-file-input" type="file" multiple style="display:none" accept="image/*,.pdf,.doc,.docx,.txt,.md,.csv,.xlsx,.json,.zip,.rar,.ppt,.pptx">
            <div class="tp-node-attachments"></div>
            <div class="tp-node-children"></div>
        `;

        const input = nodeEl.querySelector('.tp-node-input');
        const attachBtn = nodeEl.querySelector('.attach-task');
        const fileInput = nodeEl.querySelector('.tp-node-file-input');
        const attachmentHost = nodeEl.querySelector('.tp-node-attachments');
        const collapseBtn = nodeEl.querySelector('.collapse-toggle');
        const childrenContainer = nodeEl.querySelector('.tp-node-children');

        const updateAttachmentUI = (count = ensureAttachmentArray(node).length) => {
            if (attachBtn) {
                attachBtn.title = count > 0
                    ? `Attachments (${count}) - click to add more`
                    : 'Attach files/images to this task';
                attachBtn.setAttribute('aria-label', attachBtn.title);
                attachBtn.classList.toggle('has-attachments', count > 0);
            }
            renderAttachmentChips(node, attachmentHost, updateAttachmentUI);
        };

        const syncCollapseState = () => {
            const collapsed = collapsedTreeNodes.get(node) === true;
            nodeEl.classList.toggle('is-collapsed', collapsed);
            if (childrenContainer) childrenContainer.style.display = collapsed ? 'none' : '';
            if (collapseBtn) {
                const label = collapsed ? 'Expand Subtasks' : 'Collapse Subtasks';
                collapseBtn.textContent = collapsed ? 'Expand' : 'Collapse';
                collapseBtn.title = label;
                collapseBtn.setAttribute('aria-label', label);
            }
        };

        if (isCollapsed) nodeEl.classList.add('is-collapsed');
        syncCollapseState();
        updateAttachmentUI();

        input.addEventListener('input', (e) => node.title = e.target.value);
        wireAutosizeField(input);
        input.addEventListener('paste', (event) => {
            const files = collectClipboardFiles(event);
            if (!files.length) return;
            addAttachmentsToNode(node, files, 'paste');
            updateAttachmentUI();
        });

        if (attachBtn && fileInput) {
            attachBtn.addEventListener('click', () => fileInput.click());
            fileInput.addEventListener('change', () => {
                if (!fileInput.files || !fileInput.files.length) return;
                addAttachmentsToNode(node, fileInput.files, 'file');
                fileInput.value = '';
                updateAttachmentUI();
            });
        }

        if (collapseBtn) {
            collapseBtn.addEventListener('click', () => {
                const next = !nodeEl.classList.contains('is-collapsed');
                collapsedTreeNodes.set(node, next);
                syncCollapseState();
            });
        }

        nodeEl.addEventListener('dragstart', (event) => {
            activeTreeDragChild = nodeEl;
            nodeEl.classList.add('is-dragging');
            event.dataTransfer.effectAllowed = 'move';
        });

        nodeEl.addEventListener('dragend', () => {
            nodeEl.classList.remove('is-dragging');
            activeTreeDragChild = null;
            container.querySelectorAll('.tp-node-child').forEach((el) => el.classList.remove('drop-target'));
        });

        nodeEl.addEventListener('dragover', (event) => {
            event.preventDefault();
            if (activeTreeDragChild && activeTreeDragChild !== nodeEl) nodeEl.classList.add('drop-target');
        });

        nodeEl.addEventListener('dragleave', () => nodeEl.classList.remove('drop-target'));

        nodeEl.addEventListener('drop', (event) => {
            event.preventDefault();
            nodeEl.classList.remove('drop-target');
            if (!activeTreeDragChild || activeTreeDragChild === nodeEl) return;

            const items = Array.from(container.querySelectorAll('.tp-node-child'));
            const fromIdx = items.indexOf(activeTreeDragChild);
            const toIdx = items.indexOf(nodeEl);
            if (fromIdx === -1 || toIdx === -1 || fromIdx === toIdx) return;

            const moved = parentArray.splice(fromIdx, 1)[0];
            if (!moved) return;
            parentArray.splice(toIdx, 0, moved);
            renderTree();
        });

        nodeEl.querySelector('.add-child').addEventListener('click', () => {
            node.children = node.children || [];
            node.children.push(ensureNodeShape({ title: '', children: [], attachments: [] }, node.id));
            renderTree();
        });

        // Duplicate child
        nodeEl.querySelector('.duplicate').addEventListener('click', () => {
            const idx = parentArray.indexOf(node);
            if (idx === -1) return;
            const copy = JSON.parse(JSON.stringify(node));
            parentArray.splice(idx + 1, 0, copy);
            renderTree();
        });

        nodeEl.querySelector('.delete').addEventListener('click', () => {
            const shouldDelete = window.confirm('Delete this sub-task? This action cannot be undone.');
            if (!shouldDelete) return;
            const idx = parentArray.indexOf(node);
            if (idx > -1) parentArray.splice(idx, 1);
            renderTree();
        });

        if (node.children && node.children.length > 0) {
            node.children.forEach((child, j) => {
                renderChildNode(childrenContainer, child, `${index}.${j + 1}`, node.children);
            });
        }

        container.appendChild(nodeEl);
    };

    renderTree();

    if (sizeToggleBtn) {
        sizeToggleBtn.addEventListener('click', () => setFullscreen());
    }

    backdrop.addEventListener('click', () => setFullscreen(false));
    const onKeyDown = (event) => {
        if (event.key === 'Escape' && plannerSurface.classList.contains('tp-expanded')) {
            setFullscreen(false);
        }
    };
    document.addEventListener('keydown', onKeyDown);

    const originalRemove = wrapper.remove.bind(wrapper);
    wrapper.remove = () => {
        document.removeEventListener('keydown', onKeyDown);
        document.body.classList.remove('tp-no-scroll');
        backdrop.remove();
        originalRemove();
    };

    // Add Project/Root button
    wrapper.querySelector('#add-project-btn').addEventListener('click', () => {
        taskTree.push({ title: '', children: [], attachments: [] });
        renderTree();
    });

    // Cancel
    wrapper.querySelector('#tp-cancel-btn').addEventListener('click', () => wrapper.remove());

    // Generate
    wrapper.querySelector('#tp-generate-btn').addEventListener('click', async () => {
        const parseTitleWithSubtasks = (text) => {
            if (!text || typeof text !== 'string') return null;
            const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
            if (lines.length <= 1) return null;
            // If first line looks like a main title and subsequent lines start with numbering (e.g. 1.1, 1., 2:)
            const numberingRe = /^\s*\d+(?:[\.\d]*)\s*[\)\-:\.]?\s*/;
            const subsequentNumbered = lines.slice(1).every(l => numberingRe.test(l));
            if (!subsequentNumbered) return null;
            const main = lines[0];
            const subs = lines.slice(1).map(l => l.replace(numberingRe, '').trim()).filter(Boolean);
            return { title: main, subtasks: subs };
        };

        const toRawTaskPayload = (node) => {
            const rawTitle = String(node?.title || '').trim();
            const parseEnabled = wrapper.querySelector('#tp-parse-numbered')?.checked;
            let title = rawTitle;
            let inferredSubtasks = [];
            if (parseEnabled) {
                const parsed = parseTitleWithSubtasks(rawTitle);
                if (parsed) {
                    title = parsed.title;
                    inferredSubtasks = parsed.subtasks;
                }
            }
            const childSubtasks = Array.isArray(node?.children) ? node.children.map(toRawTaskPayload).filter((child) => child.title) : [];
            // Merge inferred subtasks (from title) with explicit children, preferring explicit children when present
            const subtasks = childSubtasks.length ? childSubtasks.map(s => s.title || s) : inferredSubtasks;
            return {
                title: title,
                subtasks: subtasks,
                attachments: Array.isArray(node?.attachments) ? JSON.parse(JSON.stringify(node.attachments)) : []
            };
        };

        const rawTasks = taskTree.map(toRawTaskPayload).filter((node) => node.title);

        if (rawTasks.length === 0) return;

        wrapper.querySelector('.task-planner-input').innerHTML = `
            <div class="tp-loading">
                <div class="spinner"></div>
                Architecting ${rawTasks.length} Projects...
            </div>
        `;

        try {
            // Sequentially preview and commit each project
            let filepath = null;
            const notSaved = [];
            for (let i = 0; i < rawTasks.length; i++) {
                const project = rawTasks[i];
                // Ask server to preview (LLM expand) this single project
                const pv = await fetch('/api/tasks/preview', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ project })
                });
                console.log('Preview response status', pv.status);
                let pd;
                try { pd = await pv.json(); } catch (e) { pd = { error: 'invalid-json', text: await pv.text() }; }
                console.log('Preview payload', pd);
                let finalProject = pd.project || project;

                // Review loop: user can request targeted rewrites until approve
                let approved = false;
                while (!approved) {
                    const previewText = [finalProject.title]
                        .concat((finalProject.subtasks || []).map((s, idx) => `  ${idx + 1}. ${s.title || s}`))
                        .join('\n');

                    const ok = confirm(`Project preview:\n\n${previewText}\n\nApprove this project? (OK = approve, Cancel = rewrite selected point)`);
                    if (ok) {
                        approved = true;
                        break;
                    }

                    const instruction = prompt(
                        'Write only the points to rewrite, one per line. Example:\n2: Make this step more technical\n3: Add testing details',
                        ''
                    );

                    if (instruction === null) {
                        // user closed prompt; keep current preview and ask confirm again
                        continue;
                    }
                    if (!instruction.trim()) {
                        continue;
                    }

                    const rw = await fetch('/api/tasks/preview', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ project: finalProject, edit_instruction: instruction })
                    });
                    console.log('Rewrite response status', rw.status);
                    let rd;
                    try { rd = await rw.json(); } catch (e) { rd = { error: 'invalid-json', text: await rw.text() }; }
                    console.log('Rewrite payload', rd);
                    finalProject = rd.project || finalProject;
                }

                // Commit this project to file (create file on first commit)
                const cm = await fetch('/api/tasks/commit', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ project: finalProject, filepath, plan_title: document.querySelector('#chat-input')?.value || (finalProject && finalProject.title) || '' })
                });
                console.log('Commit response status', cm.status);
                let cd;
                try { cd = await cm.json(); } catch (e) { cd = { error: 'invalid-json', text: await cm.text() }; }
                console.log('Commit payload', cd);
                if (cm.ok && cd.filepath) filepath = cd.filepath;
                else notSaved.push(finalProject.title || project.title || `project ${i + 1}`);
                // proceed to next project
            }

            // After all committed, fetch final file to preview
            if (filepath && notSaved.length) {
                // Some projects never reached the file. Do not render a plan that
                // claims to hold them, and do not say all of them were processed.
                const savedCount = rawTasks.length - notSaved.length;
                wrapper.querySelector('.tp-loading').textContent =
                    `⚠️ Saved ${savedCount} of ${rawTasks.length} projects to ${filepath}. Not saved: ${notSaved.join(', ')}.`;
                showToast(`${savedCount} of ${rawTasks.length} projects saved. Not saved: ${notSaved.join(', ')}`, 'error');
            } else if (filepath) {
                const fileResp = await fetch(`/data/tasks/${encodeURIComponent(filepath.split('/').pop())}`);
                const fileText = await fileResp.text();
                wrapper.innerHTML = '';
                renderTaskPlan(wrapper, rawTasks, filepath, chatHistory);
                showToast('All projects processed. Final plan saved to: ' + filepath, 'success');
            } else {
                wrapper.querySelector('.tp-loading').textContent = '❌ Failed to create plan file.';
            }
        } catch (e) {
            console.error(e);
            wrapper.querySelector('.tp-loading').textContent = '❌ Error: ' + e.message;
        }
    });
}

// Expose to window for debugging and fallback
window.showTaskInput = showTaskInput;
window.renderTaskPlan = renderTaskPlan;

/**
 * Renders the full interactive plan view with edit/add/delete controls.
 * Exported for use in app.js
 */
/**
 * How an attachment chip reads.
 *
 * The chip is drawn as soon as the file is picked, before the upload finishes,
 * so a failed upload left a file looking attached while the server had nothing.
 */
export function attachmentChipLabel(att) {
    const kind = (att && att.type || '').startsWith('image/') ? 'Image' : 'File';
    const name = escHtml((att && att.name) || 'attachment') + (att && att.upload_failed ? ' (not uploaded)' : '');
    return { kind, name };
}

export function renderTaskPlan(container, tasks, filepath, chatHistory) {
    if (!chatHistory) chatHistory = document.getElementById('chat-messages');
    const planDiv = document.createElement('div');
    planDiv.className = 'task-plan-view';

    let totalSubs = tasks.reduce((sum, t) => sum + (t.subtasks?.length || 0), 0);

    planDiv.innerHTML = `
        <div class="tp-plan-header">
            <div class="tp-plan-title">
                ${ICONS.check}
                <div>
                    <h3>Execution Plan</h3>
                    <p>Review, expand, edit, or delete tasks before execution.</p>
                </div>
            </div>
            <div class="tp-plan-header-actions">
                <button class="tp-btn tp-btn-ghost tp-size-toggle" id="tp-plan-size-toggle" type="button">Expand</button>
                <span class="tp-plan-badge">${tasks.length} tasks · ${totalSubs} steps</span>
                <span id="tp-save-indicator" class="tp-save-indicator"></span>
            </div>
        </div>
        <div class="tp-plan-controls">
            <button class="tp-add-task" id="tp-add-main-task">
                ${ICONS.plus}
                Add Main Task
            </button>
            <span class="tp-meta-chip">Project Order: use drag & drop or ↑ ↓ buttons</span>
            <button class="tp-btn-ghost" id="tp-preview-md">
                ${ICONS.edit}
                Preview Markdown
            </button>
            <button class="tp-btn-ghost" id="tp-back-to-input">
                ${ICONS.edit}
                Back to Edit
            </button>
            <label class="tp-drag-mode-label">Drag Mode:
                <select id="tp-drag-mode-select">
                    <option value="same">Same-level only</option>
                    <option value="cross">Allow cross-task moves</option>
                </select>
            </label>
        </div>
        <div class="tp-tasks-list"></div>
        <div class="tp-bottom-actions">
            <button class="tp-btn-save" id="tp-save-changes" type="button">
                ${ICONS.save}
                Update Draft
            </button>
            <button class="tp-btn-execute" id="tp-execute-btn" type="button">
                ${ICONS.play}
                Save Order & Execute
            </button>
        </div>
    `;

    const backdrop = document.createElement('div');
    backdrop.className = 'tp-backdrop';
    backdrop.style.display = 'none';
    container.appendChild(backdrop);

    const setFullscreen = (enabled) => {
        const next = typeof enabled === 'boolean' ? enabled : !planDiv.classList.contains('tp-expanded');
        planDiv.classList.toggle('tp-expanded', next);
        backdrop.style.display = next ? 'block' : 'none';
        document.body.classList.toggle('tp-no-scroll', next);
        if (sizeToggleBtn) sizeToggleBtn.textContent = next ? 'Collapse' : 'Expand';
        try { localStorage.setItem('rafiq_plan_view_expanded', next ? '1' : '0'); } catch (e) { /* ignore */ }
    };

    const sizeToggleBtn = planDiv.querySelector('#tp-plan-size-toggle');
    if (sizeToggleBtn) {
        sizeToggleBtn.addEventListener('click', () => setFullscreen());
    }

    backdrop.addEventListener('click', () => setFullscreen(false));
    const onKeyDown = (event) => {
        if (event.key === 'Escape' && planDiv.classList.contains('tp-expanded')) {
            setFullscreen(false);
        }
    };
    document.addEventListener('keydown', onKeyDown);
    // restore persisted expanded state for plan view
    try {
        const persistedPlan = localStorage.getItem('rafiq_plan_view_expanded');
        if (persistedPlan === '1') setFullscreen(true);
    } catch (e) { /* ignore */ }
    
    // Preview Markdown: this button existed but had no click handler. It now shows the current
    // plan (read from the editor, so unsaved edits count) as Markdown in a small dialog with Copy.
    planDiv.querySelector('#tp-preview-md')?.addEventListener('click', () => {
        const snapshot = [];
        collectTasksFromDOM(planDiv, snapshot);
        const md = snapshot
            .map((t, i) => [`## ${i + 1}. ${t.title}`, ...t.subtasks.map((st) => `- ${st}`)].join('\n'))
            .join('\n\n');
        const overlay = document.createElement('div');
        overlay.className = 'tp-md-overlay';
        overlay.innerHTML = `
            <div class="tp-md-dialog" role="dialog" aria-label="Plan as Markdown">
                <div class="tp-md-head"><strong>Plan as Markdown</strong>
                    <span><button type="button" class="tp-btn-ghost tp-md-copy">Copy</button>
                    <button type="button" class="tp-btn-ghost tp-md-close">Close</button></span></div>
                <pre class="tp-md-body"></pre>
            </div>`;
        overlay.querySelector('.tp-md-body').textContent = md || '(no tasks yet)';
        const close = () => overlay.remove();
        overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
        overlay.querySelector('.tp-md-close').addEventListener('click', close);
        overlay.querySelector('.tp-md-copy').addEventListener('click', async (e) => {
            try { await navigator.clipboard.writeText(md); e.target.textContent = 'Copied'; }
            catch (_) { e.target.textContent = 'Copy failed'; }
        });
        document.body.appendChild(overlay);
    });

    // Back to input
    planDiv.querySelector('#tp-back-to-input').addEventListener('click', () => {
        showTaskInput(chatHistory);
        container.remove();
    });

    container.appendChild(planDiv);

    const tasksList = planDiv.querySelector('.tp-tasks-list');
    const saveIndicatorEl = planDiv.querySelector('#tp-save-indicator');
    const dragModeSelect = planDiv.querySelector('#tp-drag-mode-select');
    if (dragModeSelect) {
        dragModeSelect.addEventListener('change', (e) => {
            dragAllowCrossTask = e.target.value === 'cross';
        });
    }

    const renumberTasks = () => {
        const cards = Array.from(tasksList.querySelectorAll('.tp-task-card'));
        cards.forEach((card, index) => {
            card.dataset.taskIdx = String(index);
            const num = card.querySelector('.tp-task-num');
            if (num) num.textContent = String(index + 1);
        });
    };

    const syncTasksFromDOM = () => {
        const reordered = [];
        tasksList.querySelectorAll('.tp-task-card').forEach((card) => {
            const idx = Number(card.dataset.taskIdx);
            if (!Number.isNaN(idx) && tasks[idx]) reordered.push(tasks[idx]);
        });
        tasks.length = 0;
        reordered.forEach((task) => tasks.push(task));
        updateBadge(planDiv, tasks);
        renumberTasks();
        // Autosave on change
        try {
            const saveIndicator = planDiv.querySelector('#tp-save-indicator');
            if (autosaveEnabled) debouncedSaveTasks(filepath, tasks, saveIndicator);
        } catch (err) { /* ignore */ }
    };

    const rebuildTaskCards = () => {
        tasksList.innerHTML = '';
        tasks.forEach((task, idx) => {
            renderTaskCard(tasksList, task, idx, tasks, syncTasksFromDOM, rebuildTaskCards);
        });
        if (tasks.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'tp-empty-state';
            empty.innerHTML = '<h4>No tasks yet</h4><p>Add a main task to start building the plan.</p>';
            tasksList.appendChild(empty);
        }
        updateBadge(planDiv, tasks);
    };

    // Render each task card
    rebuildTaskCards();

    // Add Main Task button
    planDiv.querySelector('#tp-add-main-task').addEventListener('click', () => {
        const newTask = { title: 'New Task', subtasks: ['Step 1'] };
        tasks.push(newTask);
        rebuildTaskCards();
        syncTasksFromDOM();
    });

    // Save Changes
    planDiv.querySelector('#tp-save-changes').addEventListener('click', async () => {
        // Collect current state from DOM
        collectTasksFromDOM(planDiv, tasks);

        const btn = planDiv.querySelector('#tp-save-changes');
        try {
            const resp = await fetch('/api/tasks/update', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ filepath, tasks })
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);

            // Re-render
            rebuildTaskCards();

            // Flash success, only once the server took the write.
            btn.textContent = '✅ Saved!';
            setTimeout(() => { btn.innerHTML = `${ICONS.save} Save Changes`; }, 1500);
        } catch (e) {
            console.error('Save failed:', e);
            btn.textContent = '⚠️ Save failed';
            setTimeout(() => { btn.innerHTML = `${ICONS.save} Save Changes`; }, 2500);
        }
    });

    const originalRemove = container.remove.bind(container);
    container.remove = () => {
        document.removeEventListener('keydown', onKeyDown);
        document.body.classList.remove('tp-no-scroll');
        backdrop.remove();
        originalRemove();
    };

    // Execute
    planDiv.querySelector('#tp-execute-btn').addEventListener('click', async () => {
        // First save
        collectTasksFromDOM(planDiv, tasks);

        const execBtn = planDiv.querySelector('#tp-execute-btn');
        // A refused start used to replace the plan with "Executing Plan..." and
        // an empty log that never filled, because data.job_id was undefined.
        const notStarted = (msg) => {
            showToast(msg, 'error');
            if (execBtn) {
                const was = execBtn.innerHTML;
                execBtn.textContent = '⚠️ Not started';
                setTimeout(() => { execBtn.innerHTML = was; }, 3000);
            }
        };
        try {
            const saved = await fetch('/api/tasks/update', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ filepath, tasks })
            });
            if (!saved.ok) {
                notStarted('The plan could not be saved, so it was not started. Nothing is running.');
                return;
            }

            const resp = await fetch('/api/tasks/approve', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ filepath })
            });
            let data = {};
            try { data = await resp.json(); } catch (_) { data = {}; }
            if (!resp.ok || !data.job_id) {
                const why = (data && typeof data.error === 'string' && data.error) ? data.error : 'The plan could not be started.';
                notStarted(why + ' Nothing is running.');
                return;
            }

            // Replace plan with execution view
            planDiv.innerHTML = `
                <div class="tp-plan-header">
                    <div class="tp-plan-title">
                        ${ICONS.zap}
                        <h3>Executing Plan...</h3>
                    </div>
                </div>
                <div class="tp-exec-log"></div>
            `;

            const logDiv = planDiv.querySelector('.tp-exec-log');

            // Poll for progress
            if (data.job_id) {
                pollExecution(data.job_id, logDiv, planDiv, chatHistory);
            }
        } catch (e) {
            console.error('Execution failed:', e);
            notStarted('The plan could not be started. Nothing is running.');
        }
    });

    chatHistory.scrollTop = chatHistory.scrollHeight;
}

function renderTaskCard(container, task, idx, allTasks, onMutate, onRebuild) {
    const card = document.createElement('div');
    card.className = 'tp-task-card';
    card.dataset.taskIdx = idx;
    card.dataset.taskId = task.id || '';
    card._taskRef = task;
    card.draggable = true;
    const isCollapsed = collapsedSubtasks.get(task) === true;

    card.innerHTML = `
        <div class="tp-task-header">
            <button class="tp-drag-handle" type="button" title="Drag to reorder" aria-label="Drag to reorder">⋮⋮</button>
            <div class="tp-task-title">
                <span class="tp-task-num">${idx + 1}</span>
                <span class="tp-task-title-text" contenteditable="true">${escHtml(task.title)}</span>
            </div>
            <div class="tp-task-actions">
                <button class="tp-icon-btn move-up" title="Move project up" type="button">↑</button>
                <button class="tp-icon-btn move-down" title="Move project down" type="button">↓</button>
                <button class="tp-icon-btn collapse-toggle" title="Collapse / Expand Subtasks" type="button">
                    ${ICONS.zap}
                </button>
                <button class="tp-icon-btn edit" title="Edit task title">
                    ${ICONS.edit}
                </button>
                <button class="tp-icon-btn duplicate" title="Duplicate task">
                    ${ICONS.clipboard}
                </button>
                <button class="tp-icon-btn delete" title="Delete task">
                    ${ICONS.trash}
                </button>
            </div>
        </div>
        <div class="tp-task-attachments"></div>
        <div class="tp-subtasks"></div>
    `;

    const subtasksList = card.querySelector('.tp-subtasks');
    const taskAttachmentHost = card.querySelector('.tp-task-attachments');
    const collapseBtn = card.querySelector('.collapse-toggle');

    const syncCollapsedState = () => {
        const collapsed = collapsedSubtasks.get(task) === true;
        card.classList.toggle('is-subtasks-collapsed', collapsed);
        if (collapseBtn) {
            collapseBtn.textContent = collapsed ? 'Expand Subtasks' : 'Collapse Subtasks';
            collapseBtn.title = collapsed ? 'Expand Subtasks' : 'Collapse Subtasks';
            collapseBtn.setAttribute('aria-label', collapseBtn.title);
        }
    };

    if (isCollapsed) {
        card.classList.add('is-subtasks-collapsed');
    }
    syncCollapsedState();

    const renderTaskAttachments = () => {
        const attachments = Array.isArray(task.attachments) ? task.attachments : [];
        if (!taskAttachmentHost) return;
        if (!attachments.length) {
            taskAttachmentHost.innerHTML = '';
            taskAttachmentHost.style.display = 'none';
            return;
        }
        taskAttachmentHost.style.display = 'flex';
        taskAttachmentHost.innerHTML = attachments.map((att) => {
            const kind = (att.type || '').startsWith('image/') ? 'Image' : 'File';
            const safeName = escHtml(att.name || 'attachment');
            return `
                <span class="tp-attach-chip tp-attach-chip-plan" title="${safeName}">
                    <span class="tp-attach-kind">${kind}</span>
                    <span class="tp-attach-name">${safeName}</span>
                </span>
            `;
        }).join('');
    };
    renderTaskAttachments();
    let subtaskDragTarget = null;

    card.addEventListener('dragstart', (event) => {
        if (event.target.closest('.tp-subtask')) return;
        activeTaskDragCard = card;
        card.classList.add('is-dragging');
        event.dataTransfer.effectAllowed = 'move';
    });

    card.addEventListener('dragend', () => {
        card.classList.remove('is-dragging');
        activeTaskDragCard = null;
        container.querySelectorAll('.tp-task-card').forEach((el) => el.classList.remove('drop-target'));
    });

    card.addEventListener('dragover', (event) => {
        event.preventDefault();
        if (activeTaskDragCard && activeTaskDragCard !== card) card.classList.add('drop-target');
    });

    card.addEventListener('dragleave', () => card.classList.remove('drop-target'));

    card.addEventListener('drop', (event) => {
        event.preventDefault();
        card.classList.remove('drop-target');
        if (!activeTaskDragCard || activeTaskDragCard === card) return;

        const fromIdx = Number(activeTaskDragCard.dataset.taskIdx);
        const toIdx = Number(card.dataset.taskIdx);
        if (Number.isNaN(fromIdx) || Number.isNaN(toIdx) || fromIdx === toIdx) return;

        const moved = allTasks.splice(fromIdx, 1)[0];
        if (!moved) return;
        allTasks.splice(toIdx, 0, moved);
        const referenceNode = container.querySelector(`.tp-task-card[data-task-idx="${toIdx}"]`);
        if (referenceNode) {
            container.insertBefore(activeTaskDragCard, fromIdx < toIdx ? referenceNode.nextSibling : referenceNode);
        }
        renumberCards(container);
        if (onMutate) onMutate();
    });

    // Render subtasks
    (task.subtasks || []).forEach((sub, sIdx) => {
        const subText = typeof sub === 'string' ? sub : sub.title || '';
        renderSubtask(subtasksList, subText, sIdx, task, onMutate, allTasks);
    });

    // Add subtask button
    const addBtn = document.createElement('button');
    addBtn.className = 'tp-add-subtask';
    addBtn.type = 'button';
    addBtn.innerHTML = `${ICONS.plus} Add Step`;
    addBtn.addEventListener('click', () => {
        const newSub = 'New step';
        task.subtasks = task.subtasks || [];
        task.subtasks.push(newSub);
        renderSubtask(subtasksList, newSub, task.subtasks.length - 1, task, onMutate, allTasks);
        if (onMutate) onMutate();
    });
    subtasksList.appendChild(addBtn);

    // Delete task
    card.querySelector('.tp-icon-btn.delete').addEventListener('click', () => {
        const shouldDelete = window.confirm('Delete this task? This action cannot be undone.');
        if (!shouldDelete) return;
        const realIdx = allTasks.indexOf(task);
        if (allTasks.length <= 1) {
            task.title = '';
            task.subtasks = [];
            const titleEl = card.querySelector('.tp-task-title-text');
            if (titleEl) titleEl.textContent = '';
            card.querySelectorAll('.tp-subtask').forEach((el) => el.remove());
        } else if (realIdx > -1) {
            allTasks.splice(realIdx, 1);
            card.remove();
            renumberCards(container);
        }
        if (onMutate) onMutate();
    });

    // Duplicate task
    card.querySelector('.tp-icon-btn.duplicate').addEventListener('click', () => {
        const realIdx = allTasks.indexOf(task);
        if (realIdx === -1) return;
        const copy = JSON.parse(JSON.stringify(task));
        allTasks.splice(realIdx + 1, 0, copy);
        // Render new card and insert after current
        const referenceNode = container.querySelector(`.tp-task-card[data-task-idx="${realIdx}"]`);
        const newCard = document.createElement('div');
        // render into a temporary container and extract element
        renderTaskCard(container, copy, realIdx + 1, allTasks, onMutate, onRebuild);
        const inserted = container.querySelector(`.tp-task-card[data-task-idx="${realIdx + 1}"]`);
        if (referenceNode && inserted) {
            container.insertBefore(inserted, referenceNode.nextSibling);
        }
        // Re-number cards to keep indices consistent
        renumberCards(container);
        if (onMutate) onMutate();
    });

    const moveTaskBy = (delta) => {
        const realIdx = allTasks.indexOf(task);
        if (realIdx < 0) return;
        const nextIdx = realIdx + delta;
        if (nextIdx < 0 || nextIdx >= allTasks.length) return;
        const moved = allTasks.splice(realIdx, 1)[0];
        allTasks.splice(nextIdx, 0, moved);
        if (onRebuild) onRebuild();
        if (onMutate) onMutate();
    };

    const upBtn = card.querySelector('.tp-icon-btn.move-up');
    const downBtn = card.querySelector('.tp-icon-btn.move-down');
    if (upBtn) upBtn.addEventListener('click', () => moveTaskBy(-1));
    if (downBtn) downBtn.addEventListener('click', () => moveTaskBy(1));

    if (collapseBtn) {
        collapseBtn.addEventListener('click', () => {
            const next = !card.classList.contains('is-subtasks-collapsed');
            collapsedSubtasks.set(task, next);
            syncCollapsedState();
        });
    }

    // Title editing
    const titleEl = card.querySelector('.tp-task-title-text');
    titleEl.addEventListener('blur', () => {
        task.title = titleEl.textContent.trim() || 'Untitled';
        if (onMutate) onMutate();
    });
    titleEl.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); titleEl.blur(); }
    });
    wireAutosizeField(titleEl);

    container.appendChild(card);
}

function renderSubtask(container, text, sIdx, task, onMutate, allTasks) {
    const sub = document.createElement('div');
    sub.className = 'tp-subtask';
    sub.dataset.subIdx = sIdx;
    sub.draggable = true;

    sub.innerHTML = `
        <button class="tp-drag-handle tp-drag-handle-sub" type="button" title="Drag to reorder" aria-label="Drag to reorder">⋮⋮</button>
        <span class="tp-subtask-dot"></span>
        <span class="tp-subtask-text" contenteditable="true">${escHtml(text)}</span>
        <div class="tp-subtask-actions">
            <button class="tp-icon-btn delete" title="Delete step" type="button">
                ${ICONS.trash}
            </button>
        </div>
    `;

    sub.addEventListener('dragstart', (event) => {
        activeSubtaskDrag = sub;
        sub.classList.add('is-dragging');
        event.dataTransfer.effectAllowed = 'move';
    });

    sub.addEventListener('dragend', () => {
        sub.classList.remove('is-dragging');
        activeSubtaskDrag = null;
        container.querySelectorAll('.tp-subtask').forEach((el) => el.classList.remove('drop-target'));
    });

    sub.addEventListener('dragover', (event) => {
        event.preventDefault();
        if (activeSubtaskDrag && activeSubtaskDrag !== sub) sub.classList.add('drop-target');
    });

    sub.addEventListener('dragleave', () => sub.classList.remove('drop-target'));

    sub.addEventListener('drop', (event) => {
        event.preventDefault();
        sub.classList.remove('drop-target');
        if (!activeSubtaskDrag || activeSubtaskDrag === sub) return;

        const srcCard = activeSubtaskDrag.closest('.tp-task-card');
        const destCard = sub.closest('.tp-task-card');
        const srcIdx = srcCard ? Number(srcCard.dataset.taskIdx) : -1;
        const destIdx = destCard ? Number(destCard.dataset.taskIdx) : -1;
        if (srcIdx === -1 || destIdx === -1) return;

        // If cross-task moves are disabled, ensure same parent
        if (srcIdx !== destIdx && !dragAllowCrossTask) return;

        const srcContainer = srcCard.querySelector('.tp-subtasks');
        const srcItems = Array.from(srcContainer.querySelectorAll('.tp-subtask'));
        const destItems = Array.from(container.querySelectorAll('.tp-subtask'));

        const fromIdx = srcItems.indexOf(activeSubtaskDrag);
        const toIdx = destItems.indexOf(sub);
        if (fromIdx === -1 || toIdx === -1) return;

        const srcTask = allTasks ? allTasks[srcIdx] : null;
        const destTask = allTasks ? allTasks[destIdx] : null;

        // if moving within same task
        if (srcIdx === destIdx) {
            const moved = task.subtasks.splice(fromIdx, 1)[0];
            if (typeof moved === 'undefined') return;
            task.subtasks.splice(toIdx, 0, moved);
            if (fromIdx < toIdx) container.insertBefore(activeSubtaskDrag, sub.nextSibling);
            else container.insertBefore(activeSubtaskDrag, sub);
        } else {
            // moving to a different task
            const moved = srcTask.subtasks.splice(fromIdx, 1)[0];
            if (typeof moved === 'undefined') return;
            // insert into destination at toIdx
            const destTaskRef = allTasks[destIdx];
            if (!destTaskRef.subtasks) destTaskRef.subtasks = [];
            destTaskRef.subtasks.splice(toIdx, 0, moved);
            // move DOM node under destination container
            const destSubContainer = destCard.querySelector('.tp-subtasks');
            if (fromIdx < toIdx) destSubContainer.insertBefore(activeSubtaskDrag, sub.nextSibling);
            else destSubContainer.insertBefore(activeSubtaskDrag, sub);
        }

        if (onMutate) onMutate();
    });

    // Delete subtask
    sub.querySelector('.tp-icon-btn.delete').addEventListener('click', () => {
        const shouldDelete = window.confirm('Delete this step? This action cannot be undone.');
        if (!shouldDelete) return;
        const realIdx = Array.from(container.querySelectorAll('.tp-subtask')).indexOf(sub);
        if (realIdx > -1 && task.subtasks) task.subtasks.splice(realIdx, 1);
        sub.remove();
        if (onMutate) onMutate();
    });

    // Duplicate subtask
    const actions = sub.querySelector('.tp-subtask-actions');
    const dupBtn = document.createElement('button');
    dupBtn.className = 'tp-icon-btn duplicate';
    dupBtn.type = 'button';
    dupBtn.title = 'Duplicate step';
    dupBtn.innerHTML = ICONS.clipboard;
    actions.insertBefore(dupBtn, actions.firstChild);
    dupBtn.addEventListener('click', () => {
        const realIdx = Array.from(container.querySelectorAll('.tp-subtask')).indexOf(sub);
        if (realIdx === -1) return;
        const copy = String(text || 'Untitled step');
        task.subtasks.splice(realIdx + 1, 0, copy);
        renderSubtask(container, copy, realIdx + 1, task, onMutate, allTasks);
        if (onMutate) onMutate();
    });

    // Inline edit
    const textEl = sub.querySelector('.tp-subtask-text');
    textEl.addEventListener('blur', () => {
        const realIdx = Array.from(container.querySelectorAll('.tp-subtask')).indexOf(sub);
        if (realIdx > -1 && task.subtasks) {
            task.subtasks[realIdx] = textEl.textContent.trim() || 'Untitled step';
        }
        if (onMutate) onMutate();
    });
    textEl.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); textEl.blur(); }
    });
    wireAutosizeField(textEl);

    // Insert before the "Add Step" button
    const addBtn = container.querySelector('.tp-add-subtask');
    if (addBtn) {
        container.insertBefore(sub, addBtn);
    } else {
        container.appendChild(sub);
    }
}

function renumberCards(container) {
    container.querySelectorAll('.tp-task-card').forEach((card, index) => {
        card.dataset.taskIdx = String(index);
        const num = card.querySelector('.tp-task-num');
        if (num) num.textContent = String(index + 1);
    });
}

function collectTasksFromDOM(planDiv, tasks) {
    const cards = planDiv.querySelectorAll('.tp-task-card');
    // Clear and rebuild from DOM
    tasks.length = 0;
    cards.forEach(card => {
        const title = card.querySelector('.tp-task-title-text')?.textContent?.trim() || 'Untitled';
        const subs = [];
        card.querySelectorAll('.tp-subtask-text').forEach(el => {
            const t = el.textContent.trim();
            if (t) subs.push(t);
        });
        const attachments = Array.isArray(card._taskRef?.attachments) ? card._taskRef.attachments : [];
        tasks.push({
            title,
            subtasks: subs,
            attachments,
            id: card._taskRef?.id || card.dataset.taskId || createNodeId('tp-task')
        });
    });
}

function updateBadge(planDiv, tasks) {
    const badge = planDiv.querySelector('.tp-plan-badge');
    if (badge) {
        const totalSubs = tasks.reduce((sum, t) => sum + (t.subtasks?.length || 0), 0);
        badge.textContent = `${tasks.length} tasks · ${totalSubs} steps`;
    }
}

function pollExecution(jobId, logDiv, planDiv, chatHistory) {
    const eventSource = new EventSource(`/api/status/${jobId}`);

    eventSource.addEventListener('progress', (e) => {
        try {
            const data = JSON.parse(e.data);
            const action = data.current_action || data.step || '';
            if (action) {
                const stepEl = document.createElement('div');
                stepEl.className = 'tp-exec-step';
                if (action.includes('✅')) stepEl.classList.add('done');
                else if (action.includes('❌')) stepEl.classList.add('failed');
                else stepEl.classList.add('running');
                stepEl.textContent = action;
                logDiv.appendChild(stepEl);
                chatHistory.scrollTop = chatHistory.scrollHeight;
            }
        } catch (err) { /* ignore parse errors */ }
    });

    eventSource.addEventListener('done', (e) => {
        eventSource.close();
        try {
            const data = JSON.parse(e.data);
            const header = planDiv.querySelector('.tp-plan-title h3');
            // Let the server's verdict drive the header: only claim completion
            // when it actually said the plan completed.
            if (header) {
                const ok = String(data.reply || '').trim().startsWith('✅');
                header.textContent = ok ? '✅ Execution Complete' : '⚠️ Execution Finished';
            }

            if (data.reply) {
                const { addChatMessage } = window.__rafiqComponents || {};
                if (addChatMessage) {
                    addChatMessage(chatHistory, 'ai', data.reply, 'Task Runner');
                }
            }
        } catch (err) { /* ignore */ }
    });

    eventSource.addEventListener('error', () => {
        eventSource.close();
        const header = planDiv.querySelector('.tp-plan-title h3');
        if (header) header.textContent = '❌ Execution Error';
    });
}

function escHtml(text) {
    return String(text || '').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
