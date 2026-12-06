import requests
import time

def send_command(payload):
    try:
        response = requests.post('http://localhost:8766/command', json=payload, timeout=10)
        print(f"Sent {payload['type']} -> Response: {response.json()}")
    except Exception as e:
        print(f"Failed to send command. Is the UI running? Error: {e}")

if __name__ == "__main__":
    print("🤖 Testing Rafiq UI Backend API...")
    
    print("\n1. Making Rafiq jump and say hello...")
    send_command({"type": "bubble", "message": "Hello there, I am awake!"})
    send_command({"type": "action", "action": "jump"})
    time.sleep(3)
    
    print("\n2. Showing Hologram...")
    send_command({
        "type": "hologram", 
        "title": "System Update", 
        "content": "<strong style='color: #4CAF50;'>Task Completed!</strong><br>I have finished organizing your files."
    })
    send_command({"type": "action", "action": "nod"})
    time.sleep(4)
    
    print("\n3. Testing Anger/Crack Screen mechanics remotely...")
    send_command({"type": "bubble", "message": "Who is touching my system from the backend?!"})
    time.sleep(2)
    send_command({"type": "crack_screen"})
    
    print("\n✅ All tests sent!")
