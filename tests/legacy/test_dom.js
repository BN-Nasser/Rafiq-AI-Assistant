const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');
const workspaceRoot = path.join(__dirname, '..');

const html = fs.readFileSync(path.join(workspaceRoot, 'ui/index.html'), 'utf8');
const dom = new JSDOM(html, { url: "http://localhost:8000/", runScripts: "dangerously" });

dom.window.localStorage.setItem('rafiq_sessions', JSON.stringify({
    "test_id": { title: "Test", messages: [], timestamp: Date.now() }
}));
dom.window.sessionStorage.setItem('rafiq_session_id', 'test_id');

const componentsJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/components.js'), 'utf8');
const utilsJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/utils.js'), 'utf8');
const apiJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/api.js'), 'utf8');
const appJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/app.js'), 'utf8');

const script = `
  window.marked = { parse: text => text };
  ${utilsJs.replace(/export /g, '')}
  ${componentsJs.replace(/export /g, '').replace(/import .*;/g, '')}
  ${apiJs.replace(/export /g, '')}
  window.api = api;
  ${appJs.replace(/export /g, '').replace(/import .*;/g, '')}
`;

try {
  dom.window.eval(script);
  console.log("DOM loaded successfully!");
} catch (e) {
  console.log("CRASH AT:", e);
}
