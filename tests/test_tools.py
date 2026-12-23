"""The list of tools and the checks before one is installed."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import pytest

from aynthor.core.tools.manager import ToolError, ToolsManager
from aynthor.core.tools.manifest import (
    BOOTSTRAP_KEY,
    INSTALLABLE,
    SPECS_BY_KEY,
    TOOL_SPECS,
    ToolFile,
    ToolSpec,
)

# Dolphin doesn't publish checksums. Nothing else may be here without a reason.
UNVERIFIABLE = {"DolphinTool"}


def test_keys_are_unique():
    keys = [spec.key for spec in TOOL_SPECS]
    assert len(keys) == len(set(keys))


def test_every_download_is_over_https():
    for spec in TOOL_SPECS:
        if spec.url:
            assert spec.url.startswith("https://"), spec.key


def test_every_tool_records_where_it_came_from():
    for spec in TOOL_SPECS:
        assert spec.homepage.startswith("https://"), spec.key
        assert spec.license, spec.key
        assert spec.version, spec.key


def test_only_the_documented_entry_lacks_a_checksum():
    without = {
        spec.key for spec in TOOL_SPECS
        if any(f.sha256 is None for f in spec.files)
    }
    assert without == UNVERIFIABLE


def test_checksums_look_like_sha256():
    for spec in TOOL_SPECS:
        for wanted in spec.files:
            if wanted.sha256 is None:
                continue
            assert len(wanted.sha256) == 64, f"{spec.key}/{wanted.name}"
            assert wanted.sha256 == wanted.sha256.lower()
            int(wanted.sha256, 16)  # raises if it is not hex


def test_archive_entries_name_a_member():
    for spec in TOOL_SPECS:
        if spec.archive == "exe":
            continue
        for wanted in spec.files:
            assert wanted.member, f"{spec.key}/{wanted.name} has no archive path"


def test_seven_zip_pins_the_x64_build():
    """The archive has a 32-bit 7za.exe at the top and the 64-bit one in a folder."""
    members = {f.name: f.member for f in SPECS_BY_KEY["7z"].files}
    assert members["7za.exe"] == "x64/7za.exe"
    assert members["7za.dll"] == "x64/7za.dll"


def test_the_3ds_decryptor_is_pinned_to_a_commit_not_a_branch():
    url = SPECS_BY_KEY["3ds-decryptor"].url
    assert "refs/heads" not in url
    assert "/archive/" in url


def test_archive_types_are_ones_the_manager_understands():
    assert {spec.archive for spec in TOOL_SPECS} <= {"exe", "zip", "7z"}


def test_bootstrap_is_excluded_from_the_installable_list():
    assert BOOTSTRAP_KEY not in {spec.key for spec in INSTALLABLE}


def test_pip_installed_tools_declare_no_files():
    for spec in TOOL_SPECS:
        if spec.pip_package:
            assert spec.files == ()


def make_spec(sha: str | None) -> ToolSpec:
    return ToolSpec(
        key="test", label="Test", description="", homepage="https://example.invalid",
        license="MIT", version="1.0",
        files=(ToolFile("tool.exe", sha256=sha),),
    )


def test_verify_accepts_a_matching_file(tmp_path: Path):
    target = tmp_path / "tool.exe"
    target.write_bytes(b"payload")
    digest = hashlib.sha256(b"payload").hexdigest()
    ToolsManager._verify(make_spec(digest), {"tool.exe": target})


def test_verify_rejects_a_tampered_file(tmp_path: Path):
    target = tmp_path / "tool.exe"
    target.write_bytes(b"something else entirely")
    digest = hashlib.sha256(b"payload").hexdigest()
    with pytest.raises(ToolError, match="does not match the checksum"):
        ToolsManager._verify(make_spec(digest), {"tool.exe": target})


def test_verify_skips_an_entry_with_no_checksum(tmp_path: Path):
    target = tmp_path / "tool.exe"
    target.write_bytes(b"anything")
    ToolsManager._verify(make_spec(None), {"tool.exe": target})


def test_member_lookup_prefers_the_exact_path(tmp_path: Path):
    (tmp_path / "x64").mkdir()
    (tmp_path / "7za.exe").write_bytes(b"32-bit")
    (tmp_path / "x64" / "7za.exe").write_bytes(b"64-bit")
    found = ToolsManager._find_member(tmp_path, ToolFile("7za.exe", member="x64/7za.exe"))
    assert found.read_bytes() == b"64-bit"


def test_member_lookup_sees_through_a_versioned_top_directory(tmp_path: Path):
    nested = tmp_path / "Repo-2fb1ac5" / "bin"
    nested.mkdir(parents=True)
    (nested / "ctrtool.exe").write_bytes(b"tool")
    found = ToolsManager._find_member(tmp_path, ToolFile("ctrtool.exe", member="bin/ctrtool.exe"))
    assert found == nested / "ctrtool.exe"


def test_member_lookup_returns_none_when_absent(tmp_path: Path):
    assert ToolsManager._find_member(tmp_path, ToolFile("missing.exe")) is None


def test_member_lookup_does_not_match_a_partial_name(tmp_path: Path):
    (tmp_path / "not7za.exe").write_bytes(b"decoy")
    assert ToolsManager._find_member(tmp_path, ToolFile("7za.exe")) is None


def test_zip_staging_extracts_only_the_named_members(tmp_path: Path, monkeypatch):
    archive = tmp_path / "download.bin"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("wanted.exe", "good")
        zf.writestr("unwanted.dll", "surprise")

    spec = ToolSpec(
        key="test", label="Test", description="", homepage="https://example.invalid",
        license="MIT", version="1.0", archive="zip",
        files=(ToolFile("wanted.exe", member="wanted.exe",
                        sha256=hashlib.sha256(b"good").hexdigest()),),
    )
    manager = ToolsManager.__new__(ToolsManager)
    manager.tools_root = tmp_path / "tools"
    manager.tools_root.mkdir()

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    archive.replace(scratch / "download.bin")
    staged = manager._stage(spec, scratch / "download.bin", scratch)

    assert set(staged) == {"wanted.exe"}
    ToolsManager._verify(spec, staged)


def staging_manager(tmp_path: Path) -> ToolsManager:
    manager = ToolsManager.__new__(ToolsManager)
    manager.tools_root = tmp_path / "tools"
    manager.tools_root.mkdir(exist_ok=True)
    manager._available = {}
    return manager


def test_a_zip_with_a_traversing_entry_is_rejected_before_extraction(tmp_path: Path):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("tool.exe", "harmless")
        zf.writestr("../../pwned.exe", "not harmless")

    manager = staging_manager(tmp_path)
    into = tmp_path / "unpacked"
    into.mkdir()
    with pytest.raises(ToolError, match="outside"):
        manager._extract_zip(archive, into)
    assert not (tmp_path.parent / "pwned.exe").exists()


def test_a_normal_zip_extracts(tmp_path: Path):
    archive = tmp_path / "fine.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("bin/tool.exe", "content")

    manager = staging_manager(tmp_path)
    into = tmp_path / "unpacked"
    into.mkdir()
    manager._extract_zip(archive, into)
    assert (into / "bin" / "tool.exe").read_text() == "content"


def test_a_member_resolved_outside_the_root_is_refused(tmp_path: Path):
    root = tmp_path / "unpacked"
    root.mkdir()
    outside = tmp_path / "elsewhere.exe"
    outside.write_text("x")
    with pytest.raises(ToolError, match="outside"):
        ToolsManager._assert_inside(root, outside)


def test_a_member_inside_the_root_is_accepted(tmp_path: Path):
    root = tmp_path / "unpacked"
    root.mkdir()
    inside = root / "bin" / "tool.exe"
    inside.parent.mkdir()
    inside.write_text("x")
    assert ToolsManager._assert_inside(root, inside) == inside.resolve()


def test_availability_is_cached_until_refreshed(tmp_path: Path, monkeypatch):
    manager = staging_manager(tmp_path)
    probes = []
    monkeypatch.setattr(ToolsManager, "_probe",
                        lambda self, key: probes.append(key) or False)

    manager.is_available("chdman")
    manager.is_available("chdman")
    manager.is_available("chdman")
    assert probes == ["chdman"]

    manager.refresh()
    manager.is_available("chdman")
    assert probes == ["chdman", "chdman"]


def test_an_unknown_key_is_simply_unavailable(tmp_path: Path):
    assert staging_manager(tmp_path).is_available("not-a-tool") is False


def test_a_github_hosted_tool_is_checkable():
    from aynthor.core.tools.versions import repository_of

    assert repository_of(SPECS_BY_KEY["maxcso"]) == "unknownbrackets/maxcso"
    assert repository_of(SPECS_BY_KEY["rom-converto"]) == "DevYukine/rom-converto"


def test_dolphin_is_the_only_tool_that_cannot_be_checked():
    from aynthor.core.tools.versions import repository_of

    unreachable = {s.key for s in INSTALLABLE if repository_of(s) is None and not s.pip_package}
    assert unreachable == {"DolphinTool"}


def test_a_tag_with_no_numbers_never_looks_newer():
    from aynthor.core.tools.versions import newer_tags

    assert newer_tags(["nightly", "latest"], "1.0.0") == []


def test_only_genuinely_newer_tags_are_reported():
    from aynthor.core.tools.versions import newer_tags

    tags = ["v0.14.0", "v0.15.0", "v0.19.0", "v0.20.0"]
    assert newer_tags(tags, "0.15.0") == ["v0.19.0", "v0.20.0"]


def test_double_digit_upstream_versions_sort_correctly():
    from aynthor.core.tools.versions import newer_tags

    assert newer_tags(["1.9.0", "1.10.0"], "1.9.0") == ["1.10.0"]


def test_a_pip_installed_tool_is_not_asked_about(monkeypatch):
    from aynthor.core.tools import versions

    monkeypatch.setattr(versions, "fetch_tags",
                        lambda *a, **k: pytest.fail("should not have asked"))
    report = versions.check_one(SPECS_BY_KEY["nsz"])
    assert report.status is versions.Status.PIP


def test_a_failed_check_is_reported_not_raised(monkeypatch):
    from aynthor.core import net
    from aynthor.core.tools import versions

    monkeypatch.setattr(versions, "fetch_tags",
                        lambda *a, **k: (_ for _ in ()).throw(net.NetworkError("offline")))
    report = versions.check_one(SPECS_BY_KEY["maxcso"])
    assert report.status is versions.Status.UNKNOWN
    assert "offline" in report.detail


def test_a_behind_tool_reports_the_newest_tag(monkeypatch):
    from aynthor.core.tools import versions

    monkeypatch.setattr(versions, "fetch_tags", lambda *a, **k: ["v1.13.0", "v1.14.0"])
    report = versions.check_one(SPECS_BY_KEY["maxcso"])
    assert report.status is versions.Status.BEHIND
    assert report.latest == "v1.14.0"


def test_a_current_tool_reports_nothing_newer(monkeypatch):
    from aynthor.core.tools import versions

    monkeypatch.setattr(versions, "fetch_tags", lambda *a, **k: ["v1.12.0", "v1.13.0"])
    assert versions.check_one(SPECS_BY_KEY["maxcso"]).status is versions.Status.CURRENT


def test_a_rate_limited_check_explains_itself(monkeypatch):
    """GitHub answers 403, which looks like missing permission."""
    from aynthor.core import net
    from aynthor.core.tools import versions

    def refuse(*_a, **_k):
        raise net.NetworkError("... returned 403 Forbidden.", 403)

    monkeypatch.setattr(versions, "fetch_tags", refuse)
    report = versions.check_one(SPECS_BY_KEY["maxcso"])
    assert report.status is versions.Status.UNKNOWN
    assert report.detail == versions.RATE_LIMITED
    assert "403" not in report.detail


def test_the_rest_are_not_asked_once_github_is_rate_limiting(monkeypatch):
    from aynthor.core import net
    from aynthor.core.tools import versions

    calls = []

    def refuse(repo, *_a, **_k):
        calls.append(repo)
        raise net.NetworkError("... returned 403 Forbidden.", 403)

    monkeypatch.setattr(versions, "fetch_tags", refuse)
    specs = [SPECS_BY_KEY["maxcso"], SPECS_BY_KEY["ndstrim"], SPECS_BY_KEY["nsz"]]
    reports = versions.check_all(specs)

    assert len(calls) == 1
    assert [r.status for r in reports] == [
        versions.Status.UNKNOWN, versions.Status.UNKNOWN, versions.Status.PIP,
    ]
    assert reports[1].detail == versions.RATE_LIMITED


def test_a_tool_that_no_longer_matches_the_manifest_is_reported_outdated(tmp_path, monkeypatch):
    """The file is there, but it's from an older version of the app."""
    from aynthor.core.tools import manager as manager_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    mgr = manager_module.ToolsManager()

    spec = SPECS_BY_KEY["ndstrim"]
    target = tmp_path / spec.files[0].name
    target.write_bytes(b"an older build")

    assert mgr.is_available("ndstrim") is True
    assert mgr.matches_manifest("ndstrim") is False
    assert "ndstrim" in mgr.outdated()


