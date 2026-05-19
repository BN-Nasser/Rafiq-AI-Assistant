/**
 * Rafiq Desktop Avatar - UI Entry Point
 * 
 * @author Rafiq AI
 * @version 1.0.0
 * 
 */

import fs from 'fs';
import { spawn, ChildProcess } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

interface ExtensionConfig {
  enabled?: boolean;
  alwaysOnTop?: boolean;
  transparent?: boolean;
  theme?: string;
  performanceMode?: 'normal' | 'low';
}

let electronProcess: ChildProcess | null = null;
let pythonProcess: ChildProcess | null = null;

const EXTENSION_ID = 'rafiq-desktop-ui';
const LOCK_FILE = path.join(process.env.USERPROFILE || '', '.rafiq', 'extensions', EXTENSION_ID + '.lock');

let electronPid: number | null = null;

function isAlreadyRunning(): boolean {
  try {
    if (fs.existsSync(LOCK_FILE)) {
      const lockContent = fs.readFileSync(LOCK_FILE, 'utf-8');
      const pid = parseInt(lockContent.trim(), 10);
      
      if (pid && !isNaN(pid)) {
        try {
          process.kill(pid, 0);
          console.log(`ℹ️ ${EXTENSION_ID} Event（PID ${pid}），Event`);
          return true;
        } catch (e) {
          console.log(`🗑️ Event（PID ${pid} Event）`);
          fs.unlinkSync(LOCK_FILE);
        }
      }
    }
  } catch (error) {
    console.error('❌ Event:', error);
  }
  return false;
}

function createLockFile(pid: number) {
  try {
    const lockDir = path.dirname(LOCK_FILE);
    if (!fs.existsSync(lockDir)) {
      fs.mkdirSync(lockDir, { recursive: true });
    }
    fs.writeFileSync(LOCK_FILE, pid.toString(), 'utf-8');
    console.log(`🔒 Event：${LOCK_FILE} (Electron PID ${pid})`);
  } catch (error) {
    console.error('❌ Event:', error);
  }
}

function removeLockFile() {
  try {
    if (fs.existsSync(LOCK_FILE)) {
      fs.unlinkSync(LOCK_FILE);
      console.log(`🗑️ Event：${LOCK_FILE}`);
    }
  } catch (error) {
    console.error('❌ Event:', error);
  }
}

function getExtensionRoot() {
  return path.join(__dirname, '..');
}

function resolveElectronCommand() {
  const extensionRoot = getExtensionRoot();

  if (process.platform === 'win32') {
    const localElectronExe = path.join(extensionRoot, 'node_modules', 'electron', 'dist', 'electron.exe');
    if (fs.existsSync(localElectronExe)) {
      return localElectronExe;
    }

    const localElectron = path.join(extensionRoot, 'node_modules', '.bin', 'electron.cmd');
    if (fs.existsSync(localElectron)) {
      return localElectron;
    }
  } else {
    const localElectron = path.join(extensionRoot, 'node_modules', '.bin', 'electron');
    if (fs.existsSync(localElectron)) {
      return localElectron;
    }
  }

  return 'electron';
}

function resolvePythonCommand() {
  const extensionRoot = getExtensionRoot();
  const userRafiqRoot = path.join(process.env.USERPROFILE || '', '.rafiq');

  if (process.platform === 'win32') {
    const candidates = [
      path.join(extensionRoot, '.venv', 'Scripts', 'python.exe'),
      path.join(userRafiqRoot, '.venv', 'Scripts', 'python.exe'),
      'python',
    ];

    for (const candidate of candidates) {
      if (candidate && fs.existsSync(candidate)) {
        return candidate;
      }
    }

    return 'python';
  }

  const candidates = [
    path.join(extensionRoot, '.venv', 'bin', 'python3'),
    path.join(userRafiqRoot, '.venv', 'bin', 'python3'),
    'python3',
  ];

  for (const candidate of candidates) {
    if (candidate && fs.existsSync(candidate)) {
      return candidate;
    }
  }

  return 'python3';
}

/**
 */
