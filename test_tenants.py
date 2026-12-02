import json
import base64
import hashlib
import hmac
from pathlib import Path

import pytest


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("MASTER_ADMIN_TOKEN", "master-admin")
    monkeypatch.setenv("KANSAI_CHANNEL_ACCESS_TOKEN", "kansai-token")
    monkeypatch.setenv("KANSAI_CHANNEL_SECRET", "kansai-secret")
    monkeypatch.setenv("KANSAI_ADMIN_TOKEN", "kansai-admin")
    monkeypatch.setenv("KANSAI_LIFF_ID", "kansai-liff")
    monkeypatch.setenv("KANSAI_LINE_CHANNEL_ID", "111")
    monkeypatch.setenv("KANSAI_PANEL_NAME", "関西")
    monkeypatch.setenv("KANSAI_SCHEDULE_ENABLED", "true")
    monkeypatch.setenv("KANSAI_CARTE_ENABLED", "false")
    monkeypatch.setenv("KANTO_CHANNEL_ACCESS_TOKEN", "kanto-token")
    monkeypatch.setenv("KANTO_CHANNEL_SECRET", "kanto-secret")
    monkeypatch.setenv("KANTO_ADMIN_TOKEN", "kanto-admin")
    monkeypatch.setenv("KANTO_CARTE_LIFF_ID", "kanto-carte")
    monkeypatch.setenv("KANTO_LINE_CHANNEL_ID", "222")
    monkeypatch.setenv("KANTO_PANEL_NAME", "関東")
    monkeypatch.setenv("KANTO_SCHEDULE_ENABLED", "false")
    monkeypatch.setenv("KANTO_CARTE_ENABLED", "true")

    import importlib
    import tenant_config
    import storage
    import app

    importlib.reload(tenant_config)
    importlib.reload(storage)
    importlib.reload(app)
    monkeypatch.setattr(storage, "BASE_DIR", tmp_path)
    return app.app.test_client(), storage, tmp_path


def test_feature_routes_are_tenant_scoped(client):
    http, _, _ = client
    assert http.get("/kansai/liff").status_code == 200
    assert http.get("/kansai/carte").status_code == 404
    assert http.get("/kanto/liff").status_code == 404
    assert http.get("/kanto/carte").status_code == 200


def test_carte_pages_embed_youtube_videos(client):
    http, _, _ = client
    student_html = http.get("/kanto/carte").get_data(as_text=True)

    import carte

    for html in (student_html, carte.ADMIN_HTML):
        assert 'id="videoDialog"' in html
        assert 'id="videoFrame"' in html
        assert "function youtubeId(url)" in html
        assert "www.youtube-nocookie.com/embed/" in html
        assert "playVideo(event,this.dataset.video)" in html
        assert "再生できない場合はYouTubeで開く" in html


def test_admin_page_keeps_tenant_in_links(client):
    http, _, _ = client
    response = http.get("/kansai/admin/panel?token=kansai-admin")
    assert response.status_code == 200
    assert "関西 管理画面" in response.get_data(as_text=True)
    assert "'/kansai/admin/" in response.get_data(as_text=True)


def test_shared_teacher_login_opens_all_admin_pages(client):
    http, _, _ = client
    secure = {"base_url": "https://localhost"}

    response = http.post(
        "/admin/login", data={"password": "master-admin"}, **secure
    )
    assert response.status_code == 302
    home = http.get("/admin", **secure)
    html = home.get_data(as_text=True)
    assert home.status_code == 200
    assert "/kansai/admin/panel" in html
    assert "/kanto/admin/panel" in html
    assert "/kanto/admin/carte" in html

    panel = http.get("/kansai/admin/panel", **secure)
    assert panel.status_code == 200
    assert "kansai-admin" not in panel.get_data(as_text=True)
    assert http.get("/kanto/admin/carte", **secure).status_code == 200


def test_shared_teacher_login_rejects_wrong_password(client):
    http, _, _ = client
    response = http.post(
        "/admin/login",
        data={"password": "wrong"},
        base_url="https://localhost",
    )
    assert response.status_code == 401


def test_teacher_can_add_custom_song_without_sheet_writer(client, monkeypatch):
    http, storage, tmp_path = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)

    import carte

    monkeypatch.setattr(carte, "load_materials", lambda force=False: [])
    response = http.post(
        "/admin/songs",
        data={
            "title": "新しい曲",
            "instrument": "ウクレレ",
            "kind": "弾き語り",
            "video": "https://youtu.be/example123",
        },
        **secure,
    )
    assert response.status_code == 302
    rows = json.loads(
        (Path(tmp_path) / "kanto_carte_custom_materials.json").read_text()
    )
    assert rows[0]["title"] == "新しい曲"
    assert rows[0]["id"] >= 1000000


def test_song_entry_rejects_duplicate_youtube_alias(client, monkeypatch):
    http, _, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)

    import carte

    monkeypatch.setattr(
        carte,
        "load_materials",
        lambda force=False: [{
            "id": 10,
            "title": "登録済み",
            "video": "https://www.youtube.com/watch?v=abc123",
        }],
    )
    response = http.post(
        "/admin/songs",
        data={"title": "別名", "video": "https://youtu.be/abc123"},
        **secure,
    )
    assert response.status_code == 400
    assert "同じ動画URL" in response.get_data(as_text=True)


