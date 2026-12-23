"""Unsplash API 客户端。

只使用 Client-ID（Access Key）即可调用的接口：
  * GET /search/photos       按风格 / 关键词检索横图
  * GET /photos/random       验证 Key
  * GET links.download_location  按 API 规范标记一次下载

真正的图片文件走 images.unsplash.com，不占用 API 配额。
"""

from __future__ import annotations

import logging
import platform
import random
import re
import ssl
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from . import __version__

LOGGER = logging.getLogger(__name__)

API_ROOT = "https://api.unsplash.com"
API_HOST = "api.unsplash.com"
IMAGE_HOST = "images.unsplash.com"
USER_AGENT = f"LuminaWallpaper/{__version__} ({platform.system() or 'Unknown'})"
TIMEOUT = (12, 40)
MAX_PHOTO_BYTES = 40 * 1024 * 1024
MAX_PREVIEW_BYTES = 12 * 1024 * 1024


def _log_network_error(operation: str, host: str, error: Exception) -> None:
    """只记录结构化原因，异常原文可能包含查询参数、代理密码或密钥。"""
    chain: list[str] = []
    seen: set[int] = set()
    cause: BaseException | None = error
    while cause is not None and id(cause) not in seen and len(chain) < 12:
        seen.add(id(cause))
        detail = type(cause).__name__
        if isinstance(cause, ssl.SSLError) and cause.reason:
            detail += f"({cause.reason})"
        if isinstance(cause, ssl.SSLCertVerificationError):
            code = getattr(cause, "verify_code", None)
            reason = {
                9: "证书尚未生效", 10: "证书已过期", 18: "自签名证书",
                19: "证书链含自签名证书", 20: "无法找到本地颁发者证书",
                21: "无法验证证书链", 62: "证书主机名不匹配",
            }.get(code, "证书校验失败")
            detail += f"({reason}，校验码={code})"
        elif isinstance(cause, OSError):
            number = getattr(cause, "winerror", None) or cause.errno
            if number is not None:
                detail += f"(错误码={number})"
        chain.append(detail)
        # requests 和 urllib3 也会把底层异常放在 reason、original_error 或 args 里。
        nested = (cause.__cause__, getattr(cause, "reason", None),
                  getattr(cause, "original_error", None), *cause.args, cause.__context__)
        cause = next((item for item in nested if isinstance(item, BaseException)
                      and id(item) not in seen), None)
    # 有些版本只留下格式化后的错误文字，严格限制可提取的标记。
    if len(chain) == 1:
        marker = re.search(
            r"\[SSL: ([A-Z_0-9]{1,64})\]|\[((?:WinError|Errno) -?\d{1,10})\]",
            str(error),
        )
        if marker:
            chain.append(marker.group(1) or marker.group(2))
    LOGGER.warning("%s失败，目标=%s，异常链=%s", operation, host, " → ".join(chain))


def _is_https_host(url: str, expected_host: str) -> bool:
    """只接受 HTTPS 且 host 完全匹配的 URL。"""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return (
        parts.scheme.lower() == "https"
        and (parts.hostname or "").lower() == expected_host
    )


class UnsplashError(Exception):
    """可以直接展示给用户的 API / 网络错误。"""

    def __init__(self, message: str, kind: str = "error") -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind


class AuthError(UnsplashError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "auth")


class NetworkError(UnsplashError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "network")


class NoSuitablePhoto(UnsplashError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "no_photo")


@dataclass
class PhotoCandidate:
    photo: dict[str, Any]
    query: str
    style_label: str = ""


def photo_summary(photo: dict[str, Any]) -> dict[str, Any]:
    """只保留展示 / 重新下载所需的字段，避免配置文件无限膨胀。"""
    user = photo.get("user") or {}
    links = photo.get("links") or {}
    urls = photo.get("urls") or {}
    return {
        "id": photo.get("id", ""),
        "width": photo.get("width", 0),
        "height": photo.get("height", 0),
        "color": photo.get("color", "#14171C"),
        "description": photo.get("description") or "",
        "alt_description": photo.get("alt_description") or "",
        "user": {
            "name": user.get("name", "Unsplash 摄影师"),
            "username": user.get("username", ""),
            "link": user.get("links", {}).get("html", ""),
        },
        "links": {
            "html": links.get("html", ""),
            "download_location": links.get("download_location", ""),
        },
        "urls": {
            "raw": urls.get("raw", ""),
            "regular": urls.get("regular", ""),
            "small": urls.get("small", ""),
        },
    }


def render_url(photo: dict[str, Any], width: int, height: int) -> str:
    """构造 Unsplash 原图 URL，让服务端直接裁切到目标分辨率。"""
    raw = (photo.get("urls") or {}).get("raw") or ""
    if not raw:
        raise NoSuitablePhoto("这张图片没有可用的原图地址，请换一张试试。")
    if not _is_https_host(raw, IMAGE_HOST):
        raise NoSuitablePhoto("这张图片的地址不是受信任的 Unsplash 图片域名，已跳过。")
    parts = urlsplit(raw)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(
        {
            "w": str(width),
            "h": str(height),
            "fit": "crop",
            "crop": "entropy",
            "fm": "jpg",
            "q": "92",
            "dpr": "1",
        }
    )
    return urlunsplit(parts._replace(query=urlencode(query)))


