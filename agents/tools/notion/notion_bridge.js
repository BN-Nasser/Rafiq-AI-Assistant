const apiKey = process.env.NOTION_API_KEY || process.argv.slice(2).find(a => a.startsWith('--api-key='))?.split('=')[1] || process.argv[process.argv.indexOf('--api-key') + 1];
const databaseId = process.argv.slice(2).find(a => a.startsWith('--database-id='))?.split('=')[1] || process.argv[process.argv.indexOf('--database-id') + 1];
const search = process.argv.slice(2).find(a => a.startsWith('--search='))?.split('=')[1] || (process.argv.indexOf('--search') !== -1 ? process.argv[process.argv.indexOf('--search') + 1] : null);
const statusesStr = process.argv.slice(2).find(a => a.startsWith('--statuses='))?.split('=')[1] || (process.argv.indexOf('--statuses') !== -1 ? process.argv[process.argv.indexOf('--statuses') + 1] : "In Progress,Todo");
const statuses = statusesStr.split(",").map(s => s.trim());
const updatePage = process.argv.slice(2).find(a => a.startsWith('--update-page='))?.split('=')[1] || (process.argv.indexOf('--update-page') !== -1 ? process.argv[process.argv.indexOf('--update-page') + 1] : null);
const newStatus = process.argv.slice(2).find(a => a.startsWith('--status='))?.split('=')[1] || (process.argv.indexOf('--status') !== -1 ? process.argv[process.argv.indexOf('--status') + 1] : null);

async function run() {
    if (!apiKey) {
        console.log(JSON.stringify({ error: "Missing API Key" }));
        process.exit(1);
    }

    try {
        if (updatePage) {
            // STATUS UPDATE MODE
            if (!newStatus) {
                console.log(JSON.stringify({ error: "Missing --status for page update" }));
                process.exit(1);
            }
            const response = await fetch(`https://api.notion.com/v1/pages/${updatePage}`, {
                method: 'PATCH',
                headers: {
                    'Authorization': `Bearer ${apiKey}`,
                    'Notion-Version': '2022-06-28',
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ properties: { Status: { status: { name: newStatus } } } })
            });
            const data = await response.json();
            if (!response.ok || data.object === 'error') {
                console.log(JSON.stringify({ error: data.message || `Notion API error ${response.status}` }));
                process.exit(1);
            }
            console.log(JSON.stringify({ ok: true, id: data.id || updatePage, status: newStatus }));
            process.exit(0);
        }

        if (search !== null) {
            // GLOBAL SEARCH MODE
            const response = await fetch(`https://api.notion.com/v1/search`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${apiKey}`,
                    'Notion-Version': '2022-06-28',
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ query: search, page_size: 20 })
            });
            const data = await response.json();
            if (!response.ok || data.object === 'error') {
                console.log(JSON.stringify({ error: data.message || `Notion API error ${response.status}` }));
                process.exit(1);
            }
            const items = (data.results || []).map(r => ({
                id: r.id,
                type: r.object,
                title: r.properties?.title?.title?.[0]?.plain_text || r.title?.[0]?.plain_text || "Untitled",
                url: r.url
            }));
            console.log(JSON.stringify(items));
            process.exit(0);
        }

        // DATABASE QUERY MODE (Existing logic)
        if (!databaseId) {
            console.log(JSON.stringify({ error: "Missing Database ID for query" }));
            process.exit(1);
        }
        // ... (rest of query logic remains same, I'll just use the fetch call I wrote earlier)
        const filters = statuses.map(s => ({
            property: "Status",
            status: { equals: s }
        }));
        const body = {
            filter: filters.length > 0 ? (filters.length > 1 ? { or: filters } : filters[0]) : undefined
        };
        const response = await fetch(`https://api.notion.com/v1/databases/${databaseId}/query`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${apiKey}`,
                'Notion-Version': '2022-06-28',
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(body)
        });
        const data = await response.json();
        if (!response.ok || data.object === 'error') {
            // Never report "no tasks" when the real answer is "Notion refused the request".
            console.log(JSON.stringify({ error: data.message || `Notion API error ${response.status}` }));
            process.exit(1);
        }
        // ... (rest of mapping logic)
        const results = (data.results || []).map(page => {
            const props = page.properties;
            let title = "Untitled Task";
            const titleProp = props.Name || props.Title || props.task_name || props.Task;
            if (titleProp) {
                const titleArray = titleProp.title || titleProp.rich_text || [];
                if (titleArray[0]) title = titleArray[0].plain_text;
            }
            // (Rest of the mapping I already have in the file)
            let priority = "medium";
            const priorityProp = props.Priority || props.priority;
            if (priorityProp && priorityProp.select && priorityProp.select.name) {
                const p = priorityProp.select.name.toLowerCase();
                if (["high", "medium", "low"].includes(p)) priority = p;
            }
            let status = "pending";
            const statusProp = props.Status || props.status;
            if (statusProp && statusProp.status && statusProp.status.name) {
                const s = statusProp.status.name.toLowerCase();
                if (s.includes("done") || s.includes("complete")) status = "done";
                else if (s.includes("progress")) status = "in_progress";
                else status = "pending";
            }
            let due = null;
            const dateProp = props.Date || props.Due || props.due_date;
            if (dateProp && dateProp.date && dateProp.date.start) {
                due = dateProp.date.start;
            }
            let tags = [];
            const tagsProp = props.Tags || props.tags || props.Labels;
            if (tagsProp && tagsProp.multi_select) {
                tags = tagsProp.multi_select.map(t => t.name);
            }
            return { id: page.id, title: title, source: "notion", priority: priority, due: due, status: status, subtasks: [], tags: tags, agent_insight: null, notion_url: page.url };
        });
        console.log(JSON.stringify(results));
    } catch (error) {
        console.log(JSON.stringify({ error: error.message }));
        process.exit(1);
    }
}
run();
