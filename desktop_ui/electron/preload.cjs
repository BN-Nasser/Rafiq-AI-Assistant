const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  getSystemStatus: () => ipcRenderer.invoke('get-system-status'),
  playSound: (soundType) => ipcRenderer.send('play-sound', soundType),
  toggleVisibility: () => ipcRenderer.send('toggle-visibility'),
  hideWindow: () => ipcRenderer.send('hide-window'),
  quitApp: () => ipcRenderer.send('quit-app'),
  moveWindow: (screenX, screenY, deltaX, deltaY) => {
    ipcRenderer.send('move-window', deltaX, deltaY);
  },
  setWindowPosition: (x, y) => {
    ipcRenderer.send('set-window-position', x, y);
  },
  getWindowPosition: () => ipcRenderer.invoke('get-window-position'),
  
  startRafiqBackend: () => ipcRenderer.invoke('start-rafiq-backend'),
  checkRafiqBackendStatus: () => ipcRenderer.invoke('check-rafiq-backend-status'),

  sendToOpenClaw: (message, sessionKey) => ipcRenderer.invoke('send-to-openclaw', message, sessionKey),

  getChatHistory: () => ipcRenderer.invoke('get-chat-history'),

  setEmotion: (emotion, intensity) => ipcRenderer.send('set-emotion', emotion, intensity),

  getMemoryFiles: () => ipcRenderer.invoke('get-memory-files'),

  deletePendingTopic: (sessionKey) => ipcRenderer.invoke('delete-pending-topic', sessionKey),

  openDesktopPetSession: (sessionKey) => ipcRenderer.invoke('open-desktop-pet-session', sessionKey),

  hasTavilyAPIKey: () => ipcRenderer.invoke('has-tavily-api-key'),

  getGatewayToken: () => ipcRenderer.invoke('get-gateway-token'),

  logToConsole: (message, data) => {
    ipcRenderer.send('log-to-console', message, data);
  },

  onGatewayEvent: (callback) => {
    ipcRenderer.on('gateway-event', (event, message) => callback(message));
  },
  onGoToSleep: (callback) => {
    ipcRenderer.on('go-to-sleep', () => callback());
  },
  onWakeUp: (callback) => {
    ipcRenderer.on('wake-up', () => callback());
  },

  setIgnoreMouse: (ignore) => {
    ipcRenderer.send('set-ignore-mouse', ignore);
  },
  onGlobalMouseMove: (callback) => {
    ipcRenderer.on('global-mouse-move', (event, data) => callback(data));
  },
});
