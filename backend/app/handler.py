"""Lambda entry point (function URL, payload format 2.0) and the URL routes."""
import base64
import json
import logging
import re
import traceback
from urllib.parse import parse_qs

from . import agent, catalog, config, quotes, services, voice
from .ai import AIError
from .auth import AuthError, user_from_headers

log = logging.getLogger()
log.setLevel(logging.INFO)

ROUTES = []


def route(method, pattern, public=False):
    regex = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern) + "$")

    def wrap(fn):
        ROUTES.append((method, regex, fn, public))
        return fn

    return wrap


# ------------------------------------------------------------------ public

@route("GET", "/api/health", public=True)
def health(req):
    s = config.settings
    return {"ok": True, "ai": s.ai_mode, "auth": s.auth_mode, "store": s.store_mode, "model": s.model_id if s.is_aws_ai else None}


@route("GET", "/api/fun", public=True)
def fun(req):
    return {"login": quotes.login_lines(), "loading": quotes.LOADING, "cities": catalog.CITY_LABELS,
            "categories": catalog.CATEGORY_LABELS}


# ------------------------------------------------------------------ profile

@route("GET", "/api/me")
def me(req):
    return services.dashboard(req["uid"], req["email"])


@route("PUT", "/api/profile")
def profile(req):
    return services.save_profile(req["uid"], req["body"])


@route("POST", "/api/uploads")
def uploads(req):
    b = req["body"]
    return services.upload_link(req["uid"], b.get("kind", "photo"), b.get("contentType", "image/jpeg"))


# ------------------------------------------------------------------ gifts

@route("POST", "/api/gifts/analyze")
def gifts_analyze(req):
    b = req["body"]
    return services.analyze_gift(req["uid"], b.get("photoKeys") or [], b.get("note", ""))


@route("POST", "/api/gifts/describe")
def gifts_describe(req):
    b = req["body"]
    return services.describe_gift(req["uid"], b.get("text", ""), b.get("photoKeys") or [])


@route("POST", "/api/gifts/answer")
def gifts_answer(req):
    b = req["body"]
    return services.answer_question(req["uid"], b.get("field", ""), b.get("question", ""), b.get("text", ""))


@route("POST", "/api/gifts/dictation")
def gifts_dictation(req):
    return services.parse_dictation(req["uid"], req["body"].get("text", ""))


@route("GET", "/api/gifts")
def gifts_list(req):
    return {"gifts": services.list_gifts(req["uid"])}


@route("POST", "/api/gifts")
def gifts_create(req):
    return services.create_gifts(req["uid"], req["body"])


@route("GET", "/api/gifts/{gid}")
def gift_get(req, gid):
    gift = services._view(services.get_gift(req["uid"], gid))
    people = {p["id"]: p for p in services.list_people(req["uid"])}
    gift["giver"] = people.get(gift.get("giverId"))
    return gift


@route("PATCH", "/api/gifts/{gid}")
def gift_patch(req, gid):
    return services.update_gift(req["uid"], gid, req["body"])


@route("DELETE", "/api/gifts/{gid}")
def gift_delete(req, gid):
    return services.delete_gift(req["uid"], gid)


@route("POST", "/api/gifts/{gid}/listing")
def gift_listing(req, gid):
    return services.listing(req["uid"], gid)


@route("GET", "/api/gifts/{gid}/donate")
def gift_donate(req, gid):
    return services.donate_options(req["uid"], gid=gid)


@route("GET", "/api/donate")
def donate(req):
    return services.donate_options(req["uid"], category=(req["query"].get("category") or ["other"])[0])


@route("POST", "/api/home-items/{hid}/done")
def home_item_done(req, hid):
    return services.home_item_done(req["uid"], hid, req["body"].get("done", True))


@route("POST", "/api/sort")
def sort(req):
    return services.sort_pile(req["uid"])


# ------------------------------------------------------------------ family

@route("GET", "/api/people")
def people(req):
    return {"people": services.list_people(req["uid"]), "households": services.list_households(req["uid"])}


@route("POST", "/api/people")
def people_save(req):
    return services.save_person(req["uid"], req["body"])


@route("DELETE", "/api/people/{pid}")
def people_delete(req, pid):
    return services.delete_person(req["uid"], pid)


@route("POST", "/api/households")
def households_save(req):
    return services.save_household(req["uid"], req["body"])


@route("DELETE", "/api/households/{hid}")
def households_delete(req, hid):
    return services.delete_household(req["uid"], hid)


# ------------------------------------------------------------------ rooms

@route("GET", "/api/rooms")
def rooms(req):
    return {"rooms": services.rooms_view(req["uid"])}


