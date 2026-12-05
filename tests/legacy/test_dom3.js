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
const interestsJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/interests.js'), 'utf8');
const appJs = fs.readFileSync(path.join(workspaceRoot, 'ui/js/app.js'), 'utf8');

const stripImports = (code) => code.replace(/import\s+[\s\S]*?from\s+['"][^'"]+['"];?/g, '');
const stripExports = (code) => code.replace(/export\s+/g, '');

const script = `
  window.marked = { parse: text => text };
  window.alert = console.log;
  ${stripImports(stripExports(utilsJs))}
  ${stripImports(stripExports(componentsJs))}
  ${stripImports(stripExports(apiJs))}
  ${stripImports(stripExports(interestsJs))}
  window.api = api;
  ${stripImports(stripExports(appJs))}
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
