const { Client } = require("@notionhq/client");

/**
 * Bridge script to fetch tasks from Notion.
 * Accepts CLI arguments for configuration.
 */

const args = process.argv.slice(2);

function getArg(name) {
    const idx = args.indexOf(name);
    return (idx !== -1 && idx + 1 < args.length) ? args[idx + 1] : null;
}

const apiKey = getArg("--api-key");
const databaseId = getArg("--database-id");
const statusesStr = getArg("--statuses") || "In Progress,Todo";
const statuses = statusesStr.split(",").map(s => s.trim());

// 8-second self-timeout to prevent hanging processes
setTimeout(() => {
    console.log(JSON.stringify({ error: "Bridge timeout (8s)" }));
    process.exit(1);
}, 8000);

async function run() {
    if (!apiKey || !databaseId) {
        console.log(JSON.stringify({ error: "Missing API Key or Database ID" }));
        process.exit(1);
    }

    try {
        const notion = new Client({ auth: apiKey });
        
        // Build filters based on status
        const filters = statuses.map(s => ({
            property: "Status",
            status: { equals: s }
        }));

        const response = await notion.databases.query({
            database_id: databaseId,
            filter: filters.length > 0 ? (filters.length > 1 ? { or: filters } : filters[0]) : undefined
        });

        const results = response.results.map(page => {
            const props = page.properties;
            
            // Extract title
            let title = "Untitled Task";
            const titleProp = props.Name || props.Title || props.task_name;
            if (titleProp && titleProp.title && titleProp.title[0]) {
                title = titleProp.title[0].plain_text;
            }

            // Extract Priority
            let priority = "medium";
            const priorityProp = props.Priority || props.priority;
            if (priorityProp && priorityProp.select && priorityProp.select.name) {
                const p = priorityProp.select.name.toLowerCase();
                if (["high", "medium", "low"].includes(p)) priority = p;
            }

            // Extract Status
            let status = "pending";
            const statusProp = props.Status || props.status;
            if (statusProp && statusProp.status && statusProp.status.name) {
                const s = statusProp.status.name.toLowerCase();
                if (s.includes("done") || s.includes("complete")) status = "done";
                else if (s.includes("progress")) status = "in_progress";
                else status = "pending";
            }

            // Extract Date
            let due = null;
            const dateProp = props.Date || props.Due || props.due_date;
            if (dateProp && dateProp.date && dateProp.date.start) {
                due = dateProp.date.start;
            }

            // Extract Tags
            let tags = [];
            const tagsProp = props.Tags || props.tags || props.Labels;
            if (tagsProp && tagsProp.multi_select) {
                tags = tagsProp.multi_select.map(t => t.name);
            }

            return {
                id: page.id,
                title: title,
                source: "notion",
                priority: priority,
                due: due,
                status: status,
                subtasks: [],
                tags: tags,
                agent_insight: null,
                notion_url: page.url
            };
        });

        console.log(JSON.stringify(results));
        process.exit(0);
    } catch (error) {
        console.log(JSON.stringify({ error: error.message }));
        process.exit(1);
    }
}

run();
