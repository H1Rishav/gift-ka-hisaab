"""The decisions. Code decides; the AI only describes items and phrases things.

decide_all()          keep / regift / sell / donate for every gift in the pile
suggest_for_event()   which gift from the pile to take to an event
value_notes()         rupees per litre / per piece for comparable items
"""
import re

from . import catalog

ALIASES = {
    "mixie": "mixer_grinder",
    "mixer": "mixer_grinder",
    "mixer_grinder_set": "mixer_grinder",
    "cooker": "pressure_cooker",
    "pressure_cooker_set": "pressure_cooker",
    "dinnerset": "dinner_set",
    "dinner_set_set": "dinner_set",
    "bed_sheet": "bedsheet",
    "bedsheet_set": "bedsheet",
    "kettle": "electric_kettle",
    "dryer": "hair_dryer",
    "hairdryer": "hair_dryer",
    "clock": "wall_clock",
    "frame": "photo_frame",
    "lamp": "table_lamp",
    "sari": "saree",
}

ACTIVE = {"unsorted", "keep", "regift", "sell", "donate"}
DURABLE = {"kitchen_appliance", "cookware", "dinnerware", "home_linen", "decor", "electronics"}
AREA_LABEL = {"kitchen": "Kitchen", "wardrobe": "Almirah", "living": "Living room", "store": "Store room", "bathroom": "Bathroom"}


def norm_type(value):
    t = re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")
    return ALIASES.get(t, t) or "item"


def rupees(n):
    n = int(round(n or 0))
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def price_mid(gift):
    lo, hi = gift.get("priceMin"), gift.get("priceMax")
    if lo and hi:
        return (float(lo) + float(hi)) / 2
    if lo or hi:
        return float(lo or hi)
    guide = catalog.PRICE_GUIDE.get(norm_type(gift.get("itemType")))
    return (guide[0] + guide[1]) / 2 if guide else 1000.0


def group_key(gift):
    t = norm_type(gift.get("itemType") or gift.get("name"))
    if gift.get("category") == "clothing" and gift.get("colour"):
        return f"{t}:{gift['colour'].strip().lower()}"
    return t


def household_size(profile):
    try:
        return max(1, int((profile or {}).get("householdSize") or 2))
    except (TypeError, ValueError):
        return 2


def owned_counts(rooms):
    counts = {}
    for room in rooms or []:
        for item in (room.get("analysis") or {}).get("itemsSeen", []) or []:
            t = norm_type(item.get("itemType") or item.get("name"))
            key = f"{t}:{item['colour'].strip().lower()}" if item.get("colour") and item.get("category") == "clothing" else t
            try:
                n = int(item.get("count") or 1)
            except (TypeError, ValueError):
                n = 1
            counts[key] = counts.get(key, 0) + max(0, n)
    return counts


def area_space(rooms):
    """Free space per home area: none / some / plenty.

    The couple's own answer wins. Otherwise the spots the AI saw are combined:
    all plenty -> plenty, all none -> none, a mix -> some.
    """
    space = {}
    for room in rooms or []:
        analysis = room.get("analysis") or {}
        area = analysis.get("area") or room.get("area")
        if not area:
            continue
        override = (room.get("answers") or {}).get("space")
        if override in ("none", "some", "plenty"):
            space[area] = override
            continue
        seen = {spot.get("free") for spot in analysis.get("storage", []) or []} & {"none", "some", "plenty"}
        if not seen:
            continue
        combined = seen.pop() if len(seen) == 1 else "some"
        if area in space and space[area] != combined:
            combined = "some"
        space[area] = combined
    return space


def _people_map(people):
    return {p["id"]: p for p in people or [] if p.get("id")}


def _giver(gift, people_by_id):
    return people_by_id.get(gift.get("giverId")) or {"name": gift.get("giverName") or "", "closeness": gift.get("giverCloseness") or "other"}


def _r(code, text):
    return {"code": code, "text": text}


