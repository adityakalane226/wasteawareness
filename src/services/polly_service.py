"""
Amazon Polly Voice Synthesis Service
------------------------------------
Converts report confirmations and status updates into natural spoken audio.
- Uses Amazon Polly (`synthesize_speech`) when AWS credentials / IAM Role are available.
- Uses Python's standard `wave` generator as a zero-dependency local fallback so
  dashboard audio previews and automated tests succeed offline without AWS costs.
"""

import io
import os
import wave
import logging
from pathlib import Path
from typing import Optional

from src.schemas import WasteReportResponse, VoiceSynthesisResponse
from src.services.aws_utils import (
    create_boto3_client,
    get_upload_dir,
    has_aws_credentials,
)

logger = logging.getLogger("waste_awareness_api.polly")


def build_report_speech_text(report: WasteReportResponse) -> str:
    """Creates a concise, citizen-friendly spoken summary for a waste report."""
    status_label = report.status.value.replace("_", " ")
    category_label = report.waste_category.value
    priority_label = report.priority.value

    message = (
        f"Hello. Your Waste to Awareness report {report.report_id} "
        f"for {category_label} waste at {report.location_name} "
        f"has been logged with {priority_label} priority. "
        f"The current status is {status_label}."
    )
    if report.resolution_notes:
        message += f" Maintenance note: {report.resolution_notes}."
    return message


def _generate_silent_wav_bytes(duration_seconds: float = 0.5, sample_rate: int = 8000) -> bytes:
    """Generates minimal valid PCM WAV bytes for offline local testing."""
    buf = io.BytesIO()
    num_frames = int(duration_seconds * sample_rate)
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * num_frames)
    return buf.getvalue()


class PollyVoiceService:
    def __init__(self):
        self.region = os.getenv("AWS_REGION", "us-east-1")
        self.voice_id = os.getenv("POLLY_VOICE_ID", "Joanna")
        self._client = None

    def get_client(self):
        if self._client is None and has_aws_credentials():
            self._client = create_boto3_client("polly", region=self.region)
        return self._client

    def synthesize_report_audio(self, report: WasteReportResponse) -> VoiceSynthesisResponse:
        """Synthesizes voice confirmation for a report and returns a playable URL."""
        spoken_text = build_report_speech_text(report)
        audio_bytes: Optional[bytes] = None
        file_ext = "wav"
        provider_used = "Offline Audio Fallback (Ready for Amazon Polly)"

        client = self.get_client()
        if client:
            try:
                response = client.synthesize_speech(
                    Text=spoken_text,
                    OutputFormat="mp3",
                    VoiceId=self.voice_id,
                    Engine="standard"
                )
                stream = response.get("AudioStream")
                if stream:
                    audio_bytes = stream.read()
                    file_ext = "mp3"
                    provider_used = f"Amazon Polly ({self.voice_id})"
            except Exception as exc:
                logger.warning(f"Amazon Polly synthesis failed: {str(exc)}. Using offline audio fallback.")

        if audio_bytes is None:
            audio_bytes = _generate_silent_wav_bytes()

        audio_dir = get_upload_dir() / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{report.report_id}.{file_ext}"
        file_path = audio_dir / filename

        with open(file_path, "wb") as f:
            f.write(audio_bytes)

        # If S3 is configured, also store in S3 and return pre-signed URL
        from src.services.s3_service import s3_service
        if s3_service.is_configured() and file_ext == "mp3":
            _, s3_url = s3_service.upload_image(
                file_bytes=audio_bytes,
                filename=filename,
                content_type="audio/mpeg"
            )
            audio_url = s3_url
        else:
            audio_url = f"/uploads/audio/{filename}"

        return VoiceSynthesisResponse(
            report_id=report.report_id,
            spoken_text=spoken_text,
            audio_url=audio_url,
            voice_id=self.voice_id,
            provider_used=provider_used
        )


polly_service = PollyVoiceService()
