#!/usr/bin/env node
/**
 * WhatsApp Session Cleanup Script
 * 
 * Usage:
 *   node cleanup.js          # Clean session directory
 *   node cleanup.js --kill   # Kill running processes and clean
 */

const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

const sessionDir = path.join(__dirname, '.wwebjs_auth');

function killProcesses() {
    try {
        console.log('Killing WhatsApp-related processes...');
        // Kill any Node.js processes using wwebjs_auth
        execSync("pkill -f '.wwebjs_auth' || true", { stdio: 'inherit' });
        // Kill Chrome/Chromium processes
        execSync("pkill -f 'chrome' || true", { stdio: 'inherit' });
        console.log('✓ Processes killed');
    } catch (err) {
        console.warn('Warning during process kill:', err.message);
    }
}

function cleanSession() {
    if (fs.existsSync(sessionDir)) {
        try {
            console.log(`Cleaning session directory: ${sessionDir}`);
            fs.rmSync(sessionDir, { recursive: true, force: true });
            console.log('✓ Session directory cleaned');
        } catch (err) {
            console.error('✗ Error cleaning session:', err.message);
            process.exit(1);
        }
    } else {
        console.log('No session directory found (already clean)');
    }
}

function main() {
    const shouldKill = process.argv.includes('--kill');
    
    console.log('WhatsApp Session Cleanup Tool');
    console.log('================================\n');
    
    if (shouldKill) {
        killProcesses();
        // Wait a bit for processes to die
        setTimeout(() => {
            cleanSession();
            console.log('\n✓ Cleanup complete! You can now restart the WhatsApp service.');
            process.exit(0);
        }, 2000);
    } else {
        cleanSession();
        console.log('\n✓ Cleanup complete! You can now restart the WhatsApp service.');
        console.log('  Tip: Use "node cleanup.js --kill" to also kill running processes');
        process.exit(0);
    }
}

main();
