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
    assert any("per litre" in n for n in d["c3"]["notes"])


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
