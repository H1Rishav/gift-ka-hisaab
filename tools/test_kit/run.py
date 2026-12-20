#!/usr/bin/env python3
"""Gift ka Hisaab test kit.

Puts 20 real gift photos and spoken voice notes through the deployed app, the way a couple would,
and writes a report you can open in a browser.

    cd ~/gift-ka-hisaab
    python3 tools/test_kit/run.py                 # the live AWS app (needs the AWS CLI logged in)
    python3 tools/test_kit/run.py --only 1,4,18   # just some gifts
    python3 tools/test_kit/run.py --local         # against backend/local_server.py (mock AI, no AWS)

What it does
  1. Downloads one photo per gift and room from Wikimedia Commons (Openverse as a backup), with credits.
  2. Makes the voice notes with Amazon Polly (voice Kajal, Hindi and Indian English), 16 kHz WAV.
     Some get fan noise mixed in, like a real room.
  3. Makes a fresh test login in your Cognito user pool and signs in.
  4. Sets up the home, scans the kitchen and almirah (photo + voice + answers), adds the 20 gifts
     (photo + voice, answers Didi's questions by voice), sorts the pile, plans a shaadi gift,
     asks Didi 4 questions by voice, and checks resale, donation and Didi's voice.
  5. Writes out/report.html, out/results.json, and keeps every photo and voice note in out/.

Only the Python standard library and the AWS CLI are used. Nothing here is needed by the app itself.
"""
import argparse
import base64
import datetime as dt
import difflib
import hashlib
import html
import json
import os
import random
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "out")
UA = "GiftKaHisaabTestKit/1.0 (hackathon test script; https://github.com/H1Rishav)"
STACK = "gift-ka-hisaab"

sys.path.insert(0, os.path.join(ROOT, "backend"))
try:
    from app.rules import norm_type  # same names the app uses
except Exception:  # the kit still runs without the backend folder
    def norm_type(v):
        return re.sub(r"[^a-z0-9]+", "_", (v or "").lower()).strip("_")


def say(msg):
    print(msg, flush=True)


# ------------------------------------------------------------------ setup

def read_env():
    env = {}
    path = os.path.join(ROOT, "frontend", ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    return env


def aws(args, region, out_file=None):
    cmd = ["aws", *args, "--region", region, "--output", "json"]
    if out_file:
        cmd.append(out_file)
    p = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "AWS_PAGER": ""})
    if p.returncode != 0:
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {p.stderr.strip()[:500]}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def http_json(url, body=None, headers=None, method=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"User-Agent": UA, **({"Content-Type": "application/json"} if data else {}), **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def sign_in_cognito(region, client_id, email, password):
    req = urllib.request.Request(
        f"https://cognito-idp.{region}.amazonaws.com/",
        data=json.dumps({"AuthFlow": "USER_PASSWORD_AUTH", "ClientId": client_id,
                         "AuthParameters": {"USERNAME": email, "PASSWORD": password}}).encode(),
        headers={"Content-Type": "application/x-amz-json-1.1",
                 "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["AuthenticationResult"]["AccessToken"]


def make_test_user(region, client_id):
    outputs = aws(["cloudformation", "describe-stacks", "--stack-name", STACK], region)["Stacks"][0]["Outputs"]
    pool = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "UserPoolId")
    stamp = dt.datetime.now().strftime("%m%d-%H%M")
    email = f"didi.test.{stamp}@example.com"
    password = "Hisaab-" + secrets.token_hex(4)
    aws(["cognito-idp", "admin-create-user", "--user-pool-id", pool, "--username", email,
         "--user-attributes", f"Name=email,Value={email}", "Name=email_verified,Value=true",
         "--message-action", "SUPPRESS"], region)
    aws(["cognito-idp", "admin-set-user-password", "--user-pool-id", pool, "--username", email,
         "--password", password, "--permanent"], region)
    return email, password, sign_in_cognito(region, client_id, email, password)


# ------------------------------------------------------------------ photos

def _strip_tags(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()[:120]


BAD_WORDS = ("logo", "diagram", "icon", "map", "drawing", "patent", "chart", "svg", "poster", "advert", "screenshot")


def commons_candidates(query):
    params = {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
              "gsrnamespace": "6", "gsrlimit": "12", "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata",
              "iiurlwidth": "1000"}
    data = http_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params))
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("mime") not in ("image/jpeg", "image/png") or (ii.get("width") or 0) < 500:
            continue
        if any(w in p["title"].lower() for w in BAD_WORDS):
            continue
        meta = ii.get("extmetadata") or {}
        yield {"url": ii.get("thumburl") or ii["url"], "page": ii.get("descriptionurl", ""), "title": p["title"],
               "by": _strip_tags((meta.get("Artist") or {}).get("value")), "license": _strip_tags((meta.get("LicenseShortName") or {}).get("value")),
               "source": "Wikimedia Commons"}


def openverse_candidates(query):
    time.sleep(1.5)  # Openverse allows a few anonymous searches a minute
    data = http_json("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": query, "page_size": 12, "license_type": "all-cc"}))
    for r in data.get("results") or []:
        if (r.get("width") or 1000) < 500 or (r.get("filetype") or "jpg") not in ("jpg", "jpeg", "png"):
            continue
        yield {"url": r["url"], "page": r.get("foreign_landing_url", ""), "title": r.get("title", ""),
               "by": r.get("creator", ""), "license": f"CC {r.get('license', '').upper()} {r.get('license_version', '')}".strip(),
               "source": "Openverse"}


