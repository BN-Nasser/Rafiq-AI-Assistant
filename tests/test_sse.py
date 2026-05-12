import requests
import json
import sys
import time
import sseclient

def main():
    res = requests.post("http://localhost:8000/api/chat", json={
        "message": "عايز تقرير اليومي",
        "session_id": "test_session",
        "uploaded_files": []
    })
    if res.status_code != 200:
        print(f"Error starting chat: {res.text}")
        return
    job_id = res.json()["job_id"]
    print(f"Started job: {job_id}")
    
    url = f"http://localhost:8000/api/status/{job_id}"
    response = requests.get(url, stream=True)
    client = sseclient.SSEClient(response)
    for event in client.events():
        print(f"Event: {event.event}")
        print(f"Data: {event.data}")
        if event.event == "done" or event.event == "error":
            break

if __name__ == "__main__":
    main()
