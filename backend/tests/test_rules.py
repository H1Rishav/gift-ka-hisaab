import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import rules  # noqa: E402


def gift(gid, **kw):
    base = {"id": gid, "name": kw.get("name", gid), "itemType": "thing", "category": "decor", "condition": "sealed",
            "priceMin": 1000, "priceMax": 2000, "status": "unsorted"}
    base.update(kw)
    return base


def test_first_of_kind_is_kept():
    d = rules.decide_all([gift("a", itemType="wall_clock")])
    assert d["a"]["action"] == "keep"


def test_duplicate_kurti_with_three_at_home_goes_out():
    rooms = [{"analysis": {"area": "wardrobe", "itemsSeen": [{"itemType": "kurti", "category": "clothing", "colour": "Blue", "count": 3}],
                           "storage": [{"spot": "rail", "free": "none"}]}}]
    g = gift("k", itemType="kurti", category="clothing", colour="blue", priceMin=700, priceMax=1200, condition="new")
    d = rules.decide_all([g], rooms=rooms)
    assert d["k"]["action"] == "regift"
    assert any(r["code"] == "duplicate" for r in d["k"]["reasons"])


def test_cookers_for_joint_family_keep_5l_and_3l():
    gifts = [
        gift("c5", itemType="pressure_cooker", category="cookware", capacityLitres=5, priceMin=1800, priceMax=2600),
        gift("c3", itemType="pressure_cooker", category="cookware", capacityLitres=3, priceMin=1300, priceMax=1900),
        gift("c5b", itemType="pressure_cooker", category="cookware", capacityLitres=5, priceMin=3000, priceMax=4000),
    ]
    d = rules.decide_all(gifts, profile={"householdSize": 5})
    kept = sorted(k for k, v in d.items() if v["action"] == "keep")
    assert len(kept) == 2 and "c3" in kept
    assert any("Har litre" in n for n in d["c3"]["notes"])


def test_close_family_gift_is_never_sold():
    people = [{"id": "p1", "name": "Nani", "closeness": "close", "householdId": "h1"}]
    gifts = [gift("x1", itemType="microwave", category="kitchen_appliance", priceMin=9000, priceMax=12000, giverId="p1"),
             gift("x2", itemType="microwave", category="kitchen_appliance", priceMin=9000, priceMax=12000, giverId="p1")]
    d = rules.decide_all(gifts, people=people)
    actions = sorted(v["action"] for v in d.values())
    assert actions == ["keep", "regift"]


def test_expensive_sealed_duplicate_from_friend_is_sold():
    people = [{"id": "p2", "name": "Rohan", "closeness": "friend", "householdId": "h2"}]
    gifts = [gift("m1", itemType="microwave", category="kitchen_appliance", priceMin=9000, priceMax=12000),
             gift("m2", itemType="microwave", category="kitchen_appliance", priceMin=9000, priceMax=12000, giverId="p2")]
    d = rules.decide_all(gifts, people=people)
    assert sorted(v["action"] for v in d.values()) == ["keep", "sell"]


def test_cash_and_sweets_are_kept():
    d = rules.decide_all([gift("c", category="cash_voucher"), gift("s", category="sweets_food", itemType="sweets_box")])
    assert d["c"]["action"] == "keep" and d["s"]["action"] == "keep"


def test_spare_space_keeps_durable_extra():
    rooms = [{"analysis": {"area": "kitchen", "storage": [{"spot": "top shelf", "free": "plenty"}, {"spot": "cabinet", "free": "none"}]},
              "answers": {"space": "plenty"}}]
    gifts = [gift("a", itemType="mixer_grinder", category="kitchen_appliance", priceMin=3000, priceMax=4000),
             gift("b", itemType="mixer_grinder", category="kitchen_appliance", priceMin=3000, priceMax=4000)]
    d = rules.decide_all(gifts, rooms=rooms)
    assert all(v["action"] == "keep" for v in d.values())
    assert any(r["code"] == "spare_space" for v in d.values() for r in v["reasons"])


