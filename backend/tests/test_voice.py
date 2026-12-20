import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import voice  # noqa: E402


def make_wav(seconds=1.0, rate=16000):
    pcm = b"\x00\x00" * int(seconds * rate)
    head = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVE"
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    return head + fmt + b"data" + struct.pack("<I", len(pcm)) + pcm


def test_wav_parse():
    pcm, rate = voice.wav_to_pcm(make_wav(1.5))
    assert rate == 16000 and abs(voice.seconds_of_audio(pcm, rate) - 1.5) < 0.01


def test_numbers_in_hindi_and_english():
    assert voice.extract_answer("capacityLitres", "paanch litre") == 5
    assert voice.extract_answer("capacityLitres", "पाँच लीटर का है") == 5
    assert voice.extract_answer("capacityLitres", "saadhe teen litre") == 3.5
    assert voice.extract_answer("capacityLitres", "dedh litre") == 1.5
    assert voice.extract_answer("priceMax", "do hazaar") == 2000
    assert voice.extract_answer("quantity", "3") == 3
    assert voice.extract_answer("pieces", "३२ pieces") == 32


def test_condition_and_giver():
    assert voice.extract_answer("condition", "dabba abhi band hai") == "sealed"
    assert voice.extract_answer("condition", "khula hua hai") == "new"
    assert voice.extract_answer("giver", "Mausi ji ne diya") == "Mausi ji"
    assert voice.extract_answer("giver", "मौसी जी ने दिया") == "Mausi ji"
    assert voice.extract_answer("giver", "Office के मेहता जी ने दिया।") == "Mehta ji"
    assert voice.extract_answer("giver", "My friend Kabir") == "Kabir"


class FakeBody:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


class FakeBedrock:
    """Converse rejects audio; InvokeModel with the object format works."""

    def __init__(self):
        self.calls = []

    def converse(self, **kw):
        self.calls.append("converse")
        raise RuntimeError("ValidationException: audio not supported")

    def invoke_model(self, modelId, body, **kw):
        import json as _json

        part = _json.loads(body)["messages"][0]["content"][0]["input_audio"]
        self.calls.append("invoke_obj" if isinstance(part, dict) else "invoke_str")
        if not isinstance(part, dict):
            raise RuntimeError("bad format")
        reply = {"choices": [{"message": {"content": '"यह प्रेस्टीज का 5 litre cooker है, बुआ जी ने दिया"'}}]}
        return {"body": FakeBody(_json.dumps(reply).encode())}


def test_voxtral_cascade_finds_working_format(monkeypatch):
    import types

    fake = FakeBedrock()
    boto3 = types.SimpleNamespace(client=lambda *a, **k: fake)
    botocore_config = types.SimpleNamespace(Config=lambda **k: None)
    monkeypatch.setitem(sys.modules, "boto3", boto3)
    monkeypatch.setitem(sys.modules, "botocore", types.SimpleNamespace(config=botocore_config))
    monkeypatch.setitem(sys.modules, "botocore.config", botocore_config)
    voice._working.clear()
    text, model = voice.transcribe_voxtral(make_wav(1.0), "wav", "hi-IN")
    assert text == "यह प्रेस्टीज का 5 litre cooker है, बुआ जी ने दिया"
    assert fake.calls == ["converse", "invoke_obj"]
    assert voice._working["method"] == "invoke_obj"
    fake.calls.clear()
    voice.transcribe_voxtral(make_wav(1.0), "wav", "hi-IN")
    assert fake.calls == ["invoke_obj"]  # remembered


def test_silence_is_rejected_before_calling_ai(monkeypatch):
    from app import config

    monkeypatch.setattr(config.settings, "ai_mode", "aws")
    try:
        voice.transcribe(None, "hi-IN", audio=make_wav(1.0), fmt="wav")
        assert False, "should have raised"
    except voice.VoiceError as exc:
        assert "sunai" in str(exc)