def test_song_entry_allows_same_title_with_different_instrument_or_kind(client, monkeypatch):
    http, _, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)

    import carte

    existing = [{"id": 10, "title": "ハナミズキ", "instrument": "ギター", "kind": "弾き語り", "video": ""}]
    monkeypatch.setattr(carte, "load_materials", lambda force=False: existing)

    same = http.post(
        "/admin/songs",
        data={"title": "ハナミズキ", "instrument": "ギター", "kind": "弾き語り"},
        **secure,
    )
    assert same.status_code == 400
    assert "同じ曲名・楽器・形態" in same.get_data(as_text=True)

    other_instrument = http.post(
        "/admin/songs",
        data={"title": "ハナミズキ", "instrument": "ウクレレ", "kind": "弾き語り"},
        **secure,
    )
    assert other_instrument.status_code == 302

    other_kind = http.post(
        "/admin/songs",
        data={"title": "ハナミズキ", "instrument": "ギター", "kind": "ソロ弾き"},
        **secure,
    )
    assert other_kind.status_code == 302


def test_song_edit_rejects_change_into_existing_same_song():
    import carte

    materials = [
        {"id": 1, "title": "ハナミズキ", "instrument": "ギター", "kind": "弾き語り", "video": "", "active": True},
        {"id": 2, "title": "ハナミズキ", "instrument": "ウクレレ", "kind": "弾き語り", "video": "", "active": True},
    ]
    item, error = carte.update_material(
        2, {"title": "ハナミズキ", "instrument": "ギター", "kind": "弾き語り"}, "update", materials
    )
    assert item is None
    assert "同じ曲名・楽器・形態" in error


def test_teacher_song_entry_writes_to_google_sheet_when_configured(client, monkeypatch):
    http, _, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)

    import carte

    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_URL", "https://script.example/exec")
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_SECRET", "writer-secret")
    monkeypatch.setattr(carte, "load_materials", lambda force=False: [])

    sent = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True, "id": 430}

    def post(url, json, timeout):
        sent.update(url=url, payload=json, timeout=timeout)
        return Response()

    monkeypatch.setattr(carte.requests, "post", post)
    response = http.post(
        "/admin/songs",
        data={
            "title": "シートへ追加する曲",
            "instrument": "ウクレレ",
            "kind": "弾き語り",
            "artist": "歌手",
            "video": "https://youtu.be/new-sheet-song",
            "note": "メモ",
            "genre": "ポップス",
        },
        **secure,
    )

    assert response.status_code == 302
    assert sent["url"] == "https://script.example/exec"
    assert sent["timeout"] == 20
    assert sent["payload"]["secret"] == "writer-secret"
    assert sent["payload"]["genre"] == "ポップス"
    assert "Google+Sheet" in response.headers["Location"]


def test_next_lesson_summary_can_be_sent(client, monkeypatch):
    http, storage, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)

    import app
    import carte
    from flask import g

    monkeypatch.setattr(
        carte,
        "load_materials",
        lambda force=False: [{
            "id": 50,
            "title": "次回の曲",
            "artist": "",
            "video": "https://youtu.be/next123",
        }],
    )
    with http.application.test_request_context("/kanto/carte"):
        g.tenant = "kanto"
        storage.save_json(
            "carte:members", [{"user_id": "student-1", "display_name": "生徒A"}]
        )
        storage.save_json(
            "carte:progress",
            [{
                "user_id": "student-1",
                "display_name": "生徒A",
                "material_id": 50,
                "next_lesson": True,
                "student_note": "練習メモ",
            }],
        )

    sent = []
    monkeypatch.setattr(app, "push_text_message", lambda uid, text: sent.append((uid, text)))
    data = http.get("/kanto/admin/carte/next/data", **secure).get_json()
    assert data["groups"][0]["items"][0]["title"] == "次回の曲"

    response = http.post(
        "/kanto/admin/carte/next/send",
        json={"user_id": "student-1"},
        **secure,
    )
    assert response.status_code == 200
    assert sent[0][0] == "student-1"
    assert "次回の曲" in sent[0][1]


def test_teacher_can_create_recoverable_snapshot(client):
    http, _, tmp_path = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)
    response = http.post("/admin/maintenance/backup", **secure)
    assert response.status_code == 302
    path = Path(tmp_path) / "kanto_carte_backups.json"
    assert path.exists()
    snapshots = json.loads(path.read_text())
    assert snapshots[-1]["schedules"]["kansai"] is not None
    assert snapshots[-1]["carte"] is not None


def test_teacher_can_open_maintenance_status(client, monkeypatch):
    http, _, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)

    import maintenance

    monkeypatch.setattr(
        maintenance,
        "system_status",
        lambda: {
            "storage": {"ok": True, "backend": "upstash", "error": ""},
            "sheet": {"ok": True, "count": 429, "error": ""},
            "tenants": {
                "kansai": {
                    "line_configured": True,
                    "schedule_enabled": True,
                    "carte_enabled": False,
                },
                "kanto": {
                    "line_configured": True,
                    "schedule_enabled": False,
                    "carte_enabled": True,
                },
            },
            "keepalive": {"configured": False, "enabled": False},
            "backup": {"count": 1, "latest_at": "2026-08-16T00:00:00Z"},
        },
    )
    response = http.get("/admin/maintenance", **secure)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "429曲" in html
    assert "1世代" in html
    assert "関西 LINE" in html


def test_storage_is_isolated_by_tenant(client):
    http, storage, tmp_path = client
    with http.application.test_request_context("/kansai/liff"):
        from flask import g
        g.tenant = "kansai"
        storage.save_json("members", [{"user_id": "west"}])
    with http.application.test_request_context("/kanto/carte"):
        from flask import g
        g.tenant = "kanto"
        storage.save_json("members", [{"user_id": "east"}])

    assert json.loads((Path(tmp_path) / "members.json").read_text()) == [{"user_id": "west"}]
    assert json.loads((Path(tmp_path) / "kanto_members.json").read_text()) == [{"user_id": "east"}]


