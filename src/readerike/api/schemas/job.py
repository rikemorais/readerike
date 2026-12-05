"""API-layer Pydantic schemas — decoupled from domain entities."""

from datetime import datetime

from pydantic import BaseModel

from readerike.core.entities.job import JobStatus


class SegmentResponse(BaseModel):
    start: float
    end: float
    text: str


class TranscriptionResponse(BaseModel):
    text: str
    language: str
    model_name: str
    segments: list[SegmentResponse]


class JobResponse(BaseModel):
    """Full job response including optional transcription."""

    id: str
    video_filename: str
    language: str | None
    model_name: str
    audio_track: int | None = None
    source: str = "whisper"
    subtitle_track: int | None = None
    status: JobStatus
    created_at: datetime
    completed_at: datetime | None
    error: str | None
    transcription: TranscriptionResponse | None

    model_config = {"from_attributes": True}


class JobListItem(BaseModel):
    """Lightweight job response — omits transcription for list endpoints."""

    id: str
    video_filename: str
    language: str | None
    model_name: str
    audio_track: int | None = None
    source: str = "whisper"
    subtitle_track: int | None = None
    status: JobStatus
    created_at: datetime
    completed_at: datetime | None
    error: str | None

    model_config = {"from_attributes": True}


class JobCreateResponse(BaseModel):
    """Response immediately after creating a job."""

    id: str
    status: JobStatus
    message: str


class AudioTrackResponse(BaseModel):
    index: int
    codec_name: str
    language: str | None
    title: str | None
    channels: int | None


class SubtitleTrackResponse(BaseModel):
    index: int
    codec_name: str
    language: str | None
    title: str | None
    extractable: bool


class ProbeAudioResponse(BaseModel):
    """Response from probing an uploaded video's audio and subtitle streams."""

    upload_id: str
    filename: str
    audio_tracks: list[AudioTrackResponse]
    subtitle_tracks: list[SubtitleTrackResponse]


class MuxSubtitleRequest(BaseModel):
    """Request to embed a subtitle track into a copy of the source video.

    Segments are sent as-is by the caller (original transcription or an
    already-translated one) — nothing is re-translated server-side.
    """

    language: str
    segments: list[SegmentResponse]
