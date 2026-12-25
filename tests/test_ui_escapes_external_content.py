"""Mail and scraped pages were rendered as markup.

Three places put text written by someone else straight into innerHTML:

- ui/js/components.js renderBriefingEmails: an email's sender, date, subject and
  snippet.
- ui/js/components.js renderNewsArticles: a scraped article's title, source,
  summary and its url as an href (a javascript: url ran on click).
- ui/js/app.js renderEmailList and the message view: the same fields again.

This page shares an origin with the local API, so markup in an email subject ran
with the app's own access to the user's mail, files and messages. escapeHtml()
and safeHref() now sit in components.js, every one of those fields goes through
them, and a link is only drawn when it is http(s).

The checks below are source-shape plus a node run of the real functions against
hostile payloads, since the repo has no browser test runner.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPONENTS = (ROOT / "ui" / "js" / "components.js").read_text(encoding="utf-8")
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")


def test_the_helpers_exist():
    assert "export function escapeHtml(value)" in COMPONENTS
    assert "export function safeHref(url)" in COMPONENTS
    assert r"/^https?:\/\//i.test(raw)" in COMPONENTS


def test_every_external_field_is_escaped():
    news = COMPONENTS[COMPONENTS.index("export function renderNewsArticles"):COMPONENTS.index("export function renderDownloads")]
    assert "${escapeHtml(article.importance)}" in news
    assert "${escapeHtml(article.source)}" in news
    assert "${escapeHtml(article.summary)}" in news
    assert "const title = escapeHtml(article.title);" in news, "the article title is still raw markup"
    assert "${article.title}" not in news
    assert "${article.url}" not in news, "the article url is still used as a raw href"
    assert "const href = safeHref(article.url);" in news

    mail = COMPONENTS[COMPONENTS.index("export function renderBriefingEmails"):COMPONENTS.index("export function renderTasksSuite")]
    for field in ("em.sender", "em.date", "em.subject", "em.snippet"):
        assert f"${{escapeHtml({field})}}" in mail, f"{field} is still raw markup"
    assert "(Array.isArray(emails) ? emails : [])" in mail

    email_list = APP[APP.index("async function renderEmailList"):APP.index(" * The email panel's read problem")]
    assert "escapeHtml((m.from || m.sender || '').toString())" in email_list
    assert "escapeHtml((m.subject || '').toString())" in email_list
    assert "escapeHtml((m.snippet || '').toString())" in email_list
    assert "escapeHtml((m.id || m.message_id || '').toString())" in email_list


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_hostile_content_is_not_markup(tmp_path):
    harness = tmp_path / "escape.js"
    harness.write_text(_HARNESS)
    import os

    env = dict(os.environ, RAFIQ_ROOT=str(ROOT))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True, env=env)
    result = json.loads(out.stdout.strip().splitlines()[-1])

    assert result["news_hostile"]["script"] is False
    assert result["news_hostile"]["img"] is False
    assert result["news_hostile"]["javascript_href"] is False
    assert result["news_hostile"]["escaped_title"] is True
    assert result["news_safe"]["link_kept"] is True
    assert result["news_safe"]["rel"] is True
    assert result["mail_hostile"]["script"] is False
    assert result["mail_hostile"]["img"] is False
    assert result["mail_hostile"]["iframe"] is False
    assert result["mail_hostile"]["escaped_sender"] is True
    assert result["mail_missing"]["ok"] is True
    assert result["list_hostile"]["script"] is False
    assert result["list_hostile"]["escaped_subject"] is True
    assert result["list_hostile"]["escaped_id"] is True


_HARNESS = r"""
const fs = require('fs'), path = require('path'), vm = require('vm');
const root = process.env.RAFIQ_ROOT;
const comp = fs.readFileSync(path.join(root, 'ui/js/components.js'), 'utf8');
const app = fs.readFileSync(path.join(root, 'ui/js/app.js'), 'utf8');

function slice(text, a, b) { return text.slice(text.indexOf(a), text.indexOf(b)); }
const code = [
  slice(comp, 'export function escapeHtml', 'export function renderCodeExecutionResult'),
  slice(comp, 'export function renderNewsArticles', 'export function renderDownloads'),
  slice(comp, 'export function renderBriefingEmails', 'export function renderTasksSuite'),
  slice(app, 'async function renderEmailList', '/**\n * The email panel'),
].join('\n').replace(/^export /gm, '');

function makeEl() { return { className: '', innerHTML: '', style: {}, children: [], appendChild(c) { this.children.push(c); } }; }
const sandbox = { console, String, Array, RegExp, createElement: () => makeEl() };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(code + '\nglobalThis.__x = { renderNewsArticles, renderBriefingEmails, renderEmailList };', sandbox);

(async () => {
  const r = {};
  const c = makeEl();
  sandbox.__x.renderNewsArticles(c, [{ importance: 'high"><script>alert(1)</script>', source: '<img src=x onerror=alert(2)>',
    title: 'Title <b>bold</b>', summary: 'Sum <script>alert(3)</script>', url: 'javascript:alert(4)' }]);
  const news = c.children[0].children[0].innerHTML;
  r.news_hostile = { script: /<script/i.test(news), img: /<img/i.test(news), javascript_href: /href="javascript:/i.test(news),
    escaped_title: news.includes('Title &lt;b&gt;bold&lt;/b&gt;') };

  const c2 = makeEl();
  sandbox.__x.renderNewsArticles(c2, [{ importance: 'low', source: 'Example', title: 'Ok', summary: 'Fine', url: 'https://example.com/a?b=1' }]);
  const safe = c2.children[0].children[0].innerHTML;
  r.news_safe = { link_kept: safe.includes('href="https://example.com/a?b=1"'), rel: safe.includes('rel="noopener noreferrer"') };

  const box = makeEl();
  sandbox.__x.renderBriefingEmails(box, [{ sender: '<script>alert(5)</script>@x.com', date: '<b>today</b>',
    subject: 'Hi <img src=x>', snippet: '<iframe src=//evil>' }]);
  const mail = box.innerHTML;
  r.mail_hostile = { script: /<script/i.test(mail), img: /<img/i.test(mail), iframe: /<iframe/i.test(mail),
    escaped_sender: mail.includes('&lt;script&gt;alert(5)&lt;/script&gt;@x.com') };

  const box2 = makeEl();
  sandbox.__x.renderBriefingEmails(box2, undefined);
  r.mail_missing = { ok: box2.innerHTML.startsWith('<div class="news-grid"') };

  const list = makeEl();
  await sandbox.__x.renderEmailList(list, [{ from: '<img src=x onerror=alert(1)>', subject: 'Hi <script>alert(2)</script>',
    snippet: '<b>x</b>', date: '<i>d</i>', id: '"><script>alert(3)</script>', is_unread: true }]);
  const html = list.innerHTML;
  r.list_hostile = { script: /<script/i.test(html), escaped_subject: html.includes('Hi &lt;script&gt;alert(2)&lt;/script&gt;'),
    escaped_id: html.includes('data-id="&quot;&gt;&lt;script&gt;') };

  console.log(JSON.stringify(r));
})();
"""
