"""M1: cases, search and history."""


def test_tc_case_01_create_case(investigator):
    case = investigator.new_case(case_no="2026/014", title="Shop robbery", case_date="2026-11-02",
                                 notes="Two witnesses")
    assert case["status"] == "open" and case["owner_name"] == "Ayesha Khan" and case["can_edit"]
    listed = investigator.get("/cases").json()["items"]
    assert listed[0]["case_no"] == "2026/014"
    again = investigator.post("/cases", {"case_no": "2026/014", "title": "x", "case_date": "2026-11-02"}, expect=409)
    assert again.json()["detail"] == "You already have a case with number 2026/014."


def test_two_investigators_may_use_the_same_case_number(investigator, other_investigator):
    investigator.new_case(case_no="SAME-1")
    other_investigator.new_case(case_no="SAME-1")


def test_tc_case_02_search_by_number_title_date_and_status(new_investigator):
    user = new_investigator("Searcher")
    for number, title, day, state in [
        ("LHR-01", "Bank robbery", "2026-10-01", "open"), ("LHR-02", "Street theft", "2026-10-15", "closed"),
        ("BWP-07", "Robbery at a fuel station", "2026-11-03", "in_review"), ("50%_OFF", "Fraud", "2026-11-04", "open"),
    ]:
        case = user.new_case(case_no=number, title=title, case_date=day)
        user.call("PATCH", f"/cases/{case['case_id']}", 200, json={"status": state})

    def found(**params):
        answer = user.get("/cases", params=params).json()
        assert answer["total"] == len(answer["items"])
        return {c["case_no"] for c in answer["items"]}

    assert found(search="lhr") == {"LHR-01", "LHR-02"}
    assert found(search="robbery") == {"LHR-01", "BWP-07"}
    assert found(search="2026-11-03") == {"BWP-07"}
    assert found(status="closed") == {"LHR-02"}
    assert found(search="robbery", status="open") == {"LHR-01"}
    assert found(date_from="2026-10-10", date_to="2026-11-03") == {"LHR-02", "BWP-07"}
    assert found(search="%") == {"50%_OFF"}  # typed characters are not wildcards
    assert found(search="nothing like this") == set()
    page = user.get("/cases", params={"page": 2, "page_size": 3}).json()
    assert page["total"] == 4 and len(page["items"]) == 1


def test_tc_case_03_timeline_shows_everything_in_order(investigator, generated, run_worker):
    case, sketches = generated["case_id"], generated["sketches"]
    investigator.post(f"/sketches/{sketches[0]['sketch_id']}/refine",
                      {"feature": "nose", "instruction": "make the nose thinner"}, 202)
    run_worker()
    investigator.post(f"/sketches/{sketches[1]['sketch_id']}/final", {"notes": "Witness agrees"})
    investigator.post(f"/cases/{case}/reports", expect=201)
    events = investigator.get(f"/cases/{case}/timeline").json()
    assert [e["kind"] for e in events] == ["case", "description", "sketch", "refinement", "final", "report"]
    assert [e["time"] for e in events] == sorted(e["time"] for e in events)
    assert events[1]["attribute_id"] == generated["attributes"]["attribute_id"]
    assert events[2]["title"] == "Versions 1 to 4 generated" and len(events[2]["sketch_ids"]) == 4
    assert events[3]["title"] == "Version 5, refined from version 1"
    assert "broad" in events[3]["text"] and "thin" in events[3]["text"]
    assert events[4]["text"] == "Witness agrees"


def test_deleting_hides_a_case_but_keeps_its_records(investigator, db):
    from app.models import Case
    case = investigator.new_case(case_no="DEL-1")
    investigator.call("DELETE", f"/cases/{case['case_id']}", 204)
    investigator.get(f"/cases/{case['case_id']}", expect=404)
    assert db.get(Case, case["case_id"]).deleted_at is not None
    investigator.new_case(case_no="DEL-1")  # the number may be used again


def test_bad_input_gives_one_readable_sentence(investigator):
    answer = investigator.post("/cases", {"case_no": "  ", "title": "x", "case_date": "2026-01-01"}, expect=422)
    assert answer.json()["detail"].startswith("Case no: ")
    answer = investigator.post("/cases", {"case_no": "1", "title": "x", "case_date": "yesterday"}, expect=422)
    assert answer.json()["detail"].startswith("Case date: ")
    investigator.get("/cases/999999", expect=404)
