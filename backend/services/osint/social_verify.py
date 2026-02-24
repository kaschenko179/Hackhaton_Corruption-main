import re
from typing import Any, Dict, List
from urllib.parse import urlparse

import httpx

_URL_RE = re.compile(r"(https?://[^\s,;]+|www\.[^\s,;]+)", re.IGNORECASE)

_PLATFORMS = [
    {
        "name": "instagram",
        "host": "www.instagram.com",
        "url_fmt": "https://www.instagram.com/{handle}/",
        "keywords": ["instagram", "insta"],
    },
    {
        "name": "facebook",
        "host": "www.facebook.com",
        "url_fmt": "https://www.facebook.com/{handle}",
        "keywords": ["facebook", "fb"],
    },
    {
        "name": "telegram",
        "host": "t.me",
        "url_fmt": "https://t.me/{handle}",
        "keywords": ["telegram", "tg", "телеграм"],
    },
    {
        "name": "linkedin",
        "host": "www.linkedin.com",
        "url_fmt": "https://www.linkedin.com/in/{handle}",
        "keywords": ["linkedin", "ln", "лінкедін", "лінкедин"],
    },
    {
        "name": "x",
        "host": "x.com",
        "url_fmt": "https://x.com/{handle}",
        "keywords": ["twitter", "x", "твітер"],
    },
    {
        "name": "tiktok",
        "host": "www.tiktok.com",
        "url_fmt": "https://www.tiktok.com/@{handle}",
        "keywords": ["tiktok", "тікток", "тік-ток", "тік ток"],
    },
    {
        "name": "github",
        "host": "github.com",
        "url_fmt": "https://github.com/{handle}",
        "keywords": ["github", "gh"],
    },
    {
        "name": "youtube",
        "host": "www.youtube.com",
        "url_fmt": "https://www.youtube.com/@{handle}",
        "keywords": ["youtube", "yt", "ютуб"],
    },
]

_ALLOWED_HOSTS = {p["host"] for p in _PLATFORMS} | {"instagram.com", "facebook.com", "linkedin.com", "tiktok.com", "youtube.com"}
_HOST_TO_PLATFORM = {p["host"]: p["name"] for p in _PLATFORMS}
_HOST_TO_PLATFORM.update(
    {
        "instagram.com": "instagram",
        "facebook.com": "facebook",
        "linkedin.com": "linkedin",
        "tiktok.com": "tiktok",
        "youtube.com": "youtube",
    }
)


def _normalize_url(raw: str) -> str:
    raw = raw.strip()
    raw = raw.rstrip(").,;")
    if raw.startswith("www."):
        return f"https://{raw}"
    return raw


def _extract_platform_handles(raw_text: str) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    lower_text = raw_text.lower()

    for platform in _PLATFORMS:
        for keyword in platform["keywords"]:
            pattern = re.compile(
                rf"{re.escape(keyword)}\s*[:\-]?\s*@?([a-zA-Z0-9._-]{{3,}})",
                re.IGNORECASE,
            )
            for match in pattern.findall(raw_text):
                handle = match.strip().lstrip("@").rstrip(").,;")
                results.append({"platform": platform["name"], "handle": handle})

    bare_handles = [m.lstrip("@").rstrip(").,;") for m in re.findall(r"@([a-zA-Z0-9._-]{3,})", raw_text)]
    if bare_handles:
        platform_mentions = [
            p["name"]
            for p in _PLATFORMS
            if any(k in lower_text for k in p["keywords"])
        ]
        unique_platforms = list(dict.fromkeys(platform_mentions))
        if len(unique_platforms) == 1:
            for handle in bare_handles:
                results.append({"platform": unique_platforms[0], "handle": handle})
        else:
            for handle in bare_handles:
                results.append({"platform": "unknown", "handle": handle})

    if not results:
        token = raw_text.strip()
        if re.fullmatch(r"[a-zA-Z0-9._-]{3,}", token):
            results.append({"platform": "unknown", "handle": token})

    return results


def _host_allowed(url: str) -> bool:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return False
    return host in _ALLOWED_HOSTS


def _check_url(client: httpx.Client, url: str) -> Dict[str, Any]:
    try:
        response = client.get(url, timeout=10.0)
        status = response.status_code
        if status == 404:
            return {"status": "not_found", "http_status": status}
        if status in (200, 301, 302, 303, 307, 308):
            return {"status": "exists_or_public", "http_status": status}
        return {"status": "unknown", "http_status": status}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def verify_social_links(raw_text: str) -> Dict[str, Any]:
    raw_text = (raw_text or "").strip()
    if not raw_text:
        return {"status": "no_social_provided", "results": []}

    matches = [_normalize_url(m) for m in _URL_RE.findall(raw_text)]
    platform_handles = _extract_platform_handles(raw_text)
    if not matches and not platform_handles:
        return {"status": "no_urls_detected", "results": []}

    results: List[Dict[str, Any]] = []
    with httpx.Client(follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
        for url in matches:
            if not _host_allowed(url):
                results.append({"input": url, "status": "unsupported_domain"})
                continue

            check = _check_url(client, url)
            check["input"] = url
            host = urlparse(url).netloc.lower()
            check["host"] = host
            if host in _HOST_TO_PLATFORM:
                check["platform"] = _HOST_TO_PLATFORM[host]
            results.append(check)

        for item in platform_handles:
            platform = item["platform"]
            handle = item["handle"]
            if platform == "unknown":
                results.append(
                    {
                        "input": f"@{handle}",
                        "status": "platform_unknown",
                        "handle": handle,
                    }
                )
                continue

            platform_cfg = next((p for p in _PLATFORMS if p["name"] == platform), None)
            if not platform_cfg:
                results.append({"input": f"@{handle}", "status": "unsupported_platform"})
                continue

            url = platform_cfg["url_fmt"].format(handle=handle)
            check = _check_url(client, url)
            check["input"] = f"{platform}:{handle}"
            check["platform"] = platform
            check["handle"] = handle
            results.append(check)

    return {"status": "ok", "results": results}
