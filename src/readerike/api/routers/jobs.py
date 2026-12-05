"""Jobs REST router."""

import asyncio
import contextlib
import logging
import shutil
import tempfile
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask

from readerike.adapters.ffmpeg_extractor import probe_audio_tracks, probe_subtitle_tracks
from readerike.adapters.ffmpeg_muxer import mux_subtitle
from readerike.adapters.ffmpeg_subtitle_extractor import TEXT_BASED_SUBTITLE_CODECS
from readerike.adapters.sqlite_job_repository import SQLiteJobRepository
from readerike.adapters.whisper_transcriber import WHISPER_MODELS
from readerike.api.dependencies import (
    get_job_repository,
    get_settings,
    get_subtitle_use_case,
    get_translate_use_case,
    get_use_case_factory,
)
from readerike.api.routers.ws import broadcast
from readerike.api.schemas.job import (
    AudioTrackResponse,
    JobCreateResponse,
    JobListItem,
    JobResponse,
    MuxSubtitleRequest,
    ProbeAudioResponse,
    SegmentResponse,
    SubtitleTrackResponse,
    TranscriptionResponse,
)
from readerike.core.entities.job import Job, JobStatus
from readerike.core.entities.transcription import TranscriptionSegment
from readerike.core.exceptions import AudioExtractionError, TranslationError
from readerike.core.use_cases.extract_subtitle import ExtractSubtitleUseCase
from readerike.core.use_cases.transcribe_video import TranscribeVideoUseCase
from readerike.core.use_cases.translate_transcription import TranslateTranscriptionUseCase
from readerike.infrastructure import system_stats
from readerike.infrastructure.config import Settings
from readerike.infrastructure.srt_format import segments_to_srt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
_UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MB


def _job_to_response(job: Job) -> JobResponse:
    transcription_resp = None
    if job.transcription:
        transcription_resp = TranscriptionResponse(
            text=job.transcription.text,
            language=job.transcription.language,
            model_name=job.transcription.model_name,
            segments=[
                SegmentResponse(start=s.start, end=s.end, text=s.text)
                for s in job.transcription.segments
            ],
        )
    return JobResponse(
        id=job.id,
        video_filename=job.video_filename,
        language=job.language,
        model_name=job.model_name,
        audio_track=job.audio_track,
        source=job.source,
        subtitle_track=job.subtitle_track,
        status=job.status,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error=job.error,
        transcription=transcription_resp,
    )


_STATS_INTERVAL_SECONDS = 1.5


async def _stream_stats(job_id: str, interval: float = _STATS_INTERVAL_SECONDS) -> None:
    """Broadcast CPU/RAM usage snapshots for *job_id* until cancelled."""
    while True:
        await broadcast(job_id, {"event": "stats", **system_stats.sample()})
        await asyncio.sleep(interval)