def get_photo(name, queries, pick=0):
    """Download once into out/images. Put your own photo at the same path to replace it."""
    os.makedirs(os.path.join(OUT, "images"), exist_ok=True)
    for ext in ("jpg", "png"):
        path = os.path.join(OUT, "images", f"{name}.{ext}")
        if os.path.exists(path):
            credit_path = path + ".json"
            credit = json.load(open(credit_path)) if os.path.exists(credit_path) else {"source": "your own photo"}
            return path, credit
    for q in queries:
        for finder in (commons_candidates, openverse_candidates):
            try:
                found = list(finder(q))
            except Exception as exc:
                say(f"    photo search failed ({finder.__name__}, {q}): {exc}")
                continue
            if len(found) > pick:
                c = found[pick]
                try:
                    req = urllib.request.Request(c["url"], headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        data, ctype = r.read(), r.headers.get("Content-Type", "")
                except Exception as exc:
                    say(f"    download failed: {exc}")
                    continue
                ext = "png" if "png" in ctype or data[:4] == b"\x89PNG" else "jpg"
                path = os.path.join(OUT, "images", f"{name}.{ext}")
                open(path, "wb").write(data)
                json.dump({**c, "query": q}, open(path + ".json", "w"), indent=1)
                return path, c
    return None, None


# ------------------------------------------------------------------ voice notes

def _wav(pcm, path):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)


def _add_noise(pcm, snr_db=14, seed=1):
    """Fan hum + hiss under the voice, like a real room."""
    import array
    import math

    a = array.array("h", pcm)
    if not a:
        return pcm
    rms = math.sqrt(sum(x * x for x in a[::8]) / max(1, len(a[::8])))
    amp = rms / (10 ** (snr_db / 20))
    rnd = random.Random(seed)
    out = array.array("h")
    for i, x in enumerate(a):
        n = amp * (0.7 * rnd.gauss(0, 1) + 0.6 * math.sin(2 * math.pi * 120 * i / 16000))
        out.append(max(-32768, min(32767, int(x + n))))
    return out.tobytes()


def make_voice(name, text, lang, region, noise=False):
    os.makedirs(os.path.join(OUT, "audio"), exist_ok=True)
    path = os.path.join(OUT, "audio", f"{name}.wav")
    if os.path.exists(path):
        return path
    raw = path + ".pcm"
    aws(["polly", "synthesize-speech", "--engine", "neural", "--voice-id", "Kajal", "--language-code", lang,
         "--output-format", "pcm", "--sample-rate", "16000", "--text", text], region, out_file=raw)
    pcm = open(raw, "rb").read()
    os.remove(raw)
    pcm = b"\x00\x00" * 4000 + pcm + b"\x00\x00" * 4000  # a little silence around it, like a real tap
    _wav(_add_noise(pcm, seed=len(text)) if noise else pcm, path)
    return path


def similarity(a, b):
    clean = lambda s: re.sub(r"[^\w]+", " ", (s or "").lower()).strip()
    return round(difflib.SequenceMatcher(None, clean(a), clean(b)).ratio(), 2)


# ------------------------------------------------------------------ the app

class App:
    def __init__(self, base, token):
        self.base, self.token, self.calls = base.rstrip("/"), token, []

    def call(self, method, path, body=None, timeout=150):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"})
        start = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status, out = r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="replace")
            try:
                out = json.loads(raw)
            except ValueError:
                out = {"error": raw[:500]}
            status = e.code
        except Exception as e:
            status, out = 0, {"error": f"{type(e).__name__}: {e}"}
        ms = int((time.time() - start) * 1000)
        self.calls.append({"call": f"{method} {path}", "status": status, "ms": ms,
                           "error": out.get("error") if isinstance(out, dict) else None})
        return status, out, ms

    def upload(self, path, kind):
        ext = path.rsplit(".", 1)[-1].lower()
        ctype = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}[ext]
        status, link, _ = self.call("POST", "/api/uploads", {"kind": kind, "contentType": ctype})
        if status != 200:
            raise RuntimeError(f"upload link failed: {link}")
        req = urllib.request.Request(link["url"], data=open(path, "rb").read(), method="PUT", headers={"Content-Type": ctype})
        urllib.request.urlopen(req, timeout=60).read()
        return link["key"]

    def hear(self, wav_path, lang, fallback_text, use_voice):
        """Send a voice note to /api/voice/transcribe. Returns (text, info)."""
        if not use_voice or not wav_path:
            return fallback_text, {"engine": "typed", "ms": 0}
        audio = base64.b64encode(open(wav_path, "rb").read()).decode()
        status, res, ms = self.call("POST", "/api/voice/transcribe", {"audio": audio, "format": "wav", "lang": lang})
        if status != 200:
            return "", {"engine": "failed", "error": res.get("error"), "ms": ms}
        return res.get("text", ""), {"engine": res.get("engine"), "model": res.get("model"), "ms": ms}


