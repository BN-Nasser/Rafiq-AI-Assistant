const { Client } = require("@notionhq/client");

/**
 * Bridge script to fetch tasks from Notion.
 * Uses standard Notion Client but adheres to Rafiq unified schema requirements.
 */
async function getTasks() {
    const apiKey = process.env.NOTION_API_KEY;
    const databaseId = process.env.NOTION_DATABASE_ID;
    const filterStatusStr = process.env.FILTER_STATUS || '[]';
    
    let filterStatus = [];
    try {
        filterStatus = JSON.parse(filterStatusStr);
    } catch (e) {
        filterStatus = ["In Progress", "Todo"];
    }

    if (!apiKey || !databaseId) {
        return [];
    }

    try {
        const notion = new Client({ auth: apiKey });
        
        // Build filters based on status
        const filters = filterStatus.map(s => ({
            property: "Status",
            status: { equals: s }
        }));

        const response = await notion.databases.query({
            database_id: databaseId,
            filter: filters.length > 0 ? (filters.length > 1 ? { or: filters } : filters[0]) : undefined
        });

        return response.results.map(page => {
            const props = page.properties;
            
            // Extract title (Name property is standard in many task templates)
            let title = "Untitled Task";
            const titleProp = props.Name || props.Title || props.task_name;
            if (titleProp && titleProp.title && titleProp.title[0]) {
                title = titleProp.title[0].plain_text;
            }

            // Extract Priority
            let priority = "medium";
            const priorityProp = props.Priority || props.priority;
            if (priorityProp && priorityProp.select && priorityProp.select.name) {
                priority = priorityProp.select.name.toLowerCase();
            }

            // Extract Status
            let status = "pending";
            const statusProp = props.Status || props.status;
            if (statusProp && statusProp.status && statusProp.status.name) {
                status = statusProp.status.name.toLowerCase();
                if (status.includes("done") || status.includes("complete")) status = "done";
                else if (status.includes("progress")) status = "in_progress";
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
                priority: priority,
                status: status,
                due: due,
                subtasks: [], 
                tags: tags,
                insight: ""
            };
        });
    } catch (error) {
        console.error("Notion API Error:", error.message);
        return [];
    }
}

getTasks().then(tasks => {
    console.log(JSON.stringify(tasks));
    process.exit(0);
}).catch(err => {
    console.error("Bridge Failure:", err);
    process.exit(1);
});
