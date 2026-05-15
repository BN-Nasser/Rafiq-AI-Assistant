/**
 * Task Planner — Interactive UI Component for /task command
 * Renders inline in the chat as a rich task-building widget.
 */

const ICONS = {
    clipboard: '<svg viewBox="0 0 24 24"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"></path><rect x="8" y="2" width="8" height="4" rx="1" ry="1"></rect></svg>',
    plus: '<svg viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>',
    edit: '<svg viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path></svg>',
    trash: '<svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>',
    play: '<svg viewBox="0 0 24 24"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>',
    save: '<svg viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline></svg>',
    check: '<svg viewBox="0 0 24 24"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>',
    zap: '<svg viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>',
};

/**
 * Shows the hierarchical task tree builder in the chat.
 */
export function showTaskInput(chatHistory) {
    const wrapper = document.createElement('div');
    wrapper.className = 'chat-message ai';
    
    // Initial data structure: one empty task
    let taskTree = [{ title: '', children: [] }];

    wrapper.innerHTML = `
        <div class="task-planner-input" id="task-planner-widget">
            <div class="tp-header" style="display:flex; align-items:center; gap:12px; margin-bottom:10px;">
                <span style="color:var(--primary-blue)">${ICONS.clipboard}</span>
                <h3 style="margin:0; font-size:1.1rem; font-weight:700;">Project Architect</h3>
            </div>
            <p class="tp-desc" style="font-size:0.85rem; opacity:0.7; margin-bottom:15px;">Build your project hierarchy. Use (+) to add sub-tasks or new projects.</p>
            
            <div class="tp-tree-container" id="tree-root"></div>
            
            <button class="tp-btn-add-root" id="add-project-btn">
                ${ICONS.plus} Add New Project/Phase
            </button>

            <div class="tp-actions" style="margin-top:20px; display:flex; justify-content:flex-end; gap:12px;">
                <button class="tp-btn tp-btn-ghost" id="tp-cancel-btn">Cancel</button>
                <button class="tp-btn tp-btn-primary" id="tp-generate-btn">
                    ${ICONS.zap} Generate Deep Plan
                </button>
            </div>
        </div>
    `;
    chatHistory.appendChild(wrapper);
    chatHistory.scrollTop = chatHistory.scrollHeight;

    const treeContainer = wrapper.querySelector('#tree-root');

    const renderTree = () => {
        treeContainer.innerHTML = '';
        taskTree.forEach((node, i) => {
            renderNode(treeContainer, node, `${i + 1}`, taskTree);
        });
    };

    const renderNode = (container, node, index, parentArray) => {
        const nodeEl = document.createElement('div');
        nodeEl.className = 'tp-node';
        nodeEl.innerHTML = `
            <div class="tp-node-header">
                <span class="tp-node-num">${index}</span>
                <input class="tp-node-input" value="${node.title}" placeholder="Task title...">
                <div class="tp-node-actions">
                    <button class="tp-icon-btn add-child" title="Add Sub-task">
                        ${ICONS.plus}
                    </button>
                    <button class="tp-icon-btn delete" title="Remove">
                        ${ICONS.trash}
                    </button>
                </div>
            </div>
            <div class="tp-node-children"></div>
        `;

        const input = nodeEl.querySelector('.tp-node-input');
        input.addEventListener('input', (e) => node.title = e.target.value);
        
        // Add child
        nodeEl.querySelector('.add-child').addEventListener('click', () => {
            node.children = node.children || [];
            node.children.push({ title: '', children: [] });
            renderTree();
        });

        // Delete
        nodeEl.querySelector('.delete').addEventListener('click', () => {
            const idx = parentArray.indexOf(node);
            if (idx > -1) parentArray.splice(idx, 1);
            if (taskTree.length === 0) taskTree.push({ title: '', children: [] });
            renderTree();
        });

        const childrenContainer = nodeEl.querySelector('.tp-node-children');
        if (node.children && node.children.length > 0) {
            node.children.forEach((child, j) => {
                renderNode(childrenContainer, child, `${index}.${j + 1}`, node.children);
            });
        }

        container.appendChild(nodeEl);
    };

    renderTree();

    // Add Project/Root button
    wrapper.querySelector('#add-project-btn').addEventListener('click', () => {
        taskTree.push({ title: '', children: [] });
        renderTree();
    });

    // Cancel
    wrapper.querySelector('#tp-cancel-btn').addEventListener('click', () => wrapper.remove());

    // Generate
    wrapper.querySelector('#tp-generate-btn').addEventListener('click', async () => {
        // Flatten or convert the tree to the backend expected structure
        const simplified = [];
        const process = (nodes, prefix = "") => {
            nodes.forEach((n, i) => {
                const num = prefix ? `${prefix}.${i+1}` : `${i+1}`;
                if (n.title) {
                    if (!prefix) {
                        simplified.push({ title: n.title, subtasks: [] });
                    } else {
                        simplified[simplified.length - 1].subtasks.push(`${num} ${n.title}`);
                    }
                }
                if (n.children) process(n.children, num);
            });
        };
        process(taskTree);

        if (simplified.length === 0) return;

        wrapper.querySelector('.task-planner-input').innerHTML = `
            <div class="tp-loading">
                <div class="spinner"></div>
                Architecting ${simplified.length} Projects...
            </div>
        `;

        try {
            const resp = await fetch('/api/tasks/generate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ tasks: simplified.map(s => s.title + "\n" + s.subtasks.join("\n")) })
            });
            const data = await resp.json();
            wrapper.innerHTML = '';
            renderTaskPlan(wrapper, data.tasks, data.filepath, chatHistory);
        } catch (e) {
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
export function renderTaskPlan(container, tasks, filepath, chatHistory) {
    if (!chatHistory) chatHistory = document.getElementById('chat-messages');
    const planDiv = document.createElement('div');
    planDiv.className = 'task-plan-view';

    let totalSubs = tasks.reduce((sum, t) => sum + (t.subtasks?.length || 0), 0);

    planDiv.innerHTML = `
        <div class="tp-plan-header">
            <div class="tp-plan-title">
                ${ICONS.check}
                <h3>Execution Plan</h3>
            </div>
            <span class="tp-plan-badge">${tasks.length} tasks · ${totalSubs} steps</span>
        </div>
        <div class="tp-tasks-list"></div>
        <div class="tp-plan-controls">
            <button class="tp-add-task" id="tp-add-main-task">
                ${ICONS.plus}
                Add Main Task
            </button>
            <button class="tp-btn-ghost" id="tp-preview-md">
                ${ICONS.edit}
                Preview Markdown
            </button>
            <button class="tp-btn-ghost" id="tp-back-to-input">
                ${ICONS.edit}
                Back to Edit
            </button>
        </div>
        <div class="tp-bottom-actions">
            <button class="tp-btn-save" id="tp-save-changes">
                ${ICONS.save}
                Update Draft
            </button>
            <button class="tp-btn-execute" id="tp-execute-btn">
                ${ICONS.play}
                Submit & Execute
            </button>
        </div>
    `;
    
    // Back to input
    planDiv.querySelector('#tp-back-to-input').addEventListener('click', () => {
        showTaskInput(chatHistory);
        container.remove();
    });

    container.appendChild(planDiv);

    const tasksList = planDiv.querySelector('.tp-tasks-list');

    // Render each task card
    tasks.forEach((task, idx) => {
        renderTaskCard(tasksList, task, idx, tasks);
    });

    // Add Main Task button
    planDiv.querySelector('#tp-add-main-task').addEventListener('click', () => {
        const newTask = { title: 'New Task', subtasks: ['Step 1'] };
        tasks.push(newTask);
        renderTaskCard(tasksList, newTask, tasks.length - 1, tasks);
        updateBadge(planDiv, tasks);
    });

    // Save Changes
    planDiv.querySelector('#tp-save-changes').addEventListener('click', async () => {
        // Collect current state from DOM
        collectTasksFromDOM(planDiv, tasks);

        try {
            await fetch('/api/tasks/update', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ filepath, tasks })
            });

            // Re-render
            tasksList.innerHTML = '';
            tasks.forEach((task, idx) => renderTaskCard(tasksList, task, idx, tasks));
            updateBadge(planDiv, tasks);

            // Flash success
            const btn = planDiv.querySelector('#tp-save-changes');
            btn.textContent = '✅ Saved!';
            setTimeout(() => { btn.innerHTML = `${ICONS.save} Save Changes`; }, 1500);
        } catch (e) {
            console.error('Save failed:', e);
        }
    });

    // Execute
    planDiv.querySelector('#tp-execute-btn').addEventListener('click', async () => {
        // First save
        collectTasksFromDOM(planDiv, tasks);

        try {
            await fetch('/api/tasks/update', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ filepath, tasks })
            });

            const resp = await fetch('/api/tasks/approve', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ filepath })
            });
            const data = await resp.json();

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
        }
    });

    chatHistory.scrollTop = chatHistory.scrollHeight;
}

