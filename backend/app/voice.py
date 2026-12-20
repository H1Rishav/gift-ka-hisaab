"""Voice: Amazon Transcribe (speech to text) and Amazon Polly (text to speech).

The browser records a short clip, converts it to 16 kHz mono WAV and uploads
it to S3. We then:
  1. stream the audio to Amazon Transcribe streaming (fast: text in ~2-4 s),
  2. if streaming fails for any reason, fall back to a Transcribe batch job
     that also auto-detects Hindi vs Indian English (slower: ~10-20 s).
Polly's Kajal voice (neural) reads replies aloud; Aditi is the fallback.
"""
import asyncio
import base64
import json
import logging
import re
import struct
import time
import unicodedata
import uuid

from . import config
from .blobs import get_blobs

log = logging.getLogger(__name__)

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
MEDIA_FORMATS = {"wav": "wav", "webm": "webm", "m4a": "mp4", "mp3": "mp3", "ogg": "ogg"}
LANGS = {"hi-IN", "en-IN"}


class VoiceError(Exception):
    pass


# ------------------------------------------------------------------ WAV

def wav_to_pcm(data):
    """Return (pcm_bytes, sample_rate) from a 16-bit PCM WAV file."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise VoiceError("Recording is not a WAV file")
    pos, rate, pcm = 12, 16000, None
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            rate = struct.unpack("<I", body[4:8])[0]
        elif cid == b"data":
            pcm = body
            break
        pos += 8 + size + (size & 1)
    if not pcm:
        raise VoiceError("Recording is empty")
    return pcm, rate


def seconds_of_audio(pcm, rate):
    return len(pcm) / 2 / max(1, rate)


# ------------------------------------------------------------------ streaming

async def _stream(pcm, rate, lang, region):
    from amazon_transcribe.client import TranscribeStreamingClient
    from amazon_transcribe.handlers import TranscriptResultStreamHandler

    class Collect(TranscriptResultStreamHandler):
        def __init__(self, stream):
            super().__init__(stream)
            self.parts = []

        async def handle_transcript_event(self, event):
            for result in event.transcript.results:
                if not result.is_partial and result.alternatives:
                    self.parts.append(result.alternatives[0].transcript)

    client = TranscribeStreamingClient(region=region)
    stream = await client.start_stream_transcription(language_code=lang, media_sample_rate_hz=rate, media_encoding="pcm")
    handler = Collect(stream.output_stream)
    chunk = int(rate * 2 * 0.1)  # 100 ms of 16-bit mono audio

    async def send():
        for i in range(0, len(pcm), chunk):
            await stream.input_stream.send_audio_event(audio_chunk=pcm[i:i + chunk])
            await asyncio.sleep(0.04)  # a little faster than real time
        await stream.input_stream.end_stream()

    await asyncio.gather(send(), handler.handle_events())
    return " ".join(p.strip() for p in handler.parts if p.strip())


def transcribe_streaming(pcm, rate, lang):
    seconds = seconds_of_audio(pcm, rate)
    return asyncio.run(asyncio.wait_for(_stream(pcm, rate, lang, config.settings.region), timeout=seconds * 0.6 + 15))


# ------------------------------------------------------------------ batch

def transcribe_batch(key, lang=None):
    import boto3

    s = config.settings
    fmt = MEDIA_FORMATS.get(key.rsplit(".", 1)[-1].lower())
    if not fmt:
        raise VoiceError("Unsupported audio format")
    client = boto3.client("transcribe", region_name=s.region)
    job = f"hisaab-{uuid.uuid4().hex[:20]}"
    out_key = f"transcripts/{job}.json"
    args = dict(TranscriptionJobName=job, Media={"MediaFileUri": f"s3://{s.bucket}/{key}"}, MediaFormat=fmt,
                OutputBucketName=s.bucket, OutputKey=out_key)
    if lang in LANGS:
        args["LanguageCode"] = lang
    else:
        args.update(IdentifyLanguage=True, LanguageOptions=["hi-IN", "en-IN"])
    client.start_transcription_job(**args)
    deadline, delay = time.monotonic() + 80, 0.5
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
            return text, res.get("LanguageCode") or lang or "hi-IN"
        if status == "FAILED":
            raise VoiceError(res.get("FailureReason") or "Could not understand the audio")
        time.sleep(delay)
        delay = min(1.5, delay + 0.25)
    raise VoiceError("Transcribe took too long. Try a shorter clip.")


# ------------------------------------------------------------------ public

def transcribe(key, lang="hi-IN"):
    lang = lang if lang in LANGS else "hi-IN"
    if not config.settings.is_aws_ai:
        demo = {"hi-IN": "Yeh mixer grinder Bua ji ne diya", "en-IN": "This mixer grinder is from Bua ji"}[lang]
        return {"text": demo, "language": lang, "engine": "mock", "mock": True}
    data = get_blobs().read(key)
    started = time.monotonic()
    if key.endswith(".wav"):
        pcm, rate = wav_to_pcm(data)
        if seconds_of_audio(pcm, rate) < 0.4:
            raise VoiceError("Recording bahut chhoti thi. Thoda lamba bolo.")
        try:
            text = transcribe_streaming(pcm, rate, lang)
            log.info("transcribe streaming ok in %.1fs (%s): %r", time.monotonic() - started, lang, text[:80])
            if text:
                return {"text": text, "language": lang, "engine": "streaming"}
        except Exception as exc:  # missing SDK, network, limits: use batch instead
            log.warning("streaming transcribe failed, using batch: %s: %s", type(exc).__name__, exc)
    text, detected = transcribe_batch(key, None)
    log.info("transcribe batch ok in %.1fs (%s): %r", time.monotonic() - started, detected, text[:80])
    return {"text": text, "language": detected, "engine": "batch"}


def speak(text):
    """Return MP3 audio for the text, or None in mock mode."""
    clean = re.sub(r"\*\*", "", text or "").strip()[:2500]
    if not clean or not config.settings.is_aws_ai:
        return None
    import boto3

    lang = "hi-IN" if DEVANAGARI.search(clean) else "en-IN"
    polly = boto3.client("polly", region_name=config.settings.region)
    for voice, engine in (("Kajal", "neural"), ("Aditi", "standard")):
        try:
            res = polly.synthesize_speech(Text=clean, OutputFormat="mp3", VoiceId=voice, Engine=engine, LanguageCode=lang)
            return {"contentType": "audio/mpeg", "audio": base64.b64encode(res["AudioStream"].read()).decode(), "voice": voice}
        except Exception as exc:
            log.warning("Polly %s/%s failed: %s", voice, engine, exc)
    return None


# ------------------------------------------------------------------ spoken answers

HINDI_NUMBERS = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "chheh": 6,
    "saat": 7, "sat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "bees": 20, "tees": 30, "pachas": 50,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twelve": 12, "twenty": 20, "thirty": 30, "fifty": 50,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "बारह": 12, "बीस": 20, "तीस": 30, "पचास": 50,
}
FRACTIONS = {"dedh": 1.5, "डेढ़": 1.5, "dhai": 2.5, "dhaai": 2.5, "ढाई": 2.5}
NUMERIC_FIELDS = {"capacityLitres", "pieces", "quantity", "priceMin", "priceMax"}


def _number(text):
    t = "".join(str(unicodedata.digit(c)) if unicodedata.category(c) == "Nd" else c for c in text.lower())
    t = t.replace(",", "")
    for word, value in FRACTIONS.items():
        if word in t:
            return value
    m = re.search(r"\d+(?:\.\d+)?", t)
    if m:
        value = float(m.group())
    else:
        value = None
        for word in re.findall(r"[\w\u0900-\u097F]+", t):
            if word in HINDI_NUMBERS:
                value = float(HINDI_NUMBERS[word])
                break
    if value is None:
        return None
    if re.search(r"saadhe|साढ़े", t):
        value += 0.5
    if re.search(r"hazaar|hazar|thousand|हज़ार|हजार|\bk\b", t) and value < 1000:
        value *= 1000
    return int(value) if value == int(value) else value


def extract_answer(field, text):
    """Turn a spoken answer into a value for the gift field (rules, no AI)."""
    t = (text or "").strip()
    low = t.lower()
    if field in NUMERIC_FIELDS:
        return _number(t)
    if field == "condition":
        if re.search(r"seal|band|pack|सील|बंद|पैक", low):
            return "sealed"
        if re.search(r"use|purana|old|इस्तेमाल|पुराना", low):
            return "used"
        if re.search(r"khul|open|naya|new|खुल|नया", low):
            return "new"
        return None
    if field in ("giver", "giverName"):
        name = re.sub(r"\b(ne|diya|di|hai|tha|thi|gift|kiya|yeh|ye|from|by|gave|it|this|was)\b|ने|दिया|दी|है|था|यह", " ", t, flags=re.I)
        name = re.sub(r"\s+", " ", name).strip(" .,!?")
        return name[:60] or None
    return t[:120] or None
