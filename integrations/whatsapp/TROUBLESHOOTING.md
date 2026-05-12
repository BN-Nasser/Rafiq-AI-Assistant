# WhatsApp Integration - Troubleshooting

## Common Issues & Solutions

### Issue: "The browser is already running" Error

This happens when the Chrome process wasn't properly closed from a previous run.

#### Quick Fix:
```bash
cd integrations/whatsapp
node cleanup.js --kill
```

This will:
1. Kill any hanging Chrome processes
2. Kill any Node.js processes using the WhatsApp session
3. Clean the `.wwebjs_auth` session directory
4. Allow you to restart fresh

#### Full Restart:
```bash
# Kill and clean
node cleanup.js --kill

# Wait a moment
sleep 2

# Restart the service
node server.js
```

### Issue: Session Lock Persists

If `cleanup.js --kill` doesn't work:

```bash
# Force kill all Chrome processes
pkill -9 -f chrome

# Remove session completely
rm -rf .wwebjs_auth

# Restart
node server.js
```

### Issue: QR Code Not Appearing

1. Make sure terminal output is visible
2. Try scanning with your phone camera
3. If it times out, run cleanup and try again

### Best Practices

1. **Always clean gracefully on shutdown:**
   ```bash
   # Good
   Ctrl+C (sends SIGINT)
   
   # Avoid
   pkill -9 node
   ```

2. **Check session periodically:**
   ```bash
   ls -la .wwebjs_auth/
   ```

3. **Monitor memory usage:**
   ```bash
   ps aux | grep node
   ```

### Server Configuration

The improved `server.js` now includes:
- ✅ Proper session directory handling
- ✅ Memory optimization (`--disable-dev-shm-usage`)
- ✅ Graceful shutdown handlers (SIGINT, SIGTERM)
- ✅ Retry logic on initialization
- ✅ Better error handling and logging
- ✅ Single-process mode to prevent resource contention

### Environment Variables

```bash
# Custom port
export PORT=3002
node server.js

# Default uses port 3001
node server.js
```

---

**Need more help?** Check the logs for specific error messages.
