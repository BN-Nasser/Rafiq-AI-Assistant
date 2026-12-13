const { Client, LocalAuth, MessageMedia } = require('whatsapp-web.js');
const qrcode = require('qrcode');
const express = require('express');
const axios = require('axios');
const path = require('path');
const fs = require('fs');
// Load environment variables explicitly using dotenv
const mime = require('mime');
const util = require('util');
require('dotenv').config({ path: path.join(__dirname, '..', '..', '.env') });
require('dotenv').config({ path: path.join(__dirname, '..', '..', 'config', 'envs', 'services.env') });

/** Last inbound user message (for reply-thread media send; helps some @lid / self-chat cases). */
let lastInboundUserMessage = null;

/** Extensions that WhatsApp handles reliably as documents (not “gallery” media). */
const SEND_AS_DOCUMENT_EXT = new Set([
    '.zip', '.rar', '.7z', '.tar', '.gz', '.tgz',
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
    '.txt', '.csv', '.json', '.xml', '.py', '.js', '.ts', '.md',
]);

function sanitizeCaption(text) {
    if (!text || typeof text !== 'string') return '';
    return text
        .replace(/[\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/g, '')
        .trim()
        .slice(0, 1020);
}

/**
 * Build MessageMedia from an absolute file path (binary-safe read).
 * Never use readFileSync(..., { encoding: 'base64' }) alone — pair with size checks.
 */
function buildMessageMediaFromFile(absPath) {
    const abs = path.resolve(String(absPath || '').trim());
    if (!fs.existsSync(abs)) {
        throw new Error(`media file missing: ${abs}`);
    }
    const st = fs.statSync(abs);
    if (!st.isFile()) {
        throw new Error(`media path is not a regular file: ${abs}`);
    }
    if (st.size === 0) {
        throw new Error(`media file is empty (0 bytes): ${abs}`);
    }
    const buf = fs.readFileSync(abs);
    if (!buf.length) {
        throw new Error(`read returned 0 bytes despite non-zero size: ${abs}`);
    }
    const ext = path.extname(abs).toLowerCase();
    let mimetype = mime.getType(abs) || (ext ? mime.getType(`file${ext}`) : null);
    if (ext === '.zip') {
        mimetype = 'application/zip';
    }
    if (!mimetype) {
        mimetype = 'application/octet-stream';
    }
    const rawName = path.basename(abs);
    const filename = rawName.replace(/[/\x00-\x1f]/g, '_').slice(0, 200) || `file${ext || '.bin'}`;
    const b64 = buf.toString('base64');
    return new MessageMedia(mimetype, b64, filename, st.size);
}

/**
 * Linked-device / “message yourself” chats often need @lid (or PN) instead of @c.us.
 * Try LID first when WA exposes it.
 */
async function resolveRecipientIds(client, to) {
    const out = [];
    const push = (id) => {
        if (id && typeof id === 'string' && !out.includes(id)) {
            out.push(id);
        }
    };
    if (!to) {
        return [];
    }
    try {
        const pairs = await client.getContactLidAndPhone([to]);
        const p = pairs && pairs[0];
        if (p) {
            if (p.lid) {
                push(p.lid);
            }
            if (p.pn) {
                push(p.pn);
            }
        }
    } catch (e) {
        console.error('[WA] getContactLidAndPhone failed:', e?.message || e);
    }
    // Alternate PN JID used by some WA Web code paths
    if (to.endsWith('@c.us')) {
        const digits = to.slice(0, -5);
        if (/^\d+$/.test(digits)) {
            push(`${digits}@s.whatsapp.net`);
        }
    }
    push(to);
    return out;
}

/**
 * Send media with fallbacks: LID/PN/@c.us, document mode, caption sanitize.
 * Reads bytes directly from the resolved source path (avoids empty temp copies).
 */
async function sendMediaToChat(client, to, media_path, body) {
    const caption = sanitizeCaption(body);
    const resolved = path.resolve(String(media_path || '').trim());
    const ext = path.extname(resolved).toLowerCase();
    const asDocument = SEND_AS_DOCUMENT_EXT.has(ext);

    const media = buildMessageMediaFromFile(resolved);
    console.log(
        `[WA] media source ${resolved} filesize=${media.filesize ?? '?'} base64Chars=${media?.data?.length || 0}`,
    );

    // Prefer replying in-thread to the user's last message (often fixes broken direct sends to self / LID).
    if (lastInboundUserMessage) {
        const lm = lastInboundUserMessage;
        const fromChat = lm.from || '';
        const authorChat = lm.author || '';
        const digits = (s) => (s || '').replace(/\D/g, '');
        const toDigits = digits(to);
        const matchesTo =
            fromChat === to ||
            authorChat === to ||
            (toDigits.length > 6 &&
                (toDigits === digits(fromChat) || toDigits === digits(authorChat)));
        if (matchesTo) {
            const replyAttempts = [
                { label: 'reply+caption+doc', caption, sendMediaAsDocument: asDocument },
                { label: 'reply+no-caption+doc', caption: '', sendMediaAsDocument: true },
            ];
            for (const a of replyAttempts) {
                try {
                    console.log(`[WA] send try ${a.label} (reply to last inbound)`);
                    await lm.reply(media, undefined, {
                        caption: a.caption,
                        sendMediaAsDocument: a.sendMediaAsDocument,
                    });
                    console.log(`[WA] Media sent (${a.label}) via reply thread`);
                    return;
                } catch (e) {
                    console.error(`[WA] reply thread failed (${a.label}):`, e?.message || e);
                }
            }
        }
    }

    const dests = await resolveRecipientIds(client, to);
    console.log(`[WA] send targets order: ${dests.join(' → ')}`);

    const attempts = [
        { label: 'caption+document', caption, sendMediaAsDocument: asDocument },
        { label: 'no-caption+document', caption: '', sendMediaAsDocument: true },
        { label: 'caption+no-document', caption, sendMediaAsDocument: false },
        { label: 'bare', caption: '', sendMediaAsDocument: false },
    ];

    let lastErr;
    for (const dest of dests) {
        let chat;
        try {
            chat = await client.getChatById(dest);
            if (chat && typeof chat.fetchMessages === 'function') {
                await chat.fetchMessages({ limit: 1 });
            }
        } catch (e) {
            console.error(`[WA] getChatById(${dest}) failed, will use client.sendMessage:`, e?.message || e);
        }
        for (const a of attempts) {
            try {
                console.log(`[WA] send try ${a.label} → ${dest}`);
                if (chat) {
                    await chat.sendMessage(media, {
                        caption: a.caption,
                        sendMediaAsDocument: a.sendMediaAsDocument,
                    });
                } else {
                    await client.sendMessage(dest, media, {
                        caption: a.caption,
                        sendMediaAsDocument: a.sendMediaAsDocument,
                    });
                }
                console.log(`[WA] Media sent (${a.label}) via ${dest}`);
                return;
            } catch (e) {
                lastErr = e;
                console.error(`[WA] send try failed (${a.label} @ ${dest}):`, e?.message || e);
            }
        }
    }
    throw lastErr;
}

const app = express();
app.use(express.json());

let lastQr = null;
let lastQrBase64 = null;
let clientStatus = 'initializing';
const processedMessages = new Set();

// More robust session directory with cleanup
const sessionDir = path.join(__dirname, '.wwebjs_auth');

const waClientOptions = {
    authStrategy: new LocalAuth({
        clientId: 'rafiq-bot',
        dataPath: sessionDir
    }),
    puppeteer: {
        headless: true,
        args: [
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-dev-shm-usage',
            '--disable-accelerated-2d-canvas',
            '--no-first-run',
            '--no-zygote',
            '--disable-gpu'
        ],
        timeout: 60000,
        // Large media uploads can exceed default CDP timeouts and surface as cryptic page errors.
        protocolTimeout: 600000,
    },
};

// Optional: pin a known WA Web HTML build (requires session dir compatible; see wppconnect-team/wa-version).
const pinned = process.env.WHATSAPP_WEB_VERSION;
if (pinned) {
    waClientOptions.webVersion = pinned;
    waClientOptions.webVersionCache = {
        type: 'remote',
        remotePath:
            'https://raw.githubusercontent.com/wppconnect-team/wa-version/main/html/{version}.html',
        strict: false,
    };
    console.log(`[WA] Using pinned WhatsApp Web version: ${pinned}`);
}

const client = new Client(waClientOptions);

// Better error handling
client.on('auth_failure', (msg) => {
    console.error('Authentication failed:', msg);
    // Force re-authentication by deleting session
    if (fs.existsSync(sessionDir)) {
        fs.rmSync(sessionDir, { recursive: true });
        console.log('Session cleared. Please re-authenticate.');
    }
});

// Note: main disconnected handler is at the bottom of the file (single handler to avoid duplicates)

client.on('qr', (qr) => {
    lastQr = qr;
    clientStatus = 'qr';
    
    // Save QR to image file for the UI
    const qrPath = path.join(__dirname, '../../ui/img/whatsapp_qr.png');
    qrcode.toFile(qrPath, qr, { scale: 10 }, (err) => {
        if (err) console.error('[WA] Failed to save QR image:', err);
        else console.log('[WA] QR Image saved to:', qrPath);
    });

    // Generate base64 data URL for API consumers
    qrcode.toDataURL(qr, { width: 512, margin: 2 }, (err, dataUrl) => {
        if (!err) {
            lastQrBase64 = dataUrl;
            console.log('[WA] QR base64 data URL generated');
        }
    });

    // Emit to webhook subscribers
    qrcode.toDataURL(qr, { width: 512, margin: 2 }, (err, dataUrl) => {
        if (!err) emitWebhook('session.qr', { code: qr, image: dataUrl });
    });

    console.log('\n  [SCAN QR CODE - WhatsApp]\n');
    qrcode.toString(qr, { type: 'terminal', small: true, margin: 1 }, (err, str) => {
        if (!err) console.log(str);
    });
});

client.on('ready', () => {
    // Guard against duplicate 'ready' events (whatsapp-web.js can fire multiple times)
    if (clientStatus === 'ready') {
        return;
    }
    lastQr = null;
    lastQrBase64 = null;
    clientStatus = 'ready';
    retries = 0;
    console.log('WhatsApp Client is ready!');
    emitWebhook('session.status', { status: 'ready', phoneNumber: client.info?.wid?.user });

    // Enable browser console & error logging for debugging
    if (client.pupPage) {
        client.pupPage.on('console', msg => {
            const text = msg.text();
            // Filter out extremely noisy or irrelevant messages if needed, but print errors
            if (msg.type() === 'error' || text.includes('Error') || text.includes('fail')) {
                console.log(`[WA-BROWSER-CONSOLE-ERROR] [${msg.type()}] ${text}`);
            }
        });
        client.pupPage.on('pageerror', err => {
            console.error('[WA-BROWSER-PAGEERROR]', err.message);
        });
    }

    // Auto-sync contacts & groups on first ready
    setTimeout(() => {
        syncContactsAndGroups().catch(e => console.error('[WA] Auto-sync on ready failed:', e.message));
    }, 5000);
});

// ── Local Contacts & Groups Cache ─────────────────────────────────
const CONTACTS_CACHE_FILE = path.join(__dirname, '..', '..', 'data', 'whatsapp_contacts_cache.json');
const SYNC_INTERVAL_MS = 7 * 24 * 60 * 60 * 1000; // 1 week

function _loadCache() {
    try {
        if (fs.existsSync(CONTACTS_CACHE_FILE)) {
            return JSON.parse(fs.readFileSync(CONTACTS_CACHE_FILE, 'utf-8'));
        }
    } catch (e) {
        console.error('[WA] Failed to load contacts cache:', e.message);
    }
    return { contacts: [], groups: [], lastSynced: null };
}

function _saveCache(data) {
    try {
        const dir = path.dirname(CONTACTS_CACHE_FILE);
        if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
        fs.writeFileSync(CONTACTS_CACHE_FILE, JSON.stringify(data, null, 2), 'utf-8');
    } catch (e) {
        console.error('[WA] Failed to save contacts cache:', e.message);
    }
}

function promiseWithTimeout(promise, ms, defaultValue = []) {
    let timeoutId;
    const timeoutPromise = new Promise((resolve) => {
        timeoutId = setTimeout(() => {
            console.warn(`[WA] Sync operation timed out after ${ms}ms. Proceeding with default values.`);
            resolve(defaultValue);
        }, ms);
    });
    return Promise.race([
        promise.then((res) => {
            clearTimeout(timeoutId);
            return res;
        }),
        timeoutPromise
    ]);
}

async function syncContactsAndGroups() {
    if (clientStatus !== 'ready') {
        console.log('[WA] Sync skipped — client not ready.');
        return null;
    }
    console.log('[WA] Syncing contacts & groups to local cache...');

    const rawContacts = await promiseWithTimeout(client.getContacts(), 15000, []);
    const contacts = rawContacts
        .filter(c => c.isMyContact && !c.isGroup && !c.isMe && c.name)
        .map(c => ({
            id: c.id._serialized,
            name: c.name || c.pushname || c.number,
            number: c.number,
            pushname: c.pushname || '',
            isBlocked: c.isBlocked || false,
        }))
        .sort((a, b) => (a.name || '').localeCompare(b.name || ''));

    const chats = await promiseWithTimeout(client.getChats(), 15000, []);

    const groups = chats
        .filter(c => c.isGroup)
        .map(c => ({
            id: c.id._serialized,
            name: c.name,
            participantCount: c.participants?.length || 0,
            description: c.description || '',
            isReadOnly: c.isReadOnly || false,
        }))
        .sort((a, b) => (a.name || '').localeCompare(b.name || ''));

    const cacheData = {
        contacts,
        groups,
        totalContacts: contacts.length,
        totalGroups: groups.length,
        lastSynced: new Date().toISOString(),
    };
    _saveCache(cacheData);
    console.log(`[WA] Cache synced: ${contacts.length} contacts, ${groups.length} groups.`);
    return cacheData;
}

// Weekly auto-sync timer
setInterval(async () => {
    if (clientStatus === 'ready') {
        try {
            await syncContactsAndGroups();
        } catch (e) {
            console.error('[WA] Weekly auto-sync failed:', e.message);
        }
    }
}, SYNC_INTERVAL_MS);

async function forwardMessage(msg) {
    const mySerialized = client.info?.wid?._serialized || '';
    const myNumber = client.info?.wid?.user || '';
    const ownerNumber = process.env.WHATSAPP_OWNER_NUMBER || process.env.DEFAULT_USER_CONTACT || '';

    let myLid = '';
    try {
        if (client.pupPage) {
            myLid = await client.pupPage.evaluate(() => {
                return window.require('WAWebUserPrefsMeUser')?.getMaybeMeLidUser()?._serialized || '';
            });
        }
    } catch (e) {
        // Suppress
    }

    let senderNumber = '';
    try {
        const contact = await msg.getContact();
        senderNumber = contact.number || '';
    } catch (err) {
        console.error('[WA] Failed to get contact number:', err.message);
    }
    if (!senderNumber && msg.from) {
        const digits = msg.from.split('@')[0].replace(/\D/g, '');
        if (digits) {
            senderNumber = digits;
        }
    }

    console.log(`[WA DEBUG TRACE] msg.from=${msg.from}, msg.to=${msg.to}, msg.fromMe=${msg.fromMe}, myNumber=${myNumber}, mySerialized=${mySerialized}, myLid=${myLid}, ownerNumber=${ownerNumber}, senderNumber=${senderNumber}`);

    // 1. SILENT PRIVACY CHECK: Only allow messages where YOU are the sender AND receiver (Self-Chat)
    const isSelfChat = 
        (msg.from === mySerialized && msg.to === mySerialized) ||
        (myLid && msg.from === myLid && msg.to === myLid) ||
        (msg.fromMe && (
            msg.to === msg.from ||
            (myNumber && msg.to?.includes(myNumber)) ||
            msg.to === mySerialized ||
            (myLid && msg.to === myLid)
        ));

    // 2. OWNER CHECK: If the bot runs on a different number, allow incoming messages from the owner.
    const isFromOwnerToBot = ownerNumber && (
        msg.from.includes(ownerNumber) || 
        senderNumber === ownerNumber ||
        (myLid && msg.from === myLid)
    ) && !msg.fromMe;

    if (!isSelfChat && !isFromOwnerToBot) {
        console.log(`[WA] Ignoring unauthorized message from JID: ${msg.from} (senderNumber: ${senderNumber})`);
        return;
    }

    console.log(`[WA DEBUG] Message received: from=${msg.from}, to=${msg.to}, fromMe=${msg.fromMe}, body=${String(msg.body).slice(0, 30)}`);
    const msgId = msg?.id?._serialized || `${msg.from}-${msg.timestamp}-${(msg.body || '').slice(0, 32)}`;
    if (processedMessages.has(msgId)) return;
    processedMessages.add(msgId);
    if (processedMessages.size > 2000) {
        const first = processedMessages.values().next().value;
        if (first) processedMessages.delete(first);
    }

    // Ignore messages that were sent by Rafiq itself (to prevent infinite loops)
    if (msg.body && msg.body.includes('[Rafiq]')) {
        return;
    }

    // Forward message to Rafiq API
    try {
        console.log(`[WA] Incoming self-message: ${String(msg.body || '').slice(0, 50)}`);
        lastInboundUserMessage = msg;
        
        // Normalize the sender number to ownerNumber if authorized to bypass backend security blocks
        const finalSenderNumber = (isSelfChat || senderNumber === ownerNumber) ? ownerNumber : senderNumber;

        const response = await axios.post('http://localhost:8000/api/chat/whatsapp', {
            from: msg.from,
            senderNumber: finalSenderNumber,
            body: msg.body,
            hasMedia: msg.hasMedia,
            media: msg.hasMedia ? await msg.downloadMedia() : null
        }, { timeout: 30000 });
        
        if (response.data && response.data.reply) {
            msg.reply(response.data.reply);
        }
    } catch (err) {
        console.error('Error forwarding to Rafiq:', err.message);
    }
}

// Handle both incoming and self-chat sent messages.
client.on('message', forwardMessage);
client.on('message_create', forwardMessage);

app.get('/status', (req, res) => {
    const info = clientStatus === 'ready' ? {
        phoneNumber: client.info?.wid?.user || null,
        pushName: client.info?.pushname || null,
        platform: client.info?.platform || null,
    } : {};
    res.json({
        status: clientStatus,
        qr: lastQr,
        qrBase64: lastQrBase64,
        ...info,
    });
});

app.get('/screenshot', async (req, res) => {
    try {
        if (!client || !client.pupPage) {
            return res.status(404).json({ error: 'Puppeteer page not available yet' });
        }
        const buffer = await client.pupPage.screenshot({ type: 'png' });
        res.set('Content-Type', 'image/png');
        res.send(buffer);
    } catch (err) {
        res.status(500).json({ error: 'Failed to capture screenshot: ' + err.message });
    }
});

app.post('/eval', async (req, res) => {
    try {
        if (!client || !client.pupPage) {
            return res.status(404).json({ error: 'Puppeteer page not available yet' });
        }
        const result = await client.pupPage.evaluate((code) => {
            try {
                return eval(code);
            } catch (evalErr) {
                return 'Eval Error: ' + evalErr.message;
            }
        }, req.body.code);
        res.json({ result });
    } catch (err) {
        res.status(500).json({ error: 'Failed to evaluate: ' + err.message });
    }
});


// Dedicated QR endpoint — returns base64 image or raw PNG
app.get('/qr', (req, res) => {
    if (clientStatus === 'ready') {
        return res.json({ status: 'ready', message: 'Already authenticated, no QR needed' });
    }
    if (!lastQr) {
        return res.status(404).json({ status: clientStatus, message: 'No QR code available yet' });
    }
    const format = req.query.format || 'json'; // json | png
    if (format === 'png') {
        // Return raw PNG binary
        qrcode.toBuffer(lastQr, { width: 512, margin: 2, type: 'png' }, (err, buf) => {
            if (err) return res.status(500).json({ error: err.message });
            res.set('Content-Type', 'image/png');
            res.set('Cache-Control', 'no-store');
            res.send(buf);
        });
    } else {
        // Return JSON with base64 data URL
        res.json({
            status: 'qr',
            code: lastQr,
            image: lastQrBase64 || null,
        });
    }
});

app.post('/reset', (req, res) => {
    try {
        if (fs.existsSync(sessionDir)) {
            fs.rmSync(sessionDir, { recursive: true, force: true });
        }
        res.json({ status: 'success', message: 'Session wiped. Please restart Rafiq.' });
    } catch (err) {
        res.status(500).json({ error: err.message });
    }
});

// Typing indicator endpoint
app.post('/typing', async (req, res) => {
    const { to } = req.body;
    try {
        const chat = await client.getChatById(to);
        await chat.sendStateTyping();
        res.json({ status: 'typing' });
    } catch (err) {
        res.json({ status: 'ok', warning: err.message });
    }
});

app.post('/send', async (req, res) => {
    const { to, body, media_path } = req.body;
    try {
        if (media_path) {
            console.log(`[WA] Attempting to send media: ${media_path} to ${to}`);
            if (!fs.existsSync(media_path)) {
                console.error(`[WA] File not found: ${media_path}`);
                return res.status(404).json({ error: 'File not found on disk' });
            }
            await sendMediaToChat(client, to, media_path, body);
            console.log(`[WA] Media sent successfully to ${to}`);
        } else {
            await client.sendMessage(to, body);
            console.log(`[WA] Text sent successfully to ${to}`);
        }
        res.json({ status: 'success' });
    } catch (err) {
        const detail = err?.message || util.inspect(err, { depth: 3, breakLength: 120 });
        console.error('[WA] Send error:', detail, err?.stack || '');
        res.status(500).json({
            error: detail,
            stack: err?.stack || String(err),
        });
    }
});

// ═══════════════════════════════════════════════════════════════════
// Enhanced WhatsApp API — Full-featured bridge (OpenWA-grade)
// ═══════════════════════════════════════════════════════════════════

// ── Message ACK Tracking ──────────────────────────────────────────
const messageAcks = new Map(); // messageId -> { ack, ackName, timestamp }
client.on('message_ack', (msg, ack) => {
    const ackNames = { 0: 'error', 1: 'pending', 2: 'sent', 3: 'delivered', 4: 'read', 5: 'played' };
    const id = msg?.id?._serialized;
    if (id) {
        messageAcks.set(id, { ack, ackName: ackNames[ack] || 'unknown', timestamp: Date.now() });
        // Emit to webhook subscribers
        emitWebhook('message.ack', { messageId: id, ack, ackName: ackNames[ack] || 'unknown' });
    }
    // Prune old entries (keep last 5000)
    if (messageAcks.size > 5000) {
        const oldest = messageAcks.keys().next().value;
        if (oldest) messageAcks.delete(oldest);
    }
});

// ── Webhook Event System ──────────────────────────────────────────
const webhookSubscribers = []; // array of { url, events, secret, headers }

function emitWebhook(event, data) {
    for (const sub of webhookSubscribers) {
        if (sub.events.includes('*') || sub.events.includes(event)) {
            const payload = {
                event,
                timestamp: new Date().toISOString(),
                data,
            };
            axios.post(sub.url, payload, {
                headers: { ...sub.headers, 'Content-Type': 'application/json' },
                timeout: 10000,
            }).catch(e => console.error(`[WA] Webhook delivery failed (${sub.url}):`, e.message));
        }
    }
}

// Forward events to webhooks
client.on('message', (msg) => {
    if (!msg.fromMe) {
        emitWebhook('message.received', {
            messageId: msg.id?._serialized,
            from: msg.from,
            body: msg.body,
            type: msg.type,
            hasMedia: msg.hasMedia,
            isGroup: msg.from?.endsWith('@g.us'),
            timestamp: new Date(msg.timestamp * 1000).toISOString(),
        });
    }
});

client.on('message_create', (msg) => {
    if (msg.fromMe) {
        emitWebhook('message.sent', {
            messageId: msg.id?._serialized,
            to: msg.to,
            body: msg.body,
            type: msg.type,
            timestamp: new Date(msg.timestamp * 1000).toISOString(),
        });
    }
});

// ── Contacts (Enhanced — with cache fallback) ─────────────────────
app.get('/contacts', async (req, res) => {
    try {
        if (clientStatus !== 'ready') {
            // Fall back to local cache
            const cache = _loadCache();
            return res.json({ contacts: cache.contacts || [], total: (cache.contacts || []).length, cached: true, lastSynced: cache.lastSynced });
        }
        const contacts = await client.getContacts();
        const saved = contacts
            .filter(c => c.isMyContact && !c.isGroup && !c.isMe && c.name)
            .map(c => ({
                id: c.id._serialized,
                name: c.name || c.pushname || c.number,
                number: c.number,
                pushname: c.pushname || '',
                isBlocked: c.isBlocked || false,
            }))
            .sort((a, b) => (a.name || '').localeCompare(b.name || ''));
        res.json({ contacts: saved, total: saved.length, cached: false });
    } catch (err) {
        console.error('[WA] Failed to list contacts:', err.message);
        // Fall back to cache on error too
        const cache = _loadCache();
        res.json({ contacts: cache.contacts || [], total: (cache.contacts || []).length, cached: true, lastSynced: cache.lastSynced, error: err.message });
    }
});

// ── Groups (Enhanced — with cache fallback) ───────────────────────
app.get('/groups', async (req, res) => {
    try {
        if (clientStatus !== 'ready') {
            const cache = _loadCache();
            return res.json({ groups: cache.groups || [], total: (cache.groups || []).length, cached: true, lastSynced: cache.lastSynced });
        }
        const chats = await client.getChats();
        const groups = chats
            .filter(c => c.isGroup)
            .map(c => ({
                id: c.id._serialized,
                name: c.name,
                participantCount: c.participants?.length || 0,
                description: c.description || '',
                isReadOnly: c.isReadOnly || false,
            }))
            .sort((a, b) => (a.name || '').localeCompare(b.name || ''));
        res.json({ groups, total: groups.length, cached: false });
    } catch (err) {
        console.error('[WA] Failed to list groups:', err.message);
        const cache = _loadCache();
        res.json({ groups: cache.groups || [], total: (cache.groups || []).length, cached: true, lastSynced: cache.lastSynced, error: err.message });
    }
});

// ── Manual Sync Trigger ───────────────────────────────────────────
app.post('/sync-contacts', async (req, res) => {
    try {
        const result = await syncContactsAndGroups();
        if (!result) {
            return res.status(503).json({ error: 'Client not ready' });
        }
        res.json({ status: 'synced', ...result });
    } catch (err) {
        console.error('[WA] Manual sync failed:', err.message);
        res.status(500).json({ error: err.message });
    }
});

// ── Read Cached Contacts/Groups ───────────────────────────────────
app.get('/contacts-cache', (req, res) => {
    const cache = _loadCache();
    res.json(cache);
});

// ── Group Info (detailed) ─────────────────────────────────────────
app.get('/groups/:groupId', async (req, res) => {
    try {
        const chat = await client.getChatById(req.params.groupId);
        if (!chat || !chat.isGroup) {
            return res.status(404).json({ error: 'Group not found' });
        }
        const participants = chat.participants?.map(p => ({
            id: p.id._serialized,
            isAdmin: p.isAdmin || false,
            isSuperAdmin: p.isSuperAdmin || false,
        })) || [];
        res.json({
            id: chat.id._serialized,
            name: chat.name,
            description: chat.description || '',
            participants,
            participantCount: participants.length,
        });
    } catch (err) {
        res.status(500).json({ error: err.message });
    }
});

// ── Check Number on WhatsApp ──────────────────────────────────────
app.get('/check-number/:phone', async (req, res) => {
    try {
        if (clientStatus !== 'ready') {
            return res.json({ exists: false, error: 'WhatsApp client not ready' });
        }
        const phone = req.params.phone.replace(/\D/g, '');
        const numberId = await client.getNumberId(phone);
        if (numberId) {
            res.json({ exists: true, chatId: numberId._serialized });
        } else {
            res.json({ exists: false, chatId: null });
        }
    } catch (err) {
        res.status(500).json({ exists: false, error: err.message });
    }
});

// ── Profile Picture ───────────────────────────────────────────────
app.get('/profile-picture/:contactId', async (req, res) => {
    try {
        const url = await client.getProfilePicUrl(req.params.contactId);
        res.json({ url: url || null });
    } catch (err) {
        res.json({ url: null, error: err.message });
    }
});

// ── Send Voice Note (PTT) ─────────────────────────────────────────
app.post('/send-voice', async (req, res) => {
    const { to, audio_path } = req.body;
    try {
        if (!audio_path || !fs.existsSync(audio_path)) {
            return res.status(404).json({ error: 'Audio file not found' });
        }
        const media = buildMessageMediaFromFile(audio_path);
        const msg = await client.sendMessage(to, media, {
            sendAudioAsVoice: true, // This is the PTT flag
        });
        console.log(`[WA] Voice note sent to ${to}`);
        res.json({ status: 'success', messageId: msg?.id?._serialized });
    } catch (err) {
        console.error('[WA] Voice note send error:', err.message);
        res.status(500).json({ error: err.message });
    }
});

// ── Send Location ─────────────────────────────────────────────────
app.post('/send-location', async (req, res) => {
    const { to, latitude, longitude, description } = req.body;
    try {
        const { Location } = require('whatsapp-web.js');
        const loc = new Location(latitude, longitude, description || '');
        const msg = await client.sendMessage(to, loc);
        console.log(`[WA] Location sent to ${to}: ${latitude},${longitude}`);
        res.json({ status: 'success', messageId: msg?.id?._serialized });
    } catch (err) {
        console.error('[WA] Location send error:', err.message);
        res.status(500).json({ error: err.message });
    }
});

// ── Send Contact (vCard) ──────────────────────────────────────────
app.post('/send-contact', async (req, res) => {
    const { to, contactName, contactPhone } = req.body;
    try {
        // Build vCard 3.0 string
        const cleanPhone = (contactPhone || '').replace(/\D/g, '');
        const vcard = `BEGIN:VCARD\nVERSION:3.0\nFN:${contactName}\nTEL;type=CELL;type=VOICE;waid=${cleanPhone}:+${cleanPhone}\nEND:VCARD`;
        const msg = await client.sendMessage(to, vcard, {
            parseVCards: true,
        });
        console.log(`[WA] vCard sent to ${to}: ${contactName}`);
        res.json({ status: 'success', messageId: msg?.id?._serialized });
    } catch (err) {
        console.error('[WA] vCard send error:', err.message);
        res.status(500).json({ error: err.message });
    }
});

// ── Send Sticker ──────────────────────────────────────────────────
app.post('/send-sticker', async (req, res) => {
    const { to, sticker_path } = req.body;
    try {
        if (!sticker_path || !fs.existsSync(sticker_path)) {
            return res.status(404).json({ error: 'Sticker file not found' });
        }
        const media = buildMessageMediaFromFile(sticker_path);
        const msg = await client.sendMessage(to, media, {
            sendMediaAsSticker: true,
            stickerAuthor: 'Rafiq',
            stickerName: 'Rafiq Sticker',
        });
        console.log(`[WA] Sticker sent to ${to}`);
        res.json({ status: 'success', messageId: msg?.id?._serialized });
    } catch (err) {
        console.error('[WA] Sticker send error:', err.message);
        res.status(500).json({ error: err.message });
    }
});

// ── Message ACK Status ────────────────────────────────────────────
app.get('/message-status/:messageId', (req, res) => {
    const info = messageAcks.get(req.params.messageId);
    if (info) {
        res.json({ found: true, ...info });
    } else {
        res.json({ found: false, ack: null, ackName: 'unknown' });
    }
});

// ── Smart Bulk Send (with delay + template variables) ─────────────
// Bulk send outcomes, so a caller can learn what really went out.
const bulkBatches = new Map();
const BULK_KEEP = 50;

function rememberBulk(batchId, entry) {
    bulkBatches.set(batchId, entry);
    while (bulkBatches.size > BULK_KEEP) {
        const oldest = bulkBatches.keys().next().value;
        bulkBatches.delete(oldest);
    }
}

app.post('/send-bulk', async (req, res) => {
    const {
        targets,         // [{ type, id, name?, variables? }]
        body,            // Message template, e.g. "مرحباً {name}!"
        media_path,
        options = {},
    } = req.body;

    if (!targets || !Array.isArray(targets) || targets.length === 0) {
        return res.status(400).json({ error: 'No targets provided' });
    }

    const delayMs = Math.max(options.delayBetweenMessages || 3000, 1000);
    const randomize = options.randomizeDelay !== false; // default true
    const stopOnError = options.stopOnError === true;

    const batchId = `batch_${Date.now()}`;
    const results = [];
    let sentCount = 0, failCount = 0;

    rememberBulk(batchId, {
        batchId,
        status: 'processing',
        total: targets.length,
        sent: 0,
        failed: 0,
        errors: [],
        startedAt: Date.now(),
        finishedAt: null,
    });

    // Respond immediately with batch ID
    res.json({
        status: 'processing',
        batchId,
        totalMessages: targets.length,
        estimatedTimeMs: targets.length * (delayMs + (randomize ? 1000 : 0)),
    });

    // Process asynchronously
    (async () => {
        for (let i = 0; i < targets.length; i++) {
            const t = targets[i];
            try {
                // Template variable substitution
                let messageText = body || '';
                if (t.variables && typeof t.variables === 'object') {
                    for (const [key, val] of Object.entries(t.variables)) {
                        messageText = messageText.replace(new RegExp(`\\{${key}\\}`, 'g'), val);
                    }
                }
                // Fallback: replace {name} with t.name if present
                if (t.name) {
                    messageText = messageText.replace(/\{name\}/g, t.name);
                }

                if (media_path && fs.existsSync(media_path)) {
                    await sendMediaToChat(client, t.id, media_path, messageText);
                } else {
                    await client.sendMessage(t.id, messageText);
                }
                sentCount++;
                results.push({ id: t.id, status: 'sent' });
                console.log(`[WA] Bulk [${batchId}] ${i + 1}/${targets.length} sent to ${t.id}`);
            } catch (err) {
                failCount++;
                results.push({ id: t.id, status: 'failed', error: err.message });
                console.error(`[WA] Bulk [${batchId}] failed for ${t.id}:`, err.message);
                if (stopOnError) break;
            }

            // Smart delay between messages (skip after last)
            if (i < targets.length - 1) {
                const jitter = randomize ? Math.floor(Math.random() * 2000) : 0;
                await new Promise(r => setTimeout(r, delayMs + jitter));
            }
        }

        // Emit batch completion webhook
        emitWebhook('batch.completed', {
            batchId,
            total: targets.length,
            sent: sentCount,
            failed: failCount,
            results,
        });

        // Record the real outcome so the caller can stop guessing.
        rememberBulk(batchId, {
            batchId,
            status: 'done',
            total: targets.length,
            sent: sentCount,
            failed: failCount,
            errors: results.filter(r => r.status === 'failed').map(r => ({ id: r.id, error: r.error })),
            startedAt: bulkBatches.get(batchId)?.startedAt || Date.now(),
            finishedAt: Date.now(),
        });
        console.log(`[WA] Bulk [${batchId}] complete: ${sentCount} sent, ${failCount} failed`);
    })();
});

app.get('/batch/:batchId', (req, res) => {
    const entry = bulkBatches.get(req.params.batchId);
    if (!entry) return res.status(404).json({ error: 'unknown_batch' });
    res.json(entry);
});

// ── Webhook Management ────────────────────────────────────────────
app.post('/webhooks', (req, res) => {
    const { url, events = ['*'], secret, headers = {} } = req.body;
    if (!url) return res.status(400).json({ error: 'Webhook URL required' });
    // Prevent duplicates
    const exists = webhookSubscribers.find(s => s.url === url);
    if (exists) {
        Object.assign(exists, { events, secret, headers });
        return res.json({ status: 'updated', url });
    }
    webhookSubscribers.push({ url, events, secret, headers });
    console.log(`[WA] Webhook registered: ${url} for events: ${events.join(', ')}`);
    res.json({ status: 'created', url, events });
});

app.get('/webhooks', (req, res) => {
    res.json({ webhooks: webhookSubscribers.map(s => ({ url: s.url, events: s.events })) });
});

app.delete('/webhooks', (req, res) => {
    const { url } = req.body;
    const idx = webhookSubscribers.findIndex(s => s.url === url);
    if (idx >= 0) {
        webhookSubscribers.splice(idx, 1);
        res.json({ status: 'deleted', url });
    } else {
        res.status(404).json({ error: 'Webhook not found' });
    }
});

// Graceful shutdown
process.on('SIGINT', async () => {
    console.log('Shutting down WhatsApp client...');
    try {
        await client.destroy();
    } catch (err) {
        console.error('Error during shutdown:', err);
    }
    process.exit(0);
});

process.on('SIGTERM', async () => {
    console.log('Terminating WhatsApp client...');
    try {
        await client.destroy();
    } catch (err) {
        console.error('Error during termination:', err);
    }
    process.exit(0);
});

// Start client with robust self-healing logic
let retries = 0;
const maxRetries = 10;
let isInitializing = false;

async function initializeClient() {
    if (isInitializing) return;
    isInitializing = true;
    
    try {
        console.log(`[WA] Initializing WhatsApp client (attempt ${retries + 1}/${maxRetries})...`);
        clientStatus = 'initializing';
        
        // Safety timeout: if it hangs for more than 180s in 'initializing' (not QR), crash and let watchdog restart
        // If status is 'qr', the browser launched fine and is just waiting for QR scan — don't kill it!
        const timeoutId = setTimeout(() => {
            if (clientStatus === 'initializing') {
                console.error('[WA] Initialization timed out (180s). Force exiting for watchdog recovery.');
                process.exit(1);
            } else if (clientStatus === 'qr') {
                console.log('[WA] QR displayed, still waiting for scan — keeping alive.');
            }
        }, 180000);

        await client.initialize();
        clearTimeout(timeoutId);
    } catch (err) {
        console.error('[WA] Critical Initialization Error:', err.message);
        clientStatus = 'error';
        if (retries < maxRetries) {
            retries++;
            console.log(`[WA] Retrying in 5 seconds...`);
            setTimeout(() => {
                isInitializing = false;
                initializeClient();
            }, 5000);
        } else {
            console.error('[WA] Max retries reached. Process will exit to trigger watchdog.');
            process.exit(1);
        }
    } finally {
        isInitializing = false;
    }
}

// Health Check Loop (Self-Healing)
setInterval(async () => {
    if (clientStatus === 'ready') {
        try {
            // Simple ping to check if browser is responsive
            await client.getState();
        } catch (e) {
            console.error('[WA] Health check failed (browser unresponsive):', e.message);
            clientStatus = 'unresponsive';
            // Optional: restart or notify
        }
    }
}, 30000);

// Auto-restart on disconnect (single handler — no duplicate listeners)
client.on('disconnected', async (reason) => {
    console.warn('[WA] Client was disconnected:', reason);
    clientStatus = 'disconnected';
    retries = 0;

    // On LOGOUT, the session is invalidated — wipe it so next init starts fresh with QR
    if (reason === 'LOGOUT' || reason === 'CONFLICT') {
        console.log(`[WA] Reason is ${reason} — wiping stale session for clean re-auth...`);
        try {
            if (fs.existsSync(sessionDir)) {
                fs.rmSync(sessionDir, { recursive: true, force: true });
            }
        } catch (e) {
            console.error('[WA] Failed to wipe session:', e.message);
        }
    }

    // Wait a moment before re-initializing to avoid rapid restart loops
    console.log('[WA] Will re-initialize in 5 seconds...');
    await new Promise(r => setTimeout(r, 5000));
    isInitializing = false;
    initializeClient();
});

initializeClient();

const PORT = process.env.PORT || 3001;
app.listen(PORT, () => {
    console.log(`WhatsApp Microservice listening on port ${PORT}`);
    console.log('Session directory:', sessionDir);
});
