<p align="center">
  <img alt="Ayn Thor Compression" src="docs/images/banner.png" width="100%">
</p>

ROMs take up a lot of space, and every console needs another program to shrink them. Ayn Thor Compression is a free Windows app that does it from one window. Add your games, press **Start**, and each one is converted to a format that emulators open directly.

It can also send the finished games to an Android handheld over USB. They go into the right folders for ES-DE, so there's no card reader and nothing to copy by hand. It's made for the AYN Thor, but it isn't tied to it.

<p align="center">
  <a href="https://github.com/asa07-salihg/Ayn-Thor-Compression/releases/latest/download/AynThorCompression.exe"><img src="https://img.shields.io/badge/Download-for%20Windows-EE5A24?style=for-the-badge" alt="Download for Windows"></a>
</p>

<p align="center">
  <a href="https://github.com/asa07-salihg/Ayn-Thor-Compression/releases"><img src="https://img.shields.io/github/downloads/asa07-salihg/Ayn-Thor-Compression/total?style=for-the-badge&label=Total%20downloads&color=EE5A24" alt="Total downloads"></a>
</p>

> Unofficial. Not affiliated with AYN or Retroid. Only download it from this repository's [Releases](https://github.com/asa07-salihg/Ayn-Thor-Compression/releases). No games or keys are included.

<p align="center">
  <img src="docs/images/ui-dark.png" alt="The queue in the dark theme: games sorted by console, each with the format it becomes" width="49%">
  <img src="docs/images/ui-light.png" alt="The same queue in the light theme" width="49%">
</p>

## Formats

| Console | Becomes | Converted by |
|---|---|---|
| PS1, PS2, PSP, Dreamcast, Saturn, Sega CD, PC Engine CD, Neo Geo CD, 3DO | **CHD** | chdman |
| GameCube, Wii | **RVZ** | DolphinTool |
| Wii U | **WUA** | rom-converto |
| Switch | **NSZ**, **XCZ** | nsz |
| 3DS | **ZCCI**, **ZCIA** | rom-converto |
| DS | trimmed **.nds** | ndstrim |
| SNES, GB, GBC, GBA, Mega Drive, Master System, Game Gear, 32X, PC Engine | **7z** | 7-Zip |
| Arcade, Neo Geo | **ZIP** | 7-Zip |

PSP games can become **CSO** or **ZSO** instead. N64 games stay as they are, because the emulators want a plain `.z64`.

You can go back, too. Add a `.chd`, `.rvz`, `.cso`, `.nsz` or `.zcci` and the app offers to decompress it. Only WUA and trimmed DS games can't be reversed.

## Install