def value_notes(items):
    """Compare comparable items by rupees per litre or per piece."""
    notes = []
    with_cap = [g for g in items if g.get("capacityLitres")]
    if len(with_cap) >= 2:
        rated = sorted(((price_mid(g) / float(g["capacityLitres"]), g) for g in with_cap), key=lambda x: x[0])
        best, worst = rated[0], rated[-1]
        if best[1] is not worst[1]:
            notes.append(
                f"{best[1].get('name')} ({float(best[1]['capacityLitres']):g} L) ~₹{rupees(best[0])} per litre vs "
                f"{worst[1].get('name')} ({float(worst[1]['capacityLitres']):g} L) ~₹{rupees(worst[0])} per litre. Mehenga matlab behtar nahi!"
            )
    with_pieces = [g for g in items if g.get("pieces") and int(g["pieces"]) > 1]
    if len(with_pieces) >= 2:
        rated = sorted(((price_mid(g) / int(g["pieces"]), g) for g in with_pieces), key=lambda x: x[0])
        best, worst = rated[0], rated[-1]
        if best[1] is not worst[1]:
            notes.append(
                f"{best[1].get('name')} gives {best[1]['pieces']} pieces at ~₹{rupees(best[0])} each vs "
                f"~₹{rupees(worst[0])} each for {worst[1].get('name')}."
            )
    return notes


def _keep_score(gift, profile, people_by_id):
    score = 0.0
    needs = {norm_type(n) for n in (profile or {}).get("needs", [])}
    if norm_type(gift.get("itemType")) in needs:
        score += 3
    if gift.get("condition") in ("sealed", "new"):
        score += 1
    if _giver(gift, people_by_id).get("closeness") == "close":
        score += 2
    # Value for money, not price: a cheaper item that gives more litres or pieces wins.
    cap, pieces = gift.get("capacityLitres"), gift.get("pieces")
    if cap:
        score += min(3.0, 1000.0 / max(1.0, price_mid(gift) / float(cap)))
    elif pieces and int(pieces) > 1:
        score += min(2.0, 200.0 / max(1.0, price_mid(gift) / int(pieces)))
    return score


def _dispose(gift, giver, reasons):
    mid = price_mid(gift)
    category = gift.get("category") or "other"
    new = gift.get("condition") in ("sealed", "new", None, "")
    name = gift.get("name") or "Yeh gift"
    if giver.get("closeness") == "close" and giver.get("name"):
        reasons.append(_r("close_giver", f"{giver['name']} close family hain, bechna awkward hoga. Family circle ke bahar aage do."))
        return "regift"
    if category in ("clothing", "home_linen", "toys"):
        if new:
            reasons.append(_r("clothes_new", "Naya hai, kisi function mein aage de sakte ho."))
            return "regift"
        reasons.append(_r("clothes_used", "Kisi zaroorat-mand ke kaam aayega. Daan kar do."))
        return "donate"
    if mid >= 8000 and new:
        reasons.append(_r("high_resale", f"Sealed aur mehenga hai (~₹{rupees(mid)}). Bechne pe acche paise milenge."))
        return "sell"
    if mid < 500:
        reasons.append(_r("low_value", f"Chhota gift hai (~₹{rupees(mid)}). Daan karna sabse kaam ka."))
        return "donate"
    reasons.append(_r("good_regift", f"{name} achhi condition mein hai. Agle function ke liye perfect."))
    return "regift"


