import random

import pytest

from app.unsplash import (
    AuthError,
    NetworkError,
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


def test_find_photo_starts_changed_query_at_page_one(monkeypatch):
    client = UnsplashClient("key")
    calls = []

    def fake_search(query, width, height, page=1, per_page=30):
        calls.append((query, page))
        if query == "A":
            return [], 3
        if query == "B" and page == 1:
            return [PHOTO], 1
        return [], 1

    monkeypatch.setattr(client, "search", fake_search)

    class FakeRng:
        def __init__(self):
            self.picks = 0

        def choice(self, values):
            if values and isinstance(values[0], tuple):
                self.picks += 1
                return ("A", "风格 A") if self.picks == 1 else ("B", "风格 B")
            return values[0]

    candidate = client.find_photo([("A", "风格 A"), ("B", "风格 B")], 3840, 2160, rng=FakeRng())
    assert candidate.query == "B"
    assert calls == [("A", 1), ("A", 2), ("B", 1)]
    assert not any(query == "B" and page == 2 for query, page in calls)


def test_find_photo_does_not_request_missing_next_page(monkeypatch):
    client = UnsplashClient("key")
    calls = []
    small = dict(PHOTO, width=1200, height=800)

    def fake_search(query, width, height, page=1, per_page=30):
        calls.append((query, page))
        return [small], 1

    monkeypatch.setattr(client, "search", fake_search)
    with pytest.raises(NoSuitablePhoto):
        client.find_photo([("nature", "自然")], 3840, 2160)
    assert calls == [("nature", 1), ("nature", 1)]


class FakeImageResponse:
    status_code = 200
    headers = {"Content-Length": "4"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, size):
        yield b"test"


class RecordingSession:
    def __init__(self):
        self.headers = {}
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeImageResponse()

    def close(self):
        pass


def test_image_session_has_no_authorization_and_download_keeps_it_out():
    client = UnsplashClient("secret-key")
    client.image_session = RecordingSession()
    assert client.image_session.headers == {}
    data = client.download_bytes("https://images.unsplash.com/photo-1")
    assert data == b"test"
    assert "Authorization" not in client.image_session.calls[0][1]["headers"]
    assert client.session.headers["Authorization"] == "Client-ID secret-key"
    client.close()


def test_image_download_rejects_untrusted_host_without_request():
    client = UnsplashClient("secret-key")
    client.image_session = RecordingSession()
    with pytest.raises(NetworkError):
        client.download_bytes("https://example.com/photo.jpg")
    assert client.image_session.calls == []


def test_trigger_download_does_not_send_key_to_third_party(monkeypatch):
    client = UnsplashClient("secret-key")
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return FakeResponse(200)

    monkeypatch.setattr(client.session, "get", fake_get)
    result = client.trigger_download(
        {"links": {"download_location": "https://example.com/track"}}
    )
    assert result is False
    assert calls == []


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


def test_ssl_diagnostics_hide_request_and_credentials(monkeypatch, caplog):
    import ssl

    import requests
    from urllib3.exceptions import MaxRetryError, SSLError

    client = UnsplashClient("private-key")
    cert = ssl.SSLCertVerificationError(1, "private-key")
    cert.verify_code = 10
    cert.reason = "CERTIFICATE_VERIFY_FAILED"
    retry = MaxRetryError(None, "/search/photos?query=private-query", SSLError(cert))

    def fail(*args, **kwargs):
        raise requests.exceptions.SSLError(retry)

    monkeypatch.setattr(client.session, "get", fail)
    with pytest.raises(NetworkError) as caught:
        client._api_get("/search/photos")
    assert "系统时间" not in str(caught.value)
    for part in ("壁纸搜索", "api.unsplash.com", "MaxRetryError", "CERTIFICATE_VERIFY_FAILED",
                 "证书已过期", "校验码=10"):
        assert part in caplog.text
    assert "private-" not in caplog.text


def test_proxy_diagnostics_for_image_and_download_report(monkeypatch, caplog):
    import requests

    client = UnsplashClient("private-key")

    def fail(*args, **kwargs):
        try:
            raise ConnectionRefusedError(10061, "http://user:private-pass@localhost")
        except ConnectionRefusedError as cause:
            raise requests.exceptions.ProxyError("private-key") from cause

    monkeypatch.setattr(client.image_session, "get", fail)
    monkeypatch.setattr(client.session, "get", fail)
    with pytest.raises(NetworkError):
        client.fetch_preview(PHOTO)
    assert not client.trigger_download(PHOTO)
    assert not client.trigger_download({"links": {"download_location": "https://bad.test/private-url"}})
    for part in ("图片下载", "images.unsplash.com", "下载上报", "ProxyError",
                 "ConnectionRefusedError", "10061"):
        assert part in caplog.text
    assert "private-" not in caplog.text


def test_flat_ssl_error_exposes_only_reason(monkeypatch, caplog):
    import requests

    client = UnsplashClient("private-key")

    def fail(*args, **kwargs):
        raise requests.exceptions.SSLError("[SSL: WRONG_VERSION_NUMBER] private-key")

    monkeypatch.setattr(client.session, "get", fail)
    with pytest.raises(NetworkError):
        client._api_get("/photos/random")
    assert "WRONG_VERSION_NUMBER" in caplog.text
    assert "private-key" not in caplog.text
