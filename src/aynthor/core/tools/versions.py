"""Look for newer versions of the converters on GitHub."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum

from aynthor.core import net
from aynthor.core.text import version_numbers
from aynthor.core.tools.manifest import ToolSpec
from aynthor.core.tools.pins import effective_version

_GITHUB_REPO = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)")

# Newest first, so this is more than enough.
_TAGS_PER_PAGE = 30

RATE_LIMITED = (
    "GitHub only allows a limited number of checks per hour. Try again later. The installed "
    "version keeps working.")


class Status(str, Enum):
    CURRENT = "current"
    BEHIND = "behind"
    MANUAL = "manual"      # not hosted somewhere this can ask
    UNKNOWN = "unknown"    # the request failed
    PIP = "pip"            # pip resolves its own version


@dataclass(frozen=True)
class VersionReport:
    spec: ToolSpec
    status: Status
    latest: str = ""
    detail: str = ""

    @property
    def label(self) -> str:
        return self.spec.label


def repository_of(spec: ToolSpec) -> str | None:
    """`owner/name` on GitHub, or None."""
    for candidate in (spec.url or "", spec.homepage):
        match = _GITHUB_REPO.match(candidate)
        if match:
            return match.group(1).removesuffix(".git")
    return None


def newer_tags(tags: Iterable[str], pinned: str) -> list[str]:
    current = version_numbers(pinned)
    return sorted({tag for tag in tags if version_numbers(tag) > current}, key=version_numbers)


def rewrite_version_url(url: str, pinned_version: str, tag: str) -> str:
    """The download URL for another version.

    Projects write versions in different ways, such as `26.03` and `7z2603`, so each
    spelling is tried.
    """
    if not url:
        raise ValueError("No download URL to rewrite.")
    old_bare = pinned_version.lstrip("vV")
    new_bare = tag.lstrip("vV")
    pairs = [
        (pinned_version, tag),
        (old_bare, new_bare),
        (f"v{old_bare}", f"v{new_bare}"),
        (f"V{old_bare}", f"V{new_bare}"),
        (old_bare.replace(".", ""), new_bare.replace(".", "")),
    ]
    seen: set[tuple[str, str]] = set()
    ordered: list[tuple[str, str]] = []
    for old, new in pairs:
        if not old or old == new or (old, new) in seen:
            continue
        seen.add((old, new))
        ordered.append((old, new))
    ordered.sort(key=lambda pair: len(pair[0]), reverse=True)

    out = url
    for old, new in ordered:
        if old in out:
            out = out.replace(old, new)
    if out == url:
        raise ValueError(
            f"Could not put {tag!r} into the download URL for pinned {pinned_version!r}."
        )
    return out


def url_for_tag(spec: ToolSpec, tag: str) -> str:
    if not spec.url:
        raise ValueError(f"{spec.label} has no download URL.")
    return rewrite_version_url(spec.url, spec.version, tag)


def fetch_tags(repo: str, timeout: int = net.DEFAULT_TIMEOUT) -> list[str]:
    payload = net.fetch_json(
        f"https://api.github.com/repos/{repo}/tags?per_page={_TAGS_PER_PAGE}",
        timeout=timeout,
    )
    if not isinstance(payload, list):
        raise net.NetworkError(f"{repo} did not return a list of tags.")
    return [str(entry.get("name", "")) for entry in payload if entry.get("name")]


def _explain(exc: net.NetworkError) -> str:
    """A readable message for a failed check. GitHub answers 403 when there were too many
    requests from one address.
    """
    if exc.status in (403, 429):
        return RATE_LIMITED
    return str(exc)


def check_one(spec: ToolSpec, timeout: int = net.DEFAULT_TIMEOUT) -> VersionReport:
    if spec.pip_package:
        return VersionReport(spec, Status.PIP,
                             detail=f"pip resolves {spec.pip_package} itself")

    repo = repository_of(spec)
    if repo is None:
        return VersionReport(spec, Status.MANUAL,
                             detail=f"not published through GitHub; see {spec.homepage}")

    try:
        tags = fetch_tags(repo, timeout)
    except net.NetworkError as exc:
        return VersionReport(spec, Status.UNKNOWN, detail=_explain(exc))

    newer = newer_tags(tags, effective_version(spec))
    if not newer:
        return VersionReport(spec, Status.CURRENT)
    return VersionReport(spec, Status.BEHIND, latest=newer[-1],
                         detail=f"newer: {', '.join(newer[-4:])}")


def check_all(
    specs: Iterable[ToolSpec],
    on_report: Callable[[VersionReport], None] | None = None,
    timeout: int = net.DEFAULT_TIMEOUT,
) -> list[VersionReport]:
    """Check all tools and report each one as it's done.

    After GitHub's rate limit the rest aren't asked.
    """
    reports: list[VersionReport] = []
    limited = False
    for spec in specs:
        if limited and not spec.pip_package and repository_of(spec) is not None:
            report = VersionReport(spec, Status.UNKNOWN, detail=RATE_LIMITED)
        else:
            report = check_one(spec, timeout)
            limited = limited or report.detail == RATE_LIMITED
        reports.append(report)
        if on_report:
            on_report(report)
    return reports


def releases_url(spec: ToolSpec) -> str:
    repo = repository_of(spec)
    return f"https://github.com/{repo}/releases" if repo else spec.homepage
