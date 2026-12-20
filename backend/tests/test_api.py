"""Walks the whole app through the Lambda handler in local mock mode."""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402

from app import ai, blobs, config, store  # noqa: E402
from app.handler import lambda_handler  # noqa: E402

TOKEN = "dev:couple@example.com"


@pytest.fixture(autouse=True)
def local_env():
    tmp = tempfile.mkdtemp()
    os.environ.update({"AI_MODE": "mock", "AUTH_MODE": "local", "STORE_MODE": "local", "LOCAL_DATA_DIR": tmp})
    config.reload()
    store.reset()
    blobs.reset()
    ai.reset()
    yield
    shutil.rmtree(tmp, ignore_errors=True)


def call(method, path, body=None, token=TOKEN, query=""):
    event = {"rawPath": path, "rawQueryString": query, "requestContext": {"http": {"method": method}},
             "headers": {"authorization": f"Bearer {token}"} if token else {}, "body": json.dumps(body) if body is not None else ""}
    res = lambda_handler(event, None)
    return res["statusCode"], json.loads(res["body"]) if res["body"] else {}


def upload(kind="photo", content=b"\xff\xd8fake-jpeg-bytes-cooker", ctype="image/jpeg"):
    status, link = call("POST", "/api/uploads", {"kind": kind, "contentType": ctype})
    assert status == 200 and link["key"].startswith("u/dev-")
    blobs.get_blobs().write(link["key"], content, ctype)
    return link["key"]


def test_auth_required():
    assert call("GET", "/api/me", token=None)[0] == 401
    assert call("GET", "/api/health", token=None)[0] == 200