async def _run_transcription(
    job: Job,
    repo: SQLiteJobRepository,
    use_case_factory: Callable[[str], TranscribeVideoUseCase],
    subtitle_use_case: ExtractSubtitleUseCase,
    output_dir: Path,
) -> None:
    """Background task: run the transcription (or subtitle extraction) pipeline."""
    stats_task = asyncio.create_task(_stream_stats(job.id))
    try:
        processing_job = Job(
            id=job.id,
            video_filename=job.video_filename,
            video_path=job.video_path,
            language=job.language,
            model_name=job.model_name,
            audio_track=job.audio_track,
            source=job.source,
            subtitle_track=job.subtitle_track,
            status=JobStatus.PROCESSING,
            created_at=job.created_at,
        )
        await repo.save(processing_job)

        if job.source == "subtitle":
            if job.subtitle_track is None:
                raise ValueError("subtitle job without subtitle_track")
            await broadcast(job.id, {"event": "progress", "step": "extracting_subtitle", "pct": 30})
            transcription = await asyncio.to_thread(
                subtitle_use_case.execute,
                video_path=job.video_path,
                subtitle_track=job.subtitle_track,
                output_dir=output_dir,
                language=job.language,
            )
            await broadcast(job.id, {"event": "progress", "step": "extracting_subtitle", "pct": 90})
        else:
            await broadcast(job.id, {"event": "progress", "step": "loading_model", "pct": 5})

            # Resolves (and, on first use of this model size, loads/downloads)
            # the Whisper model actually requested for this job — run off the
            # event loop since loading model weights is blocking.
            use_case = await asyncio.to_thread(use_case_factory, job.model_name)

            await broadcast(job.id, {"event": "progress", "step": "extracting_audio", "pct": 10})
            await broadcast(job.id, {"event": "progress", "step": "extracting_audio", "pct": 30})

            transcription = await asyncio.to_thread(
                use_case.execute,
                video_path=job.video_path,
                output_dir=output_dir,
                language=job.language,
                audio_track=job.audio_track,
            )

            await broadcast(job.id, {"event": "progress", "step": "transcribing", "pct": 90})

        completed_job = Job(
            id=job.id,
            video_filename=job.video_filename,
            video_path=job.video_path,
            language=job.language,
            model_name=job.model_name,
            audio_track=job.audio_track,
            source=job.source,
            subtitle_track=job.subtitle_track,
            status=JobStatus.COMPLETED,
            created_at=job.created_at,
            completed_at=datetime.now(timezone.utc),
            transcription=transcription,
        )
        await repo.save(completed_job)
        await broadcast(
            job.id,
            {"event": "completed", "job": _job_to_response(completed_job).model_dump(mode="json")},
        )
        logger.info("Job %s completed successfully", job.id)

    except Exception as exc:  # noqa: BLE001
        logger.exception("Job %s failed: %s", job.id, exc)
        failed_job = Job(
            id=job.id,
            video_filename=job.video_filename,
            video_path=job.video_path,
            language=job.language,
            model_name=job.model_name,
            audio_track=job.audio_track,
            source=job.source,
            subtitle_track=job.subtitle_track,
            status=JobStatus.FAILED,
            created_at=job.created_at,
            completed_at=datetime.now(timezone.utc),
            error=str(exc),
        )
        await repo.save(failed_job)
        await broadcast(job.id, {"event": "error", "message": str(exc)})

    finally:
        stats_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await stats_task


