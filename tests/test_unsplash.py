import random

import pytest

from app.unsplash import (
    AuthError,
    NoSuitablePhoto,
    UnsplashClient,
    UnsplashError,
    build_queries,
    photo_summary,
    photo_title,
    render_url,
    with_attribution,
)

PHOTO = {
    "id": "abc123",
    "width": 6000,
    "height": 4000,
    "description": "a quiet mountain lake",
    "alt_description": "mountain lake",
    "color": "#222222",
    "user": {
        "name": "Jane Doe",
        "username": "jane",
        "links": {"html": "https://unsplash.com/@jane"},
    },
    "links": {
        "html": "https://unsplash.com/photos/abc123",
        "download_location": "https://api.unsplash.com/photos/abc123/download",
    },
    "urls": {
        "raw": "https://images.unsplash.com/photo-1?ixlib=rb-4.0.3&fm=jpg",
        "regular": "https://images.unsplash.com/photo-1?w=1080",
        "small": "https://images.unsplash.com/photo-1?w=400",
    },
}


def test_render_url_requests_exact_crop():
    url = render_url(PHOTO, 3840, 2160)
    assert "w=3840" in url
    assert "h=2160" in url
    assert "fit=crop" in url
    assert "q=92" in url
    assert "fm=jpg" in url


def test_render_url_requires_raw():
    with pytest.raises(NoSuitablePhoto):
        render_url({"urls": {}}, 1920, 1080)


def test_photo_summary_and_title():
    summary = photo_summary(PHOTO)
    assert summary["id"] == "abc123"
    assert summary["user"]["name"] == "Jane Doe"
    assert summary["links"]["download_location"].endswith("/download")
    assert "regular" in summary["urls"]
    assert photo_title(PHOTO) == "A quiet mountain lake"


def test_photo_title_fallback():
    assert photo_title({}) == "Untitled"


def test_build_queries_uses_presets_and_custom():
    queries = build_queries(["nature", "space"], "misty forest")
    assert ("nature landscape", "自然风光") in queries
    assert ("space galaxy stars", "星空") in queries
    assert ("misty forest", "misty forest") in queries


def test_build_queries_fallback():
    assert build_queries([], "") == [("wallpaper", "随机")]


def test_is_large_enough():
    assert UnsplashClient._is_large_enough(PHOTO, 6000, 4000)
    assert not UnsplashClient._is_large_enough(PHOTO, 6001, 4000)
    assert not UnsplashClient._is_large_enough(PHOTO, 3840, 4001)
    assert not UnsplashClient._is_large_enough({}, 100, 100)


def test_find_photo_skips_small_results(monkeypatch):
    client = UnsplashClient("key")
    small = dict(PHOTO, id="small", width=1920, height=1080)
    big = dict(PHOTO, id="big", width=5000, height=3000)

    calls = []

    def fake_search(query, width, height, page=1, per_page=30):
        calls.append((query, page))
        return ([small], 3) if len(calls) == 1 else ([big], 3)

    monkeypatch.setattr(client, "search", fake_search)
    candidate = client.find_photo(
        [("nature landscape", "自然风光")],
        3840,
        2160,
        rng=random.Random(1),
    )
    assert candidate.photo["id"] == "big"
    assert candidate.style_label == "自然风光"


def test_with_attribution_preserves_existing_query():
    url = with_attribution("https://unsplash.com/@jane?foo=bar")
    assert "foo=bar" in url
    assert "utm_source=lumina_wallpaper" in url
    assert "utm_medium=referral" in url
    assert with_attribution("").startswith("https://unsplash.com/")


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.headers = {}
        self.last_url = None

    def get(self, url, **kwargs):
        self.last_url = url
        return self.response

    def close(self):
        pass


@pytest.mark.parametrize(
    "status,exc_type,kind",
    [
        (401, AuthError, "auth"),
        (403, UnsplashError, "forbidden"),
        (429, UnsplashError, "rate_limit"),
    ],
)
def test_api_errors_are_user_friendly(status, exc_type, kind):
    client = UnsplashClient("bad-key", session=FakeSession(FakeResponse(status)))
    with pytest.raises(exc_type) as exc:
        client.verify_key()
    assert exc.value.kind == kind


def test_api_search_filters_by_resolution():
    payload = {
        "results": [
            dict(PHOTO, id="big", width=5000, height=3000),
            dict(PHOTO, id="small", width=1000, height=600),
            dict(PHOTO, id="premium", width=5000, height=3000, premium=True),
            dict(PHOTO, id="plus", width=5000, height=3000, plus=True),
        ],
        "total_pages": 2,
    }
    client = UnsplashClient("key", session=FakeSession(FakeResponse(200, payload)))
    results, pages = client.search("nature", 3840, 2160)
    assert [p["id"] for p in results] == ["big"]
    assert pages == 2


def test_find_photo_propagates_api_errors(monkeypatch):
    client = UnsplashClient("bad-key")

    def fake_search(*args, **kwargs):
        raise AuthError("Access Key 无效或已失效，请重新填写。")

    monkeypatch.setattr(client, "search", fake_search)
    with pytest.raises(AuthError):
        client.find_photo([("nature", "自然")], 3840, 2160)


def test_find_photo_reports_unsuitable(monkeypatch):
    client = UnsplashClient("key")
    small = dict(PHOTO, width=1200, height=800)
    monkeypatch.setattr(
        client, "search", lambda *args, **kwargs: ([small], 1)
    )
    with pytest.raises(NoSuitablePhoto) as exc:
        client.find_photo([("nature", "自然")], 3840, 2160)
    assert "3840" in str(exc.value)
