"""All network access: HTTPS only, checked certificates, a timeout and a size limit.

The downloads get run, so the callers also check their SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aynthor import PROJECT_URL, __version__

# GitHub refuses requests without a user agent.
USER_AGENT = f"AynThorCompression/{__version__} (+{PROJECT_URL})"

DEFAULT_TIMEOUT = 30
_CHUNK = 256 * 1024

MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024


class NetworkError(RuntimeError):
    """A failed request, with a message that can be shown as it is.

    `status` is the HTTP status, or None if there was no answer.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """GitHub sends downloads to a CDN. Follow that, but never to plain http."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise NetworkError(
                f"Refused a redirect that leaves HTTPS: {newurl.split('://')[0]}://...")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener() -> urllib.request.OpenerDirector:
    context = ssl.create_default_context()
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=context),
        _HttpsOnlyRedirects(),
    )


def _request(url: str, accept: str | None = None) -> urllib.request.Request:
    if not url.lower().startswith("https://"):
        raise NetworkError(f"Refusing a URL that is not HTTPS: {url}")
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    return urllib.request.Request(url, headers=headers)


def _describe(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return f"{exc.code} {exc.reason}"
    if isinstance(exc, urllib.error.URLError):
        return str(exc.reason)
    return str(exc)


def fetch_json(url: str, timeout: int = DEFAULT_TIMEOUT) -> Any:
    """Fetch a JSON document."""
    try:
        with _opener().open(_request(url, "application/json"), timeout=timeout) as response:
            body = response.read(4 * 1024 * 1024)
        return json.loads(body.decode("utf-8"))
    except NetworkError:
        raise
    except urllib.error.HTTPError as exc:
        raise NetworkError(f"{url} returned {exc.code} {exc.reason}.", exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetworkError(f"Could not reach {url}: {_describe(exc)}") from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise NetworkError(f"{url} did not return readable JSON: {exc}") from exc


def download(
    url: str,
    destination: Path,
    on_progress: Callable[[int], None] | None = None,
    *,
    expected_size: int = 0,
    timeout: int = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
) -> Path:
    """Save `url` to `destination`, and delete it again if the download fails.

    `expected_size` is only for the progress bar.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with _opener().open(_request(url), timeout=timeout) as response, \
                destination.open("wb") as handle:
            declared = expected_size or int(response.headers.get("Content-Length") or 0)
            if declared and declared > max_bytes:
                raise NetworkError(
                    f"{url} says it is {declared / 1e6:.0f} MB, over the "
                    f"{max_bytes / 1e6:.0f} MB limit.")

            last_percent = -1
            while True:
                chunk = response.read(_CHUNK)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise NetworkError(
                        f"{url} sent more than the {max_bytes / 1e6:.0f} MB limit.")
                handle.write(chunk)
                if on_progress and declared:
                    percent = min(99, int(written * 100 / declared))
                    if percent != last_percent:
                        last_percent = percent
                        on_progress(percent)
            if declared and written != declared:
                raise NetworkError(
                    f"{url} stopped early ({written} of {declared} bytes).")
    except NetworkError:
        destination.unlink(missing_ok=True)
        raise
    except urllib.error.HTTPError as exc:
        destination.unlink(missing_ok=True)
        raise NetworkError(f"{url} returned {exc.code} {exc.reason}.", exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        destination.unlink(missing_ok=True)
        raise NetworkError(f"Download failed: {_describe(exc)}") from exc

    if written == 0:
        destination.unlink(missing_ok=True)
        raise NetworkError(f"{url} returned an empty file.")
    if on_progress:
        on_progress(100)
    return destination


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()