def test_carte_storage_is_shared_across_tenants(client):
    http, storage, tmp_path = client
    with http.application.test_request_context("/kansai/carte"):
        from flask import g
        g.tenant = "kansai"
        storage.save_json("carte:progress", [{"user_id": "shared"}])
    with http.application.test_request_context("/kanto/carte"):
        from flask import g
        g.tenant = "kanto"
        assert storage.load_json("carte:progress") == [{"user_id": "shared"}]

    assert (Path(tmp_path) / "kanto_carte_progress.json").exists()


def test_unknown_tenant_is_rejected(client):
    http, _, _ = client
    assert http.post("/webhook/unknown").status_code == 404


@pytest.mark.parametrize(
    ("tenant", "secret"),
    [("kansai", "kansai-secret"), ("kanto", "kanto-secret")],
)
def test_each_webhook_uses_its_own_secret(client, tenant, secret):
    http, _, _ = client
    body = b'{"events":[]}'
    signature = base64.b64encode(
        hmac.new(secret.encode(), body, hashlib.sha256).digest()
    ).decode()
    assert http.post(
        f"/webhook/{tenant}",
        data=body,
        headers={"X-Line-Signature": signature, "Content-Type": "application/json"},
    ).status_code == 200

    wrong = base64.b64encode(
        hmac.new(b"wrong-secret", body, hashlib.sha256).digest()
    ).decode()
    assert http.post(
        f"/webhook/{tenant}",
        data=body,
        headers={"X-Line-Signature": wrong, "Content-Type": "application/json"},
    ).status_code == 400


def test_song_edit_and_archive_keep_the_same_id(client, monkeypatch):
    http, _, _ = client
    import carte

    current = {
        "id": 430,
        "title": "元の曲名",
        "artist": "",
        "instrument": "ウクレレ",
        "kind": "弾き語り",
        "video": "",
        "note": "",
        "genre": "",
        "active": True,
        "source": "sheet",
    }
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_URL", "https://script.example/exec")
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_SECRET", "writer-secret")
    monkeypatch.setattr(
        carte,
        "load_materials",
        lambda force=False, include_inactive=False: [dict(current)],
    )
    payloads = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True, "id": 430}

    monkeypatch.setattr(
        carte.requests,
        "post",
        lambda url, json, timeout: (payloads.append(dict(json)) or Response()),
    )
    with http.application.test_request_context("/kanto/carte"):
        from flask import g

        g.tenant = "kanto"
        item, error = carte.update_material(
            430,
            {**current, "title": "変更後の曲名"},
            "update",
        )
        assert not error
        assert item["id"] == 430
        archived, error = carte.update_material(430, action="archive")
        assert not error
        assert archived["id"] == 430
        assert archived["active"] is False
    assert payloads[0]["action"] == "update"
    assert payloads[0]["id"] == 430
    assert payloads[1]["action"] == "archive"


def test_schedule_conflict_is_detected_across_regions(client):
    http, storage, _ = client
    from flask import g
    from lesson_operations import cross_tenant_conflicts

    with http.application.test_request_context("/kanto/admin/panel"):
        g.tenant = "kanto"
        storage.save_json(
            "assignment",
            [{"day": "2026-08-20", "time": "13:00", "end": "14:00", "name": "関東A"}],
        )
        g.tenant = "kansai"
        problems = cross_tenant_conflicts(
            "kansai",
            [{"day": "2026-08-20", "time": "13:30", "end": "14:30", "name": "関西B"}],
        )
    assert problems
    assert "関東" in problems[0]


def test_reminder_preview_targets_only_nonrespondents(client):
    http, storage, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)
    from flask import g

    with http.application.test_request_context("/kansai/admin/panel"):
        g.tenant = "kansai"
        storage.save_json(
            "members",
            [
                {"user_id": "answered", "display_name": "回答済み"},
                {"user_id": "waiting", "display_name": "未回答"},
            ],
        )
        storage.save_json(
            "votes",
            [{"user_id": "answered", "display_name": "回答済み", "candidate_index": 1}],
        )
        storage.save_json("schedule_targets", ["answered", "waiting"])
    page = http.get("/admin/reminders/kansai", **secure)
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "未回答" in html
    assert "未回答者リマインド（1人）" in html


def test_full_backup_can_be_restored_with_a_safety_copy(client):
    http, storage, tmp_path = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)
    from flask import g
    import maintenance

    with http.application.test_request_context("/kansai/admin/panel"):
        g.tenant = "kansai"
        storage.save_json("members", [{"user_id": "before"}])
        first = maintenance.save_snapshot()
        storage.save_json("members", [{"user_id": "after"}])
        result = maintenance.restore_snapshot(0)
        assert storage.load_json("members")[0]["user_id"] == "before"
    snapshots = json.loads((Path(tmp_path) / "kanto_carte_backups.json").read_text())
    assert len(snapshots) == 2
    assert result["restored_at"] == first["created_at"]


def test_student_carte_has_tap_summary_filters(client):
    http, _, _ = client
    html = http.get("/kanto/carte").get_data(as_text=True)
    assert "function renderSummary()" in html
    assert "function chooseSummary(value)" in html
    assert "次回" in html