def test_a_tool_that_matches_is_not_reported_outdated(tmp_path, monkeypatch):
    import hashlib
    from dataclasses import replace

    from aynthor.core.tools import manager as manager_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    mgr = manager_module.ToolsManager()

    spec = SPECS_BY_KEY["ndstrim"]
    payload = b"the pinned build"
    (tmp_path / spec.files[0].name).write_bytes(payload)

    pinned = replace(spec, files=(
        replace(spec.files[0], sha256=hashlib.sha256(payload).hexdigest()),))
    monkeypatch.setitem(manager_module.SPECS_BY_KEY, "ndstrim", pinned)

    assert mgr.matches_manifest("ndstrim") is True
    assert "ndstrim" not in mgr.outdated()


def test_the_entry_with_no_checksum_cannot_be_called_outdated(tmp_path, monkeypatch):
    from aynthor.core.tools import manager as manager_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    mgr = manager_module.ToolsManager()
    (tmp_path / "DolphinTool.exe").write_bytes(b"whatever this is")

    assert mgr.matches_manifest("DolphinTool") is True


def test_no_module_falls_back_to_an_executable_from_PATH():
    """Nobody has checked those."""
    import ast

    source = Path(__file__).resolve().parents[1] / "src" / "aynthor"
    offenders = []
    for path in source.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and node.attr == "which"
                    and isinstance(node.value, ast.Name) and node.value.id == "shutil"):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_an_archive_that_unpacks_to_absurd_size_is_refused(tmp_path, monkeypatch):
    import zipfile

    from aynthor.core.tools import manager as manager_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    monkeypatch.setattr(manager_module, "_MAX_UNPACKED", 1024)
    mgr = manager_module.ToolsManager()

    archive = tmp_path / "bomb.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("payload.bin", b"\0" * 65536)

    with pytest.raises(manager_module.ToolError, match="unpacks to"):
        mgr._extract_zip(archive, tmp_path / "into")


