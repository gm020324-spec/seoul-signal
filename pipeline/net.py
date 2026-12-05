"""HTTP 공통 도구: 재시도와 User-Agent 처리."""
import time

import requests

USER_AGENT = "SeoulSignal/1.0 (https://github.com/; student research project)"

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT})


def get(url, params=None, retries=3, wait=5, timeout=30, ok_404=False):
    """GET 요청. 실패하면 몇 번 다시 시도한다. 404는 ok_404면 None을 돌려준다."""
    last = None
    for attempt in range(retries):
        try:
            r = _session.get(url, params=params, timeout=timeout)
            if r.status_code == 404 and ok_404:
                return None
            if r.status_code == 429 or r.status_code >= 500:
                last = RuntimeError(f"HTTP {r.status_code} from {url}")
                time.sleep(wait * (attempt + 1))
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            time.sleep(wait * (attempt + 1))
    raise RuntimeError(f"요청 실패: {url} ({last})")


def post_json(url, payload, headers=None, timeout=120):
    return _session.post(url, json=payload, headers=headers or {}, timeout=timeout)
