"""The WhatsApp bridge keeps the recipient out of its log and out of responses.

The bridge runs as a Node process beside Rafiq. Its log is copied into bug
reports, so a console line that interpolates the chat id, the recipient, a
contact name or a media path leaks a phone number or a person's name. A 500
response used to carry the bridge's own error text and a stack trace as well.
"""
import re
from pathlib import Path

SOURCE = Path("integrations/whatsapp/server.js")

# Variables that hold who the message is for, or where a file lives.
HANDLES = ("to", "chatId", "chat_id", "number", "phone", "contactName", "media_path")


def _lines():
    return SOURCE.read_text(encoding="utf-8").splitlines()


def test_no_console_line_carries_a_recipient_or_a_path():
    offenders = []
    for number, line in enumerate(_lines(), start=1):
        if "console." not in line:
            continue
        for name in HANDLES:
            if "${" + name + "}" in line:
                offenders.append(f"line {number}: {name}")
    assert offenders == [], "console lines carry a recipient or a path:\n" + "\n".join(offenders)


def test_no_response_body_carries_a_stack_trace():
    source = SOURCE.read_text(encoding="utf-8")
    assert not re.search(r"res\.(status\(\d+\)\.)?json\(\{[^}]*stack", source)
