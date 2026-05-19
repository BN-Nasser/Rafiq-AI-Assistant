#!/bin/bash

# Port of our local Electron toggle server
PORT=48322
URL="http://127.0.0.1:$PORT/toggle"

# Check if the server is active by sending the toggle request
if curl --connect-timeout 1 -s "$URL" > /dev/null; then
    # Server is running, and the request above already toggled it!
    exit 0
else
    # Server is not running, start the application in the background
    cd /home/mo/rafiq/desktop_ui
    nohup npm start > /dev/null 2>&1 &
fi