function startElectron(config: ExtensionConfig) {
  try {
    const extensionRoot = getExtensionRoot();
    const electronCommand = resolveElectronCommand();
    const electronPath = path.join(extensionRoot, 'electron', 'main.cjs');
    
    electronProcess = spawn(electronCommand, [electronPath], {
      cwd: extensionRoot,
      env: {
        ...process.env,
        PET_THEME: config.theme || 'default',
        PET_ALWAYS_ON_TOP: String(config.alwaysOnTop ?? true),
        PET_TRANSPARENT: String(config.transparent ?? true),
        ELECTRON_ENABLE_LOGGING: undefined,
        ELECTRON_ENABLE_STACK_DUMPING: undefined,
        DEBUG: undefined,
      },
    });

    if (electronProcess.pid) {
      electronPid = electronProcess.pid;
      createLockFile(electronPid as number);
      console.log(`🔒 Event Electron PID: ${electronPid}`);
    }

    electronProcess.stdout?.on('data', (data: any) => {
      console.log(`[Electron] ${data.toString().trim()}`);
    });

    electronProcess.stderr?.on('data', (data: any) => {
      console.error(`[Electron Error] ${data.toString().trim()}`);
    });

    electronProcess.on('error', (error: any) => {
      console.error('❌ Electron Event:', error);
      electronProcess = null;
      electronPid = null;
    });

    electronProcess.on('close', (code: any) => {
      console.log(`[Electron] Event，Event：${code}`);
      electronProcess = null;
      electronPid = null;
      removeLockFile();
    });

    console.log('✅ Electron Event');
  } catch (error) {
    console.error('❌ Event Electron Event:', error);
    electronPid = null;
  }
}

/**
 */
function startPython() {
  try {
    const extensionRoot = getExtensionRoot();
    const pythonPath = path.join(extensionRoot, 'python', 'server.py');
    const pythonCommand = resolvePythonCommand();
    
    pythonProcess = spawn(pythonCommand, [pythonPath], {
      cwd: path.join(extensionRoot, 'python'),
      env: process.env,
    });

    pythonProcess.stdout?.on('data', (data: any) => {
      console.log(`[Python] ${data.toString().trim()}`);
    });

    pythonProcess.stderr?.on('data', (data: any) => {
      console.error(`[Python Error] ${data.toString().trim()}`);
    });

    pythonProcess.on('error', (error: any) => {
      console.error('❌ Python Event:', error);
      pythonProcess = null;
    });

    pythonProcess.on('close', (code: any) => {
      console.log(`[Python] Event，Event：${code}`);
      pythonProcess = null;
    });

    console.log('✅ Python Event');
  } catch (error) {
    console.error('❌ Event Python Event:', error);
  }
}

/**
 */
function stopProcesses() {
  console.log('🛑 Event...');
  
  if (electronProcess) {
    console.log('🛑 Event Electron...');
    if (process.platform === 'win32') {
      spawn('taskkill', ['/F', '/PID', String(electronProcess.pid)], { stdio: 'ignore' });
    } else {
      electronProcess.kill('SIGTERM');
    }
    electronProcess = null;
  }
  
  if (pythonProcess) {
    console.log('🛑 Event Python...');
    if (process.platform === 'win32') {
      spawn('taskkill', ['/F', '/PID', String(pythonProcess.pid)], { stdio: 'ignore' });
    } else {
      pythonProcess.kill('SIGTERM');
    }
    pythonProcess = null;
  }
  
  console.log('✅ Event');
}

/**
 * 
 * @param api - OpenClaw Plugin API
 */
export default function register(api: any) {
  if (isAlreadyRunning()) {
    return { dispose: () => {} };
  }
  
  console.log('🦅 Rafiq Avatar Event...');
  
  const config: ExtensionConfig = api.config || {};
  
  if (config.enabled === false) {
    console.log('ℹ️ Rafiq Avatar Event，Event');
    removeLockFile();
    return { dispose: () => {} };
  }
  
  startElectron(config);
  
  
  api.onConfigChange?.((newConfig: ExtensionConfig) => {
    console.log('📝 Event:', newConfig);
  });
  
  console.log('✅ Rafiq Avatar Event');
  
  return {
    dispose: () => {
      console.log('🦅 Rafiq Avatar Event...');
      stopProcesses();
      removeLockFile();
    }
  };
}