def test_teacher_can_sync_each_region_to_google_calendar(client, monkeypatch):
    http, storage, tmp_path = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_URL", "https://script.example/exec")
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_SECRET", "writer-secret")

    from flask import g
    import lesson_operations

    with http.application.test_request_context("/kansai/admin/panel"):
        g.tenant = "kansai"
        storage.save_json(
            "assignment",
            [{
                "day": "2099-08-20",
                "time": "13:00",
                "end": "14:00",
                "name": "生徒A",
                "location": "梅田教室",
                "member_ids": ["student-a"],
            }],
        )

    sent = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            event = sent["payload"]["events"][0]
            return {
                "ok": True,
                "calendar_id": "kansai-calendar@example.com",
                "calendar_name": "Lesson 関西 日程",
                "created": 1,
                "updated": 0,
                "deleted": 0,
                "records": [{**event, "event_id": "event-1"}],
            }

    def post(url, json, timeout):
        sent.update(url=url, payload=json, timeout=timeout)
        return Response()

    monkeypatch.setattr(lesson_operations.requests, "post", post)
    response = http.post("/admin/calendar/kansai", **secure)
    assert response.status_code == 302
    assert sent["payload"]["action"] == "calendar_sync"
    assert sent["payload"]["tenant"] == "kansai"
    assert sent["payload"]["secret"] == "writer-secret"
    assert sent["payload"]["events"][0]["title"] == "【関西】レッスン：生徒A"
    assert sent["payload"]["events"][0]["start"].startswith("2099-08-20T13:00")

    state = json.loads((Path(tmp_path) / "calendar_sync.json").read_text())
    assert state["calendar_name"] == "Lesson 関西 日程"
    assert state["records"][0]["event_id"] == "event-1"

    page = http.get("/admin/calendar", **secure)
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "Lesson 関西 日程" in html
    assert "同期済み 1件" in html
    assert "Lesson 関東 日程" in html


def test_calendar_sync_deletes_removed_future_events(client, monkeypatch):
    http, storage, _ = client
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_URL", "https://script.example/exec")
    monkeypatch.setenv("REPERTOIRE_SHEET_WRITE_SECRET", "writer-secret")
    from flask import g
    import lesson_operations

    with http.application.test_request_context("/kansai/admin/panel"):
        g.tenant = "kansai"
        storage.save_json("assignment", [])
        storage.save_json(
            "calendar_sync",
            {
                "records": [{
                    "key": "old-key",
                    "event_id": "old-event",
                    "start": "2099-08-20T13:00:00+09:00",
                }]
            },
        )

    sent = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "ok": True,
                "calendar_name": "Lesson 関西 日程",
                "records": [],
                "deleted": 1,
            }

    monkeypatch.setattr(
        lesson_operations.requests,
        "post",
        lambda url, json, timeout: (sent.update(payload=json) or Response()),
    )
    result = lesson_operations.sync_calendar_schedule("kansai")
    assert result["ok"] is True
    assert result["deleted"] == 1
    assert sent["payload"]["delete_event_ids"] == ["old-event"]


def test_teacher_can_open_new_management_pages(client):
    http, _, _ = client
    secure = {"base_url": "https://localhost"}
    http.post("/admin/login", data={"password": "master-admin"}, **secure)
    for path, label in (
        ("/admin/automations", "自動通知"),
        ("/admin/lessons", "変更・キャンセル"),
        ("/admin/attendance?month=2026-08", "出欠・月謝"),
    ):
        response = http.get(path, **secure)
        assert response.status_code == 200
        assert label in response.get_data(as_text=True)


def test_automatic_tomorrow_reminder_is_not_sent_twice(client):
    _, storage, _ = client
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import lesson_operations

    with lesson_operations.tenant_scope("kansai"):
        storage.save_json(
            "members", [{"user_id": "student-1", "display_name": "生徒A"}]
        )
        storage.save_json(
            "assignment",
            [{
                "day": "2026-08-17",
                "time": "13:00",
                "end": "14:00",
                "name": "生徒A",
                "member_ids": ["student-1"],
            }],
        )
    sent = []
    now = datetime(2026, 8, 16, 18, 5, tzinfo=ZoneInfo("Asia/Tokyo"))
    lesson_operations.run_due_automations(lambda uid, text: sent.append((uid, text)), now=now)
    lesson_operations.run_due_automations(lambda uid, text: sent.append((uid, text)), now=now)
    assert [uid for uid, _ in sent] == ["student-1"]
    assert "明日のレッスン" in sent[0][1]


def test_lesson_reschedule_updates_attendance_and_cancel_keeps_history(client):
    _, storage, _ = client
    import lesson_operations

    with lesson_operations.tenant_scope("kansai"):
        storage.save_json(
            "members", [{"user_id": "student-1", "display_name": "生徒A"}]
        )
        storage.save_json(
            "assignment",
            [{
                "day": "2099-08-20",
                "time": "13:00",
                "end": "14:00",
                "name": "生徒A",
                "location": "梅田",
                "member_ids": ["student-1"],
            }],
        )
    lesson_id = lesson_operations.ensure_lesson_ids("kansai")[0]["lesson_id"]
    result = lesson_operations.update_lesson(
        "kansai",
        lesson_id,
        {"day": "2099-08-21", "time": "14:00", "end": "15:00", "location": "難波"},
        notify=False,
    )
    assert result["ok"] is True
    with lesson_operations.tenant_scope("kansai"):
        assert storage.load_json("assignment")[0]["day"] == "2099-08-21"
    with lesson_operations.tenant_scope("kanto"):
        attendance = storage.load_json("carte:attendance")
    assert attendance[0]["day"] == "2099-08-21"
    lesson_operations.cancel_lesson("kansai", lesson_id, notify=False)
    with lesson_operations.tenant_scope("kansai"):
        assert storage.load_json("assignment") == []
    with lesson_operations.tenant_scope("kanto"):
        assert storage.load_json("carte:attendance")[0]["status"] == "cancelled"


