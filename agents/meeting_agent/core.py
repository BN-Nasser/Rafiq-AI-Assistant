"""
╔══════════════════════════════════════════════════════════════════════════════╗
║         RAFIQ — MEETING AGENT  |  Agent 08 · Intelligence Layer              ║
║  Transcribes recordings and extracts structured minutes, decisions, and      ║
║  action items — in minutes, not hours.                                       ║
╚══════════════════════════════════════════════════════════════════════════════╝

Single-file implementation.  Run with:
    streamlit run rafiq_meeting_agent.py

Required .env variables:
    OPENAI_API_KEY=sk-...            ← for Whisper API backend
    # OR set TRANSCRIPTION_BACKEND=faster_whisper for fully local transcription

Optional .env variables:
    TRANSCRIPTION_BACKEND=whisper_api   (whisper_api | faster_whisper)
    FASTER_WHISPER_MODEL=large-v3
    DIARIZATION_ENABLED=false
    HUGGINGFACE_TOKEN=hf_...            ← required if DIARIZATION_ENABLED=true

System requirements:
    apt-get install ffmpeg              ← required by pydub for audio conversion
    pip install openai pydub streamlit python-docx reportlab
         chromadb sentence-transformers pydantic tenacity python-dotenv
         beautifulsoup4

Architecture (all in one file, clearly sectioned):
    ① CONFIG          — env loading, constants, supported formats
    ② DATABASE        — SQLite: meetings table, action_items table
    ③ MODELS          — Pydantic dataclasses: all data contracts
    ④ AUDIO PROCESSOR — pydub: convert → normalize → split on silence
    ⑤ TRANSCRIBER     — Whisper API + faster-whisper (two backends, one interface)
    ⑥ DIARIZER        — pyannote.audio speaker identification + alignment
    ⑦ EXTRACTOR       — LLM JSON extraction → validated MeetingMinutes
    ⑧ EXPORTER        — python-docx DOCX + reportlab PDF generation
    ⑨ MEMORY CLIENT   — ChromaDB: summaries, action items, decisions
    ⑩ MEETING AGENT   — Orchestrator: audio & transcript pipelines
    ⑪ STREAMLIT UI    — Process · Minutes · History · Actions · Memory tabs
"""

# ──────────────────────────────────────────────────────────────────────────────
#  STDLIB
# ──────────────────────────────────────────────────────────────────────────────
import json
import logging
import math
import os
import shutil
import sqlite3
import tempfile
import uuid
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

# ──────────────────────────────────────────────────────────────────────────────
#  THIRD-PARTY
# ──────────────────────────────────────────────────────────────────────────────
import chromadb
from chromadb.config import Settings as ChromaSettings
from pydantic import BaseModel, Field as PydanticField, field_validator
from sentence_transformers import SentenceTransformer
from tenacity import (
    retry, retry_if_exception_type,
    stop_after_attempt, wait_exponential,
    before_sleep_log,
)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


# ══════════════════════════════════════════════════════════════════════════════
#  ①  CONFIG
# ══════════════════════════════════════════════════════════════════════════════

import config.settings as _settings
from config.settings import CHROMA_DB_PATH, REPORTS_PATH
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

OPENAI_API_KEY      = os.getenv("OPENAI_API_KEY", "")

TRANSCRIPTION_BACKEND = os.getenv("TRANSCRIPTION_BACKEND", "whisper_api")
FASTER_WHISPER_MODEL  = os.getenv("FASTER_WHISPER_MODEL", "large-v3")
FASTER_WHISPER_DEVICE = os.getenv("FASTER_WHISPER_DEVICE", "cpu")
FASTER_WHISPER_COMPUTE = os.getenv("FASTER_WHISPER_COMPUTE_TYPE", "int8")

DIARIZATION_ENABLED   = os.getenv("DIARIZATION_ENABLED", "false").lower() == "true"
HUGGINGFACE_TOKEN     = os.getenv("HUGGINGFACE_TOKEN", "")

AUDIO_CHUNK_MAX_MB    = int(os.getenv("AUDIO_CHUNK_MAX_MB", "24"))
AUDIO_SAMPLE_RATE     = int(os.getenv("AUDIO_TARGET_SAMPLE_RATE", "16000"))
CONFIDENCE_THRESHOLD  = float(os.getenv("WHISPER_CONFIDENCE_THRESHOLD", "0.7"))

EXPORT_DIR     = os.getenv("EXPORT_DIR", REPORTS_PATH)
COMPANY_NAME   = os.getenv("COMPANY_NAME", "")
CHROMA_PATH    = os.getenv("CHROMA_DB_PATH", CHROMA_DB_PATH)
CHROMA_COL     = os.getenv("CHROMA_COLLECTION_NAME", "rafiq_memory")
SQLITE_PATH    = os.getenv("SQLITE_DB_PATH", os.path.join(BASE_DIR, "../../data/state.db"))

SUPPORTED_AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".webm", ".mp4"}

PRIORITY_COLOURS = {"high": "#FEE2E2", "medium": "#FEF9C3", "low": "#F0FDF4"}

# Retry decorators
_log = logging.getLogger("tenacity")
logger = logging.getLogger(__name__)

_llm_retry = retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    before_sleep=before_sleep_log(_log, logging.WARNING),
    reraise=True,
)


# ══════════════════════════════════════════════════════════════════════════════
#  ②  DATABASE  (SQLite)
# ══════════════════════════════════════════════════════════════════════════════

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    date            TEXT,
    source_type     TEXT NOT NULL,
    source_filename TEXT,
    status          TEXT NOT NULL DEFAULT 'processing',
    transcript_path TEXT,
    minutes_docx    TEXT,
    minutes_pdf     TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_items (
    id          TEXT PRIMARY KEY,
    meeting_id  TEXT NOT NULL,
    task        TEXT NOT NULL,
    owner       TEXT,
    deadline    TEXT,
    priority    TEXT DEFAULT 'medium',
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL,
    FOREIGN KEY (meeting_id) REFERENCES meetings(id)
);

