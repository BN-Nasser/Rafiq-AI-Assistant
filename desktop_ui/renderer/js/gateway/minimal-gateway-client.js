/**
 * Minimal Gateway Client for Desktop Pet
 * 
 * @version 1.0.0
 * @based OpenClaw src/gateway/client.ts
 */


/**
 */
function generateUUID() {
  if (crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0;
    const v = c === 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

/**
 */
function base64UrlEncode(buffer) {
  let binary = '';
  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < bytes.byteLength; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary)
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replace(/=+$/g, '');
}

/**
 */
function base64UrlDecode(input) {
  const normalized = input.replaceAll('-', '+').replaceAll('_', '/');
  const padded = normalized + '='.repeat((4 - (normalized.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}


/**
 */
async function generateEd25519KeyPair() {
  try {
    return await crypto.subtle.generateKey(
      { name: 'Ed25519', namedCurve: 'Ed25519' },
      true,
      ['sign', 'verify']
    );
  } catch (e) {
    console.warn('⚠️ Ed25519 Event，Event ECDSA P-256 Event');
    return await crypto.subtle.generateKey(
      {
        name: 'ECDSA',
        namedCurve: 'P-256'
      },
      true,
      ['sign', 'verify']
    );
  }
}

/**
 */
async function exportPublicKeyPem(key) {
  const exported = await crypto.subtle.exportKey('spki', key);
  const base64 = btoa(String.fromCharCode(...new Uint8Array(exported)))
    .match(/.{1,64}/g)
    .join('\n');
  return `-----BEGIN PUBLIC KEY-----\n${base64}\n-----END PUBLIC KEY-----`;
}

/**
 */
async function exportPrivateKeyPem(key) {
  const exported = await crypto.subtle.exportKey('pkcs8', key);
  const base64 = btoa(String.fromCharCode(...new Uint8Array(exported)))
    .match(/.{1,64}/g)
    .join('\n');
  return `-----BEGIN PRIVATE KEY-----\n${base64}\n-----END PRIVATE KEY-----`;
}

/**
 */
async function fingerprintPublicKey(publicKeyPem) {
  const encoder = new TextEncoder();
  const data = encoder.encode(publicKeyPem);
  const hashBuffer = await crypto.subtle.digest('SHA-256', data);
  const hashArray = Array.from(new Uint8Array(hashBuffer));
  return hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
}


const STORAGE_KEY = 'desktop-pet-device-identity';

/**
 */
async function loadOrCreateDeviceIdentity() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      const parsed = JSON.parse(stored);
      if (parsed.version === 1 && parsed.deviceId && parsed.publicKeyPem && parsed.privateKeyPem) {
        console.log('✅ Event:', parsed.deviceId.substring(0, 16) + '...');
        return parsed;
      }
    }
  } catch (e) {
    console.warn('⚠️ Event:', e);
  }

  console.log('🔑 Event...');
  const keyPair = await generateEd25519KeyPair();
  const publicKeyPem = await exportPublicKeyPem(keyPair.publicKey);
  const privateKeyPem = await exportPrivateKeyPem(keyPair.privateKey);
  const deviceId = await fingerprintPublicKey(publicKeyPem);

  const identity = {
    version: 1,
    deviceId,
    publicKeyPem,
    privateKeyPem,
    createdAtMs: Date.now()
  };

  localStorage.setItem(STORAGE_KEY, JSON.stringify(identity));
  console.log('✅ Event:', deviceId.substring(0, 16) + '...');
  
  return identity;
}


/**
 */
function buildDeviceAuthPayloadV3(params) {
  const scopes = params.scopes.join(',');
  const token = params.token ?? '';
  const platform = params.platform ?? '';
  const deviceFamily = params.deviceFamily ?? '';
  
  return [
    'v3',
    params.deviceId,
    params.clientId,
    params.clientMode,
    params.role,
    scopes,
    String(params.signedAtMs),
    token,
    params.nonce,
    platform,
    deviceFamily
  ].join('|');
}

/**
 */
async function signDevicePayload(privateKeyPem, payload) {
  try {
    const base64Data = privateKeyPem
      .replace('-----BEGIN PRIVATE KEY-----', '')
      .replace('-----END PRIVATE KEY-----', '')
      .replaceAll('\n', '');
    
    const privateKeyDer = base64UrlDecode(base64Data);
    
    const algorithm = { name: 'ECDSA', namedCurve: 'P-256' };
    const privateKey = await crypto.subtle.importKey(
      'pkcs8',
      privateKeyDer,
      algorithm,
      true,
      ['sign']
    );

    const encoder = new TextEncoder();
    const data = encoder.encode(payload);
    const signature = await crypto.subtle.sign(
      { name: 'ECDSA', hash: 'SHA-256' },
      privateKey,
      data
    );

    return base64UrlEncode(signature);
  } catch (e) {
    console.error('❌ Event:', e);
    throw e;
  }
}

// ==================== Minimal Gateway Client ====================

export class MinimalGatewayClient {
  constructor(options = {}) {
    this.url = options.url || 'ws://127.0.0.1:18789';
    this.token = options.token || null;
    this.onToolCall = options.onToolCall || (() => {});
    this.onSessionStart = options.onSessionStart || (() => {});
    this.onSessionEnd = options.onSessionEnd || (() => {});
    this.onConnectError = options.onConnectError || (() => {});
    this.onConnected = options.onConnected || (() => {});
    
    this.ws = null;
    this.isConnected = false;
    this.connectNonce = null;
    this.connectSent = false;
    this.deviceIdentity = null;
    this.reconnectAttempts = 0;
    this.maxReconnectAttempts = 10;
    this.reconnectDelay = 1000;
    
    this.clientInfo = {
      id: 'openclaw-desktop-pet',
      version: '3.2.7',
      platform: 'electron',
      mode: 'ui'
    };
  }

  /**
   */
  async start() {
    console.log('🔌 [MinimalGateway] Event:', this.url);
    
    try {
      this.deviceIdentity = await loadOrCreateDeviceIdentity();
      
      this.ws = new WebSocket(this.url);
      
      this.ws.onopen = () => this.handleOpen();
      this.ws.onmessage = (event) => this.handleMessage(event.data);
      this.ws.onclose = (event) => this.handleClose(event);
      this.ws.onerror = (error) => this.handleError(error);
      
    } catch (error) {
      console.error('❌ [MinimalGateway] Event:', error);
      this.onConnectError(error);
    }
  }

  /**
   */
  handleOpen() {
    console.log('✅ [MinimalGateway] WebSocket Event');
    this.isConnected = true;
    this.reconnectAttempts = 0;
    
    console.log('⏳ [MinimalGateway] Event connect.challenge...');
    
    setTimeout(() => {
      if (!this.connectNonce && this.ws?.readyState === WebSocket.OPEN) {
        console.error('❌ [MinimalGateway] connect.challenge Event');
        this.ws?.close(1008, 'connect.challenge timeout');
      }
    }, 10000);
  }

  /**
   */
  handleMessage(raw) {
    try {
      const message = JSON.parse(raw);
      
      if (message.type === 'event') {
        this.handleEvent(message);
      } else if (message.type === 'res') {
        this.handleResponse(message);
      }
    } catch (error) {
      console.error('❌ [MinimalGateway] Event:', error);
    }
  }

  /**
   */
  handleEvent(event) {
    if (event.event === 'connect.challenge') {
      this.handleChallenge(event.payload);
    } else if (event.event === 'tool.call') {
      console.log('🔧 [MinimalGateway] Event:', event.payload);
      this.onToolCall(event.payload);
    } else if (event.event === 'session.start') {
      this.onSessionStart(event.payload);
    } else if (event.event === 'session.end') {
      this.onSessionEnd(event.payload);
    } else {
    }
  }

  /**
   */
  async handleChallenge(payload) {
    const nonce = payload?.nonce;
    
    if (!nonce || nonce.trim().length === 0) {
      console.error('❌ [MinimalGateway] challenge nonce Event');
      this.ws?.close(1008, 'challenge nonce missing');
      return;
    }
    
    console.log('🔐 [MinimalGateway] Event challenge, nonce:', nonce.substring(0, 16) + '...');
    this.connectNonce = nonce.trim();
    
    await this.sendConnect();
  }

  /**
   */
  async sendConnect() {
    if (this.connectSent) {
      console.warn('⚠️ [MinimalGateway] connect Event，Event');
      return;
    }
    
    if (!this.connectNonce) {
      console.error('❌ [MinimalGateway] connectNonce Event，Event connect');
      return;
    }
    
    this.connectSent = true;
    console.log('📤 [MinimalGateway] Event connect Event...');
    
    const requestId = generateUUID();
    const signedAtMs = Date.now();
    const role = 'operator';
    const scopes = ['operator.admin'];
    
    const payload = buildDeviceAuthPayloadV3({
      deviceId: this.deviceIdentity.deviceId,
      clientId: this.clientInfo.id,
      clientMode: this.clientInfo.mode,
      role,
      scopes,
      signedAtMs,
      token: this.token,
      nonce: this.connectNonce,
      platform: this.clientInfo.platform,
      deviceFamily: 'desktop-pet'
    });
    
    console.log('📝 [MinimalGateway] Event payload:', payload.substring(0, 50) + '...');
    
    const signature = await signDevicePayload(this.deviceIdentity.privateKeyPem, payload);
    console.log('✍️ [MinimalGateway] Event:', signature.substring(0, 32) + '...');
    
    const connectRequest = {
      type: 'req',
      id: requestId,
      method: 'connect',
      params: {
        minProtocol: 3,
        maxProtocol: 3,
        client: {
          id: this.clientInfo.id,
          version: this.clientInfo.version,
          platform: this.clientInfo.platform,
          mode: this.clientInfo.mode
        },
        role,
        scopes,
        caps: ['tool-events'],
        auth: {
          token: this.token
        },
        device: {
          id: this.deviceIdentity.deviceId,
          publicKey: base64UrlEncode(base64UrlDecode(
            this.deviceIdentity.publicKeyPem
              .replace('-----BEGIN PUBLIC KEY-----', '')
              .replace('-----END PUBLIC KEY-----', '')
              .replaceAll('\n', '')
          )),
          signature,
          signedAt: signedAtMs,
          nonce: this.connectNonce
        }
      }
    };
    
    console.log('📤 [MinimalGateway] Event connect:', JSON.stringify(connectRequest, null, 2).substring(0, 500) + '...');
    this.ws.send(JSON.stringify(connectRequest));
  }

  /**
   */
  handleResponse(response) {
    if (response.ok && response.payload?.type === 'hello-ok') {
      console.log('✅ [MinimalGateway] Event！protocol:', response.payload.protocol);
      console.log('🎉 [MinimalGateway] Event Token:', response.payload.auth?.deviceToken ? 'Event' : 'Event');
      this.onConnected(response.payload);
    } else if (!response.ok) {
      console.error('❌ [MinimalGateway] Event:', response.error);
      this.onConnectError(response.error);
    }
  }

  /**
   */
  handleClose(event) {
    console.log('⚠️ [MinimalGateway] Event:', event.code, event.reason);
    this.isConnected = false;
    this.connectSent = false;
    this.connectNonce = null;
    
    if (event.code !== 1000) {
      this.scheduleReconnect();
    }
  }

  /**
   */
  handleError(error) {
    console.error('❌ [MinimalGateway] Event:', error);
    this.onConnectError(error);
  }

  /**
   */
  scheduleReconnect() {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error('❌ [MinimalGateway] Event');
      return;
    }
    
    this.reconnectAttempts++;
    const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);
    console.log(`🔄 [MinimalGateway] ${delay}ms Event (${this.reconnectAttempts}/${this.maxReconnectAttempts})`);
    
    setTimeout(() => {
      console.log('🔄 [MinimalGateway] Event...');
      this.start();
    }, delay);
  }

  /**
   */
  stop() {
    console.log('🛑 [MinimalGateway] Event');
    if (this.ws) {
      this.ws.close(1000, 'client stopped');
      this.ws = null;
    }
    this.isConnected = false;
    this.connectSent = false;
    this.connectNonce = null;
  }

  /**
   */
  get connected() {
    return this.isConnected && this.ws?.readyState === WebSocket.OPEN;
  }
}

export default MinimalGatewayClient;