def decide_all(gifts, profile=None, rooms=None, people=None):
    """Return {gift_id: decision} for every active gift without a manual choice."""
    people_by_id = _people_map(people)
    owned = owned_counts(rooms)
    space = area_space(rooms)
    hh = household_size(profile)
    needs = {norm_type(n) for n in (profile or {}).get("needs", [])}
    decisions = {}

    active = [g for g in gifts if g.get("status", "unsorted") in ACTIVE]
    groups = {}
    for g in active:
        groups.setdefault(group_key(g), []).append(g)

    for key, items in groups.items():
        manual = [g for g in items if (g.get("decision") or {}).get("manual")]
        auto = [g for g in items if g not in manual]
        if not auto:
            continue
        sample = auto[0]
        t = norm_type(sample.get("itemType"))
        category = sample.get("category") or "other"
        area = catalog.CATEGORY_AREA.get(category)
        free = space.get(area) if area else None
        total = len(items) + owned.get(key, 0)
        notes = value_notes(items)

        # Things that are never "extra".
        if category in ("cash_voucher", "jewellery", "sweets_food"):
            for g in auto:
                code, text = {
                    "cash_voucher": ("cash", "Cash ya voucher hai. Isko sort nahi, use karte hain!"),
                    "jewellery": ("jewellery", "Jewellery/silver hai. Locker mein rakho, Masi ki nazar se door."),
                    "sweets_food": ("sweets", "Mithai hai. Is hafte baant do, rakhne se kharab hogi."),
                }[category]
                decisions[g["id"]] = {"action": "keep", "reasons": [_r(code, text)], "notes": []}
            continue

        need = catalog.NEED_COUNT.get(t, 1)
        if t == "pressure_cooker":
            sizes = catalog.COOKER_SIZES.get(min(hh, 6), [5])
            need = len(sizes)
        kept_manual = sum(1 for g in manual if g["decision"].get("action") == "keep")
        slots = max(0, need - owned.get(key, 0) - kept_manual)

        if t == "pressure_cooker" and any(g.get("capacityLitres") for g in auto):
            sizes = list(catalog.COOKER_SIZES.get(min(hh, 6), [5]))
            ranked, rest = [], list(auto)
            for size in sizes:
                if not rest:
                    break
                best = min(rest, key=lambda g: (abs(float(g.get("capacityLitres") or 99) - size), -_keep_score(g, profile, people_by_id)))
                ranked.append(best)
                rest.remove(best)
            ranked += sorted(rest, key=lambda g: -_keep_score(g, profile, people_by_id))
            size_text = " + ".join(f"{s} L" for s in sizes)
            size_reason = _r("cooker_size", f"{hh} logon ke ghar ke liye {size_text} cooker sahi rehta hai.")
        else:
            ranked = sorted(auto, key=lambda g: -_keep_score(g, profile, people_by_id))
            size_reason = None
            sizes = []

        for i, g in enumerate(ranked):
            reasons = []
            giver = _giver(g, people_by_id)
            if size_reason and (i >= slots or float(g.get("capacityLitres") or 0) in [float(x) for x in sizes]):
                reasons.append(size_reason)
            if i < slots:
                if norm_type(g.get("itemType")) in needs:
                    reasons.append(_r("needed", "Ghar mein abhi nahi hai. Kaam aayega!"))
                elif total <= 1:
                    reasons.append(_r("first_of_kind", f"Pehla {g.get('name') or 'item'} hai. Rakh lo."))
                else:
                    reasons.append(_r("best_of_group", "Is group mein yeh sabse kaam ka hai. Yeh rakho."))
                if free == "none" and price_mid(g) < 3000 and norm_type(g.get("itemType")) not in needs:
                    reasons.append(_r("no_space", f"{AREA_LABEL.get(area, 'Ghar')} mein jagah nahi bachi."))
                    action = _dispose(g, giver, reasons)
                else:
                    action = "keep"
            else:
                have = owned.get(key, 0)
                enough = need if need < 99 else 1
                text = (f"Ghar mein ab {total} ho jayenge ({have} pehle se + {len(items)} gift). {enough} kaafi hai." if have
                        else f"{len(items)} aa gaye hain, {enough} kaafi hai.")
                reasons.append(_r("duplicate", text))
                if free == "plenty" and category in DURABLE and price_mid(g) >= 1000:
                    reasons.append(_r("spare_space", f"{AREA_LABEL.get(area, 'Ghar')} mein jagah hai. Spare rakh lo, ya agle function mein aage do."))
                    action = "keep"
                else:
                    action = _dispose(g, giver, reasons)
            decisions[g["id"]] = {"action": action, "reasons": reasons, "notes": notes}
    return decisions


# ---------------------------------------------------------------- events

def _household_of(person_id, people_by_id):
    p = people_by_id.get(person_id)
    return p.get("householdId") if p else None