def test_manual_choice_is_respected():
    g = gift("m", itemType="wall_clock", status="donate", decision={"action": "donate", "manual": True})
    assert "m" not in rules.decide_all([g])


def test_event_never_returns_gift_to_giver_family():
    people = [{"id": "bua", "name": "Bua ji", "householdId": "hb", "closeness": "family"},
              {"id": "mausi", "name": "Mausi ji", "householdId": "hm", "closeness": "family"}]
    gifts = [gift("from_bua", itemType="dinner_set", category="dinnerware", giverId="bua", status="regift"),
             gift("from_mausi", itemType="casserole_set", category="dinnerware", giverId="mausi", status="regift")]
    event = {"id": "e1", "title": "Griha pravesh", "type": "griha_pravesh", "hostPersonId": "mausi", "hostName": "Mausi ji"}
    res = rules.suggest_for_event(event, {}, gifts, people)
    assert [p["giftId"] for p in res["picks"]] == ["from_bua"]
    assert res["skipped"][0]["giftId"] == "from_mausi"

    res2 = rules.suggest_for_event(event, {"attendingHouseholds": ["hb"]}, gifts, people)
    assert res2["picks"] == [] and res2["message"]


def test_event_skips_item_type_already_given_to_that_family():
    people = [{"id": "mausi", "name": "Mausi ji", "householdId": "hm"}]
    gifts = [gift("old", itemType="dinner_set", category="dinnerware", status="given", givenTo={"householdId": "hm"}),
             gift("new", itemType="dinner_set", category="dinnerware", status="regift")]
    event = {"id": "e2", "title": "Diwali", "type": "festival", "hostPersonId": "mausi"}
    res = rules.suggest_for_event(event, {}, gifts, people)
    assert res["picks"] == [] and res["skipped"][0]["why"].startswith("Yeh unhe pehle")


def test_rupees_format():
    assert rules.rupees(1234567) == "12,34,567"
    assert rules.rupees(950) == "950"


def test_mixed_space_counts_as_some():
    rooms = [{"analysis": {"area": "kitchen", "storage": [{"spot": "a", "free": "plenty"}, {"spot": "b", "free": "none"}]}}]
    assert rules.area_space(rooms) == {"kitchen": "some"}


def test_better_dinner_set_takes_the_keep_spot():
    cheap = gift("cello", name="Cello dinner set", itemType="dinner_set", category="dinnerware", pieces=24, priceMin=2000, priceMax=3000)
    good = gift("borosil", name="Borosil dinner set", itemType="dinner_set", category="dinnerware", pieces=36, priceMin=5000, priceMax=7000)
    d = rules.decide_all([cheap, good])
    assert d["borosil"]["action"] == "keep" and d["cello"]["action"] != "keep"
    assert "Borosil dinner set rakh rahe hain" in d["cello"]["reasons"][-2]["text"] or any(
        "Borosil" in r["text"] for r in d["cello"]["reasons"])


def test_new_gift_replaces_old_thing_at_home():
    rooms = [{"name": "Kitchen", "analysis": {"area": "kitchen", "itemsSeen": [
        {"itemType": "mixer_grinder", "name": "Purana mixer", "category": "kitchen_appliance", "count": 1, "condition": "old"}]}}]
    g = gift("mx", name="Bajaj mixer", itemType="mixer_grinder", category="kitchen_appliance", priceMin=3000, priceMax=4500)
    res = rules.plan([g], rooms=rooms)
    assert res["decisions"]["mx"]["action"] == "keep"
    assert res["decisions"]["mx"]["reasons"][0]["code"] == "upgrade"
    assert res["home"] and res["home"][0]["action"] == "sell" and res["home"][0]["giftId"] == "mx"


