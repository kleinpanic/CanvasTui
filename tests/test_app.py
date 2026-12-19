"""Drive the Textual app headlessly with canned data (no network)."""

import asyncio


def _fake_data(ct):
    items = [
        {
            "key": "7:99:assignment",
            "ptype": "assignment",
            "title": "Lab report",
            "course_code": "BIO 101",
            "course_name": "Biology",
            "due_at": "",
            "due_rel": "",
            "due_iso": "",
            "url": "https://canvas.example.edu/courses/7/assignments/99",
            "course_id": 7,
            "plannable_id": 99,
            "points": 10,
            "status_flags": [],
            "raw_plannable": {},
        },
        {
            "key": "8:1:quiz",
            "ptype": "quiz",
            "title": "Quiz 1",
            "course_code": "CHEM 2",
            "course_name": "Chemistry",
            "due_at": "",
            "due_rel": "",
            "due_iso": "",
            "url": "https://canvas.example.edu/courses/8/quizzes/1",
            "course_id": 8,
            "plannable_id": 1,
            "points": None,
            "status_flags": [],
            "raw_plannable": {},
        },
    ]
    return {7: ("BIO 101", "Biology"), 8: ("CHEM 2", "Chemistry")}, items, []


def test_filter_prompt_applies_result(ct, monkeypatch):
    monkeypatch.setattr(ct, "_fetch_all_data_sync", lambda: _fake_data(ct))
    monkeypatch.setattr(ct, "STATE", {"visibility": {}, "cache_items": [], "pomo_end_ts": None})

    async def run():
        app = ct.CanvasTUI()
        async with app.run_test() as pilot:
            for _ in range(50):
                await pilot.pause(0.05)
                if len(app.items) == 2 and not isinstance(app.screen, ct.LoadingScreen):
                    break
            assert len(app.items) == 2
            assert app.table.row_count == 2

            await pilot.press("slash")
            assert isinstance(app.screen, ct.InputPrompt)
            await pilot.press(*"chem")
            await pilot.press("enter")
            await pilot.pause(0.1)
            assert not isinstance(app.screen, ct.InputPrompt)
            assert app.table.row_count == 1
            assert [it["title"] for it in app._visible_items()] == ["Quiz 1"]

    asyncio.run(run())