def event_exclusions(event, answers, people, gifts):
    """Households and people who must never see their own gift come back."""
    people_by_id = _people_map(people)
    households = set(answers.get("attendingHouseholds") or [])
    persons = set(answers.get("attendingPeople") or [])
    if event.get("hostHouseholdId"):
        households.add(event["hostHouseholdId"])
    if event.get("hostPersonId"):
        persons.add(event["hostPersonId"])
        hh = _household_of(event["hostPersonId"], people_by_id)
        if hh:
            households.add(hh)
    for pid in list(persons):
        hh = _household_of(pid, people_by_id)
        if hh:
            households.add(hh)
    already_given = set()
    for g in gifts:
        to = g.get("givenTo") or {}
        if to.get("householdId") and to["householdId"] in households:
            already_given.add(norm_type(g.get("itemType")))
    return households, persons, already_given


def suggest_for_event(event, answers, gifts, people, top=3):
    people_by_id = _people_map(people)
    households, persons, already_given = event_exclusions(event, answers, people, gifts)
    etype = event.get("type") or "other"
    fit = list(catalog.EVENT_FIT.get(etype, catalog.EVENT_FIT["other"]))
    fit += event.get("giftCategories") or []
    closeness = answers.get("closeness") or event.get("closeness") or "family"
    lo, hi = catalog.CLOSENESS_BUDGET.get(closeness, catalog.CLOSENESS_BUDGET["other"])
    if answers.get("budgetMax"):
        hi = float(answers["budgetMax"])
        lo = min(lo, hi / 2)
    host_size = answers.get("hostSize") or "3-4"
    host_name = event.get("hostName") or "host"

    scored, skipped = [], []
    for g in gifts:
        status = g.get("status", "unsorted")
        decided = (g.get("decision") or {}).get("action")
        if g.get("givenTo") or status not in ("regift", "unsorted", "keep"):
            continue
        if status == "keep" and decided != "regift":
            continue
        giver = _giver(g, people_by_id)
        giver_hh = _household_of(g.get("giverId"), people_by_id)
        if g.get("giverId") in persons or (giver_hh and giver_hh in households):
            skipped.append({"giftId": g["id"], "name": g.get("name"), "why": f"{giver.get('name') or 'Giver'} wahan honge. Pakde jaoge!"})
            continue
        if norm_type(g.get("itemType")) in already_given:
            skipped.append({"giftId": g["id"], "name": g.get("name"), "why": "Yeh unhe pehle bhi de chuke ho."})
            continue
        mid = price_mid(g)
        score, why = 0.0, []
        if status == "regift" or decided == "regift":
            score += 1
        if (g.get("category") or "other") in fit:
            score += 3
            why.append(f"{event.get('title') or 'Is occasion'} ke liye sahi cheez hai.")
        if lo <= mid <= hi:
            score += 2
            why.append(f"Budget mein fit (~₹{rupees(mid)}).")
        elif mid > hi:
            score += 0.5
            why.append(f"Thoda mehenga hai (~₹{rupees(mid)}), par impression pakka.")
        else:
            score -= 1
        if g.get("condition") == "sealed":
            score += 1
            why.append("Sealed pack hai, bilkul naya dikhega.")
        cap = g.get("capacityLitres")
        if cap:
            big = float(cap) >= 5
            if (host_size == "5+" and big) or (host_size == "1-2" and not big):
                score += 1
                why.append(f"Unke ghar ke size ke hisaab se {float(cap):g} L sahi hai.")
        if giver.get("name"):
            why.append(f"{giver['name']} ne diya tha, woh wahan nahi honge. Safe!")
        scored.append((score, g, why))

    scored.sort(key=lambda x: -x[0])
    picks = [
        {"giftId": g["id"], "name": g.get("name"), "photoKey": g.get("photoKey"), "score": round(s, 1), "why": why}
        for s, g, why in scored[:top]
    ]
    message = None
    if answers.get("celebrate") is False:
        message = "Aap yeh tyohaar nahi manate. Chhota sa sweets box bhi kaafi hai, pressure mat lo!"
    elif not picks:
        message = f"Pile mein {host_name} ke liye koi safe gift nahi mila. Pehle pile sort karo ya naye gifts add karo."
    return {"picks": picks, "skipped": skipped[:6], "message": message}
