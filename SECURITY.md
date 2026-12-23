# Security

Found something that could harm other users? Please [report it privately](https://github.com/asa07-salihg/Ayn-Thor-Compression/security/advisories/new) and not as an issue.

## Converter programs

The app downloads programs and runs them, so this is the part that matters most.

- Each program comes from its own project, over HTTPS. A redirect to plain HTTP is refused.
- The file is unpacked in a temporary folder and compared with the SHA-256 in [`manifest.py`](src/aynthor/core/tools/manifest.py). It's only copied to `tools` if it matches.
- Only the files named in the manifest are taken from an archive.
- The Tools window compares the files in `tools` again, and shows **Needs update** for one that is old or was changed.
- The app never runs a converter it finds on `PATH`.
- Every file is passed to a converter with its full path, so a game called `-o` can't be read as an option.

Two cases are weaker than that:

- **DolphinTool has no checksum**, because Dolphin doesn't publish one. The Tools window marks it as unverified. You can use the `DolphinTool.exe` from your own Dolphin instead.
- **Tools > Check for updates** can install versions that are newer than the manifest. There's nothing to compare those with, so you're trusting the project's own release page. The app saves their checksum, so the Tools window still notices if a file changes later. Nothing is installed until you press the button.

nsz is a Python package. The exe already has it inside. If you run the app from source, pip installs it.

## Updating the app

The app only looks for a new version when you press **More > Check for updates**, and only installs it when you say so. The download has to match the `SHA256SUMS.txt` of that release.

The exe is built from the tagged source with [`build_exe.py`](packaging/build_exe.py), and you can build it yourself the same way. It isn't signed, so Windows shows a warning the first time. To check it yourself, compare this with `SHA256SUMS.txt`:

```powershell
Get-FileHash .\AynThorCompression.exe -Algorithm SHA256
```

## Switch keys

The app never downloads, uploads or shares `prod.keys`. It uses the file you choose, or one it finds next to the exe or in `%USERPROFILE%\.switch`.

nsz only reads keys from its own folder. The app copies the file there for one conversion and deletes the copy afterwards. The log only shows the name of the folder the keys are in, because people paste the log into bug reports.

## Your files

Nothing is uploaded, and there's no telemetry. The app only goes online to install programs and to check for updates, and only when you ask.

- **Delete the original after it converts** is off each time you start the app. An original is only deleted if the converter succeeded and wrote a new file.
- **NDS trim** changes the file itself if the result has the same name and folder.
- If a conversion fails or you stop it, the unfinished file is deleted.
- The names in an imported list can't make the app write outside your output folder.
