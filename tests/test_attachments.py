import os
import requests
from pathlib import Path

BASE = os.environ.get('RAFIQ_BASE', 'http://localhost:8000')


def test_upload_and_generate():
    sample = Path('data/test_sample.txt')
    assert sample.exists()

    files = {'file': open(sample, 'rb')}
    data = {'project_id': 'pytest_proj', 'task_id': 't1'}
    r = requests.post(f"{BASE}/api/tasks/upload", files=files, data=data)
    assert r.status_code == 200
    j = r.json()
    assert j.get('status') == 'ok'
    stored = j.get('stored_path')
    assert stored and os.path.exists(stored)

    # Now generate MD via engine directly (no network)
    from agents.services.task_runner.engine import TaskExecutionEngine
    e = TaskExecutionEngine(tasks_dir='data/tasks')
    tasks = [{'title': 'PyTest attach', 'subtasks': [], 'attachments': [{'name': j.get('filename'), 'stored_path': stored}]}]
    md = e.generate_md('pytest plan', tasks, 'test')
    assert os.path.exists(md)
    with open(md, 'r', encoding='utf-8') as f:
        content = f.read()
    assert 'Attachments Summary' in content