def test_tuition_and_student_home_data_are_shared(client):
    _, storage, _ = client
    import carte
    import lesson_operations

    with lesson_operations.tenant_scope("kansai"):
        storage.save_json(
            "assignment",
            [{
                "day": "2099-09-01",
                "time": "10:00",
                "end": "11:00",
                "location": "梅田",
                "name": "生徒A",
                "member_ids": ["student-1"],
            }],
        )
    progress = [{
        "user_id": "student-1",
        "material_id": 10,
        "next_lesson": True,
        "teacher_note": "サビをゆっくり練習しましょう",
    }]
    home = carte._student_home(
        "student-1", [{"id": 10, "title": "次回の曲", "artist": "歌手"}], progress
    )
    assert home["next_lesson"]["label"] == "関西"
    assert home["next_songs"][0]["title"] == "次回の曲"
    assert "ゆっくり" in home["teacher_notes"][0]

    saved = lesson_operations.save_tuition_record(
        "student-1", "2099-09", 12000, True, "振込"
    )
    assert saved["amount"] == 12000
    assert saved["paid"] is True


def test_carte_pages_include_home_card_and_teacher_note_editor(client):
    http, _, _ = client
    student_html = http.get("/kanto/carte").get_data(as_text=True)
    assert 'id="home"' in student_html
    assert "function renderHome(data)" in student_html
    import carte

    assert 'id="teacherNote"' in carte.ADMIN_HTML
    assert "teacher_note:teacherNote.value" in carte.ADMIN_HTML


def test_schedule_fee_is_saved_and_included_in_notification(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope

    with tenant_scope("kansai"):
        storage.save_json("members", [{"user_id": "U1", "display_name": "生徒A"}])
        storage.save_json("votes", [{"user_id": "U1", "display_name": "生徒A", "candidate_index": 1}])
        storage.save_json("candidates", ["2099-08-21 10:00"])
        storage.save_json(
            "assignment",
            [{"day": "2099-08-21", "time": "10:00", "end": "11:00", "name": "生徒A",
              "member_ids": ["U1"], "is_group": False, "location": "吹田教室"}],
        )

    response = http.post(
        "/kansai/admin/schedule/save?token=kansai-admin",
        json={"names": ["生徒A"], "fees": ["レッスン料 5,000円＋部屋代 990円＝5,990円"]},
    )
    assert response.status_code == 200
    assert response.get_json()["schedule"][0]["fee"] == "レッスン料 5,000円＋部屋代 990円＝5,990円"

    preview = http.get("/kansai/admin/notify?token=kansai-admin").get_data(as_text=True)
    assert "料金: レッスン料 5,000円＋部屋代 990円＝5,990円" in preview

    # 料金を空にすると、お知らせからも消える。
    http.post("/kansai/admin/schedule/save?token=kansai-admin", json={"names": ["生徒A"], "fees": [""]})
    assert "料金:" not in http.get("/kansai/admin/notify?token=kansai-admin").get_data(as_text=True)


def test_groups_are_saved_from_member_panel(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "生徒A"},
            {"user_id": "U2", "display_name": "生徒B"},
        ])

    response = http.post(
        "/kansai/admin/groups.json?token=kansai-admin",
        json={"group_names": ["火曜A班", "空の班", "火曜A班"], "groups": ["火曜A班", "|"], "quotas": [2, 1]},
    )
    assert response.status_code == 200

    data = http.get("/kansai/admin/members.json?token=kansai-admin").get_json()
    assert data["group_names"] == ["火曜A班", "空の班"]
    assert [m["groups"] for m in data["members"]] == [["火曜A班"], []]
    assert [m["quota"] for m in data["members"]] == [2, 1]


def test_group_name_is_not_shown_to_students(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope
    from schedule_tools import build_notifications

    with tenant_scope("kansai"):
        storage.save_json("members", [{"user_id": "U1", "display_name": "生徒A"}])
        items = build_notifications([
            {"day": "11/22(土)", "time": "13:00", "end": "15:00", "name": "山田さん佐藤さん組",
             "member_ids": ["U1"], "is_group": True, "location": ""},
        ])
    assert "グループレッスン" in items[0]["text"]
    assert "山田さん佐藤さん組" not in items[0]["text"]


def test_group_notification_lists_participants(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope
    from schedule_tools import build_notifications

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "山田"},
            {"user_id": "U2", "display_name": "佐藤"},
            {"user_id": "U3", "display_name": "高橋"},
        ])
        items = build_notifications([
            {"day": "11/22(土)", "time": "13:00", "end": "15:00", "name": "土曜組",
             "member_ids": ["U1", "U2", "U3"], "absent": ["U3"], "is_group": True, "location": ""},
        ])
    text = items[0]["text"]
    assert "参加メンバー: 山田さん・佐藤さん" in text
    assert "参加できない" not in text
    assert "高橋" not in text


def test_member_can_join_multiple_groups(client):
    http, storage, _ = client
    import assign
    from lesson_operations import tenant_scope

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "山田"},
            {"user_id": "U2", "display_name": "佐藤"},
            {"user_id": "U3", "display_name": "高橋"},
        ])
    response = http.post(
        "/kansai/admin/groups.json?token=kansai-admin",
        json={"group_names": ["A班", "B班"], "groups": [["A班", "B班"], ["A班"], []], "quotas": [1, 1, 2]},
    )
    assert response.status_code == 200
    data = http.get("/kansai/admin/members.json?token=kansai-admin").get_json()
    assert [m["groups"] for m in data["members"]] == [["A班", "B班"], ["A班"], []]

    avail = {"U1": {0, 1}, "U2": {0}, "U3": {1}}
    names = {"U1": "山田", "U2": "佐藤", "U3": "高橋"}
    groups = {"U1": ["A班", "B班"], "U2": "A班", "U3": []}
    entities = assign.build_entities(avail, names, {"U3": 2}, {}, groups)
    assert sorted(entities["A班"]["member_ids"]) == ["U1", "U2"]
    assert entities["B班"]["member_ids"] == ["U1"]
    assert entities["U3"]["bookings"] == 2
    assert "U1" not in entities