1. Download [AynThorCompression.exe](https://github.com/asa07-salihg/Ayn-Thor-Compression/releases/latest/download/AynThorCompression.exe) and put it in a folder of its own. It needs Windows 10 or newer, and there's nothing to install.
2. Open it. The exe isn't signed, so Windows may show a warning. Press **More info** and then **Run anyway**.
3. The setup guide gets the converter programs ready, asks where your games should go, and looks for your Switch keys.
4. Drop your games or a whole folder into the window and press **Start**.

The format is chosen from the file and its folder. To change it, click the cell under **Becomes**. If something is missing, the app tells you before it starts, and a click on **Failed** explains what went wrong.

## Send games over USB

1. Connect the handheld, unlock it, and choose **File transfer** in its USB notification.
2. Click the destination at the bottom of the window and choose **Straight onto my handheld**. If the SD card has a `ROMs` folder, it's already selected.
3. Press **Start**. Each game is converted on the PC and then sent to the folder of its console, such as `ROMs/psx`.

<p align="center">
  <img src="docs/images/ui-usb.png" alt="Choosing where games go: the SD card or the internal storage of an AYN Thor, a ROMs folder, or next to the original files" width="60%">
</p>

Games that are already there are skipped. If the cable comes out, the converted game is kept, and the next **Start** goes on from there. Games that are already compressed are sent as they are.

A card reader works as well. Choose **Into a ROMs folder** and pick the card.

<details>
<summary><b>Settings for each console</b></summary>

The defaults are fine for most people. If you want other ones, open **Settings > Platform presets**. Every console has its format and options there, and you can always reset them.

<p align="center">
  <img src="docs/images/ui-presets.png" alt="Platform presets: a table with the format and the options of each console" width="80%">
</p>

Some defaults are there for one emulator. PS2 games use zlib and hunk 2048, for example, because NetherSX2 can't open a CHD made with zstd.

**Settings > General** has the rest: what happens if a file is already there, whether each game gets its own folder, and whether the original is deleted afterwards. That last one is off each time you start the app.

</details>

<details>
<summary><b>Switch games</b></summary>

You need the `prod.keys` file from your own Switch. The app looks for it next to the exe and in `%USERPROFILE%\.switch`, or you can choose it yourself. It's never uploaded, and the app won't download one for you.

A base game, its update and its DLC are separate files. The queue keeps them together under one game and shows which is which.

</details>

<details>
<summary><b>3DS games</b></summary>

An encrypted game doesn't get smaller, so it has to be decrypted first. Choose **Decrypt 3DS** under **Becomes**, and then add the decrypted file and compress it.

</details>

<details>
<summary><b>Import a list of games</b></summary>

If you have a list of the games you want on your handheld, press **Import list**. The app finds them in your ROMs folder and adds them. Both of these work:

```
Chrono Cross -> psx -> CHD
| Chrono Cross | psx | CHD |
```

The folder names are the ones [ES-DE](https://github.com/retrogamecorps/ES-DE-Directories) uses. Regions and revisions in the file names don't matter. There's an [example list](examples/sample-list.txt).

</details>

<details>
<summary><b>Updates</b></summary>

**More > Check for updates** looks for a new version of the app, and **Tools > Check for updates** looks for new versions of the converter programs. Nothing is checked or installed unless you press the button.

</details>

<details>
<summary><b>Run it from source</b></summary>

You need Python 3.10 or newer.

```powershell
git clone https://github.com/asa07-salihg/Ayn-Thor-Compression.git
cd Ayn-Thor-Compression
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,build]"
python scripts/fetch_tools.py
python -m aynthor
```

`python packaging/build_exe.py` builds the exe. [CONTRIBUTING.md](CONTRIBUTING.md) has the rest.

</details>

## Is it safe

The converter programs come from their own projects and are compared with a checksum before they're used. DolphinTool is the exception, because Dolphin doesn't publish one. If you have Dolphin, you can use your own copy.

I build the exe from the code in this repository, and each release has a `SHA256SUMS.txt` to check your download with. You can also build it yourself. There's no telemetry. [SECURITY.md](SECURITY.md) has the details.

## What has been tested

Every change is tested on Windows and Linux. That covers the names and folders of the finished files, the options each program gets, and what happens when something fails halfway.

USB sending is tested with a simulated handheld, not with every real one. It should work with any Android device that shows up under **This PC**. If yours doesn't, please [open an issue](https://github.com/asa07-salihg/Ayn-Thor-Compression/issues) with its name and the log.

## Credits

The converting is done by [chdman](https://www.mamedev.org/), [DolphinTool](https://dolphin-emu.org/), [maxcso](https://github.com/unknownbrackets/maxcso), [7-Zip](https://www.7-zip.org/), [nsz](https://github.com/nicoboss/nsz), [rom-converto](https://github.com/DevYukine/rom-converto), [z3ds_compress](https://github.com/energeticokay/z3ds_compress), [ndstrim](https://github.com/Nemris/ndstrim), [Batch CIA 3DS Decryptor Redux](https://github.com/xxmichibxx/Batch-CIA-3DS-Decryptor-Redux) and [Project_CTR](https://github.com/3DSGuy/Project_CTR). Their licences are in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Please only use it with games you own.

If it saved you some space, you can [buy me a coffee](https://buymeacoffee.com/asa07salihg).

[Changelog](CHANGELOG.md) · [MIT license](LICENSE)
