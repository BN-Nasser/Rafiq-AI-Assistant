const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');
const workspaceRoot = path.join(__dirname, '..');

const html = fs.readFileSync(path.join(workspaceRoot, 'ui/index.html'), 'utf8');

const options = {
    url: "http://localhost:8000/",
    runScripts: "dangerously",
    resources: "usable"
};

const dom = new JSDOM(html, options);

dom.window.localStorage.setItem('rafiq_sessions', JSON.stringify({
    "test_id": { title: "Test", messages: [], timestamp: Date.now() }
}));
dom.window.sessionStorage.setItem('rafiq_session_id', 'test_id');

// Read app.js and components.js and run them in context
const componentsJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/components.js'), 'utf8');
const utilsJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/utils.js'), 'utf8');
const apiJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/api.js'), 'utf8');
const interestsJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/interests.js'), 'utf8');
const appJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/app.js'), 'utf8');

// Combine everything into one giant script to avoid module issues
const script = `
  window.marked = { parse: text => text };
  window.alert = console.log;
  ${utilsJs.replace(/export /g, '')}
  ${componentsJs.replace(/export /g, '').replace(/import .*;/g, '')}
  ${apiJs.replace(/export /g, '')}
  ${interestsJs.replace(/export /g, '')}
  window.api = api;
  ${appJs.replace(/export /g, '').replace(/import .*;/g, '')}
`;

dom.window.onerror = function(msg, url, line, col, err) {
  console.log("ERROR CAUGHT:", msg, "Line:", line);
};

try {
  dom.window.eval(script);
  console.log("DOM loaded successfully!");
} catch (e) {
  console.log("CRASH AT:", e);
}