def test_an_archive_with_absurdly_many_members_is_refused(tmp_path, monkeypatch):
    import zipfile

    from aynthor.core.tools import manager as manager_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    monkeypatch.setattr(manager_module, "_MAX_MEMBERS", 3)
    mgr = manager_module.ToolsManager()

    archive = tmp_path / "many.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for i in range(5):
            zf.writestr(f"f{i}.bin", b"x")

    with pytest.raises(manager_module.ToolError, match="entries"):
        mgr._extract_zip(archive, tmp_path / "into")


def test_url_for_tag_rewrites_7zip_and_rom_converto_urls():
    from aynthor.core.tools.versions import rewrite_version_url

    seven = rewrite_version_url(
        "https://github.com/ip7z/7zip/releases/download/26.03/7z2603-extra.7z",
        "26.03",
        "26.06",
    )
    assert seven.endswith("/26.06/7z2606-extra.7z")

    rom = rewrite_version_url(
        "https://github.com/DevYukine/rom-converto/releases/download/v0.21.0/"
        "rom-converto-cli-windows-x64.exe",
        "0.21.0",
        "v0.24.0",
    )
    assert "/v0.24.0/" in rom


def test_url_for_tag_rewrites_maxcso_urls_with_repeated_version():
    from aynthor.core.tools.versions import rewrite_version_url

    url = rewrite_version_url(
        "https://github.com/unknownbrackets/maxcso/releases/download/v1.13.0/"
        "maxcso_v1.13.0_windows.7z",
        "1.13.0",
        "v1.14.0",
    )
    assert url.endswith("/v1.14.0/maxcso_v1.14.0_windows.7z")


