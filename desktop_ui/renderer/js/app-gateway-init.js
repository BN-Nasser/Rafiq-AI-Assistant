/**
 * 
 * 
 */

/* eslint-disable no-unused-vars */
/* global handleGatewayToolCall */
/* eslint-enable no-unused-vars */

let gatewayClient = null;

export async function initGatewayConnection() {
  try {
    let gatewayToken = null;
    if (window.electronAPI?.getGatewayToken) {
      gatewayToken = await window.electronAPI.getGatewayToken();
    }
    
    window.electronAPI?.logToConsole?.('🔌 Event OpenClaw Gateway...');
    window.electronAPI?.logToConsole?.('🔑 Gateway Token:', gatewayToken ? '***' + gatewayToken.slice(-4) : 'Event');
    
    const { MinimalGatewayClient } = await import('./gateway/minimal-gateway-client.js');
    
    gatewayClient = new MinimalGatewayClient({
      url: 'ws://127.0.0.1:18789',
      token: gatewayToken,
      onConnected: (helloOk) => {
        window.electronAPI?.logToConsole?.('✅ Gateway Event！');
        window.electronAPI?.logToConsole?.('🎉 Event:', helloOk.protocol);
        if (helloOk.auth?.deviceToken) {
          window.electronAPI?.logToConsole?.('🔑 Event Token Event');
        }
      },
      onConnectError: (error) => {
        window.electronAPI?.logToConsole?.('❌ Gateway Event', error);
      },
      onToolCall: (payload) => {
        window.electronAPI?.logToConsole?.('🔧 Event', payload);
        handleGatewayToolCall(payload);
      },
      onSessionStart: (payload) => {
        window.electronAPI?.logToConsole?.('📝 Event', payload);
      },
      onSessionEnd: (payload) => {
        window.electronAPI?.logToConsole?.('📝 Event', payload);
      }
    });
    
    await gatewayClient.start();
    window.electronAPI?.logToConsole?.('⏳ Event Gateway challenge...');
    
  } catch (error) {
    window.electronAPI?.logToConsole?.('❌ Gateway Event', error);
  }
}
