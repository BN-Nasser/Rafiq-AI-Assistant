/**
 * 
 * @author 44-99
 * @version 1.0.0
 */

export class GatewayConnector {
  constructor(options = {}) {
    this.wsUrl = options.wsUrl || 'ws://127.0.0.1:18789';
    this.gatewayToken = options.gatewayToken || null;
    this.onToolCall = options.onToolCall || (() => {});
    this.onSessionStart = options.onSessionStart || (() => {});
    this.onSessionEnd = options.onSessionEnd || (() => {});
    this.onError = options.onError || (() => {});
    
    this.ws = null;
    this.reconnectAttempts = 0;
    this.maxReconnectAttempts = 10;
    this.reconnectDelay = 1000;
    this.isConnected = false;
    this.clientId = 'openclaw-desktop-pet';
    this.version = '1.0.0';
  }

  /**
   * @returns {Promise<void>}
   */
  async connect() {
    return new Promise((resolve, reject) => {
      try {
        let url = this.wsUrl;
        if (this.gatewayToken) {
          url += `?token=${encodeURIComponent(this.gatewayToken)}`;
        }
        
        const logMsg = '🔌 Event Gateway WebSocket: ' + url.replace(this.gatewayToken, '***');
        if (window.electronAPI?.logToConsole) {
          window.electronAPI.logToConsole(logMsg);
        } else {
          console.log(logMsg);
        }
        
        this.ws = new WebSocket(url);
        
        this.ws.onopen = () => {
          const logMsg = '✅ Gateway WebSocket Event';
          if (window.electronAPI?.logToConsole) {
            window.electronAPI.logToConsole(logMsg);
          } else {
            console.log(logMsg);
          }
          this.isConnected = true;
          this.reconnectAttempts = 0;
          
          this.registerClient();
          
          resolve();
        };
        
        this.ws.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data);
            this.handleMessage(message);
          } catch (error) {
            const logMsg = '❌ Event Gateway Event';
            if (window.electronAPI?.logToConsole) {
              window.electronAPI.logToConsole(logMsg, error);
            } else {
              console.error(logMsg, error);
            }
          }
        };
        
        this.ws.onclose = (event) => {
          const logMsg = '⚠️ Gateway WebSocket Event';
          if (window.electronAPI?.logToConsole) {
            window.electronAPI.logToConsole(logMsg, { code: event.code, reason: event.reason });
          } else {
            console.log(logMsg, event.code, event.reason);
          }
          this.isConnected = false;
          this.scheduleReconnect();
        };
        
        this.ws.onerror = (error) => {
          const logMsg = '❌ Gateway WebSocket Event';
          if (window.electronAPI?.logToConsole) {
            window.electronAPI.logToConsole(logMsg, error);
          } else {
            console.error(logMsg, error);
          }
          this.onError(error);
          reject(error);
        };
        
      } catch (error) {
        const logMsg = '❌ Event Gateway Event';
        if (window.electronAPI?.logToConsole) {
          window.electronAPI.logToConsole(logMsg, error);
        } else {
          console.error(logMsg, error);
        }
        reject(error);
      }
    });
  }

  /**
   */
  registerClient() {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      console.warn('⚠️ WebSocket Event，Event');
      return;
    }
    
    const registrationMessage = {
      type: 'connect',
      client: this.clientId,
      version: this.version,
      platform: 'electron',
      mode: 'ui',
      caps: ['tool-events']
    };
    
    console.log('📝 Event:', registrationMessage);
    this.ws.send(JSON.stringify(registrationMessage));
  }

  /**
   */
  handleMessage(message) {
    
    if (message.type === 'agent') {
      if (message.stream === 'tool') {
        this.onToolCall(message.data);
        
      } else if (message.stream === 'lifecycle') {
        if (message.data.phase === 'start') {
          this.onSessionStart(message.data);
        } else if (message.data.phase === 'end') {
          this.onSessionEnd(message.data);
        }
        
      } else if (message.stream === 'assistant') {
      }
    }
  }

  /**
   */
  scheduleReconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);
      console.log(`🔄 ${delay}ms Event (${this.reconnectAttempts}/${this.maxReconnectAttempts})`);
      
      setTimeout(() => {
        console.log('🔄 Event Gateway WebSocket...');
        this.connect().catch(err => {
          console.error('❌ Event:', err);
        });
      }, delay);
      
    } else {
      console.error('❌ Event，Event');
    }
  }

  /**
   */
  disconnect() {
    if (this.ws) {
      console.log('🔌 Event Gateway WebSocket Event');
      this.ws.close();
      this.ws = null;
      this.isConnected = false;
    }
  }

  /**
   * @returns {boolean}
   */
  isConnecting() {
    return this.ws && this.ws.readyState === WebSocket.CONNECTING;
  }

  /**
   * @returns {boolean}
   */
  isOpen() {
    return this.isConnected && this.ws && this.ws.readyState === WebSocket.OPEN;
  }
}

export default GatewayConnector;