function renderTaskCard(container, task, idx, allTasks) {
    const card = document.createElement('div');
    card.className = 'tp-task-card';
    card.dataset.taskIdx = idx;

    card.innerHTML = `
        <div class="tp-task-header">
            <div class="tp-task-title">
                <span class="tp-task-num">${idx + 1}</span>
                <span class="tp-task-title-text" contenteditable="true">${escHtml(task.title)}</span>
            </div>
            <div class="tp-task-actions">
                <button class="tp-icon-btn edit" title="Edit task title">
                    ${ICONS.edit}
                </button>
                <button class="tp-icon-btn delete" title="Delete task">
                    ${ICONS.trash}
                </button>
            </div>
        </div>
        <div class="tp-subtasks"></div>
    `;

    const subtasksList = card.querySelector('.tp-subtasks');

    // Render subtasks
    (task.subtasks || []).forEach((sub, sIdx) => {
        const subText = typeof sub === 'string' ? sub : sub.title || '';
        renderSubtask(subtasksList, subText, sIdx, task);
    });

    // Add subtask button
    const addBtn = document.createElement('button');
    addBtn.className = 'tp-add-subtask';
    addBtn.innerHTML = `${ICONS.plus} Add Step`;
    addBtn.addEventListener('click', () => {
        const newSub = 'New step';
        task.subtasks = task.subtasks || [];
        task.subtasks.push(newSub);
        renderSubtask(subtasksList, newSub, task.subtasks.length - 1, task);
    });
    subtasksList.appendChild(addBtn);

    // Delete task
    card.querySelector('.tp-icon-btn.delete').addEventListener('click', () => {
        const realIdx = allTasks.indexOf(task);
        if (realIdx > -1) allTasks.splice(realIdx, 1);
        card.remove();
        // Re-number remaining cards
        container.querySelectorAll('.tp-task-card').forEach((c, i) => {
            const num = c.querySelector('.tp-task-num');
            if (num) num.textContent = i + 1;
            c.dataset.taskIdx = i;
        });
    });

    // Title editing
    const titleEl = card.querySelector('.tp-task-title-text');
    titleEl.addEventListener('blur', () => {
        task.title = titleEl.textContent.trim() || 'Untitled';
    });
    titleEl.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); titleEl.blur(); }
    });

    container.appendChild(card);
}