CREATE INDEX IF NOT EXISTS idx_action_meeting ON action_items(meeting_id);
CREATE INDEX IF NOT EXISTS idx_action_owner   ON action_items(owner);
CREATE INDEX IF NOT EXISTS idx_action_status  ON action_items(status);
CREATE INDEX IF NOT EXISTS idx_meeting_date   ON meetings(date);
"""


@contextmanager
def _db():
    con = sqlite3.connect(SQLITE_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_init() -> None:
    with _db() as con:
        con.executescript(_SCHEMA)


def db_create_meeting(
    title: str, source_type: str,
    source_filename: str = "", date: str = "",
) -> str:
    mid = str(uuid.uuid4())
    ts = _now()
    with _db() as con:
        con.execute(
            """INSERT INTO meetings
               (id,title,date,source_type,source_filename,status,created_at,updated_at)
               VALUES(?,?,?,?,?,'processing',?,?)""",
            (mid, title, date, source_type, source_filename, ts, ts),
        )
    return mid


def db_update_meeting(meeting_id: str, **fields) -> None:
    allowed = {"title","date","status","transcript_path","minutes_docx","minutes_pdf"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    updates["updated_at"] = _now()
    cols = ", ".join(f"{k}=?" for k in updates)
    with _db() as con:
        con.execute(f"UPDATE meetings SET {cols} WHERE id=?",
                    (*updates.values(), meeting_id))


def db_list_meetings(limit: int = 30) -> list[dict]:
    with _db() as con:
        rows = con.execute(
            "SELECT * FROM meetings ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def db_save_action_items(meeting_id: str, items: list[dict]) -> None:
    ts = _now()
    with _db() as con:
        for item in items:
            con.execute(
                """INSERT INTO action_items
                   (id,meeting_id,task,owner,deadline,priority,status,created_at)
                   VALUES(?,?,?,?,?,?,'open',?)""",
                (str(uuid.uuid4()), meeting_id,
                 item.get("task",""), item.get("owner",""),
                 item.get("deadline",""), item.get("priority","medium"), ts),
            )


def db_get_open_actions(owner: str = "") -> list[dict]:
    with _db() as con:
        if owner:
            rows = con.execute(
                "SELECT ai.*, m.title as meeting_title FROM action_items ai "
                "JOIN meetings m ON ai.meeting_id=m.id "
                "WHERE ai.status='open' AND ai.owner=? ORDER BY ai.deadline",
                (owner,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT ai.*, m.title as meeting_title FROM action_items ai "
                "JOIN meetings m ON ai.meeting_id=m.id "
                "WHERE ai.status='open' ORDER BY ai.deadline"
            ).fetchall()
    return [dict(r) for r in rows]


def db_mark_action_done(item_id: str) -> None:
    with _db() as con:
        con.execute("UPDATE action_items SET status='done' WHERE id=?", (item_id,))


# ══════════════════════════════════════════════════════════════════════════════
#  ③  MODELS  (Pydantic — all data contracts)
# ══════════════════════════════════════════════════════════════════════════════

class AudioChunk(BaseModel):
    chunk_index: int
    file_path:   str
    start_ms:    int
    end_ms:      int
    duration_ms: int

    @property
    def start_sec(self) -> float: return self.start_ms / 1000
    @property
    def end_sec(self)   -> float: return self.end_ms   / 1000


class TranscriptSegment(BaseModel):
    segment_index:  int
    start:          float
    end:            float
    text:           str
    confidence:     float = PydanticField(default=1.0, ge=0.0, le=1.0)
    low_confidence: bool  = False

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str: return v.strip()

    @property
    def timestamp_str(self) -> str:
        return f"{int(self.start//60):02d}:{int(self.start%60):02d}"


class Transcript(BaseModel):
    segments:            list[TranscriptSegment]
    language:            str   = "en"
    total_duration_sec:  float = 0.0
    low_confidence_count: int  = 0

    @property
    def full_text(self) -> str:
        return " ".join(s.text for s in self.segments)

    @property
    def timestamped_text(self) -> str:
        lines = []
        for s in self.segments:
            prefix = "[LOW CONFIDENCE] " if s.low_confidence else ""
            lines.append(f"[{s.timestamp_str}] {prefix}{s.text}")
        return "\n".join(lines)

    @property
    def has_low_confidence(self) -> bool:
        return self.low_confidence_count > 0


class SpeakerTurn(BaseModel):
    speaker_id: str
    start:      float
    end:        float


class DiarizedSegment(BaseModel):
    segment_index:  int
    start:          float
    end:            float
    text:           str
    speaker_id:     str
    confidence:     float = 1.0
    low_confidence: bool  = False

    @property
    def timestamp_str(self) -> str:
        return f"{int(self.start//60):02d}:{int(self.start%60):02d}"

    @property
    def formatted_line(self) -> str:
        prefix = "[LOW CONFIDENCE] " if self.low_confidence else ""
        return f"[{self.timestamp_str}] {self.speaker_id}: {prefix}{self.text}"


class ActionItem(BaseModel):
    task:     str
    owner:    str = ""
    deadline: str = ""
    priority: str = "medium"

    @field_validator("priority")
    @classmethod
    def _val_priority(cls, v: str) -> str:
        v = v.lower()
        return v if v in {"low","medium","high"} else "medium"


class Decision(BaseModel):
    decision:  str
    made_by:   str = ""
    rationale: str = ""


class AgendaItem(BaseModel):
    title:         str
    summary:       str          = ""
    duration_mins: Optional[int] = None


class MeetingMinutes(BaseModel):
    """
    Fully validated meeting minutes.
    Pydantic normalises LLM's JSON output — the pipeline never crashes
    on a bad AI response.
    """
    title:           str             = "Meeting Minutes"
    date:            str             = ""
    time:            str             = ""
    location:        str             = ""
    duration_mins:   Optional[int]   = None
    attendees:       list[str]       = PydanticField(default_factory=list)
    agenda_items:    list[AgendaItem]= PydanticField(default_factory=list)
    key_discussions: list[str]       = PydanticField(default_factory=list)
    decisions:       list[Decision]  = PydanticField(default_factory=list)
    action_items:    list[ActionItem]= PydanticField(default_factory=list)
    next_meeting:    str             = ""
    summary:         str             = ""

    @field_validator("attendees", mode="before")
    @classmethod
    def _coerce_attendees(cls, v) -> list[str]:
        out = []
        for item in v or []:
            if isinstance(item, str): out.append(item)
            elif isinstance(item, dict): out.append(item.get("name", str(item)))
        return out

    @field_validator("agenda_items", mode="before")
    @classmethod
    def _coerce_agenda(cls, v) -> list[dict]:
        return [{"title": i} if isinstance(i, str) else i for i in (v or [])]

    @field_validator("decisions", mode="before")
    @classmethod
    def _coerce_decisions(cls, v) -> list[dict]:
        return [{"decision": i} if isinstance(i, str) else i for i in (v or [])]

    @field_validator("action_items", mode="before")
    @classmethod
    def _coerce_actions(cls, v) -> list[dict]:
        return [{"task": i} if isinstance(i, str) else i for i in (v or [])]

    @property
    def has_action_items(self) -> bool: return bool(self.action_items)
    @property
    def has_decisions(self)    -> bool: return bool(self.decisions)


@dataclass
class ExportResult:
    docx_path:  str = ""
    pdf_path:   str = ""
    meeting_id: str = ""

    @property
    def has_docx(self) -> bool: return bool(self.docx_path)
    @property
    def has_pdf(self)  -> bool: return bool(self.pdf_path)


@dataclass
class MeetingResult:
    meeting_id:              str
    title:                   str
    minutes:                 MeetingMinutes
    export:                  ExportResult
    transcript_text:         str          = ""
    diarized:                bool         = False
    low_confidence_segments: int          = 0
    error:                   Optional[str]= None

    @property
    def ok(self)            -> bool: return self.error is None
    @property
    def action_count(self)  -> int:  return len(self.minutes.action_items)
    @property
    def decision_count(self)-> int:  return len(self.minutes.decisions)


# ══════════════════════════════════════════════════════════════════════════════
#  ④  AUDIO PROCESSOR  (pydub — convert → normalize → split on silence)
# ══════════════════════════════════════════════════════════════════════════════

class AudioProcessor:
    """
    Converts any audio format to WAV 16kHz mono, normalizes volume, and
    splits large files at natural silence points.

    Silence-based splitting (NOT fixed intervals) is critical — mid-sentence
    cuts destroy Whisper's transcription accuracy.
    """

    _SILENCE_THRESH_DB = -40
    _MIN_SILENCE_MS    = 800
    _KEEP_SILENCE_MS   = 200
    _TARGET_DBFS       = -20.0

    def __init__(self) -> None:
        self._temp_dir = tempfile.mkdtemp(prefix="rafiq_audio_")

    def prepare_from_bytes(self, audio_bytes: bytes, suffix: str = ".wav") -> list[AudioChunk]:
        """Entry point for Streamlit uploads (raw bytes)."""
        tmp = os.path.join(self._temp_dir, f"upload{suffix}")
        with open(tmp, "wb") as fh:
            fh.write(audio_bytes)
        return self.prepare(tmp)

    def prepare(self, file_path: str) -> list[AudioChunk]:
        """Full pipeline: validate → load → convert → normalize → split → export chunks."""
        from pydub import AudioSegment
        from pydub.silence import split_on_silence

        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {path}")
        if path.suffix.lower() not in SUPPORTED_AUDIO:
            raise ValueError(
                f"Unsupported format '{path.suffix}'. "
                f"Supported: {', '.join(sorted(SUPPORTED_AUDIO))}"
            )

        # Load with pydub
        fmt = path.suffix.lstrip(".").lower()
        if fmt == "m4a": fmt = "mp4"
        audio = AudioSegment.from_file(str(path), format=fmt)

        # Convert to mono 16kHz 16-bit (Whisper's optimal input)
        audio = audio.set_channels(1).set_frame_rate(AUDIO_SAMPLE_RATE).set_sample_width(2)

        # Normalize volume
        diff = self._TARGET_DBFS - audio.dBFS
        if abs(diff) > 1.0:
            audio = audio.apply_gain(diff)

        # Split if needed
        size_mb = (len(audio) / 1000 * 32000) / (1024 * 1024)
        if size_mb > AUDIO_CHUNK_MAX_MB:
            raw_chunks = split_on_silence(
                audio,
                min_silence_len=self._MIN_SILENCE_MS,
                silence_thresh=self._SILENCE_THRESH_DB,
                keep_silence=self._KEEP_SILENCE_MS,
            )
            if not raw_chunks:
                mid = len(audio) // 2
                raw_chunks = [audio[:mid], audio[mid:]]
            # Merge tiny chunks (< 3 s)
            merged, buf = [], AudioSegment.empty()
            for c in raw_chunks:
                buf += c
                if len(buf) >= 3000:
                    merged.append(buf)
                    buf = AudioSegment.empty()
            if buf:
                if merged: merged[-1] += buf
                else: merged.append(buf)
            segments = merged
        else:
            segments = [audio]

        # Export each chunk to temp WAV
        result: list[AudioChunk] = []
        cursor = 0
        for i, seg in enumerate(segments):
            chunk_path = os.path.join(self._temp_dir, f"chunk_{i:04d}.wav")
            seg.export(chunk_path, format="wav")
            dur = len(seg)
            result.append(AudioChunk(
                chunk_index=i,
                file_path=chunk_path,
                start_ms=cursor,
                end_ms=cursor + dur,
                duration_ms=dur,
            ))
            cursor += dur

        return result

    def cleanup(self) -> None:
        if os.path.exists(self._temp_dir):
            shutil.rmtree(self._temp_dir)


# ══════════════════════════════════════════════════════════════════════════════
#  ⑤  TRANSCRIBER  (Whisper API + faster-whisper — two backends, one interface)
# ══════════════════════════════════════════════════════════════════════════════

class BaseTranscriber(ABC):
    """Common interface. Both backends return identical Transcript objects."""

    @abstractmethod
    def transcribe_chunk(self, chunk: AudioChunk) -> list[TranscriptSegment]: ...

    def transcribe(self, chunks: list[AudioChunk]) -> Transcript:
        all_segs: list[TranscriptSegment] = []
        idx = 0
        for chunk in chunks:
            segs = self.transcribe_chunk(chunk)
            offset = chunk.start_sec
            for seg in segs:
                all_segs.append(TranscriptSegment(
                    segment_index=idx,
                    start=seg.start + offset,
                    end=seg.end + offset,
                    text=seg.text,
                    confidence=seg.confidence,
                    low_confidence=seg.low_confidence,
                ))
                idx += 1
        low_conf = sum(1 for s in all_segs if s.low_confidence)
        return Transcript(
            segments=all_segs,
            total_duration_sec=chunks[-1].end_sec if chunks else 0.0,
            low_confidence_count=low_conf,
        )

    def _logprob_to_conf(self, avg_logprob: float) -> float:
        return min(1.0, max(0.0, math.exp(avg_logprob) if avg_logprob < 0 else 1.0))

    def _is_low_conf(self, avg_logprob: float) -> bool:
        return self._logprob_to_conf(avg_logprob) < CONFIDENCE_THRESHOLD


class WhisperAPITranscriber(BaseTranscriber):
    """
    Uses OpenAI Whisper API (whisper-1).
    Returns verbose_json with per-segment timestamps and avg_logprob.
    """
    def __init__(self) -> None:
        import openai
        if not OPENAI_API_KEY:
            raise ValueError(
                "OPENAI_API_KEY is not set. "
                "Either set it or switch TRANSCRIPTION_BACKEND=faster_whisper."
            )
        self._client = openai.OpenAI(api_key=OPENAI_API_KEY)

    def transcribe_chunk(self, chunk: AudioChunk) -> list[TranscriptSegment]:
        with open(chunk.file_path, "rb") as f:
            resp = self._client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                response_format="verbose_json",
                timestamp_granularities=["segment"],
            )
        segs = []
        for i, seg in enumerate(resp.segments or []):
            lp  = getattr(seg, "avg_logprob", -0.1)
            segs.append(TranscriptSegment(
                segment_index=i, start=seg.start, end=seg.end,
                text=seg.text, confidence=self._logprob_to_conf(lp),
                low_confidence=self._is_low_conf(lp),
            ))
        return segs


class FasterWhisperTranscriber(BaseTranscriber):
    """
    Uses faster-whisper (CTranslate2 port). Runs fully offline.
    Models downloaded automatically on first use (~1–3GB depending on size).
    """
    def __init__(self) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise ImportError("Run: pip install faster-whisper")
        self._model = WhisperModel(
            FASTER_WHISPER_MODEL,
            device=FASTER_WHISPER_DEVICE,
            compute_type=FASTER_WHISPER_COMPUTE,
        )

    def transcribe_chunk(self, chunk: AudioChunk) -> list[TranscriptSegment]:
        segs_iter, _ = self._model.transcribe(
            chunk.file_path, beam_size=5,
            word_timestamps=False, vad_filter=True,
        )
        result = []
        for i, seg in enumerate(segs_iter):
            lp = seg.avg_logprob
            result.append(TranscriptSegment(
                segment_index=i, start=seg.start, end=seg.end,
                text=seg.text, confidence=self._logprob_to_conf(lp),
                low_confidence=self._is_low_conf(lp),
            ))
        return result


def get_transcriber() -> BaseTranscriber:
    if TRANSCRIPTION_BACKEND == "faster_whisper":
        return FasterWhisperTranscriber()
    return WhisperAPITranscriber()


# ══════════════════════════════════════════════════════════════════════════════
#  ⑥  DIARIZER  (pyannote.audio — optional speaker identification)
# ══════════════════════════════════════════════════════════════════════════════

class Diarizer:
    """
    Optional speaker diarization using pyannote.audio.

    When enabled: assigns each Whisper segment to the speaker whose turn
    overlaps it most (by duration).
    When disabled or failing: gracefully returns UNKNOWN speaker labels.

    Setup: DIARIZATION_ENABLED=true + HUGGINGFACE_TOKEN=hf_...
    Accept model terms at: https://hf.co/pyannote/speaker-diarization-3.1
    """

    def __init__(self) -> None:
        self._pipeline = None

    def is_available(self) -> bool:
        return DIARIZATION_ENABLED and bool(HUGGINGFACE_TOKEN)

    def _load(self):
        if self._pipeline:
            return self._pipeline
        try:
            from pyannote.audio import Pipeline
        except ImportError:
            raise ImportError("Run: pip install pyannote.audio torch")
        self._pipeline = Pipeline.from_pretrained(
            "pyannote/speaker-diarization-3.1",
            use_auth_token=HUGGINGFACE_TOKEN,
        )
        return self._pipeline

    def diarize(
        self,
        transcript: Transcript,
        audio_path: str,
        speaker_names: Optional[dict[str, str]] = None,
    ) -> list[DiarizedSegment]:
        if not self.is_available():
            return self._fallback(transcript)
        try:
            pipeline = self._load()
            diarization = pipeline(audio_path)
            turns: list[SpeakerTurn] = [
                SpeakerTurn(speaker_id=spk, start=turn.start, end=turn.end)
                for turn, _, spk in diarization.itertracks(yield_label=True)
            ]
            names = speaker_names or {}
            result = []
            for seg in transcript.segments:
                best_spk = "UNKNOWN"
                best_ovlp = 0.0
                for t in turns:
                    ovlp = max(0.0, min(seg.end, t.end) - max(seg.start, t.start))
                    if ovlp > best_ovlp:
                        best_ovlp = ovlp
                        best_spk  = t.speaker_id
                result.append(DiarizedSegment(
                    segment_index=seg.segment_index,
                    start=seg.start, end=seg.end, text=seg.text,
                    speaker_id=names.get(best_spk, best_spk),
                    confidence=seg.confidence, low_confidence=seg.low_confidence,
                ))
            return result
        except Exception as e:
            return self._fallback(transcript)

    @staticmethod
    def _fallback(transcript: Transcript) -> list[DiarizedSegment]:
        return [
            DiarizedSegment(
                segment_index=s.segment_index, start=s.start, end=s.end,
                text=s.text, speaker_id="UNKNOWN",
                confidence=s.confidence, low_confidence=s.low_confidence,
            )
            for s in transcript.segments
        ]


# ══════════════════════════════════════════════════════════════════════════════
#  ⑦  EXTRACTOR  (LLM → validated MeetingMinutes JSON)
# ══════════════════════════════════════════════════════════════════════════════

_EXTRACT_SYSTEM = """You are an expert meeting analyst.
Extract structured information from meeting transcripts and return ONLY valid JSON.
CRITICAL: The output (summary, titles, tasks, decisions) must be in ENGLISH ONLY, regardless of the input language.
No preamble, no explanation, no markdown fences — pure JSON only.

