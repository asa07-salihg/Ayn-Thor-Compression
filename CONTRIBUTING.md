# Contributing

You need Python 3.10 or newer.

```powershell
git clone https://github.com/asa07-salihg/Ayn-Thor-Compression.git
cd Ayn-Thor-Compression
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python scripts/fetch_tools.py
python -m aynthor
```

Run these before you open a pull request. CI runs them too, on Windows and Linux.

```powershell
pytest
ruff check .
mypy
```

If you changed a converter, try it with a real game and open the result in the emulator. Write in the pull request which ones you used.

## Where things are

| Folder | What's in it |
|---|---|
| `src/aynthor/core` | Everything except the windows. It must not import Qt, and CI tests it without PySide6 |
| `src/aynthor/core/converters` | One module per converter program |
| `src/aynthor/core/device` | Sending games to a handheld over USB |
| `src/aynthor/core/tools` | The list of converter programs, and installing them |
| `src/aynthor/ui` | The windows |

## Adding a format

1. Add it to `CompressionFormat` in `core/models.py`.
2. Describe it in the catalogue in `core/formats.py`. If two formats use the same extension, the first one in the list is used.
3. Write a `BaseConverter` in `core/converters` and add it to `registry.py`. Most of them only need the program's name and its arguments.
4. Add a panel for its options to `ui/option_panels.py`.
5. Add the program to `core/tools/manifest.py`.
6. Add tests for the name of the output file and for the command line.

The settings window and the menus use the catalogue, so there's nothing to change there.

## Adding or updating a program

Every file in the manifest has a SHA-256. For a zip or 7z, that's the checksum of the file inside it, not of the archive:

```powershell
Get-FileHash .\ndstrim.exe -Algorithm SHA256
```

Link to a release or a commit and never to a branch, because a branch changes. Write the full path of the file inside the archive. The 7-Zip archive has three files called `7za.exe`, for example, and only one is the 64-bit version.

`python scripts/check_tool_updates.py` lists the programs that have a newer version.

## Tests

The tests need no games and no converter programs. If you need a file, build it in the test. `tests/conftest.py` makes 3DS headers, and `tests/test_z3ds.py` makes whole ZCCI files.

`tests/test_ui_smoke.py` is the only file that uses Qt.

## Releasing

1. Changes are collected under `## Unreleased` in `CHANGELOG.md`. Rename that heading to the new version.
2. Set the same version in `src/aynthor/__init__.py` and `pyproject.toml`.
3. Commit and push, and wait for CI.
4. Run `python scripts/fetch_tools.py` and `python packaging/build_exe.py`, and try the exe.
5. Run the `gh release create` command that the build prints. The updater needs both `AynThorCompression.exe` and `SHA256SUMS.txt`, with exactly these names.

After changing `logo.svg` or `logo-small.svg`, run `python scripts/make_icons.py`.

## Security

Read [SECURITY.md](SECURITY.md) before you change anything about downloads, checksums or keys. All network access goes through `core/net.py`, and the app never runs a program it finds on `PATH`.