function renderSubtask(container, text, sIdx, task) {
    const sub = document.createElement('div');
    sub.className = 'tp-subtask';
    sub.dataset.subIdx = sIdx;

    sub.innerHTML = `
        <span class="tp-subtask-dot"></span>
        <span class="tp-subtask-text" contenteditable="true">${escHtml(text)}</span>
        <div class="tp-subtask-actions">
            <button class="tp-icon-btn delete" title="Delete step">
                ${ICONS.trash}
            </button>
        </div>
    `;

    // Delete subtask
    sub.querySelector('.tp-icon-btn.delete').addEventListener('click', () => {
        const realIdx = Array.from(container.querySelectorAll('.tp-subtask')).indexOf(sub);
        if (realIdx > -1 && task.subtasks) task.subtasks.splice(realIdx, 1);
        sub.remove();
    });

    // Inline edit
    const textEl = sub.querySelector('.tp-subtask-text');
    textEl.addEventListener('blur', () => {
        const realIdx = Array.from(container.querySelectorAll('.tp-subtask')).indexOf(sub);
        if (realIdx > -1 && task.subtasks) {
            task.subtasks[realIdx] = textEl.textContent.trim() || 'Untitled step';
        }
    });
    textEl.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); textEl.blur(); }
    });

    // Insert before the "Add Step" button
    const addBtn = container.querySelector('.tp-add-subtask');
    if (addBtn) {
        container.insertBefore(sub, addBtn);
    } else {
        container.appendChild(sub);
    }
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
        tasks.push({ title, subtasks: subs });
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
            if (header) header.textContent = '✅ Execution Complete';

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