def test_full_flow():
    status, prof = call("PUT", "/api/profile", {"city": "delhi", "householdSize": 5, "familyType": "joint", "needs": ["microwave"]})
    assert status == 200 and prof["householdSize"] == 5
    assert call("PUT", "/api/profile", {"city": "chennai"})[0] == 400

    # Gift 1: a cooker from Bua ji, dictated by voice
    key = upload()
    status, analysis = call("POST", "/api/gifts/analyze", {"photoKeys": [key], "note": "cooker"})
    assert status == 200
    item = analysis["items"][0]
    assert item["itemType"] == "pressure_cooker" and analysis["reaction"]
    status, said = call("POST", "/api/gifts/dictation", {"text": "Yeh cooker Bua ji ne diya"})
    assert said["giverName"] == "Bua ji"
    status, created = call("POST", "/api/gifts", {"items": [item], "photoKey": key, "giverName": said["giverName"], "giverRelation": "bua"})
    assert status == 200 and created["gifts"][0]["giverName"] == "Bua ji"
    bua_id = created["giver"]["id"]

    # Gift 2: same cooker again from Mausi ji -> duplicate reaction
    key2 = upload()
    _, analysis2 = call("POST", "/api/gifts/analyze", {"photoKeys": [key2], "note": "cooker"})
    assert analysis2["items"][0]["alreadyHave"] == 1
    _, created2 = call("POST", "/api/gifts", {"items": analysis2["items"], "photoKey": key2, "giverName": "Mausi ji"})
    mausi = created2["giver"]

    # Gift 3: a 3 L cooker, gift 4: a dinner set from Bua ji
    key3 = upload()
    _, a3 = call("POST", "/api/gifts/analyze", {"photoKeys": [key3], "note": "3 L cooker"})
    call("POST", "/api/gifts", {"items": a3["items"], "photoKey": key3, "giverId": bua_id})
    _, a4 = call("POST", "/api/gifts/analyze", {"photoKeys": [], "note": "dinner set"})
    _, g4 = call("POST", "/api/gifts", {"items": a4["items"], "giverId": bua_id})

    # Someone else's photo key is refused
    assert call("POST", "/api/gifts/analyze", {"photoKeys": ["u/other/photos/x.jpg"]})[0] == 400

    # Room scan needs a description
    rkey = upload("room")
    assert call("POST", "/api/rooms/analyze", {"name": "Kitchen", "photoKeys": [rkey], "description": ""})[0] == 400
    _, room = call("POST", "/api/rooms/analyze", {"name": "Kitchen", "photoKeys": [rkey], "description": "Upar shelf khaali hai"})
    assert room["area"] == "kitchen" and len(room["questions"]) == 3
    status, saved_room = call("POST", "/api/rooms", {"name": "Kitchen", "photoKeys": [rkey], "description": "x", "analysis": room,
                                                     "answers": {"0": "Haan"}})
    assert status == 200

    # Sort
    status, sorted_ = call("POST", "/api/sort")
    assert status == 200 and sum(sorted_["counts"].values()) == 4
    _, gifts = call("GET", "/api/gifts")
    by_type = {g["itemType"]: g for g in gifts["gifts"]}
    assert all(g["decision"] for g in gifts["gifts"])
    assert by_type["dinner_set"]["status"] == "keep"

    # Manual override
    gid = gifts["gifts"][0]["id"]
    _, patched = call("PATCH", f"/api/gifts/{gid}", {"status": "donate"})
    assert patched["decision"]["manual"] is True

    # Calendar: festivals plus an event at Mausi ji's
    _, evs = call("GET", "/api/events")
    assert any(e.get("festival") for e in evs["events"])
    status, ev = call("POST", "/api/events", {"title": "Mausi ji ka griha pravesh", "date": "2027-01-10", "type": "griha_pravesh",
                                              "hostPersonId": mausi["id"], "hostName": "Mausi ji"})
    assert status == 200 and ev["hostHouseholdId"] == mausi["householdId"]
    _, qs = call("GET", f"/api/events/{ev['id']}/questions")
    assert len(qs["questions"]) >= 3
    _, sugg = call("POST", f"/api/events/{ev['id']}/suggest", {"answers": {"closeness": "family", "hostSize": "5+"}})
    givers = {g["id"]: g["giverName"] for g in gifts["gifts"]}
    assert all(givers[p["giftId"]] != "Mausi ji" for p in sugg["picks"])
    if sugg["picks"]:
        _, given = call("POST", f"/api/events/{ev['id']}/give", {"giftId": sugg["picks"][0]["giftId"]})
        assert given["gift"]["status"] == "given"

    # Donate options and listing
    _, places = call("GET", "/api/donate", query="category=clothing")
    assert places["places"] and places["places"][0]["verified"]
    _, listing = call("POST", f"/api/gifts/{g4['gifts'][0]['id']}/listing")
    assert listing["price"] > 0 and "gift" not in listing["description"].lower()

    # Agent (mock) does real work through tools
    _, talk = call("POST", "/api/agent", {"message": "pile sort karo"})
    assert talk["actions"] and talk["engine"] == "rules"
    _, talk2 = call("POST", "/api/agent", {"message": "kapde kahan daan karu?"})
    assert "Goonj" in talk2["reply"] or "Share" in talk2["reply"]

    # Voice-first add and spoken answers
    _, desc = call("POST", "/api/gifts/describe", {"text": "Yeh dinner set hai"})
    assert desc["items"][0]["itemType"] == "dinner_set" and desc["questions"][0]["field"] == "giver"
    _, desc2 = call("POST", "/api/gifts/describe", {"text": "Yeh cooker Bua ji ne diya"})
    assert desc2["giver"]["name"] == "Bua ji" and desc2["giver"]["personId"] == bua_id
    _, ans = call("POST", "/api/gifts/answer", {"field": "capacityLitres", "question": "Kitne litre?", "text": "paanch litre ka hai"})
    assert ans["value"] == 5
    _, ans2 = call("POST", "/api/gifts/answer", {"field": "condition", "question": "Sealed hai?", "text": "haan abhi band hai"})
    assert ans2["value"] == "sealed"

    # Voice (mock) and dashboard
    akey = upload("audio", b"RIFF....WAVE", "audio/wav")
    _, text = call("POST", "/api/voice/transcribe", {"key": akey})
    assert text["text"]
    _, dash = call("GET", "/api/me")
    assert dash["total"] == 4 and dash["profile"]["city"] == "delhi"

    # People
    _, ppl = call("GET", "/api/people")
    assert {p["name"] for p in ppl["people"]} >= {"Bua ji", "Mausi ji"}
    assert call("DELETE", f"/api/households/{mausi['householdId']}")[0] == 400


