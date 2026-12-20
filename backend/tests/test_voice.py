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
    assert voice.extract_answer("giver", "मौसी जी ने दिया") == "मौसी जी"