@router.post("/probe-audio", response_model=ProbeAudioResponse)
async def probe_audio(
    file: UploadFile,
    settings: Settings = Depends(get_settings),
) -> ProbeAudioResponse:
    """Upload a video and list its audio and subtitle streams, without starting a job.

    The file is saved under an `upload_id` that can be passed straight to
    `POST /jobs` afterwards (via the `upload_id` param) so it doesn't need
    to be uploaded twice. Useful for videos with multiple audio tracks
    (e.g. original + dub), or an embedded subtitle track that can be
    extracted directly instead of running Whisper.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {allowed}",
        )

    upload_id = str(uuid.uuid4())
    upload_path = settings.upload_dir / f"{upload_id}{suffix}"
    upload_path.parent.mkdir(parents=True, exist_ok=True)

    with upload_path.open("wb") as f:
        while chunk := await file.read(_UPLOAD_CHUNK_SIZE):
            f.write(chunk)

    try:
        audio_tracks = await asyncio.to_thread(probe_audio_tracks, upload_path)
        subtitle_tracks = await asyncio.to_thread(probe_subtitle_tracks, upload_path)
    except AudioExtractionError as exc:
        upload_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return ProbeAudioResponse(
        upload_id=upload_id,
        filename=file.filename,
        audio_tracks=[
            AudioTrackResponse(
                index=t.index,
                codec_name=t.codec_name,
                language=t.language,
                title=t.title,
                channels=t.channels,
            )
            for t in audio_tracks
        ],
        subtitle_tracks=[
            SubtitleTrackResponse(
                index=t.index,
                codec_name=t.codec_name,
                language=t.language,
                title=t.title,
                extractable=t.codec_name in TEXT_BASED_SUBTITLE_CODECS,
            )
            for t in subtitle_tracks
        ],
    )


@router.post("", response_model=JobCreateResponse, status_code=201)
async def create_job(
    background_tasks: BackgroundTasks,
    file: UploadFile | None = None,
    upload_id: str | None = Query(default=None, pattern=r"^[0-9a-fA-F-]{36}$"),
    filename: str | None = Query(default=None),
    language: str | None = Query(default=None),
    model: str = Query(default="base"),
    audio_track: int | None = Query(default=None, ge=0),
    source: str = Query(default="whisper", pattern="^(whisper|subtitle)$"),
    subtitle_track: int | None = Query(default=None, ge=0),
    repo: SQLiteJobRepository = Depends(get_job_repository),
    use_case_factory: Callable[[str], TranscribeVideoUseCase] = Depends(get_use_case_factory),
    subtitle_use_case: ExtractSubtitleUseCase = Depends(get_subtitle_use_case),
    settings: Settings = Depends(get_settings),
) -> JobCreateResponse:
    """Enqueue a transcription job, either from a direct upload or a
    previously-probed `upload_id` (see `POST /jobs/probe-audio`).

    `source="whisper"` (default) runs speech recognition on the audio.
    `source="subtitle"` extracts an embedded subtitle track instead
    (requires `subtitle_track`) — faster and more accurate when available.
    """
    if source == "whisper" and model not in WHISPER_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid model '{model}'. Choose from: {', '.join(WHISPER_MODELS)}",
        )
    if source == "subtitle":
        if subtitle_track is None:
            raise HTTPException(
                status_code=400, detail="'subtitle_track' is required when source='subtitle'"
            )
        # Whisper is never invoked for this job — don't let a stale/unrelated
        # "model" query param (e.g. left over from the form's Whisper picker)
        # show up as if it were used.
        model = "embedded-subtitle"

    if upload_id:
        matches = sorted(settings.upload_dir.glob(f"{upload_id}.*"))
        if not matches:
            raise HTTPException(status_code=404, detail="Upload not found or expired")
        if not filename:
            raise HTTPException(
                status_code=400, detail="'filename' is required when using 'upload_id'"
            )
        job_id = upload_id
        upload_path = matches[0]
        video_filename = filename
    else:
        if file is None or not file.filename:
            raise HTTPException(status_code=400, detail="Filename is required")

        suffix = Path(file.filename).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{suffix}'. Allowed: {allowed}",
            )

        job_id = str(uuid.uuid4())
        upload_path = settings.upload_dir / f"{job_id}{suffix}"
        upload_path.parent.mkdir(parents=True, exist_ok=True)

        with upload_path.open("wb") as f:
            while chunk := await file.read(_UPLOAD_CHUNK_SIZE):
                f.write(chunk)
        video_filename = file.filename

    job = Job(
        id=job_id,
        video_filename=video_filename,
        video_path=upload_path,
        language=language,
        model_name=model,
        audio_track=audio_track,
        source=source,
        subtitle_track=subtitle_track,
        status=JobStatus.PENDING,
    )
    await repo.save(job)

    background_tasks.add_task(
        _run_transcription,
        job=job,
        repo=repo,
        use_case_factory=use_case_factory,
        subtitle_use_case=subtitle_use_case,
        output_dir=settings.output_dir,
    )

    return JobCreateResponse(
        id=job_id,
        status=JobStatus.PENDING,
        message="Job enqueued. Connect to the WebSocket for live updates.",
    )


@router.get("", response_model=list[JobListItem])
async def list_jobs(
    repo: SQLiteJobRepository = Depends(get_job_repository),
) -> list[JobListItem]:
    """Return all jobs (without transcription data)."""
    jobs = await repo.find_all()
    return [
        JobListItem(
            id=j.id,
            video_filename=j.video_filename,
            language=j.language,
            model_name=j.model_name,
            audio_track=j.audio_track,
            source=j.source,
            subtitle_track=j.subtitle_track,
            status=j.status,
            created_at=j.created_at,
            completed_at=j.completed_at,
            error=j.error,
        )
        for j in jobs
    ]


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    repo: SQLiteJobRepository = Depends(get_job_repository),
) -> JobResponse:
    """Return full job details including transcription."""
    job = await repo.find_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_to_response(job)


@router.delete("/{job_id}", status_code=204)
async def delete_job(
    job_id: str,
    repo: SQLiteJobRepository = Depends(get_job_repository),
) -> None:
    """Remove a job and its uploaded video file."""
    job = await repo.find_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.video_path.exists():
        job.video_path.unlink()
    await repo.delete(job_id)


@router.get("/{job_id}/translate", response_model=TranscriptionResponse)
async def translate_job(
    job_id: str,
    target_lang: str = Query(..., pattern="^[a-z]{2}$", description="BCP-47 code, e.g. 'pt', 'en'"),
    repo: SQLiteJobRepository = Depends(get_job_repository),
    use_case: TranslateTranscriptionUseCase = Depends(get_translate_use_case),
) -> TranscriptionResponse:
    """Translate a completed job's transcription into *target_lang*.

    Runs a local, offline translation model (Argos Translate) — the
    language package is downloaded once and cached, translation itself
    never leaves the machine. The result is computed on demand and not
    persisted; call again to re-translate.
    """
    job = await repo.find_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.COMPLETED or job.transcription is None:
        raise HTTPException(status_code=409, detail="Transcription not yet available")

    loop = asyncio.get_running_loop()

    def on_progress(done: int, total: int) -> None:
        # Runs in the worker thread (see asyncio.to_thread below) — hop
        # back onto the event loop to broadcast over the job's WebSocket.
        pct = round(done / total * 100) if total else 100
        asyncio.run_coroutine_threadsafe(
            broadcast(
                job_id,
                {"event": "translate_progress", "done": done, "total": total, "pct": pct},
            ),
            loop,
        )

    try:
        translated = await asyncio.to_thread(
            use_case.execute, job.transcription, target_lang, on_progress
        )
    except TranslationError as exc:
        await broadcast(job_id, {"event": "translate_error", "message": str(exc)})
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    await broadcast(job_id, {"event": "translate_completed", "target_lang": target_lang})

    return TranscriptionResponse(
        text=translated.text,
        language=translated.language,
        model_name=translated.model_name,
        segments=[
            SegmentResponse(start=s.start, end=s.end, text=s.text) for s in translated.segments
        ],
    )


@router.get("/{job_id}/download")
async def download_transcription(
    job_id: str,
    format: str = Query(default="json", pattern="^(json|txt|srt)$"),
    repo: SQLiteJobRepository = Depends(get_job_repository),
) -> Response:
    """Download the transcription in the requested format."""
    job = await repo.find_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.COMPLETED or job.transcription is None:
        raise HTTPException(status_code=409, detail="Transcription not yet available")

    stem = Path(job.video_filename).stem

    if format == "json":
        import json as _json

        payload = {
            "id": job.id,
            "video_filename": job.video_filename,
            "language": job.transcription.language,
            "model_name": job.transcription.model_name,
            "text": job.transcription.text,
            "segments": [
                {"start": s.start, "end": s.end, "text": s.text} for s in job.transcription.segments
            ],
        }
        content = _json.dumps(payload, ensure_ascii=False, indent=2)
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{stem}.json"'},
        )

    if format == "txt":
        return Response(
            content=job.transcription.text,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{stem}.txt"'},
        )

    # SRT
    return Response(
        content=segments_to_srt(job.transcription.segments),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{stem}.srt"'},
    )


@router.post("/{job_id}/muxed-video")
async def create_muxed_video(
    job_id: str,
    body: MuxSubtitleRequest,
    repo: SQLiteJobRepository = Depends(get_job_repository),
) -> FileResponse:
    """Embed *body.segments* as a new subtitle track in the source video.

    Remuxes only — the original video/audio streams are stream-copied
    (no re-encoding), so this is fast even for large files. Send whatever
    segments the client currently has displayed (original transcription
    or an already-translated one) — nothing is re-translated here.
    Returns the muxed video as a file download; nothing is persisted
    server-side.
    """
    job = await repo.find_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not job.video_path.exists():
        raise HTTPException(status_code=404, detail="Source video file is no longer available")
    if not body.segments:
        raise HTTPException(status_code=400, detail="No segments to embed")

    tmp_dir = Path(tempfile.mkdtemp(prefix="readerike-mux-"))
    try:
        segments = [
            TranscriptionSegment(start=s.start, end=s.end, text=s.text) for s in body.segments
        ]
        output_path = await asyncio.to_thread(
            mux_subtitle, job.video_path, segments, body.language, tmp_dir
        )
    except AudioExtractionError as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    stem = Path(job.video_filename).stem
    ext = output_path.suffix
    download_name = f"{stem}.{body.language}{ext}"

    return FileResponse(
        path=output_path,
        filename=download_name,
        media_type="application/octet-stream",
        background=BackgroundTask(shutil.rmtree, tmp_dir, ignore_errors=True),
    )