Rules:
- Extract only information actually present in the transcript
- For action items, include owner and deadline even when stated informally
- The summary must be exactly 3 sentences in ENGLISH: what was discussed, what was decided, what comes next
- If a field has no content, return an empty list or empty string
- Do not invent information not in the transcript

Return this exact JSON structure:
{
  "title": "<meeting title in English>",
  "date": "<date if mentioned, else ''>",
  "time": "<time if mentioned, else ''>",
  "location": "<location in English or 'Remote' if virtual, else ''>",
  "duration_mins": <integer or null>,
  "attendees": ["<name>", ...],
  "agenda_items": [{"title": "<item in English>", "summary": "<what was discussed in English>"}],
  "key_discussions": ["<one sentence per key point in English>"],
  "decisions": [{"decision": "<what was decided in English>", "made_by": "<who>", "rationale": "<why in English>"}],
  "action_items": [{"task": "<what in English>", "owner": "<who>", "deadline": "<when in English>", "priority": "<low|medium|high>"}],
  "next_meeting": "<next meeting info in English if mentioned, else ''>",
  "summary": "<3-sentence executive summary in ENGLISH>"
}"""


class MeetingExtractor:
    """Extracts structured MeetingMinutes from any transcript text using the configured API."""

    _MAX_CHARS = 24_000   # Truncate to keep prompt focused

    def __init__(self) -> None:
        pass

    @_llm_retry
    def extract(self, transcript_text: str) -> MeetingMinutes:
        """
        Core extraction. Works for all input types (plain text, timestamped,
        diarized). Unparseable output falls back to minimal MeetingMinutes.
        """
        text = transcript_text[: self._MAX_CHARS]
        prompt = (
            f"Extract structured meeting information from this transcript:\n\n"
            f"--- TRANSCRIPT START ---\n{text}\n--- TRANSCRIPT END ---"
        )
        # Provider/model are read at call time so a runtime provider switch
        # applies. API errors propagate so @_llm_retry can retry and the
        # caller can report a real failure instead of empty minutes.
        client = _settings.get_client()
        resp = client.chat.completions.create(
            model=_settings.MODEL_NAME, max_tokens=4096,
            messages=[
                {"role": "system", "content": _EXTRACT_SYSTEM},
                {"role": "user", "content": prompt}
            ],
        )
        raw = (resp.choices[0].message.content or "").strip()
        return self._parse(raw)

    def _parse(self, raw: str) -> MeetingMinutes:
        import re
        try:
            text = raw.strip()
            # Find the largest JSON block if markdown fences are present
            json_match = re.search(r"({.*})", text, re.DOTALL)
            if json_match:
                text = json_match.group(1)
            
            return MeetingMinutes(**json.loads(text))
        except Exception as e:
            print(f"[Meeting Parser Warning] Failed to parse: {e}")
            return MeetingMinutes(
                title="Meeting Minutes",
                summary="Could not parse extraction response.",
            )


# ══════════════════════════════════════════════════════════════════════════════
#  ⑧  EXPORTER  (python-docx DOCX + reportlab PDF)
# ══════════════════════════════════════════════════════════════════════════════

_NAVY = "1A3557"
_BLUE = "2563EB"
_SLATE = "475569"


def _safe_filename(title: str, meeting_id: str, ext: str) -> str:
    safe = "".join(c if c.isalnum() or c in " -_" else "_"
                   for c in title).strip().replace(" ", "_")[:40]
    return f"{safe}_{meeting_id[:8]}.{ext}"


class DocxExporter:
    """Generates a professionally styled .docx meeting minutes document."""

    def export(self, minutes: MeetingMinutes, meeting_id: str) -> str:
        from docx import Document
        from docx.shared import Pt, RGBColor, Inches, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement

        doc = Document()
        for sec in doc.sections:
            sec.top_margin = sec.bottom_margin = Inches(1)
            sec.left_margin = sec.right_margin = Inches(1.25)

        # ── Title ─────────────────────────────────────────────────────────────
        p = doc.add_paragraph()
        r = p.add_run(minutes.title or "Meeting Minutes")
        r.bold = True; r.font.size = Pt(22)
        r.font.color.rgb = RGBColor(0x1A, 0x35, 0x57)

        parts = []
        if minutes.date: parts.append(minutes.date)
        if COMPANY_NAME:  parts.append(COMPANY_NAME)
        if parts:
            p2 = doc.add_paragraph(" · ".join(parts))
            p2.runs[0].font.size = Pt(11)
            p2.runs[0].font.color.rgb = RGBColor(0x47, 0x55, 0x69)

        # HR rule
        p_rule = doc.add_paragraph()
        pPr = p_rule._p.get_or_add_pPr()
        pBdr = OxmlElement("w:pBdr")
        bot = OxmlElement("w:bottom")
        bot.set(qn("w:val"), "single"); bot.set(qn("w:sz"), "6")
        bot.set(qn("w:space"), "4");    bot.set(qn("w:color"), _BLUE)
        pBdr.append(bot); pPr.append(pBdr)

        # ── Summary box ───────────────────────────────────────────────────────
        if minutes.summary:
            p = doc.add_paragraph()
            pPr = p._p.get_or_add_pPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), "DBEAFE"); pPr.append(shd)
            pBdr2 = OxmlElement("w:pBdr")
            lft = OxmlElement("w:left")
            lft.set(qn("w:val"), "single"); lft.set(qn("w:sz"), "12")
            lft.set(qn("w:space"), "4");    lft.set(qn("w:color"), _BLUE)
            pBdr2.append(lft); pPr.append(pBdr2)
            p.paragraph_format.left_indent = Pt(16)
            r = p.add_run(minutes.summary)
            r.font.size = Pt(10.5)
            r.font.color.rgb = RGBColor(0x1E, 0x40, 0xAF)

        # ── Meeting info ──────────────────────────────────────────────────────
        info_rows = [(k, v) for k, v in [
            ("Date", minutes.date), ("Time", minutes.time),
            ("Location", minutes.location),
            ("Duration", f"{minutes.duration_mins} min" if minutes.duration_mins else ""),
        ] if v]
        if info_rows:
            tbl = doc.add_table(rows=len(info_rows), cols=2)
            tbl.style = "Table Grid"
            for i, (k, v) in enumerate(info_rows):
                kc = tbl.rows[i].cells[0]; vc = tbl.rows[i].cells[1]
                kc.width = Cm(3.5); vc.width = Cm(10)
                kr = kc.paragraphs[0].add_run(k)
                kr.bold = True; kr.font.size = Pt(10)
                kr.font.color.rgb = RGBColor(0x1A, 0x35, 0x57)
                vc.paragraphs[0].add_run(v).font.size = Pt(10)
            doc.add_paragraph()

        def section(icon_title: str):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14)
            pPr = p._p.get_or_add_pPr()
            pBdr = OxmlElement("w:pBdr")
            b = OxmlElement("w:bottom")
            b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "2")
            b.set(qn("w:space"), "4");    b.set(qn("w:color"), "CBD5E1")
            pBdr.append(b); pPr.append(pBdr)
            r = p.add_run(icon_title)
            r.bold = True; r.font.size = Pt(13)
            r.font.color.rgb = RGBColor(0x1A, 0x35, 0x57)

        def bullet(txt: str, bold: bool = False):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(txt); r.font.size = Pt(10.5); r.bold = bold

        # ── Sections ──────────────────────────────────────────────────────────
        if minutes.attendees:
            section("👥  Attendees")
            for a in minutes.attendees: bullet(a)
            doc.add_paragraph()

        if minutes.agenda_items:
            section("📋  Agenda")
            for item in minutes.agenda_items:
                bullet(item.title, bold=True)
                if item.summary:
                    p = doc.add_paragraph(f"    {item.summary}")
                    p.runs[0].font.size = Pt(10)
            doc.add_paragraph()

        if minutes.key_discussions:
            section("💬  Key Discussions")
            for pt in minutes.key_discussions: bullet(pt)
            doc.add_paragraph()

        if minutes.decisions:
            section("✅  Decisions Made")
            for d in minutes.decisions:
                txt = d.decision + (f"  (by {d.made_by})" if d.made_by else "")
                bullet(txt)
                if d.rationale:
                    p = doc.add_paragraph(f"    Rationale: {d.rationale}")
                    p.runs[0].font.size = Pt(10)
            doc.add_paragraph()

        # ── Action items table ─────────────────────────────────────────────────
        if minutes.action_items:
            section("🎯  Action Items")
            headers = ["#", "Task", "Owner", "Deadline", "Priority"]
            widths_cm = [1.0, 7.5, 3.5, 3.0, 2.5]
            tbl = doc.add_table(rows=1, cols=5)
            tbl.style = "Table Grid"
            for i, (h, w) in enumerate(zip(headers, widths_cm)):
                c = tbl.rows[0].cells[i]; c.width = Cm(w)
                tc_pr = c._tc.get_or_add_tcPr()
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), _NAVY); tc_pr.append(shd)
                r = c.paragraphs[0].add_run(h)
                r.bold = True; r.font.size = Pt(10)
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            fill_map = {"high":"FEE2E2","medium":"FEF9C3","low":"F0FDF4"}
            for i, item in enumerate(minutes.action_items):
                row = tbl.add_row()
                fill = fill_map.get(item.priority.lower(), "FFFFFF")
                vals = [str(i+1), item.task, item.owner or "—",
                        item.deadline or "—", item.priority.capitalize()]
                for j, (val, w) in enumerate(zip(vals, widths_cm)):
                    c = row.cells[j]; c.width = Cm(w)
                    tc_pr = c._tc.get_or_add_tcPr()
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), fill if j > 0 else "F8FAFC")
                    tc_pr.append(shd)
                    r = c.paragraphs[0].add_run(val); r.font.size = Pt(10)
                    if j == 0: r.bold = True
            doc.add_paragraph()

        if minutes.next_meeting:
            section("📅  Next Meeting")
            p = doc.add_paragraph(minutes.next_meeting)
            p.runs[0].font.size = Pt(10)
            doc.add_paragraph()

        # Footer
        doc.add_paragraph()
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        r = p.add_run(f"Generated by Rafiq Meeting Agent · {ts}")
        r.font.size = Pt(8); r.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

        os.makedirs(EXPORT_DIR, exist_ok=True)
        path = os.path.join(EXPORT_DIR, _safe_filename(minutes.title, meeting_id, "docx"))
        doc.save(path)
        return path


class PdfExporter:
    """Generates a professional PDF meeting minutes document using reportlab."""

    def export(self, minutes: MeetingMinutes, meeting_id: str) -> str:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table,
            TableStyle, HRFlowable,
        )

        os.makedirs(EXPORT_DIR, exist_ok=True)
        path = os.path.join(EXPORT_DIR, _safe_filename(minutes.title, meeting_id, "pdf"))

        navy = colors.HexColor(f"#{_NAVY}")
        blue = colors.HexColor(f"#{_BLUE}")
        slate = colors.HexColor(f"#{_SLATE}")

        styles = getSampleStyleSheet()
        title_s   = ParagraphStyle("RTitle",  parent=styles["Title"],
                                   fontSize=20, textColor=navy, spaceAfter=6)
        heading_s = ParagraphStyle("RHead",   parent=styles["Heading2"],
                                   fontSize=13, textColor=navy,
                                   spaceBefore=14, spaceAfter=4)
        body_s    = ParagraphStyle("RBody",   parent=styles["Normal"],
                                   fontSize=10, textColor=slate,
                                   spaceAfter=4, leading=14)
        bullet_s  = ParagraphStyle("RBullet", parent=body_s,
                                   leftIndent=cm(0.8))
        summary_s = ParagraphStyle("RSummary", parent=body_s,
                                   backColor=colors.HexColor("#DBEAFE"),
                                   borderPadding=(6,8,6,8),
                                   borderColor=blue, borderWidth=1,
                                   fontSize=10.5,
                                   textColor=colors.HexColor("#1E40AF"))
        footer_s  = ParagraphStyle("RFoot", parent=body_s,
                                   fontSize=7.5, alignment=1,
                                   textColor=colors.HexColor("#94A3B8"))

        story = []
        story.append(Paragraph(minutes.title or "Meeting Minutes", title_s))
        if minutes.date:
            story.append(Paragraph(minutes.date, body_s))
        story.append(HRFlowable(width="100%", thickness=2, color=blue, spaceAfter=10))

        if minutes.summary:
            story.append(Paragraph(minutes.summary, summary_s))
            story.append(Spacer(1, 10))

        info_rows = [(k, v) for k, v in [
            ("Date", minutes.date), ("Time", minutes.time),
            ("Location", minutes.location),
            ("Duration", f"{minutes.duration_mins} min" if minutes.duration_mins else ""),
        ] if v]
        if info_rows:
            t = Table(
                [[Paragraph(f"<b>{k}</b>", body_s), Paragraph(v, body_s)]
                 for k, v in info_rows],
                colWidths=[3*cm, 12*cm],
            )
            t.setStyle(TableStyle([
                ("GRID",       (0,0),(-1,-1), 0.5, colors.HexColor("#E2E8F0")),
                ("BACKGROUND", (0,0),(0,-1),      colors.HexColor("#F8FAFC")),
                ("TOPPADDING", (0,0),(-1,-1), 5),
                ("BOTTOMPADDING", (0,0),(-1,-1), 5),
            ]))
            story.append(t); story.append(Spacer(1, 10))

        def add_section(title_text: str, items, fmt=None):
            if not items: return
            story.append(Paragraph(title_text, heading_s))
            story.append(HRFlowable(width="100%", thickness=0.5,
                                    color=colors.HexColor("#CBD5E1"), spaceAfter=4))
            for item in items:
                text = fmt(item) if fmt else str(item)
                story.append(Paragraph(f"• {text}", bullet_s))
            story.append(Spacer(1, 8))

        add_section("👥  Attendees",       minutes.attendees)
        if minutes.agenda_items:
            story.append(Paragraph("📋  Agenda", heading_s))
            story.append(HRFlowable(width="100%", thickness=0.5,
                                    color=colors.HexColor("#CBD5E1"), spaceAfter=4))
            for item in minutes.agenda_items:
                story.append(Paragraph(f"• <b>{item.title}</b>", bullet_s))
                if item.summary:
                    story.append(Paragraph(f"   {item.summary}", body_s))
            story.append(Spacer(1, 8))
        if minutes.key_discussions:
            add_section("💬  Key Discussions", minutes.key_discussions)
        if minutes.decisions:
            story.append(Paragraph("✅  Decisions Made", heading_s))
            story.append(HRFlowable(width="100%", thickness=0.5,
                                    color=colors.HexColor("#CBD5E1"), spaceAfter=4))
            for d in minutes.decisions:
                text = f"<b>{d.decision}</b>"
                if d.made_by: text += f" <i>(by {d.made_by})</i>"
                story.append(Paragraph(f"• {text}", bullet_s))
                if d.rationale:
                    story.append(Paragraph(f"   Rationale: {d.rationale}", body_s))
            story.append(Spacer(1, 8))

        if minutes.action_items:
            story.append(Paragraph("🎯  Action Items", heading_s))
            story.append(HRFlowable(width="100%", thickness=0.5,
                                    color=colors.HexColor("#CBD5E1"), spaceAfter=4))
            header_row = [Paragraph(f"<b>{h}</b>", body_s)
                          for h in ["#", "Task", "Owner", "Deadline", "Priority"]]
            data = [header_row]
            for i, item in enumerate(minutes.action_items):
                data.append([
                    Paragraph(str(i+1), body_s),
                    Paragraph(item.task, body_s),
                    Paragraph(item.owner or "—", body_s),
                    Paragraph(item.deadline or "—", body_s),
                    Paragraph(item.priority.capitalize(), body_s),
                ])
            col_widths = [1*cm, 7.5*cm, 3.5*cm, 3*cm, 2.5*cm]
            t = Table(data, colWidths=col_widths, repeatRows=1)
            fill_map = {"high":"#FEE2E2","medium":"#FEF9C3","low":"#F0FDF4"}
            ts_cmds = [
                ("BACKGROUND", (0,0),(-1,0), navy),
                ("TEXTCOLOR",  (0,0),(-1,0), colors.white),
                ("GRID",       (0,0),(-1,-1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0,0),(-1,-1), 5),
                ("BOTTOMPADDING", (0,0),(-1,-1), 5),
            ]
            for i, item in enumerate(minutes.action_items, start=1):
                bg = fill_map.get(item.priority.lower(), "#FFFFFF")
                ts_cmds.append(("BACKGROUND", (1,i),(-1,i), colors.HexColor(bg)))
            t.setStyle(TableStyle(ts_cmds))
            story.append(t); story.append(Spacer(1, 8))

        if minutes.next_meeting:
            story.append(Paragraph("📅  Next Meeting", heading_s))
            story.append(Paragraph(minutes.next_meeting, body_s))

        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        story.append(HRFlowable(width="100%", thickness=0.5,
                                color=colors.HexColor("#E2E8F0"), spaceAfter=6))
        story.append(Paragraph(f"Generated by Rafiq Meeting Agent · {ts}", footer_s))

        doc_pdf = SimpleDocTemplate(path, pagesize=A4,
                                    rightMargin=2.5*cm, leftMargin=2.5*cm,
                                    topMargin=2*cm, bottomMargin=2*cm)
        doc_pdf.build(story)
        return path


# ══════════════════════════════════════════════════════════════════════════════
#  ⑨  MEMORY CLIENT  (ChromaDB — summaries, actions, decisions)
# ══════════════════════════════════════════════════════════════════════════════

_T_SUMMARY  = "meeting_summary"
_T_ACTION   = "meeting_action_item"
_T_DECISION = "meeting_decision"


class MemoryClient:
    """
    ChromaDB + sentence-transformers memory.
    Shared collection with other Rafiq agents — records are type-tagged.
    """

    _MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

    def __init__(self) -> None:
        self._col = None
        self._embedder: Optional[SentenceTransformer] = None

    def _get_col(self):
        if self._col is None:
            from utils.chromadb_singleton import get_chroma_client
            client = get_chroma_client(CHROMA_PATH)
            self._col = client.get_or_create_collection(
                name=CHROMA_COL,
                metadata={"hnsw:space": "cosine"},
            )
        return self._col

    def _embed(self, text: str) -> list[float]:
        if self._embedder is None:
            from utils.helpers import get_sentence_transformer
            self._embedder = get_sentence_transformer()
        return self._embedder.encode(text, normalize_embeddings=True).tolist()

    def store_summary(self, meeting_id: str, minutes: MeetingMinutes) -> None:
        data = {
            "meeting_id": meeting_id, "title": minutes.title,
            "date": minutes.date, "attendees": minutes.attendees,
            "summary": minutes.summary,
            "decision_count": len(minutes.decisions),
            "action_count": len(minutes.action_items),
            "stored_at": _now(),
        }
        decisions_text = "; ".join(d.decision for d in minutes.decisions[:5])
        embed_text = (
            f"Meeting: {minutes.title} on {minutes.date}. "
            f"Attendees: {', '.join(minutes.attendees[:8])}. "
            f"Summary: {minutes.summary}. Decisions: {decisions_text}"
        )
        self._get_col().upsert(
            ids=[f"meeting:{meeting_id}"],
            documents=[embed_text],
            embeddings=[self._embed(embed_text)],
            metadatas=[{"type": _T_SUMMARY, "meeting_id": meeting_id,
                        "title": minutes.title, "date": minutes.date,
                        "data": json.dumps(data)}],
        )

    def store_action_items(
        self, meeting_id: str, items: list[ActionItem],
        meeting_title: str = "", meeting_date: str = "",
    ) -> None:
        for item in items:
            iid = str(uuid.uuid4())
            data = {
                "meeting_id": meeting_id, "meeting_title": meeting_title,
                "meeting_date": meeting_date, "task": item.task,
                "owner": item.owner, "deadline": item.deadline,
                "priority": item.priority, "stored_at": _now(),
            }
            embed_text = (
                f"Action item from {meeting_title} ({meeting_date}): "
                f"{item.task}. Owner: {item.owner}. Deadline: {item.deadline}."
            )
            self._get_col().upsert(
                ids=[f"action:{iid}"],
                documents=[embed_text],
                embeddings=[self._embed(embed_text)],
                metadatas=[{"type": _T_ACTION, "meeting_id": meeting_id,
                            "owner": item.owner.lower() if item.owner else "",
                            "data": json.dumps(data)}],
            )

    def store_decisions(self, meeting_id: str, minutes: MeetingMinutes) -> None:
        for d in minutes.decisions:
            did = str(uuid.uuid4())
            data = {
                "meeting_id": meeting_id, "meeting_title": minutes.title,
                "meeting_date": minutes.date, "decision": d.decision,
                "made_by": d.made_by, "rationale": d.rationale, "stored_at": _now(),
            }
            embed_text = (
                f"Decision from {minutes.title} ({minutes.date}): "
                f"{d.decision}. Made by: {d.made_by}. Rationale: {d.rationale}"
            )
            self._get_col().upsert(
                ids=[f"decision:{did}"],
                documents=[embed_text],
                embeddings=[self._embed(embed_text)],
                metadatas=[{"type": _T_DECISION, "meeting_id": meeting_id,
                            "data": json.dumps(data)}],
            )

    def search(self, query: str, record_type: Optional[str] = None, limit: int = 8) -> list[dict]:
        try:
            col = self._get_col()
            n = min(limit, col.count())
            if n == 0: return []
            where = {"type": {"$eq": record_type}} if record_type else None
            kwargs = dict(
                query_embeddings=[self._embed(query)], n_results=n,
                include=["documents","metadatas","distances"],
            )
            if where: kwargs["where"] = where
            r = col.query(**kwargs)
            return [
                {"document": r["documents"][0][i],
                 "distance": round(r["distances"][0][i], 3),
                 "type": r["metadatas"][0][i].get("type"),
                 "data": json.loads(r["metadatas"][0][i].get("data", "{}"))}
                for i in range(len(r["ids"][0]))
            ]
        except Exception:
            return []


# ══════════════════════════════════════════════════════════════════════════════
#  ⑩  MEETING AGENT  (Orchestrator)
# ══════════════════════════════════════════════════════════════════════════════

class MeetingAgent:
    """
    Coordinates the full pipeline:
    audio → preprocess → transcribe → diarize → extract → export → persist

    Also handles transcript-paste (no audio) via process_transcript().
    """

    def __init__(self) -> None:
        db_init()
        self.transcriber = get_transcriber()
        self.diarizer    = Diarizer()
        self.extractor   = MeetingExtractor()
        self.docx_exp    = DocxExporter()
        self.pdf_exp     = PdfExporter()
        self.memory      = MemoryClient()

    def process_audio_bytes(
        self,
        audio_bytes: bytes,
        file_extension: str = ".wav",
        title: str = "",
        speaker_names: Optional[dict[str, str]] = None,
        export_formats: Optional[list[str]] = None,
    ) -> MeetingResult:
        """Process audio from bytes (Streamlit file uploader)."""
        fmts   = export_formats or ["docx","pdf"]
        mid    = db_create_meeting(title or "Untitled", "audio", f"upload{file_extension}")
        proc   = AudioProcessor()
        tmp    = None
        try:
            # Write to temp file so pyannote can access a path
            with tempfile.NamedTemporaryFile(suffix=file_extension, delete=False) as fh:
                fh.write(audio_bytes); tmp = fh.name

            db_update_meeting(mid, status="preprocessing")
            chunks = proc.prepare_from_bytes(audio_bytes, suffix=file_extension)

            db_update_meeting(mid, status="transcribing")
            transcript = self.transcriber.transcribe(chunks)

            # Save transcript file
            os.makedirs(EXPORT_DIR, exist_ok=True)
            t_path = os.path.join(EXPORT_DIR, f"transcript_{mid[:8]}.txt")
            with open(t_path, "w", encoding="utf-8") as fh:
                fh.write(transcript.timestamped_text)
            db_update_meeting(mid, transcript_path=t_path)

            # Diarization
            diarized = None
            did_diarize = False
            if self.diarizer.is_available():
                db_update_meeting(mid, status="diarizing")
                diarized = self.diarizer.diarize(transcript, tmp, speaker_names or {})
                did_diarize = True

            # Extraction
            db_update_meeting(mid, status="extracting")
            transcript_text = (
                "\n".join(s.formatted_line for s in diarized)
                if diarized else transcript.timestamped_text
            )
            minutes = self.extractor.extract(transcript_text)
            if title and minutes.title in ("Meeting Minutes", ""):
                minutes.title = title

            # Export
            db_update_meeting(mid, status="exporting")
            export = self._export(minutes, mid, fmts)

            # Persist
            self._persist(mid, minutes, transcript_text, export)

            return MeetingResult(
                meeting_id=mid, title=minutes.title,
                minutes=minutes, export=export,
                transcript_text=transcript_text,
                diarized=did_diarize,
                low_confidence_segments=transcript.low_confidence_count,
            )
        except Exception as e:
            db_update_meeting(mid, status="failed")
            # error is shown in the chat reply, so it stays a plain sentence;
            # the provider's own text goes to the log as the exception class.
            logger.error("Meeting audio processing failed (%s)", type(e).__name__)
            return MeetingResult(
                meeting_id=mid, title=title or "Failed",
                minutes=MeetingMinutes(), export=ExportResult(meeting_id=mid),
                error="could not process the recording",
            )
        finally:
            proc.cleanup()
            if tmp and os.path.exists(tmp):
                try: os.unlink(tmp)
                except Exception: pass

    def process_transcript(
        self,
        text: str,
        title: str = "Meeting",
        export_formats: Optional[list[str]] = None,
    ) -> MeetingResult:
        """Process plain-text transcript (no audio)."""
        fmts = export_formats or ["docx","pdf"]
        mid  = db_create_meeting(title, "transcript")
        try:
            db_update_meeting(mid, status="extracting")
            minutes = self.extractor.extract(text)
            if title and minutes.title in ("Meeting Minutes", ""):
                minutes.title = title

            db_update_meeting(mid, status="exporting")
            export = self._export(minutes, mid, fmts)
            self._persist(mid, minutes, text, export)

            return MeetingResult(
                meeting_id=mid, title=minutes.title,
                minutes=minutes, export=export, transcript_text=text,
            )
        except Exception as e:
            db_update_meeting(mid, status="failed")
            logger.error(
                "Meeting transcript processing failed (%s)", type(e).__name__
            )
            return MeetingResult(
                meeting_id=mid, title=title, minutes=MeetingMinutes(),
                export=ExportResult(meeting_id=mid),
                error="could not process the transcript",
            )

    def _export(
        self, minutes: MeetingMinutes, mid: str, fmts: list[str]
    ) -> ExportResult:
        result = ExportResult(meeting_id=mid)
        if "docx" in fmts:
            try: result.docx_path = self.docx_exp.export(minutes, mid)
            except Exception as e:
                logger.warning("DOCX export failed (%s)", type(e).__name__)
        if "pdf" in fmts:
            try: result.pdf_path = self.pdf_exp.export(minutes, mid)
            except Exception as e:
                logger.warning("PDF export failed (%s)", type(e).__name__)
        return result

    def _persist(
        self, mid: str, minutes: MeetingMinutes,
        transcript_text: str, export: ExportResult,
    ) -> None:
        try:
            db_update_meeting(mid, title=minutes.title, date=minutes.date,
                              status="complete",
                              minutes_docx=export.docx_path,
                              minutes_pdf=export.pdf_path)
        except Exception: pass
        try:
            if minutes.action_items:
                db_save_action_items(mid, [a.model_dump() for a in minutes.action_items])
        except Exception: pass
        try:
            self.memory.store_summary(mid, minutes)
            if minutes.action_items:
                self.memory.store_action_items(
                    mid, minutes.action_items,
                    meeting_title=minutes.title, meeting_date=minutes.date,
                )
            if minutes.decisions:
                self.memory.store_decisions(mid, minutes)
        except Exception: pass