def _assign_result(votes_by_user, locations=None, busy=None, all_online=False, quotas=None, groups=None):
    import assign

    cands = [f"11/22(土) {h}:00" for h in range(10, 19)]
    votes = []
    for user, hours in votes_by_user.items():
        for h in hours:
            votes.append({"user_id": user, "display_name": user, "candidate_index": h - 9})
    return assign.auto_assign(cands, votes, quotas or {}, locations or {}, groups or {},
                              busy=busy, all_online=all_online)


def test_online_lessons_are_kept_away_from_classroom_time():
    result = _assign_result(
        {"A": range(10, 19), "B": range(10, 19), "C": range(10, 19)},
        locations={"A": "吹田教室", "B": "吹田教室", "C": "オンライン"},
    )
    rows = {r["name"]: r for r in result["schedule"]}
    assert rows["C"]["location"] == "オンライン"
    a_end = max(int(rows[n]["end"].split(":")[0]) for n in ("A", "B"))
    a_start = min(int(rows[n]["time"].split(":")[0]) for n in ("A", "B"))
    c_start = int(rows["C"]["time"].split(":")[0])
    c_end = int(rows["C"]["end"].split(":")[0])
    assert c_start >= a_end + 1 or c_end <= a_start - 1


def test_online_location_does_not_count_as_second_classroom():
    result = _assign_result(
        {"A": [10], "B": [11], "C": [14]},
        locations={"A": "吹田教室", "B": "吹田教室", "C": "オンライン"},
    )
    assert result["assigned"] == 3
    times = sorted((r["time"], r["name"]) for r in result["schedule"])
    assert times == [("10:00", "A"), ("11:00", "B"), ("14:00", "C")]


def test_online_tenant_avoids_other_regions_classroom_lessons():
    # 関西で 11:00-13:00 に対面 → オンラインは 10:00 も 13:00 も不可、14:00 以降なら可
    busy = {"11/22(土)": [(22, 26, False)]}
    result = _assign_result({"X": [10, 13, 14]}, busy=busy, all_online=True)
    assert [r["time"] for r in result["schedule"]] == ["14:00"]


def test_classroom_lessons_avoid_other_regions_online_lessons():
    busy = {"11/22(土)": [(28, 30, True)]}  # オンライン 14:00-15:00
    result = _assign_result({"A": [13, 15, 16]}, locations={"A": "吹田教室"}, busy=busy)
    assert [r["time"] for r in result["schedule"]] == ["16:00"]


def test_online_notification_says_place_online(client):
    _, storage, _ = client
    from lesson_operations import tenant_scope
    from schedule_tools import build_notifications

    with tenant_scope("kansai"):
        storage.save_json("members", [{"user_id": "U1", "display_name": "生徒A"}])
        items = build_notifications([
            {"day": "11/22(土)", "time": "14:00", "end": "15:00", "name": "生徒A",
             "member_ids": ["U1"], "is_group": False, "location": "オンライン"},
        ])
    assert "場所: オンライン" in items[0]["text"]
    assert "教室:" not in items[0]["text"]


def test_online_tenant_is_off_until_configured(client):
    import tenant_config
    assert "online" not in tenant_config.TENANT_NAMES


def test_online_tenant_routes_when_configured(monkeypatch, client):
    http, storage, tmp_path = client
    monkeypatch.setenv("ONLINE_CHANNEL_ACCESS_TOKEN", "online-token")
    monkeypatch.setenv("ONLINE_CHANNEL_SECRET", "online-secret")
    monkeypatch.setenv("ONLINE_LIFF_ID", "online-liff")
    import importlib
    import tenant_config, storage as st, lesson_operations, maintenance, carte, admin_portal, app

    for mod in (tenant_config, st, lesson_operations, maintenance, carte, admin_portal, app):
        importlib.reload(mod)
    monkeypatch.setattr(st, "BASE_DIR", tmp_path)
    try:
        assert "online" in tenant_config.TENANT_NAMES
        assert lesson_operations.TENANT_LABELS["online"] == "オンライン"
        assert tenant_config.TENANTS["online"].storage_prefix == "online:"
        assert tenant_config.TENANTS["online"].panel_name == "Lesson オンライン"
        web = app.app.test_client()
        assert web.get("/online/liff").status_code == 200
        assert "オンラインの日程" in admin_portal.HOME_HTML
        snap = maintenance.build_snapshot()
        assert "online" in snap["schedules"]
    finally:
        monkeypatch.delenv("ONLINE_CHANNEL_ACCESS_TOKEN")
        for mod in (tenant_config, st, lesson_operations, maintenance, carte, admin_portal, app):
            importlib.reload(mod)


def test_send_targets_are_remembered(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "A"},
            {"user_id": "U2", "display_name": "B"},
        ])
    r = http.post("/kansai/admin/groups.json?token=kansai-admin",
                  json={"group_names": [], "groups": [[], []], "quotas": [1, 1], "send": [True, False]})
    assert r.status_code == 200
    data = http.get("/kansai/admin/members.json?token=kansai-admin").get_json()
    assert [m["send"] for m in data["members"]] == [True, False]

    # 新しく友だち追加した人は「送る」から始まる
    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "A"},
            {"user_id": "U2", "display_name": "B"},
            {"user_id": "U3", "display_name": "C"},
        ])
    data = http.get("/kansai/admin/members.json?token=kansai-admin").get_json()
    assert [m["send"] for m in data["members"]] == [True, False, True]

    # sendを送らない古い画面からの保存では、覚えている状態を消さない
    http.post("/kansai/admin/groups.json?token=kansai-admin",
              json={"group_names": [], "groups": [[], [], []], "quotas": [1, 1, 1]})
    data = http.get("/kansai/admin/members.json?token=kansai-admin").get_json()
    assert [m["send"] for m in data["members"]] == [True, False, True]


