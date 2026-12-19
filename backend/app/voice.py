"""Voice: Amazon Transcribe (speech to text) and Amazon Polly (text to speech).

The browser records a short clip, converts it to 16 kHz WAV and uploads it to
S3. Transcribe works out whether it is Hindi or English and returns the text.
Polly's Kajal voice reads replies aloud in Hindi or Indian English.
"""
import base64
import json
import re
import time
import uuid

from . import config
from .blobs import get_blobs

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
MEDIA_FORMATS = {"wav": "wav", "webm": "webm", "m4a": "mp4", "mp3": "mp3", "ogg": "ogg"}


class VoiceError(Exception):
    pass


def transcribe(key):
    if not config.settings.is_aws_ai:
        return {"text": "Yeh mixer grinder Bua ji ne diya", "language": "hi-IN", "mock": True}
    import boto3

    s = config.settings
    ext = key.rsplit(".", 1)[-1].lower()
    fmt = MEDIA_FORMATS.get(ext)
    if not fmt:
        raise VoiceError("Unsupported audio format")
    client = boto3.client("transcribe", region_name=s.region)
    job = f"hisaab-{uuid.uuid4().hex[:20]}"
    out_key = f"transcripts/{job}.json"
    client.start_transcription_job(
        TranscriptionJobName=job,
        Media={"MediaFileUri": f"s3://{s.bucket}/{key}"},
        MediaFormat=fmt,
        IdentifyLanguage=True,
        LanguageOptions=["hi-IN", "en-IN"],
        OutputBucketName=s.bucket,
        OutputKey=out_key,
    )
    deadline = time.monotonic() + 75
    delay = 0.8
    while time.monotonic() < deadline:
        res = client.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]
        status = res["TranscriptionJobStatus"]
        if status == "COMPLETED":
            data = json.loads(get_blobs().read(out_key))
            text = " ".join(t.get("transcript", "") for t in data.get("results", {}).get("transcripts", [])).strip()
            try:
                client.delete_transcription_job(TranscriptionJobName=job)
            except Exception:
                pass
            return {"text": text, "language": res.get("LanguageCode") or "hi-IN"}
        if status == "FAILED":
            raise VoiceError(res.get("FailureReason") or "Could not understand the audio")
        time.sleep(delay)
        delay = min(2.0, delay + 0.4)
    raise VoiceError("Transcribe took too long. Try a shorter clip.")


def speak(text):
    """Return MP3 audio for the text, or None in mock mode."""
    clean = re.sub(r"\*\*", "", text or "").strip()[:2500]
    if not clean:
        return None
    if not config.settings.is_aws_ai:
        return None
    import boto3

    lang = "hi-IN" if DEVANAGARI.search(clean) else "en-IN"
    polly = boto3.client("polly", region_name=config.settings.region)
    res = polly.synthesize_speech(Text=clean, OutputFormat="mp3", VoiceId="Kajal", Engine="neural", LanguageCode=lang)
    audio = res["AudioStream"].read()
    return {"contentType": "audio/mpeg", "audio": base64.b64encode(audio).decode()}