# ------------------------------------------------------------------ checks

def same_name(a, b):
    key = lambda s: re.sub(r"\b(ji|jee)\b", "", re.sub(r"[^a-z ]+", "", (s or "").lower())).replace(" ", "")
    ka, kb = key(a), key(b)
    return bool(ka) and bool(kb) and (ka == kb or ka in kb or kb in ka)


def answer_for(question, rules):
    q = question.lower()
    for r in rules:
        if not r["if"] or any(w in q for w in r["if"]):
            return r["say"]
    return "पता नहीं।"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--local", action="store_true", help="test backend/local_server.py on localhost:8787 (mock AI)")
    ap.add_argument("--api", help="API URL (default: VITE_API_URL from frontend/.env)")
    ap.add_argument("--only", help="gift numbers to run, e.g. 1,4,18")
    ap.add_argument("--no-voice", action="store_true", help="send the text instead of voice notes")
    ap.add_argument("--no-photos", action="store_true", help="skip photo download and photo upload")
    args = ap.parse_args()

    spec = json.load(open(os.path.join(HERE, "gifts.json"), encoding="utf-8"))
    env = read_env()
    region = env.get("VITE_AWS_REGION", "ap-southeast-2")
    os.makedirs(OUT, exist_ok=True)
    report = {"startedAt": dt.datetime.now().isoformat(timespec="seconds"), "mode": "local" if args.local else "aws",
              "rooms": [], "gifts": [], "event": None, "didi": [], "extras": {}, "problems": []}

    def problem(where, what):
        report["problems"].append({"where": where, "what": what})
        say(f"   ✗ {where}: {what}")

    # -- who am I
    if args.local:
        base = args.api or "http://localhost:8787"
        email = f"didi.test.{dt.datetime.now():%H%M%S}@example.com"
        app, password = App(base, f"dev:{email}"), "(local)"
        use_voice = False
        say(f"Local mode: {base}, voice notes are sent as text.")
    else:
        base = args.api or env.get("VITE_API_URL")
        if not base or not env.get("VITE_COGNITO_CLIENT_ID"):
            sys.exit("frontend/.env needs VITE_API_URL and VITE_COGNITO_CLIENT_ID (see docs/AWS_SETUP.md)")
        say("Making a test login in Cognito...")
        email, password, token = make_test_user(region, env["VITE_COGNITO_CLIENT_ID"])
        app = App(base, token)
        use_voice = not args.no_voice
    report["login"] = {"email": email, "password": password, "api": base}
    status, health, _ = app.call("GET", "/api/health")
    report["health"] = health
    say(f"API: {health}")

    def photo(name, queries):
        if args.no_photos or not queries:
            return None, None, None
        path, credit = get_photo(name, queries)
        if not path:
            problem(name, "no photo found online; put your own at " + os.path.join(OUT, "images", name + ".jpg"))
            return None, None, None
        return path, credit, app.upload(path, "photo" if not name.startswith("room") else "room")

    def voice_note(name, text, lang, noise=False):
        if not use_voice:
            return None
        try:
            return make_voice(name, text, lang, region, noise)
        except Exception as exc:
            problem(name, f"Polly could not make the voice note: {exc}")
            return None

    # -- home
    say("\n1. Ghar setup")
    status, prof, ms = app.call("PUT", "/api/profile", spec["profile"])
    if status != 200:
        problem("profile", prof.get("error"))

    # -- rooms
    say("\n2. Room scans")
    for room in spec["rooms"]:
        name = f"room-{room['id']}"
        rec = {"id": room["id"], "name": room["name"], "said": room["say"]}
        ppath, credit, key = photo(name, room.get("image_query"))
        rec.update(photo=os.path.relpath(ppath, OUT) if ppath else None, credit=credit)
        wav = voice_note(name, room["say"], room["lang"])
        rec["audio"] = os.path.relpath(wav, OUT) if wav else None
        heard, info = app.hear(wav, room["lang"], room["say"], use_voice)
        rec.update(heard=heard, voice=info, match=similarity(heard, room["say"]))
        if not heard:
            problem(name, f"voice note not understood: {info.get('error')}")
            heard = room["say"]
        status, analysis, ms = app.call("POST", "/api/rooms/analyze",
                                        {"name": room["name"], "photoKeys": [key] if key else [], "description": heard})
        rec["analyzeMs"] = ms
        if status != 200:
            problem(name, f"room scan failed: {analysis.get('error')}")
            report["rooms"].append(rec)
            continue
        answers, qa = {}, []
        for i, q in enumerate(analysis.get("questions") or []):
            text = answer_for(q["question"], room["answers"])
            awav = voice_note(f"{name}-answer-{i + 1}", text, room["lang"])
            heard_a, ainfo = app.hear(awav, room["lang"], text, use_voice)
            answers[str(i)] = heard_a or text
            qa.append({"question": q["question"], "answer": text, "heard": heard_a, "audio": os.path.relpath(awav, OUT) if awav else None})
        status, saved, ms = app.call("POST", "/api/rooms", {"name": room["name"], "photoKeys": [key] if key else [],
                                                              "description": heard, "analysis": analysis, "answers": answers})
        rec.update(summary=analysis.get("summary"), itemsSeen=analysis.get("itemsSeen"), storage=analysis.get("storage"),
                   qa=qa, learned=(saved or {}).get("learned"), saveMs=ms)
        exp = room.get("expect") or {}
        seen_old = {norm_type(i.get("itemType")) for i in analysis.get("itemsSeen") or [] if i.get("condition") in ("old", "worn")}
        rec["checks"] = {}
        for t in exp.get("old", []):
            rec["checks"][f"old {t} found"] = t in seen_old
        for t in exp.get("needs", []):
            if any(t.split("_")[0] in q["question"].lower() for q in qa):  # only if Didi asked about it
                rec["checks"][f"learned: needs {t}"] = t in ((saved or {}).get("learned") or {}).get("needs", [])
        if exp.get("space"):
            rec["checks"][f"space = {exp['space']}"] = ((saved or {}).get("answers") or {}).get("space") == exp["space"] or any(
                s.get("free") == exp["space"] for s in analysis.get("storage") or [])
        for k, ok in rec["checks"].items():
            if not ok:
                problem(name, f"expected {k}")
        say(f"   {room['name']}: saw {len(analysis.get('itemsSeen') or [])} things, {len(qa)} questions, "
            f"checks {sum(rec['checks'].values())}/{len(rec['checks'])}")
        report["rooms"].append(rec)

    # -- gifts
    say("\n3. Gifts")
    only = {int(x) for x in args.only.split(",")} if args.only else None
    ids = {}
    for n, g in enumerate(spec["gifts"], 1):
        if only and n not in only:
            continue
        exp = g["expect"]
        rec = {"n": n, "id": g["id"], "said": g.get("say", ""), "lang": g["lang"], "expect": exp, "noise": bool(g.get("noise")), "checks": {}}
        started = time.time()
        ppath, credit, key = (None, None, None) if g.get("no_photo") else photo(g["id"], g.get("image_query"))
        rec.update(photo=os.path.relpath(ppath, OUT) if ppath else None, credit=credit)

        # speak, or photo only
        if g.get("no_voice"):
            status, res, ms = app.call("POST", "/api/gifts/analyze", {"photoKeys": [key] if key else [], "note": ""})
            rec.update(heard="", voice={"engine": "none"}, describeMs=ms)
            if status == 200:
                res["giver"] = {}
        else:
            wav = voice_note(g["id"], g["say"], g["lang"], g.get("noise"))
            rec["audio"] = os.path.relpath(wav, OUT) if wav else None
            heard, info = app.hear(wav, g["lang"], g["say"], use_voice)
            rec.update(heard=heard, voice=info, match=similarity(heard, g["say"]))
            if not heard:
                problem(g["id"], f"voice note not understood: {info.get('error')}")
                heard = g["say"]
            status, res, ms = app.call("POST", "/api/gifts/describe", {"text": heard, "photoKeys": [key] if key else []})
            rec["describeMs"] = ms
        if status != 200:
            problem(g["id"], f"Didi could not read the gift: {res.get('error')}")
            report["gifts"].append(rec)
            continue
        item = dict(res["items"][0])
        giver = dict(res.get("giver") or {})
        rec.update(reaction=res.get("reaction"), firstGuess={k: item.get(k) for k in ("name", "itemType", "brand", "capacityLitres", "pieces", "condition", "priceMin", "priceMax")},
                   giverHeard=giver.get("name"))

        # Didi's questions, answered by voice
        qa = []
        for i, q in enumerate(res.get("questions") or []):
            field = q.get("field") or ""
            text = (g.get("answers") or {}).get(field)
            wasted = field in g.get("said", []) or (field == "giver" and g.get("typed_giver"))
            if field == "giver" and g.get("typed_giver"):
                giver["name"] = g["typed_giver"]
                qa.append({"field": field, "question": q["question"], "answer": g["typed_giver"], "typed": True, "value": g["typed_giver"]})
                continue
            if text is None:
                text = {"condition": "Sealed है।", "giver": exp.get("giver", "पता नहीं")}.get(field, "पता नहीं।")
            awav = voice_note(f"{g['id']}-answer-{i + 1}", text, g["lang"])
            heard_a, _ = app.hear(awav, g["lang"], text, use_voice)
            status, ans, ms = app.call("POST", "/api/gifts/answer", {"field": field, "question": q["question"], "text": heard_a or text})
            value = ans.get("value") if status == 200 else None
            if value not in (None, ""):
                if field in ("giver", "giverName"):
                    giver = {"name": str(value)}
                elif field:
                    item[field] = value
            qa.append({"field": field, "question": q["question"], "answer": text, "heard": heard_a, "value": value,
                       "audio": os.path.relpath(awav, OUT) if awav else None, "wasted": bool(wasted), "ms": ms})
            if wasted:
                problem(g["id"], f"Didi asked '{q['question']}' but the voice note already said it")
            if value in (None, "") and text != "पता नहीं।":
                problem(g["id"], f"answer to '{q['question']}' was not understood ('{heard_a or text}')")
            if field not in ("condition", "giver", "giverName", "capacityLitres", "pieces", "size"):
                problem(g["id"], f"Didi asked something that doesn't change the decision: '{q['question']}'")
        rec["qa"] = qa
        if not giver.get("name") and g.get("typed_giver"):
            giver["name"] = g["typed_giver"]

        # save
        body = {"items": [item], "giverName": giver.get("name", ""), "giverId": giver.get("personId", ""),
                "giverRelation": giver.get("relation", ""), "giverCloseness": giver.get("closeness", ""), "photoKey": key}
        status, saved, ms = app.call("POST", "/api/gifts", body)
        rec["saveMs"] = ms
        if status != 200:
            problem(g["id"], f"save failed: {saved.get('error')}")
            report["gifts"].append(rec)
            continue
        gift = saved["gifts"][0]
        ids[g["id"]] = gift["id"]
        rec.update(giftId=gift["id"], saved={k: gift.get(k) for k in ("name", "itemType", "brand", "capacityLitres", "pieces", "condition", "giverName", "priceMin", "priceMax", "status")},
                   decisionNow=gift.get("decision"), changes=saved.get("changes"), home=saved.get("home"),
                   totalMs=int((time.time() - started) * 1000))
        c = rec["checks"]
        c["item type"] = norm_type(gift.get("itemType")) == norm_type(exp["itemType"])
        c["giver"] = same_name(gift.get("giverName"), exp["giver"])
        asked_condition = any(q.get("field") == "condition" and q.get("value") for q in qa)
        if "condition" in exp and ("condition" in g.get("said", []) or asked_condition):
            c["condition"] = gift.get("condition") == exp["condition"]
        if exp.get("capacityLitres"):
            c["litres"] = float(gift.get("capacityLitres") or 0) == float(exp["capacityLitres"])
        if exp.get("replacesOld"):
            c["old one at home flagged"] = any(norm_type(h.get("key", "").split(":")[0]) == exp["replacesOld"] for h in saved.get("home") or [])
        for k, ok in c.items():
            if not ok:
                problem(g["id"], f"wrong {k}: got {gift.get('itemType') if k == 'item type' else gift.get('giverName') if k == 'giver' else gift.get('condition') if k == 'condition' else gift.get('capacityLitres') if k == 'litres' else 'nothing'}, expected {exp.get({'item type': 'itemType', 'litres': 'capacityLitres'}.get(k, k), exp.get('replacesOld'))}")
        vms = (rec.get("voice") or {}).get("ms") or 0
        say(f"   {n:2}. {gift.get('name')[:38]:38} ← {gift.get('giverName') or '?':14} → {gift.get('status'):7} "
            f"{'✓' if all(c.values()) else '✗'}  voice {vms / 1000:.1f}s · Didi {rec.get('describeMs', 0) / 1000:.1f}s · "
            f"{len(qa)} sawaal · save {rec['saveMs'] / 1000:.1f}s")
        if rec.get("heard"):
            say(f"       heard: {rec['heard'][:110]}")
        report["gifts"].append(rec)

    # -- final sort
    say("\n4. Sort the whole pile")
    status, sort_res, ms = app.call("POST", "/api/sort")
    report["extras"]["sort"] = {"ms": ms, "counts": sort_res.get("counts"), "changes": sort_res.get("changes"), "home": sort_res.get("home")}
    status, listing, _ = app.call("GET", "/api/gifts")
    final = {x["id"]: x for x in listing.get("gifts", [])}
    for rec in report["gifts"]:
        gift = final.get(rec.get("giftId"))
        if not gift:
            continue
        rec["final"] = {"status": gift.get("status"), "reasons": [r["text"] for r in (gift.get("decision") or {}).get("reasons", [])],
                        "notes": (gift.get("decision") or {}).get("notes")}
        ok = gift.get("status") in rec["expect"]["actions"]
        rec["checks"]["bin"] = ok
        if rec["expect"].get("reasonCode"):
            rec["checks"]["reason"] = any(r.get("code") == rec["expect"]["reasonCode"] for r in (gift.get("decision") or {}).get("reasons", []))
        if not ok:
            problem(rec["id"], f"bin {gift.get('status')}, expected {' or '.join(rec['expect']['actions'])}: {' '.join(rec['final']['reasons'])}")
    say(f"   {sort_res.get('counts')}")

    # -- resale, donation, Didi's voice
    say("\n5. Resale, daan, Didi ki awaaz")
    sell_id = next((g["id"] for g in listing.get("gifts", []) if g.get("status") == "sell"), None)
    if sell_id:
        status, lst, ms = app.call("POST", f"/api/gifts/{sell_id}/listing")
        report["extras"]["listing"] = {"ms": ms, "status": status, **({k: lst.get(k) for k in ("title", "price", "priceMin", "priceMax", "description", "platforms")} if status == 200 else lst)}
        if status != 200:
            problem("listing", lst.get("error"))
    else:
        problem("listing", "no gift ended up in Becho, so resale was not tested")
    donate_id = next((g["id"] for g in listing.get("gifts", []) if g.get("status") == "donate"), None)
    path = f"/api/gifts/{donate_id}/donate" if donate_id else "/api/donate?category=kitchen_appliance"
    status, don, ms = app.call("GET", path)
    report["extras"]["donate"] = {"ms": ms, "status": status, "places": (don.get("places") or [])[:5] if status == 200 else don}
    if status != 200 or not don.get("places"):
        problem("donate", f"no donation places: {don.get('error')}")
    status, sp, ms = app.call("POST", "/api/voice/speak", {"text": "Namaste! Main Hisaab Didi hoon. Aapka pile sort ho gaya."})
    speech = (sp or {}).get("speech") or {}
    if speech.get("audio"):
        os.makedirs(os.path.join(OUT, "audio"), exist_ok=True)
        ext = "mp3" if "mpeg" in (speech.get("contentType") or "mpeg") else "wav"
        open(os.path.join(OUT, "audio", f"didi-speaks.{ext}"), "wb").write(base64.b64decode(speech["audio"]))
        report["extras"]["speak"] = {"ms": ms, "voice": speech.get("voice"), "audio": f"audio/didi-speaks.{ext}"}
    else:
        report["extras"]["speak"] = {"ms": ms, "error": (sp or {}).get("error") or "no audio"}
        if not args.local:
            problem("speak", "Polly did not return Didi's voice")

    # -- a shaadi
    say("\n6. Shaadi: kya du?")
    ev = spec["event"]
    date = (dt.date.today() + dt.timedelta(days=ev["daysFromNow"])).isoformat()
    status, event, ms = app.call("POST", "/api/events", {"title": ev["title"], "date": date, "hostName": ev["hostName"], "type": "shaadi"})
    if status == 200:
        status, people, _ = app.call("GET", "/api/people")
        attending = [p.get("householdId") for p in people.get("people", []) if any(same_name(p.get("name"), a) for a in ev["attending"])]
        answers = {**ev["answers"], "attendingHouseholds": [h for h in attending if h]}
        status, sug, ms = app.call("POST", f"/api/events/{event['id']}/suggest", {"answers": answers})
        picks = (sug.get("picks") or []) if status == 200 else []
        for p in picks:
            p["giverName"] = (final.get(p.get("giftId")) or {}).get("giverName", "")
        pick_names = [p.get("name") for p in picks]
        givers = [p.get("giverName") for p in picks]
        bad = [gv for gv in givers if any(same_name(gv, x) for x in ev["expect"]["notFrom"])]
        report["event"] = {"title": ev["title"], "date": date, "answers": answers, "ms": ms, "picks": picks, "skipped": sug.get("skipped"), "status": status}
        if status != 200:
            problem("event", sug.get("error"))
        elif not picks:
            problem("event", "no gift suggested for the shaadi")
        elif bad:
            problem("event", f"suggested a gift from {bad}: they will be at the shaadi")
        say(f"   picks: {pick_names}")
    else:
        problem("event", event.get("error"))

    # -- Didi by voice
    say("\n7. Didi se poochho (voice)")
    for i, q in enumerate(spec["questions_for_didi"], 1):
        wav = voice_note(f"didi-question-{i}", q["say"], q["lang"])
        heard, info = app.hear(wav, q["lang"], q["say"], use_voice)
        status, res, ms = app.call("POST", "/api/agent", {"message": heard or q["say"]})
        reply = res.get("reply", "") if status == 200 else ""
        ok = status == 200 and any(w.lower() in reply.lower() for w in q["expect_words"])
        report["didi"].append({"said": q["say"], "heard": heard, "voice": info, "audio": os.path.relpath(wav, OUT) if wav else None,
                               "reply": reply or res.get("error"), "actions": res.get("actions"), "ms": ms, "ok": ok})
        if not ok:
            problem(f"didi-{i}", f"reply did not cover it: {(reply or res.get('error') or '')[:160]}")
        say(f"   Q{i}: {(reply or res.get('error') or '')[:110]}")

    # -- summary
    gifts = [g for g in report["gifts"] if g.get("checks")]
    checks = [ok for g in gifts for ok in g["checks"].values()] + [ok for r in report["rooms"] for ok in (r.get("checks") or {}).values()]
    timed = [g["totalMs"] for g in gifts if g.get("totalMs")]
    voices = [g["voice"]["ms"] for g in gifts if g.get("voice", {}).get("ms")]
    matches = [g["match"] for g in gifts if g.get("match") is not None and g.get("voice", {}).get("engine") not in ("typed", None)]
    asked = [q for g in gifts for q in g.get("qa", []) if not q.get("typed")]
    report["summary"] = {
        "checksPassed": sum(checks), "checks": len(checks),
        "giftsAllRight": sum(1 for g in gifts if all(g["checks"].values())), "gifts": len(gifts),
        "avgSecondsPerGift": round(sum(timed) / len(timed) / 1000, 1) if timed else None,
        "avgVoiceSeconds": round(sum(voices) / len(voices) / 1000, 1) if voices else None,
        "avgTranscriptMatch": round(sum(matches) / len(matches), 2) if matches else None,
        "questionsAsked": len(asked), "questionsWasted": sum(1 for q in asked if q.get("wasted")),
        "didiAnswered": sum(1 for d in report["didi"] if d["ok"]), "didiQuestions": len(report["didi"]),
        "problems": len(report["problems"]),
    }
    report["calls"] = app.calls
    report["finishedAt"] = dt.datetime.now().isoformat(timespec="seconds")
    json.dump(report, open(os.path.join(OUT, "results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, "report.html"), "w", encoding="utf-8").write(render(report))
    s = report["summary"]
    say(f"\nDone. {s['checksPassed']}/{s['checks']} checks passed, {s['giftsAllRight']}/{s['gifts']} gifts fully right, "
        f"{s['problems']} problems.")
    say(f"Report: {os.path.join(OUT, 'report.html')}")
    say(f"Log in to the app as {email} / {password} to see this pile.")


# ------------------------------------------------------------------ report

def render(r):
    e = html.escape
    s = r["summary"]

    def audio(p):
        return f'<audio controls preload="none" src="{e(p)}"></audio>' if p else ""

    def credit(c):
        if not c:
            return ""
        return f'<p class="credit">Photo: <a href="{e(c.get("page", ""))}">{e(c.get("title", "")[:60])}</a>, {e(c.get("by", ""))}, {e(c.get("license", ""))} ({e(c.get("source", ""))})</p>'

    def checks(c):
        return "".join(f'<span class="chk {"ok" if v else "bad"}">{"✓" if v else "✗"} {e(k)}</span>' for k, v in (c or {}).items())

    rows = []
    for g in r["gifts"]:
        qa = "".join(
            f'<li><b>{e(q["question"])}</b> → {e(q["answer"])} {audio(q.get("audio"))}'
            f'<br><small>heard: {e(q.get("heard") or "")} · value: {e(str(q.get("value")))}{" · <b class=bad>asked something already said</b>" if q.get("wasted") else ""}</small></li>'
            for q in g.get("qa", []))
        final = g.get("final") or {}
        rows.append(f"""
<section class="gift">
  <div class="pic">{f'<img src="{e(g["photo"])}" alt="">' if g.get("photo") else '<div class="nopic">no photo</div>'}{credit(g.get("credit"))}</div>
  <div class="body">
    <h2>{g["n"]}. {e((g.get("saved") or {}).get("name") or g["id"])} <span class="bin {e(final.get("status") or "")}">{e(final.get("status") or "not saved")}</span></h2>
    <p class="checks">{checks(g.get("checks"))}</p>
    {f'<p><b>Voice note</b> ({e(g["lang"])}{", fan noise" if g.get("noise") else ""}): {e(g["said"])} {audio(g.get("audio"))}</p>' if g.get("said") else '<p><b>Photo only</b>, no voice note.</p>'}
    {f'<p><b>App heard</b> ({e(str((g.get("voice") or {}).get("engine")))}, {((g.get("voice") or {}).get("ms") or 0) / 1000:.1f}s, match {g.get("match")}): {e(g.get("heard") or "")}</p>' if g.get("said") else ""}
    <p><b>Didi said:</b> {e(g.get("reaction") or "")}</p>
    {f'<p><b>Didi asked</b></p><ul>{qa}</ul>' if qa else '<p><b>Didi asked</b> nothing more.</p>'}
    <p><b>Saved:</b> {e(json.dumps(g.get("saved"), ensure_ascii=False))}</p>
    <p><b>Why {e(final.get("status") or "")}:</b> {e(" ".join(final.get("reasons") or []))}</p>
    {f'<p><b>Pile changed when added:</b> {e("; ".join(c["name"] + ": " + c["from"] + " → " + c["to"] for c in g["changes"]))}</p>' if g.get("changes") else ""}
    {f'<p><b>Old thing at home:</b> {e("; ".join(h["why"] for h in g["home"]))}</p>' if g.get("home") else ""}
    <p class="time">{(g.get("totalMs") or 0) / 1000:.1f}s from voice note to saved</p>
  </div>
</section>""")

    rooms = "".join(f"""
<section class="gift">
  <div class="pic">{f'<img src="{e(x["photo"])}" alt="">' if x.get("photo") else '<div class="nopic">no photo</div>'}{credit(x.get("credit"))}</div>
  <div class="body">
    <h2>{e(x["name"])}</h2><p class="checks">{checks(x.get("checks"))}</p>
    <p><b>Voice note:</b> {e(x["said"])} {audio(x.get("audio"))}</p>
    <p><b>App heard</b> (match {x.get("match")}): {e(x.get("heard") or "")}</p>
    <p><b>Didi saw:</b> {e(x.get("summary") or "")}<br>{e(", ".join(f'{i.get("count")} {i.get("name")} ({i.get("condition")})' for i in x.get("itemsSeen") or []))}</p>
    <ul>{"".join(f'<li><b>{e(q["question"])}</b> → {e(q["answer"])} {audio(q.get("audio"))}</li>' for q in x.get("qa") or [])}</ul>
    <p><b>Learned from answers:</b> {e(json.dumps(x.get("learned"), ensure_ascii=False))}</p>
  </div>
</section>""" for x in r["rooms"])

    didi = "".join(f'<li class="{"ok" if d["ok"] else "bad"}"><b>{e(d["said"])}</b> {audio(d.get("audio"))}<br><small>heard: {e(d.get("heard") or "")}</small><br>{e(d.get("reply") or "")}<br><small>{d["ms"] / 1000:.1f}s · {e(", ".join(d.get("actions") or []))}</small></li>' for d in r["didi"])
    ev = r.get("event") or {}
    picks = "".join(f'<li>{e(p.get("name") or "")} (from {e(p.get("giverName") or "?")}): {e(" ".join(p.get("why") or []))}</li>' for p in ev.get("picks") or [])
    probs = "".join(f"<li><b>{e(p['where'])}</b>: {e(str(p['what']))}</li>" for p in r["problems"]) or "<li>None</li>"
    slow = sorted(r.get("calls", []), key=lambda c: -c["ms"])[:8]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gift ka Hisaab test report</title>
<style>
body{{font:15px/1.5 system-ui,sans-serif;background:#F4F4F1;color:#17261F;margin:0;padding:24px;max-width:1100px;margin:auto}}
h1{{font-size:28px;margin:0 0 4px}} h2{{font-size:19px;margin:0 0 6px}} a{{color:#C2185B}}
.sum{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0}}
.sum div{{background:#fff;border-radius:12px;padding:12px}} .sum b{{display:block;font-size:24px}}
.gift{{display:grid;grid-template-columns:220px 1fr;gap:18px;background:#fff;border-radius:16px;padding:16px;margin:14px 0}}
.pic img{{width:100%;border-radius:10px;aspect-ratio:1;object-fit:cover}} .nopic{{aspect-ratio:1;background:#EAEAE5;border-radius:10px;display:grid;place-items:center;color:#56625B}}
.credit{{font-size:11px;color:#56625B}} audio{{height:30px;vertical-align:middle;max-width:260px}}
.chk{{display:inline-block;border-radius:99px;padding:1px 9px;margin:0 4px 4px 0;font-size:13px}} .chk.ok{{background:#DDF3E4}} .chk.bad,.bad{{background:#FDE2E7;color:#8a0f35}}
.bin{{font-size:13px;border-radius:99px;padding:2px 10px;background:#EAEAE5;vertical-align:middle}} .bin.keep{{background:#DDF3E4}} .bin.sell{{background:#FFF1C9}} .bin.donate{{background:#E3ECFF}} .bin.regift{{background:#F7E1FF}}
.time{{color:#56625B;font-size:13px}} li.ok{{border-left:4px solid #2E7D4F;padding-left:8px;margin:8px 0}} li.bad{{border-left:4px solid #C2185B;padding-left:8px;margin:8px 0}}
@media(max-width:700px){{.gift{{grid-template-columns:1fr}}}}
</style>
<h1>Gift ka Hisaab: test report</h1>
<p>{e(r["mode"])} run, {e(r["startedAt"])} → {e(r.get("finishedAt", ""))}. Login: <b>{e(r["login"]["email"])}</b> / {e(r["login"]["password"])}. API health: {e(json.dumps(r.get("health")))}</p>
<div class="sum">
<div><b>{s["checksPassed"]}/{s["checks"]}</b>checks passed</div>
<div><b>{s["giftsAllRight"]}/{s["gifts"]}</b>gifts fully right</div>
<div><b>{s["avgSecondsPerGift"]}s</b>per gift, voice to saved</div>
<div><b>{s["avgVoiceSeconds"]}s</b>to understand a voice note</div>
<div><b>{s["avgTranscriptMatch"]}</b>transcript match (1 = word for word)</div>
<div><b>{s["questionsWasted"]}/{s["questionsAsked"]}</b>questions about things already said</div>
<div><b>{s["didiAnswered"]}/{s["didiQuestions"]}</b>Didi questions answered</div>
<div><b>{s["problems"]}</b>problems</div>
</div>
<h2>Problems</h2><ul>{probs}</ul>
<h2>Final pile</h2><p>{e(json.dumps((r["extras"].get("sort") or {}).get("counts")))}</p>
<h2>Old things at home to clear out</h2><ul>{"".join(f"<li>{e(h['why'])}</li>" for h in (r['extras'].get('sort') or {}).get('home') or []) or "<li>None</li>"}</ul>
<h1 style="margin-top:28px">Room scans</h1>{rooms}
<h1 style="margin-top:28px">20 gifts</h1>{"".join(rows)}
<h1 style="margin-top:28px">{e(ev.get("title", "Shaadi"))}: kya du?</h1><ul>{picks or "<li>No picks</li>"}</ul>
<p><small>Skipped: {e(json.dumps(ev.get("skipped"), ensure_ascii=False)[:600])}</small></p>
<h1 style="margin-top:28px">Didi, by voice</h1><ul>{didi}</ul>
<h1 style="margin-top:28px">Resale, daan, voice</h1>
<p><b>Listing:</b> {e(json.dumps(r["extras"].get("listing"), ensure_ascii=False))}</p>
<p><b>Donation places:</b> {e(json.dumps(r["extras"].get("donate"), ensure_ascii=False)[:900])}</p>
<p><b>Didi's voice:</b> {audio((r["extras"].get("speak") or {}).get("audio"))} {e(json.dumps(r["extras"].get("speak")))}</p>
<h2>Slowest calls</h2><ul>{"".join(f"<li>{e(c['call'])}: {c['ms'] / 1000:.1f}s ({c['status']})</li>" for c in slow)}</ul>
</html>"""


if __name__ == "__main__":
    main()