def test_teacher_gets_deadline_notice_next_morning(client):
    _, storage, _ = client
    from datetime import datetime
    import lesson_operations as lo
    from lesson_operations import tenant_scope, run_due_automations, JST

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "TEACHER", "display_name": "野口亮"},
            {"user_id": "U1", "display_name": "山田"},
            {"user_id": "U2", "display_name": "佐藤"},
        ])
        storage.save_json("votes", [{"user_id": "U1", "display_name": "山田", "candidate_index": 1}])
        storage.save_json("candidates", ["11/22(土) 10:00"])
        storage.save_json("deadline", "2026-11-18 23:59")
        storage.save_json("automation_settings", {"unanswered_enabled": False, "tomorrow_enabled": False})
    with tenant_scope("kanto"):
        storage.save_json("automation_settings", {"unanswered_enabled": False, "tomorrow_enabled": False})

    sent = []
    push = lambda uid, text: sent.append((uid, text))

    run_due_automations(push, now=datetime(2026, 11, 19, 9, 50, tzinfo=JST))
    assert sent == []  # まだ10時前

    run_due_automations(push, now=datetime(2026, 11, 19, 10, 5, tzinfo=JST))
    assert len(sent) == 1
    uid, text = sent[0]
    assert uid == "TEACHER"
    assert "【関西】日程調整の回答期限が過ぎました" in text
    assert "回答 1/3人" in text
    assert "佐藤さん" in text and "山田さん" not in text
    assert "/kansai/admin/panel" in text

    run_due_automations(push, now=datetime(2026, 11, 19, 11, 0, tzinfo=JST))
    assert len(sent) == 1  # 二重に送らない

    # 古い期限は後から送らない
    with tenant_scope("kansai"):
        storage.save_json("deadline", "2026-11-01 23:59")
    run_due_automations(push, now=datetime(2026, 11, 19, 11, 0, tzinfo=JST))
    assert len(sent) == 1


def test_teacher_notice_can_be_turned_off(client):
    _, storage, _ = client
    from datetime import datetime
    from lesson_operations import tenant_scope, run_due_automations, save_teacher_notify, JST

    with tenant_scope("kansai"):
        storage.save_json("members", [{"user_id": "TEACHER", "display_name": "野口亮"}])
        storage.save_json("candidates", ["11/22(土) 10:00"])
        storage.save_json("deadline", "2026-11-18 23:59")
        storage.save_json("automation_settings", {"unanswered_enabled": False, "tomorrow_enabled": False})
    save_teacher_notify({"enabled": "", "time": "10:00", "user_id": ""})
    sent = []
    run_due_automations(lambda u, t: sent.append(u), now=datetime(2026, 11, 19, 10, 5, tzinfo=JST))
    assert sent == []


def test_unassigned_people_get_sorry_message(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "山田"},
            {"user_id": "U2", "display_name": "佐藤"},
            {"user_id": "U3", "display_name": "高橋"},
            {"user_id": "U4", "display_name": "鈴木"},
        ])
        storage.save_json("votes", [
            {"user_id": "U1", "display_name": "山田", "candidate_index": 1},
            {"user_id": "U2", "display_name": "佐藤", "candidate_index": 1},
        ])
        storage.save_json("skips", ["U3"])
        storage.save_json("candidates", ["2099-08-21 10:00"])
        storage.save_json("assignment", [
            {"day": "2099-08-21", "time": "10:00", "end": "11:00", "name": "山田",
             "member_ids": ["U1"], "is_group": False, "location": ""},
        ])

    page = http.get("/kansai/admin/notify?token=kansai-admin").get_data(as_text=True)
    assert "枠に入らなかった人（1人: 佐藤）" in page
    assert "ご希望の時間でレッスンをお取りできませんでした" in page
    assert "高橋" not in page and "鈴木" not in page

    off = http.get("/kansai/admin/notify?token=kansai-admin&sorry=0&sorry=0").get_data(as_text=True)
    assert "1通を送信します" in off

    custom = http.get("/kansai/admin/notify?token=kansai-admin&sorry=1&sorry=0&sorry_message=またお願いします").get_data(as_text=True)
    assert "またお願いします" in custom and "2通を送信します" in custom