@route("POST", "/api/rooms/analyze")
def rooms_analyze(req):
    b = req["body"]
    return services.analyze_room(req["uid"], b.get("name", ""), b.get("photoKeys") or [], b.get("description", ""))


@route("POST", "/api/rooms")
def rooms_save(req):
    return services.save_room(req["uid"], req["body"])


@route("DELETE", "/api/rooms/{rid}")
def rooms_delete(req, rid):
    return services.delete_room(req["uid"], rid)


# ------------------------------------------------------------------ events

@route("GET", "/api/events")
def events(req):
    return {"events": services.list_events(req["uid"])}


@route("POST", "/api/events")
def events_save(req):
    return services.save_event(req["uid"], req["body"])


@route("GET", "/api/events/{eid}/questions")
def event_questions(req, eid):
    return services.event_questions(req["uid"], eid)


@route("POST", "/api/events/{eid}/suggest")
def event_suggest(req, eid):
    return services.suggest_for_event(req["uid"], eid, req["body"].get("answers") or {})


@route("POST", "/api/events/{eid}/give")
def event_give(req, eid):
    return services.give_gift(req["uid"], eid, req["body"].get("giftId", ""))


@route("DELETE", "/api/events/{eid}")
def event_delete(req, eid):
    return services.delete_event(req["uid"], eid)


# ------------------------------------------------------------------ voice + agent

@route("POST", "/api/voice/transcribe")
def transcribe(req):
    b = req["body"]
    return services.transcribe(req["uid"], b.get("key"), b.get("lang", "hi-IN"), b.get("audio"), b.get("format", "wav"))


@route("POST", "/api/voice/speak")
def speak(req):
    return {"speech": voice.speak(req["body"].get("text", ""))}


@route("POST", "/api/agent")
def agent_talk(req):
    b = req["body"]
    res = agent.run(req["uid"], b.get("message", ""))
    if b.get("speak"):
        try:
            res["speech"] = voice.speak(res["reply"])
        except Exception as exc:  # a voice failure should not lose the answer
            log.warning("Polly failed: %s", exc)
            res["speech"] = None
    return res


@route("DELETE", "/api/agent/history")
def agent_reset(req):
    return agent.reset_history(req["uid"])


# ------------------------------------------------------------------ dispatch

def _response(status, payload):
    headers = {"content-type": "application/json"}
    if config.settings.add_cors:
        headers.update({
            "access-control-allow-origin": "*",
            "access-control-allow-headers": "authorization,content-type",
            "access-control-allow-methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
        })
    return {"statusCode": status, "headers": headers, "body": json.dumps(payload, ensure_ascii=False, default=str)}


def dispatch(method, path, headers, body_text, query):
    if method == "OPTIONS":
        return _response(204, {})
    for m, regex, fn, public in ROUTES:
        match = regex.match(path)
        if not match or m != method:
            continue
        try:
            body = json.loads(body_text) if body_text else {}
            if not isinstance(body, dict):
                body = {}
        except json.JSONDecodeError:
            return _response(400, {"error": "Body must be JSON"})
        req = {"method": method, "path": path, "headers": headers, "body": body, "query": query, "uid": None, "email": ""}
        try:
            if not public:
                req["uid"], req["email"] = user_from_headers(headers)
            return _response(200, fn(req, **match.groupdict()))
        except AuthError as exc:
            return _response(401, {"error": str(exc)})
        except services.NotFound as exc:
            return _response(404, {"error": str(exc)})
        except (services.BadRequest, voice.VoiceError, AIError) as exc:
            return _response(400, {"error": str(exc)})
        except Exception as exc:
            log.error("Unhandled error on %s %s: %s\n%s", method, path, exc, traceback.format_exc())
            name = type(exc).__name__
            err = getattr(exc, "response", {}).get("Error", {}) if hasattr(exc, "response") else {}
            code, op = err.get("Code", ""), getattr(exc, "operation_name", "")
            detail = f"{name}" + (f" {code}" if code else "") + (f" on {op}" if op else "")
            hint = " (AWS permission missing: check the deploy guide)" if "AccessDenied" in detail or "AccessDenied" in str(exc) else ""
            return _response(500, {"error": f"Something broke: {detail}{hint}"})
    return _response(404, {"error": f"No route for {method} {path}"})


def lambda_handler(event, context):
    http = (event.get("requestContext") or {}).get("http") or {}
    method = http.get("method") or event.get("httpMethod") or "GET"
    path = event.get("rawPath") or event.get("path") or "/"
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    body = event.get("body") or ""
    if body and event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8", "replace")
    query = parse_qs(event.get("rawQueryString") or "")
    return dispatch(method, path, headers, body, query)
