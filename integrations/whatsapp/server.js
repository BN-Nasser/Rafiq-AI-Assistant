const { Client, LocalAuth, MessageMedia } = require('whatsapp-web.js');
const qrcode = require('qrcode');
const express = require('express');
const axios = require('axios');
const path = require('path');
const fs = require('fs');
const mime = require('mime');
const util = require('util');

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

client.on('disconnected', (reason) => {
    console.log('Client disconnected:', reason);
});

client.on('qr', (qr) => {
    lastQr = qr;
    clientStatus = 'qr';
    
    // Save QR to image for the UI/User
    const qrPath = path.join(__dirname, '../../ui/img/whatsapp_qr.png');
    qrcode.toFile(qrPath, qr, { scale: 10 }, (err) => {
        if (err) console.error('[WA] Failed to save QR image:', err);
        else console.log('[WA] QR Image saved to:', qrPath);
    });

    console.log('\n  [SCAN QR CODE - WhatsApp]\n');
    qrcode.toString(qr, { type: 'terminal', small: true, margin: 1 }, (err, str) => {
        if (!err) console.log(str);
    });
});

client.on('ready', () => {
    lastQr = null;
    clientStatus = 'ready';
    console.log('WhatsApp Client is ready!');
});

async function forwardMessage(msg) {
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

    // By default, accept direct chats (not groups/status/broadcast).
    // Optional privacy mode: WHATSAPP_SELF_CHAT_ONLY=true to only process "message yourself".
    const selfChatOnly = String(process.env.WHATSAPP_SELF_CHAT_ONLY || 'false').toLowerCase() === 'true';
    const mySerialized = client.info?.wid?._serialized || '';
    const myNumber = client.info?.wid?.user || '';

    const isSelfChat = msg.fromMe && (
        msg.to === msg.from ||
        (myNumber && msg.to?.includes(myNumber)) ||
        msg.to?.endsWith('@lid') ||
        msg.to === mySerialized
    );

    const isGroupOrBroadcast = (msg.from || '').endsWith('@g.us') || (msg.from || '').endsWith('@broadcast');
    const isDirectChat = !isGroupOrBroadcast;

    // Optional owner-only mode: WHATSAPP_OWNER_NUMBER (e.g., ***REMOVED***)
    const ownerNumber = process.env.WHATSAPP_OWNER_NUMBER || '';
    const isFromOwner = ownerNumber && (msg.from.includes(ownerNumber) || msg.to.includes(ownerNumber));

    if (selfChatOnly && !isSelfChat) {
        return;
    }

    // If owner number is specified, only allow messages from owner or self-chats
    if (ownerNumber && !isFromOwner && !isSelfChat) {
        console.log(`[WA] Ignoring unauthorized message from ${msg.from}`);
        return;
    }

    if (!selfChatOnly && !isDirectChat) {
        return;
    }

    // Forward message to Rafiq API
    try {
        console.log(`[WA] Incoming message from ${msg.from}: ${String(msg.body || '').slice(0, 80)}`);
        lastInboundUserMessage = msg;
        const response = await axios.post('http://localhost:8000/api/chat/whatsapp', {
            from: msg.from,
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
    res.json({
        status: clientStatus,
        qr: lastQr
    });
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
        
        // Safety timeout: if it hangs for more than 90s, crash and let watchdog restart it
        const timeoutId = setTimeout(() => {
            if (clientStatus === 'initializing') {
                console.error('[WA] Initialization timed out (90s). Force exiting for watchdog recovery.');
                process.exit(1);
            }
        }, 90000);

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

// Auto-restart on disconnect
client.on('disconnected', (reason) => {
    console.warn('[WA] Client was disconnected:', reason);
    clientStatus = 'disconnected';
    retries = 0; // Reset retries for fresh cycle
    initializeClient();
});

initializeClient();

const PORT = process.env.PORT || 3001;
app.listen(PORT, () => {
    console.log(`WhatsApp Microservice listening on port ${PORT}`);
    console.log('Session directory:', sessionDir);
});