def test_a_local_pin_overrides_the_manifest_checksum(tmp_path, monkeypatch):
    """An update installed with Check for updates is newer than the list."""
    from aynthor.core.tools import manager as manager_module
    from aynthor.core.tools import pins as pins_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    monkeypatch.setattr(pins_module, "tools_dir", lambda: tmp_path)
    mgr = manager_module.ToolsManager()

    payload = b"local-newer-ndstrim"
    (tmp_path / "ndstrim.exe").write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    pins_module.save_pin(
        "ndstrim",
        version="9.9.9",
        url="https://example.invalid/ndstrim.exe",
        files={"ndstrim.exe": digest},
    )

    assert mgr.matches_manifest("ndstrim") is True
    assert mgr.outdated() == []
    assert pins_module.effective_version(SPECS_BY_KEY["ndstrim"]) == "9.9.9"


def test_upgrade_installs_a_newer_tag_and_records_its_hash(tmp_path, monkeypatch):
    from aynthor.core.tools import manager as manager_module
    from aynthor.core.tools import pins as pins_module

    monkeypatch.setattr(manager_module, "tools_dir", lambda: tmp_path)
    monkeypatch.setattr(pins_module, "tools_dir", lambda: tmp_path)

    payload = b"upgraded-rom-converto"
    digest = hashlib.sha256(payload).hexdigest()

    def fake_download(url, dest):
        dest.write_bytes(payload)
        return dest

    monkeypatch.setattr(manager_module.net, "download", fake_download)
    mgr = manager_module.ToolsManager()
    mgr.upgrade("rom-converto", "v0.24.0")

    assert (tmp_path / "rom-converto.exe").read_bytes() == payload
    pin = pins_module.load_pins()["rom-converto"]
    assert pin["version"] == "v0.24.0"
    assert pin["files"]["rom-converto.exe"] == digest
    assert mgr.matches_manifest("rom-converto") is True