def test_manual_schedule_rows_can_change_time_and_add(client):
    http, storage, _ = client
    from lesson_operations import tenant_scope

    with tenant_scope("kansai"):
        storage.save_json("members", [
            {"user_id": "U1", "display_name": "山田"},
            {"user_id": "U2", "display_name": "佐藤"},
            {"user_id": "U3", "display_name": "高橋"},
        ])
        storage.save_json("groups", {"U2": ["ペア"], "U3": ["ペア"]})
        storage.save_json("candidates", ["11/22(土) 10:00", "11/22(土) 11:00"])
        storage.save_json("votes", [
            {"user_id": "U1", "display_name": "山田", "candidate_index": 1},
            {"user_id": "U2", "display_name": "佐藤", "candidate_index": 2},
        ])
        storage.save_json("assignment", [
            {"day": "11/22(土)", "time": "11:00", "end": "13:00", "name": "ペア",
             "member_ids": ["U2", "U3"], "is_group": True, "location": "吹田教室", "lesson_id": "x"},
        ])

    data = http.get("/kansai/admin/schedule.json?token=kansai-admin").get_json()
    ents = {e["name"]: e for e in data["entities"]}
    assert ents["ペア"]["minutes"] == 120 and ents["山田"]["minutes"] == 60
    assert data["board"]["slots"][0]["people"][0]["name"] == "山田"
    assert data["groupMembers"]["ペア"] == ["佐藤", "高橋"]

    r = http.post("/kansai/admin/schedule/save?token=kansai-admin", json={"rows": [
        {"src": 0, "day": "11/22(土)", "time": "11:00", "end": "12:30", "name": "ペア", "location": "吹田教室", "fee": ""},
        {"src": None, "day": "11/22(土)", "time": "9:30", "end": "10:30", "name": "山田", "location": "", "fee": "4,500円"},
    ]})
    assert r.status_code == 200, r.get_json()
    sched = r.get_json()["schedule"]
    assert [(s["time"], s["end"], s["name"]) for s in sched] == [("9:30", "10:30", "山田"), ("11:00", "12:30", "ペア")]
    assert sched[0]["member_ids"] == ["U1"] and sched[0]["fee"] == "4,500円"
    assert "lesson_id" not in sched[1]  # 時間を変えたら別レッスン扱い

    bad = http.post("/kansai/admin/schedule/save?token=kansai-admin", json={"rows": [
        {"src": None, "day": "11/22(土)", "time": "12:00", "end": "11:00", "name": "山田"}]})
    assert bad.status_code == 400


def test_auto_assign_uses_price_table_lengths():
    import assign
    cands = [f"11/22(土) {h}:00" for h in range(10, 16)]
    votes = []
    for u in ("A", "B", "C"):
        for i in range(1, 7):
            votes.append({"user_id": u, "display_name": u, "candidate_index": i})
    for u in ("D", "E"):
        for i in range(1, 7):
            votes.append({"user_id": u, "display_name": u, "candidate_index": i})
    r = assign.auto_assign(cands, votes, {}, {}, {"A": ["三人"], "B": ["三人"], "C": ["三人"], "D": ["二人"], "E": ["二人"]})
    lens = {s["name"]: s["length"] for s in r["schedule"]}
    assert lens["三人"] == 3 and lens["二人"] == 4


def test_lesson_notes_teacher_and_student(client, monkeypatch):
    http, storage, _ = client
    import carte
    import requests as req_mod
    from lesson_operations import tenant_scope

    monkeypatch.setattr(carte, "load_materials", lambda force=False, include_inactive=False: [
        {"id": 1, "title": "Stand by me", "artist": "", "video": "", "active": True},
        {"id": 2, "title": "カントリーロード", "artist": "", "video": "", "active": True},
    ])

    class FakeRes:
        status_code = 200
        def json(self):
            return {"sub": "U1", "name": "山田"}
    monkeypatch.setattr(req_mod, "post", lambda *a, **k: FakeRes())

    with tenant_scope("kanto"):
        storage.save_json("carte:members", [{"user_id": "U1", "display_name": "山田"}, {"user_id": "U2", "display_name": "佐藤"}])
        storage.save_json("carte:progress", [
            {"user_id": "U1", "material_id": 1, "lesson_done": True, "lesson_date": "2026-11-29", "status": "completed"},
            {"user_id": "U1", "material_id": 2, "lesson_done": True, "lesson_date": "2026-11-22", "status": "completed"},
        ])
    with tenant_scope("kansai"):
        storage.save_json("assignment", [{"day": "11/29(土)", "time": "10:00", "end": "11:00", "name": "山田",
                                          "member_ids": ["U1"], "location": "吹田教室"}])

    http.post("/admin/login", data={"password": "master-admin"})
    assert "レッスン記録（全員）" in http.get("/kanto/admin/carte/notes").get_data(as_text=True)
    r = http.post("/kanto/admin/carte/notes/save", json={"user_id": "U1", "date": "2026-11-29", "text": "ストローク練習"})
    assert r.status_code == 200, r.get_json()
    note = r.get_json()["note"]
    assert note["songs"] == ["Stand by me"] and note["display_name"] == "山田"
    assert "吹田教室" in note["place"]
    http.post("/kanto/admin/carte/notes/save", json={"user_id": "U2", "date": "2026-11-28", "text": "佐藤さんの記録"})

    data = http.get("/kanto/admin/carte/notes/data").get_json()
    assert [n["date"] for n in data["notes"]] == ["2026-11-29", "2026-11-28"]

    # 生徒は自分の記録だけ見えて、生徒さん用メモを書ける
    me = http.post("/kanto/api/carte/me", json={"idToken": "x"}).get_json()
    assert [n["text"] for n in me["lesson_notes"]] == ["ストローク練習"]
    other = next(n for n in data["notes"] if n["user_id"] == "U2")
    assert http.post("/kanto/api/carte/note/memo", json={"idToken": "x", "id": other["id"], "text": "x"}).status_code == 404
    ok = http.post("/kanto/api/carte/note/memo", json={"idToken": "x", "id": note["id"], "text": "動画見ます"})
    assert ok.status_code == 200
    data = http.get("/kanto/admin/carte/notes/data").get_json()
    assert data["notes"][0]["student_memo"] == "動画見ます"

    # 編集しても生徒さん用メモは残る／削除できる
    http.post("/kanto/admin/carte/notes/save", json={"id": note["id"], "user_id": "U1", "date": "2026-11-29", "text": "修正"})
    data = http.get("/kanto/admin/carte/notes/data").get_json()
    assert data["notes"][0]["text"] == "修正" and data["notes"][0]["student_memo"] == "動画見ます"
    assert http.post("/kanto/admin/carte/notes/delete", json={"id": note["id"]}).status_code == 200
    assert len(http.get("/kanto/admin/carte/notes/data").get_json()["notes"]) == 1
