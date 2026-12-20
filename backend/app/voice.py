"""Voice: speech to text on Amazon Bedrock (Voxtral), text to speech with Amazon Polly.

The browser records a short clip, converts it to 16 kHz mono WAV and sends it
to the API. Speech-to-text runs on Amazon Bedrock with Mistral's Voxtral model
(Hindi, Hinglish and Indian English). Amazon Transcribe is used only when
ALLOW_TRANSCRIBE=1, because AWS free-plan accounts block it with an
organization policy. Polly's Kajal voice (neural) reads replies aloud.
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


# ------------------------------------------------------------------ Voxtral on Bedrock

VOXTRAL_MODELS = ["mistral.voxtral-small-24b-2507", "mistral.voxtral-mini-3b-2507"]
_working = {}  # remembers which model + request format worked


def _prompt(lang):
    who = ("an Indian speaker talking in Hindi or Hinglish (Hindi mixed with English words)"
           if lang == "hi-IN" else "an Indian speaker talking in English (may mix a few Hindi words)")
    return (f"Transcribe this audio exactly as spoken. It is {who}, usually describing a wedding gift and who gave it. "
            "Write Hindi words in Devanagari and English words, brand names and numbers in English letters. "
            "Words you will often hear: बुआ जी, मौसी, मामी, चाची, ताऊजी, नानी, दादी, जीजू, भैया, uncle, aunty, sealed, pack, "
            "pressure cooker, mixer grinder, dinner set, casserole, kaju katli, saree, kurti, bedsheet, microwave, kettle, iron, "
            "Prestige, Hawkins, Pigeon, Bajaj, Philips, La Opala, Cello, Milton, Borosil, Ajanta, Bombay Dyeing, LG, Samsung, JBL, Dyson. "
            "Output ONLY the transcription text: no quotes, no translation, no comments. "
            "If there is no clear speech, output nothing.")


def _clean(text):
    t = (text or "").strip().strip('"').strip("“”").strip()
    t = re.sub(r"^(transcription|transcript)\s*[:\-]\s*", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def _invoke_text(raw):
    """Pull the text out of an InvokeModel reply, whatever shape it has."""
    if isinstance(raw, dict):
        for c in raw.get("choices") or []:
            msg = c.get("message") or {}
            content = msg.get("content")
            if isinstance(content, list):
                return "".join(p.get("text", "") for p in content if isinstance(p, dict))
            if content:
                return content
            if c.get("text"):
                return c["text"]
        for o in raw.get("outputs") or []:
            if o.get("text"):
                return o["text"]
        out = raw.get("output") or {}
        if isinstance(out, dict) and out.get("message"):
            return "".join(b.get("text", "") for b in out["message"].get("content", []))
    return ""


def _voxtral_call(client, model, method, audio, fmt, lang):
    import base64 as b64

    prompt = _prompt(lang)
    if method == "converse":
        res = client.converse(
            modelId=model,
            messages=[{"role": "user", "content": [{"audio": {"format": fmt, "source": {"bytes": audio}}}, {"text": prompt}]}],
            inferenceConfig={"maxTokens": 400, "temperature": 0},
        )
        return "".join(b.get("text", "") for b in res["output"]["message"]["content"])
    data = b64.b64encode(audio).decode()
    part = {"type": "input_audio", "input_audio": {"data": data, "format": fmt} if method == "invoke_obj" else data}
    body = {"messages": [{"role": "user", "content": [part, {"type": "text", "text": prompt}]}], "max_tokens": 400, "temperature": 0}
    res = client.invoke_model(modelId=model, body=json.dumps(body), contentType="application/json", accept="application/json")
    return _invoke_text(json.loads(res["body"].read()))


def transcribe_voxtral(audio, fmt, lang):
    import boto3
    from botocore.config import Config

    client = boto3.client("bedrock-runtime", region_name=config.settings.region,
                          config=Config(read_timeout=60, retries={"max_attempts": 1}))
    forced = config.settings.voice_model_id
    models = [forced] if forced else VOXTRAL_MODELS
    tries = []
    if _working:
        tries.append((_working["model"], _working["method"]))
    for m in models:
        for method in ("converse", "invoke_obj", "invoke_str"):
            if (m, method) not in tries:
                tries.append((m, method))
    errors = []
    for model, method in tries:
        try:
            text = _clean(_voxtral_call(client, model, method, audio, fmt, lang))
            _working.update(model=model, method=method)
            return text, model
        except Exception as exc:
            errors.append(f"{model.split('.')[-1]}/{method}: {type(exc).__name__}: {str(exc)[:160]}")
            log.warning("Voxtral attempt failed %s %s: %s", model, method, exc)
            if "AccessDenied" in str(exc) and "service control policy" in str(exc):
                break
    raise VoiceError("Voxtral speech-to-text failed. " + " | ".join(errors[:3]))


def _rms(pcm):
    if len(pcm) < 4:
        return 0.0
    count = len(pcm) // 2
    step = max(1, count // 4000)
    total, n = 0, 0
    samples = struct.unpack(f"<{count}h", pcm[: count * 2])[::step]
    for v in samples:
        total += v * v
        n += 1
    return (total / max(1, n)) ** 0.5 / 32768


# ------------------------------------------------------------------ public

def transcribe(key=None, lang="hi-IN", audio=None, fmt="wav"):
    """Speech to text. Pass an S3 key or the audio bytes directly."""
    lang = lang if lang in LANGS else "hi-IN"
    if not config.settings.is_aws_ai:
        demo = {"hi-IN": "Yeh mixer grinder Bua ji ne diya", "en-IN": "This mixer grinder is from Bua ji"}[lang]
        return {"text": demo, "language": lang, "engine": "mock", "mock": True}
    if audio is None:
        audio = get_blobs().read(key)
        fmt = key.rsplit(".", 1)[-1].lower()
    fmt = {"m4a": "mp4"}.get(fmt, fmt)
    started = time.monotonic()
    if fmt == "wav":
        pcm, rate = wav_to_pcm(audio)
        if seconds_of_audio(pcm, rate) < 0.4:
            raise VoiceError("Recording bahut chhoti thi. Thoda lamba bolo.")
        if _rms(pcm) < 0.004:
            raise VoiceError("Kuch sunai nahi diya. Mic ke paas bolo aur phir try karo.")
    try:
        text, model = transcribe_voxtral(audio, fmt, lang)
        log.info("voxtral ok in %.1fs (%s, %s): %r", time.monotonic() - started, model, lang, text[:80])
        return {"text": text, "language": lang, "engine": "voxtral", "model": model,
                "ms": int((time.monotonic() - started) * 1000)}
    except VoiceError:
        if not config.settings.allow_transcribe or not key:
            raise
    pcm, rate = wav_to_pcm(audio)
    try:
        text = transcribe_streaming(pcm, rate, lang)
        if text:
            return {"text": text, "language": lang, "engine": "transcribe-streaming"}
    except Exception as exc:
        log.warning("streaming transcribe failed: %s", exc)
    text, detected = transcribe_batch(key, None)
    return {"text": text, "language": detected, "engine": "transcribe-batch"}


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
    "atharah": 18, "athara": 18, "chaubees": 24, "battees": 32, "paintees": 35, "chhattees": 36, "chalees": 40, "chalis": 40,
    "eighteen": 18, "twentyfour": 24, "thirtytwo": 32, "forty": 40,
    "अठारह": 18, "चौबीस": 24, "बत्तीस": 32, "पैंतीस": 35, "छत्तीस": 36, "चालीस": 40, "अड़तालीस": 48,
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
        not_used = re.search(r"unused|not used|never used|use\s*(nahi|nahin|नहीं)|इस्तेमाल\s*नहीं", low)
        opened = re.search(r"khul|\bopen|unpack|खुल|seal\s*(toot|tut|khul|nahi|nahin|नहीं)|not sealed", low)
        if re.search(r"seal|band|pack|सील|बंद|पैक", low) and not opened:
            return "sealed"
        if not not_used and re.search(r"\bused\b|use ho|use kiya|istemaal|purana|purani|\bold\b|इस्तेमाल|पुराना|पुरानी", low):
            return "used"
        if opened or not_used or re.search(r"naya|nayi|\bnai\b|\bnew\b|नया|नई|नए|नयी", low):
            return "new"
        return None
    if field in ("giver", "giverName"):
        from .translit import roman

        name = re.sub(r"\b(ne|diya|di|dee|hai|tha|thi|gift|kiya|yeh|ye|from|by|gave|it|this|was|my|mere|meri|hamare)\b|ने|दिया|दी|है|था|यह",
                      " ", roman(t), flags=re.I)
        name = re.sub(r"\s+", " ", name).strip(" .,!?।")
        name = re.sub(r"^.*\b(ke|ki|ka|wale|wali|waale)\s+(?=\S)", "", name, flags=re.I)  # "Office ke Mehta ji" -> "Mehta ji"
        name = re.sub(r"^((office|best|close|school|college)\s+)?(friend|dost|colleague|padosi|neighbour|neighbor)\s+(?=\S)", "", name, flags=re.I)
        return name[:60] or None
    return t[:120] or None
