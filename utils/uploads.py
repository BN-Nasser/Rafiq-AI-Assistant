"""Shared upload validation + streaming save helpers.

Used by upload endpoints so big files never load fully into memory and
validation rules stay consistent across routes.
"""
import os

AUDIO_EXTS = {'.mp3', '.wav', '.m4a', '.ogg', '.flac', '.aac', '.opus', '.webm', '.mp4'}
TRANSCRIPT_EXTS = {'.txt', '.md', '.vtt', '.srt'}
MEETING_EXTS = AUDIO_EXTS | TRANSCRIPT_EXTS
DOC_EXTS = {'.txt', '.md', '.pdf', '.docx', '.doc', '.png', '.jpg', '.jpeg', '.gif', '.csv', '.xlsx', '.pptx'}


class UploadTooLarge(Exception):
    pass


class UploadTypeNotAllowed(Exception):
    pass


def sanitize_filename(name: str) -> str:
    """Strip path components (POSIX and Windows) and traversal sequences
    from an uploaded filename."""
    base = os.path.basename((name or "upload").replace("\\", "/"))
    return base.replace("..", "_")


def validate_extension(filename: str, allowed: set) -> str:
    """Return the lowercase extension, or raise UploadTypeNotAllowed."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in allowed:
        raise UploadTypeNotAllowed(f"File type not allowed: {ext or '(none)'}")
    return ext


async def save_upload_stream(file, dest_path, max_bytes: int, chunk_size: int = 1024 * 1024) -> int:
    """Stream an UploadFile to dest_path, enforcing a byte cap.

    Returns the number of bytes written. On overflow the partial file is
    removed and UploadTooLarge is raised, so a huge upload can never exhaust
    memory or leave half-written files behind.
    """
    written = 0
    with open(dest_path, "wb") as out:
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            written += len(chunk)
            if written > max_bytes:
                out.close()
                try:
                    os.remove(dest_path)
                except OSError:
                    pass
                raise UploadTooLarge(f"File too large (max {max_bytes // (1024 * 1024)} MB)")
            out.write(chunk)
    return written