def photo_page_url(photo: dict[str, Any]) -> str:
    return (photo.get("links") or {}).get("html") or (
        f"https://unsplash.com/photos/{photo.get('id', '')}"
    )


def photographer_name(photo: dict[str, Any]) -> str:
    return (photo.get("user") or {}).get("name") or "Unsplash 摄影师"


def with_attribution(url: str, source: str = "lumina_wallpaper") -> str:
    """按 Unsplash 指南给回链加上来源标识。"""
    if not url:
        return "https://unsplash.com/?utm_source=lumina_wallpaper&utm_medium=referral"
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["utm_source"] = source
    query["utm_medium"] = "referral"
    return urlunsplit(parts._replace(query=urlencode(query)))


def photo_title(photo: dict[str, Any]) -> str:
    text = photo.get("description") or photo.get("alt_description") or ""
    text = " ".join(str(text).split())
    if not text:
        return "Untitled"
    return text[0].upper() + text[1:]


class UnsplashClient:
    def __init__(self, access_key: str, session: requests.Session | None = None) -> None:
        self.access_key = (access_key or "").strip()
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Client-ID {self.access_key}",
                "Accept-Version": "v1",
                "User-Agent": USER_AGENT,
            }
        )
        # 图片 CDN 与 API 分开使用 Session：绝不能把 API 的 Authorization
        # 头带到 images.unsplash.com（或任何第三方图片地址）。
        self.image_session = requests.Session()
        self.image_session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
        )

    def close(self) -> None:
        self.session.close()
        self.image_session.close()

    # ------------------------------------------------------------------ API
    def _api_get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        if not self.access_key:
            raise AuthError("请先填写 Unsplash Access Key。")
        url = f"{API_ROOT}{path}"
        try:
            response = self.session.get(url, params=params, timeout=TIMEOUT)
        except requests.exceptions.RequestException as exc:
            operation = {"/photos/random": "密钥验证", "/search/photos": "壁纸搜索"}.get(path, "接口请求")
            _log_network_error(operation, API_HOST, exc)
            if isinstance(exc, requests.exceptions.Timeout):
                raise NetworkError("连接 Unsplash 超时，请检查网络后重试。") from exc
            if isinstance(exc, requests.exceptions.ProxyError):
                raise NetworkError("无法连接代理服务器，请检查网络代理。") from exc
            if isinstance(exc, requests.exceptions.SSLError):
                raise NetworkError("与 Unsplash 建立安全连接失败，请查看日志了解详情。") from exc
            raise NetworkError("无法连接 Unsplash，请检查网络后重试。") from exc

        if response.status_code == 401:
            raise AuthError("Access Key 无效或已失效，请重新填写。")
        if response.status_code == 403:
            raise UnsplashError(
                "请求被 Unsplash 拒绝：请确认 Key 权限正常，或稍后再试（免费应用每小时限 50 次）。",
                "forbidden",
            )
        if response.status_code == 429:
            raise UnsplashError("请求太频繁，已触发 Unsplash 限流，请稍后再试。", "rate_limit")
        if response.status_code >= 500:
            raise UnsplashError("Unsplash 服务暂时不可用，请稍后重试。", "server")
        if response.status_code >= 400:
            raise UnsplashError(f"Unsplash 返回异常（HTTP {response.status_code}）。", "http")
        try:
            return response.json()
        except ValueError as exc:
            raise UnsplashError("Unsplash 返回了无法解析的数据。", "bad_response") from exc

    def verify_key(self) -> dict[str, Any]:
        """用一次随机图片请求验证 Key；返回图片对象。"""
        data = self._api_get(
            "/photos/random",
            {"query": "wallpaper", "orientation": "landscape", "content_filter": "high"},
        )
        if not isinstance(data, dict) or not data.get("id"):
            raise UnsplashError("Key 校验失败：返回数据不完整。", "bad_response")
        return data

    def search(
        self,
        query: str,
        width: int,
        height: int,
        page: int = 1,
        per_page: int = 30,
    ) -> tuple[list[dict[str, Any]], int]:
        orientation = "portrait" if height > width else "landscape"
        data = self._api_get(
            "/search/photos",
            {
                "query": query,
                "orientation": orientation,
                "content_filter": "high",
                "per_page": per_page,
                "page": page,
                "order_by": "relevant",
            },
        )
        results = data.get("results") if isinstance(data, dict) else None
        total_pages = int(data.get("total_pages") or 0) if isinstance(data, dict) else 0
        if not isinstance(results, list):
            raise UnsplashError("检索结果格式异常，请稍后重试。", "bad_response")
        suitable = [
            p
            for p in results
            if not p.get("premium")
            and not p.get("plus")
            and self._is_large_enough(p, width, height)
        ]
        return suitable, total_pages

    @staticmethod
    def _is_large_enough(photo: dict[str, Any], width: int, height: int) -> bool:
        try:
            return int(photo.get("width", 0)) >= width and int(photo.get("height", 0)) >= height
        except (TypeError, ValueError):
            return False

    def find_photo(
        self,
        queries: Iterable[str | tuple[str, str]],
        width: int,
        height: int,
        rng: random.Random | None = None,
    ) -> PhotoCandidate:
        """从查询池中随机挑选风格，最多检索两页，保证原图不小于目标分辨率。"""
        pool: list[tuple[str, str]] = []
        for item in queries:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                query, label = str(item[0]).strip(), str(item[1]).strip()
            else:
                query = str(item).strip()
                label = query
            if query:
                pool.append((query, label or query))
        if not pool:
            pool = [("wallpaper", "随机")]
        chooser = rng or random
        for _attempt in range(2):
            query, label = chooser.choice(pool)
            # 每个关键词都从第 1 页开始，不能沿用上一个关键词的分页状态。
            # 同一个关键词只有确实存在第 2 页时才继续翻页。
            suitable, total_pages = self.search(query, width, height, page=1)
            suitable = [
                p
                for p in suitable
                if self._is_large_enough(p, width, height)
                and not p.get("premium")
                and not p.get("plus")
            ]
            if not suitable and total_pages > 1:
                suitable, _ = self.search(query, width, height, page=2)
                suitable = [
                    p
                    for p in suitable
                    if self._is_large_enough(p, width, height)
                    and not p.get("premium")
                    and not p.get("plus")
                ]
            if suitable:
                photo = chooser.choice(suitable)
                return PhotoCandidate(photo=photo, query=query, style_label=label)
        raise NoSuitablePhoto(
            f"没有找到尺寸不低于 {width} × {height} 的原图。"
            "可以换一个风格、减少关键词，或把目标分辨率调低一些。"
        )

    # --------------------------------------------------------------- images
    def download_bytes(
        self,
        url: str,
        max_bytes: int = MAX_PHOTO_BYTES,
        referer: str | None = None,
    ) -> bytes:
        if not url:
            raise NetworkError("图片地址为空。")
        if not _is_https_host(url, IMAGE_HOST):
            raise NetworkError("图片地址不是受信任的 Unsplash 图片域名，已取消下载。")
        headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
        if referer:
            headers["Referer"] = referer
        try:
            # 使用不带 Authorization 的 image_session，避免 Key 泄露到 CDN。
            with self.image_session.get(
                url, headers=headers, stream=True, timeout=TIMEOUT
            ) as response:
                if response.status_code >= 400:
                    raise NetworkError(f"图片下载失败（HTTP {response.status_code}）。")
                length = response.headers.get("Content-Length")
                if length and int(length) > max_bytes:
                    raise NetworkError("图片文件异常地大，已取消下载。")
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_content(64 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        raise NetworkError("图片文件超过大小限制，已取消下载。")
                    chunks.append(chunk)
                if not chunks:
                    raise NetworkError("下载到的图片为空，请重试。")
                return b"".join(chunks)
        except requests.exceptions.RequestException as exc:
            _log_network_error("图片下载", IMAGE_HOST, exc)
            if isinstance(exc, requests.exceptions.Timeout):
                raise NetworkError("图片下载超时，请检查网络后重试。") from exc
            raise NetworkError("图片下载失败，请检查网络后重试。") from exc

    def fetch_preview(self, photo: dict[str, Any]) -> bytes:
        url = (photo.get("urls") or {}).get("regular") or (
            photo.get("urls") or {}
        ).get("small", "")
        return self.download_bytes(url, max_bytes=MAX_PREVIEW_BYTES)

    def trigger_download(self, photo: dict[str, Any]) -> bool:
        """按 Unsplash API 指南上报下载。失败不影响壁纸设置。"""
        location = (photo.get("links") or {}).get("download_location") or ""
        if not location or not self.access_key:
            return False
        if not _is_https_host(location, API_HOST):
            LOGGER.warning("拒绝向非 Unsplash API 域名上报下载")
            return False
        try:
            # 这是 API 请求，使用带 Authorization 的 session。
            response = self.session.get(location, timeout=(8, 20))
            return response.status_code < 400
        except requests.exceptions.RequestException as exc:
            _log_network_error("下载上报（不影响壁纸设置）", API_HOST, exc)
            return False


def build_queries(selected_styles: list[str], custom_keywords: str) -> list[tuple[str, str]]:
    """返回 (查询词, 展示用风格名) 列表；自定义关键词也作为独立候选。"""
    from .styles import STYLE_BY_ID

    queries: list[tuple[str, str]] = []
    for style_id in selected_styles:
        style = STYLE_BY_ID.get(style_id)
        if style:
            queries.append((style.query, style.label))
    custom = " ".join((custom_keywords or "").split())
    if custom:
        queries.append((custom, custom))
    if not queries:
        queries.append(("wallpaper", "随机"))
    return queries
