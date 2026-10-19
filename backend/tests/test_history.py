"""History, stats and reset tests: persistence, filtering, pagination, auth."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _seed(repository, rows):
    """Insert deterministic records and return their ids."""
    base = datetime(2026, 10, 13, 12, 0, 0, tzinfo=timezone.utc)
    ids = []
    for index, (count, confidence, ms) in enumerate(rows):
        ids.append(
            repository.insert(
                person_count=count,
                average_confidence=confidence,
                processing_time_ms=ms,
                image_width=640,
                image_height=480,
                source_filename=f"frame{index}.jpg",
                timestamp=base + timedelta(minutes=index),
            )
        )
    return ids


def test_history_is_empty_initially(client):
    body = client.get("/history").json()
    assert body["total"] == 0
    assert body["records"] == []


def test_records_survive_across_requests(client, repository):
    """Data written in one request is visible in the next, from the database."""
    _seed(repository, [(2, 0.9, 150.0), (0, None, 90.0)])
    body = client.get("/history").json()
    assert body["total"] == 2


def test_history_is_ordered_newest_first(client, repository):
    _seed(repository, [(1, 0.7, 100.0), (2, 0.8, 110.0), (3, 0.9, 120.0)])
    timestamps = [r["timestamp"] for r in client.get("/history").json()["records"]]
    assert timestamps == sorted(timestamps, reverse=True)


def test_min_confidence_filter(client, repository):
    _seed(repository, [(1, 0.42, 100.0), (2, 0.88, 120.0), (3, 0.95, 130.0)])
    body = client.get("/history", params={"min_confidence": 0.85}).json()
    assert body["total"] == 2
    assert all(r["average_confidence"] >= 0.85 for r in body["records"])


def test_null_confidence_records_are_excluded_by_confidence_filter(client, repository):
    """A zero-detection record must not satisfy a confidence filter."""
    _seed(repository, [(2, 0.9, 100.0), (0, None, 80.0)])
    body = client.get("/history", params={"min_confidence": 0.0}).json()
    assert body["total"] == 1
    assert body["records"][0]["average_confidence"] is not None


def test_date_range_filter(client, repository):
    _seed(repository, [(1, 0.7, 100.0), (2, 0.8, 110.0), (3, 0.9, 120.0)])
    body = client.get(
        "/history",
        params={
            "start_date": "2026-10-13T12:01:00+00:00",
            "end_date": "2026-10-13T12:01:30+00:00",
        },
    ).json()
    assert body["total"] == 1
    assert body["records"][0]["person_count"] == 2


def test_inverted_date_range_is_rejected(client):
    response = client.get(
        "/history",
        params={"start_date": "2026-10-14T00:00:00+00:00", "end_date": "2026-10-13T00:00:00+00:00"},
    )
    assert response.status_code == 400


def test_pagination_reports_total_and_page_size(client, repository):
    _seed(repository, [(i, 0.7, 100.0) for i in range(1, 11)])
    body = client.get("/history", params={"limit": 3, "offset": 0}).json()
    assert body["total"] == 10
    assert len(body["records"]) == 3
    assert body["limit"] == 3

    second = client.get("/history", params={"limit": 3, "offset": 3}).json()
    first_ids = {r["id"] for r in body["records"]}
    second_ids = {r["id"] for r in second["records"]}
    assert first_ids.isdisjoint(second_ids)


def test_limit_above_maximum_is_capped(client, repository):
    _seed(repository, [(1, 0.7, 100.0)])
    body = client.get("/history", params={"limit": 100000}).json()
    assert body["limit"] <= client.app.state.settings.max_history_limit


def test_stats_aggregates_match_seeded_values(client, repository):
    _seed(repository, [(2, 0.8, 100.0), (4, 0.9, 200.0)])
    body = client.get("/stats").json()
    assert body["total_detections"] == 2
    assert body["total_people"] == 6
    assert body["max_count"] == 4
    assert abs(body["average_confidence"] - 0.85) < 0.001
    assert abs(body["average_processing_time_ms"] - 150.0) < 0.001


def test_reset_requires_a_token(client, repository):
    _seed(repository, [(1, 0.8, 100.0)])
    response = client.delete("/reset")
    assert response.status_code == 401
    # The failed attempt must not have deleted anything.
    assert client.get("/history").json()["total"] == 1


def test_reset_rejects_a_wrong_token(client, repository):
    _seed(repository, [(1, 0.8, 100.0)])
    response = client.delete("/reset", headers={"X-Reset-Token": "wrong"})
    assert response.status_code == 401
    assert client.get("/history").json()["total"] == 1


def test_reset_with_correct_token_clears_history(client, repository):
    _seed(repository, [(1, 0.8, 100.0), (2, 0.9, 120.0)])
    response = client.delete("/reset", headers={"X-Reset-Token": "test-token"})
    assert response.status_code == 200
    assert response.json()["deleted"] == 2
    assert client.get("/history").json()["total"] == 0


def test_reset_is_refused_when_no_token_is_configured(client, app, repository):
    """Without a configured token the endpoint must refuse, not allow an
    anonymous wipe."""
    _seed(repository, [(1, 0.8, 100.0)])
    original = app.state.settings.reset_token
    app.state.settings.reset_token = ""
    try:
        response = client.delete("/reset")
        assert response.status_code == 503
    finally:
        app.state.settings.reset_token = original
    assert client.get("/history").json()["total"] == 1


def test_database_file_exists_on_disk(client, app):
    assert app.state.settings.database_path.exists()
