const { JSDOM } = require('jsdom');
const fs = require('fs');
const html = fs.readFileSync('/home/mo/rafiq/ui/index.html', 'utf8');
const dom = new JSDOM(html, { url: "http://localhost:8000/", runScripts: "dangerously" });

dom.window.localStorage.setItem('rafiq_sessions', JSON.stringify({
    "test_id": { title: "Test", messages: [], timestamp: Date.now() }
}));
dom.window.sessionStorage.setItem('rafiq_session_id', 'test_id');

const componentsJs = fs.readFileSync('/home/mo/rafiq/ui/js/components.js', 'utf8');
const utilsJs = fs.readFileSync('/home/mo/rafiq/ui/js/utils.js', 'utf8');
const apiJs = fs.readFileSync('/home/mo/rafiq/ui/js/api.js', 'utf8');
const appJs = fs.readFileSync('/home/mo/rafiq/ui/js/app.js', 'utf8');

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
