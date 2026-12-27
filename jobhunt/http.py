from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


class HttpError(Exception):
    pass


def request_json(url: str, method: str = "GET", body: dict | None = None,
                 headers: dict | None = None, timeout: int = 20, retries: int = 2):
    data = json.dumps(body).encode() if body is not None else None
    h = {"User-Agent": UA, "Accept": "application/json"}
    if data is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=h, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            last = e
            if e.code < 500 and e.code != 429:
                break
        except Exception as e:  # network errors, timeouts, bad JSON
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise HttpError(f"{method} {url}: {last}")


def get_json(url: str, **kw):
    return request_json(url, "GET", **kw)


def post_json(url: str, body: dict, **kw):
    return request_json(url, "POST", body=body, **kw)
