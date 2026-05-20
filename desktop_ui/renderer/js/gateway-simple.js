/**
 * 
 * 
 * @author 44-99
 * @version 0.1.0 (test)
 */

export class SimpleGatewayClient {
  constructor(options = {}) {
    this.url = options.url || 'ws://127.0.0.1:18789';
    this.token = options.token || null;
    this.onHello = options.onHello || (() => {});
    this.onEvent = options.onEvent || (() => {});
    this.onClose = options.onClose || (() => {});
    
    this.ws = null;
    this.isConnected = false;
  }

  /**
   */
  start() {
    console.log('🔌 [SimpleGateway] Event:', this.url);
    
    try {
      this.ws = new WebSocket(this.url);
      
      this.ws.onopen = () => {
        console.log('✅ [SimpleGateway] WebSocket Event');
        this.isConnected = true;
        
        this.sendConnect();
      };
      
      this.ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data);
          console.log('📨 [SimpleGateway] Event:', message);
          
          if (message.type === 'hello-ok') {
            console.log('✅ [SimpleGateway] Event！');
            this.onHello(message);
          } else if (message.type === 'event') {
            this.onEvent(message);
          } else if (message.type === 'error') {
            console.error('❌ [SimpleGateway] Event:', message);
          }
        } catch (error) {
          console.error('❌ [SimpleGateway] Event:', error);
        }
      };
      
      this.ws.onclose = (event) => {
        console.log('⚠️ [SimpleGateway] Event:', event.code, event.reason);
        this.isConnected = false;
        this.onClose({ code: event.code, reason: event.reason });
      };
      
      this.ws.onerror = (error) => {
        console.error('❌ [SimpleGateway] Event:', error);
      };
      
    } catch (error) {
      console.error('❌ [SimpleGateway] Event:', error);
    }
  }

  /**
   */
  sendConnect() {
    const connectFrame = {
      type: 'connect',
      client: 'openclaw-desktop-pet',
      version: '1.0.0',
      platform: 'electron',
      mode: 'ui',
      caps: ['tool-events'],
      auth: {
        token: this.token
      }
    };
    
    console.log('📤 [SimpleGateway] Event Connect:', JSON.stringify(connectFrame, null, 2));
    this.ws.send(JSON.stringify(connectFrame));
  }

  /**
   */
  stop() {
    if (this.ws) {
      console.log('🛑 [SimpleGateway] Event');
      this.ws.close();
      this.ws = null;
      this.isConnected = false;
    }
  }

  /**
   */
  get connected() {
    return this.isConnected && this.ws?.readyState === WebSocket.OPEN;
  }
}

export default SimpleGatewayClient;