def test_unknown_route_and_bad_json():
    assert call("GET", "/api/nope")[0] == 404
    event = {"rawPath": "/api/gifts", "requestContext": {"http": {"method": "POST"}},
             "headers": {"authorization": f"Bearer {TOKEN}"}, "body": "{bad"}
    assert lambda_handler(event, None)["statusCode"] == 400


def test_auto_sort_changes_and_home_items():
    call("PUT", "/api/profile", {"city": "pune", "householdSize": 2})
    # Kitchen scan: mock sees a worn cooker and an old mixer; answers say there is no microwave
    rkey = upload("room")
    _, room = call("POST", "/api/rooms/analyze", {"name": "Kitchen", "photoKeys": [rkey], "description": "Upar shelf khaali"})
    assert any(i["condition"] == "old" for i in room["itemsSeen"])
    _, saved = call("POST", "/api/rooms", {"name": "Kitchen", "photoKeys": [rkey], "description": "x", "analysis": room,
                                            "answers": {"1": "Nahi, microwave nahi hai"}})
    assert "microwave" in saved["learned"]["needs"]
    _, me = call("GET", "/api/me")
    assert "microwave" in me["profile"]["needs"]

    # New mixer: kept at once, and the old mixer at home should go
    _, a = call("POST", "/api/gifts/analyze", {"photoKeys": [], "note": "mixer"})
    _, created = call("POST", "/api/gifts", {"items": a["items"], "giverName": "Chachi"})
    assert created["gifts"][0]["status"] == "keep"
    assert created["home"] and created["home"][0]["action"] == "sell"

    # A cheap dinner set first, then a better one: the first one is moved out, with the reason
    cheap = {"name": "Cello dinner set", "itemType": "dinner_set", "category": "dinnerware", "pieces": 24, "priceMin": 2000, "priceMax": 3000, "condition": "sealed"}
    good = dict(cheap, name="Borosil dinner set", pieces=36, priceMin=5000, priceMax=7000)
    _, c1 = call("POST", "/api/gifts", {"items": [cheap], "giverName": "Rohan"})
    assert c1["gifts"][0]["status"] == "keep"
    _, c2 = call("POST", "/api/gifts", {"items": [good], "giverName": "Bua ji"})
    assert c2["gifts"][0]["status"] == "keep"
    assert c2["changes"] and c2["changes"][0]["name"] == "Cello dinner set" and "Borosil" in c2["changes"][0]["why"]

    # Home suggestions appear on the dashboard and can be ticked off
    _, dash = call("GET", "/api/me")
    hid = dash["home"][0]["id"]
    call("POST", f"/api/home-items/{hid}/done", {"done": True})
    _, dash2 = call("GET", "/api/me")
    assert all(h["id"] != hid for h in dash2["home"])


def test_didi_answers_from_data():
    call("PUT", "/api/profile", {"city": "pune", "householdSize": 5})
    for note, giver in [("Prestige 5 litre cooker sealed", "Bua ji"), ("Hawkins 3 litre cooker sealed", "Rohan"),
                        ("Dyson hair dryer sealed", "Vikram")]:
        _, a = call("POST", "/api/gifts/analyze", {"photoKeys": [], "note": note})
        call("POST", "/api/gifts", {"items": a["items"], "giverName": giver})
    _, r1 = call("POST", "/api/agent", {"message": "मेरे pile में कितने cooker हैं, और कौन सा रख रहे हैं?"})
    assert "2 pressure cooker" in r1["reply"] and r1["engine"] == "rules"
    _, r2 = call("POST", "/api/agent", {"message": "What should I sell first, and for how much?"})
    assert "Dyson" in r2["reply"] and "OLX" in r2["reply"]
    _, r3 = call("POST", "/api/agent", {"message": "पुराना mixer कहाँ दान करूँ?"})
    assert "Goonj" in r3["reply"] or "Share" in r3["reply"]
