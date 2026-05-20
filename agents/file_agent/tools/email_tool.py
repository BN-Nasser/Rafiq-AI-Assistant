from email import policy
from email.parser import BytesParser


class EmailTool:
    def extract(self, file_path: str) -> str:
        with open(file_path, "rb") as f:
            msg = BytesParser(policy=policy.default).parse(f)
        subject = msg.get("subject", "")
        sender = msg.get("from", "")
        date = msg.get("date", "")
        body = ""
        if msg.is_multipart():
            parts = []
            for part in msg.walk():
                if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                    parts.append(part.get_content())
            body = "\n".join(parts)
        else:
            body = msg.get_content()
        return "Subject: " + subject + "\nFrom: " + sender + "\nDate: " + date + "\n\n" + str(body).strip()