def test_good_thing_at_home_makes_gift_extra():
    rooms = [{"name": "Kitchen", "analysis": {"area": "kitchen", "itemsSeen": [
        {"itemType": "mixer_grinder", "name": "Mixer", "category": "kitchen_appliance", "count": 1, "condition": "good"}]}}]
    g = gift("mx", itemType="mixer_grinder", category="kitchen_appliance", priceMin=3000, priceMax=4500)
    res = rules.plan([g], rooms=rooms)
    assert res["decisions"]["mx"]["action"] != "keep" and not res["home"]
    assert "pehle se 1" in res["decisions"]["mx"]["reasons"][0]["text"]


def test_quantity_counts_towards_need():
    a = gift("a", itemType="towel_set", category="home_linen", quantity=3, priceMin=500, priceMax=900)
    b = gift("b", itemType="towel_set", category="home_linen", quantity=2, priceMin=500, priceMax=900)
    d = rules.decide_all([a, b])  # need 3 towel sets: the 3-pack covers it
    assert sorted(v["action"] for v in d.values()) == ["keep", "regift"]


def test_guess_relation():
    assert rules.guess_relation("Bua ji") == ("bua", "family")
    assert rules.guess_relation("Nani") == ("nani", "close")
    assert rules.guess_relation("Office boss Mehta") == ("office", "colleague")
    assert rules.guess_relation("Rohan") == ("", "")


def test_essentials_kept_even_without_space():
    from app import rules as r
    rooms = [{"name": "Kitchen", "answers": {"space": "none"}, "analysis": {"area": "kitchen", "itemsSeen": []}}]
    kettle = gift("k", itemType="electric_kettle", category="kitchen_appliance", priceMin=1200, priceMax=2000)
    clock = gift("c", itemType="showpiece", category="kitchen_appliance", priceMin=500, priceMax=900)
    d = r.decide_all([kettle, clock], rooms=rooms)
    assert d["k"]["action"] == "keep" and d["c"]["action"] != "keep"


def test_category_never_used_as_item_type():
    from app.ai import clean_item, match_person
    assert clean_item({"itemType": "cookware", "name": "Prestige pressure cooker 5 L"})["itemType"] == "pressure_cooker"
    assert clean_item({"itemType": "dinnerware", "name": "set of 6 whiskey glasses"})["itemType"] == "glass_set"
    people = [{"id": "r", "name": "Rohan"}, {"id": "b", "name": "Bua ji"}]
    assert match_person("Kunal", people) == "" and match_person("बुआ जी", people) == "b"


def test_room_description_counts():
    from app.ai import merge_said_items
    a = merge_said_items({"itemsSeen": [{"itemType": "pressure_cooker", "name": "Cooker", "count": 1, "condition": "good"}]},
                         "एक पुराना तीन litre का cooker है जो घिस गया है, और एक पुराना mixer है। ऊपर की shelf खाली है।")
    assert a["itemsSeen"][0]["condition"] == "worn"
    assert any(i["itemType"] == "mixer_grinder" for i in a["itemsSeen"]) and a["spaceSaid"] == "some"


def test_only_useful_questions():
    from app.services import useful_question
    assert not useful_question({"field": "capacityLitres"}, {"itemType": "mixer_grinder"})
    assert useful_question({"field": "capacityLitres"}, {"itemType": "pressure_cooker"})
    assert not useful_question({"field": "capacityLitres"}, {"itemType": "electric_kettle"})
    assert useful_question({"field": "pieces"}, {"itemType": "dinner_set"})


def test_sealed_luxury_gift_suggested_for_sale():
    dyson = gift("d", name="Dyson hair dryer", itemType="hair_dryer", category="personal_care", brand="Dyson",
                 priceMin=28000, priceMax=40000, condition="sealed")
    d = rules.decide_all([dyson])
    assert d["d"]["action"] == "sell" and d["d"]["summary"].startswith("Arey, Dyson")
