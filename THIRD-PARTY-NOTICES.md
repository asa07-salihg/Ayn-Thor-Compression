# Third-party notices

The converting is done by the programs below. They belong to their authors and have their own licences. The exe contains most of them and the app downloads the others. They are unchanged and run as separate programs.

| Program | Version | Licence | Used for | Checksum |
|---|---|---|---|:---:|
| [chdman](https://www.mamedev.org/) (MAME) | namDHC v2.0 build | GPL-2.0-or-later | CHD | yes |
| [DolphinTool](https://dolphin-emu.org/) | 2506a | GPL-2.0-or-later | RVZ | **no** |
| [maxcso](https://github.com/unknownbrackets/maxcso) | 1.13.0 | ISC | CSO, ZSO, DAX | yes |
| [7-Zip](https://www.7-zip.org/) | 26.06 | LGPL-2.1-or-later (with unRAR restriction) | 7z, ZIP | yes |
| [ndstrim](https://github.com/Nemris/ndstrim) | 0.2.1 | MIT | NDS trim | yes |
| [rom-converto](https://github.com/DevYukine/rom-converto) | 0.24.0 | MIT | WUA, ZCCI | yes |
| [z3ds_compress](https://github.com/energeticokay/z3ds_compress) | `corruption_fix` | GPL-3.0-or-later | ZCCI, if rom-converto is missing | yes |
| [nsz](https://github.com/nicoboss/nsz) | >= 5.0.0 | MIT | NSZ, XCZ | pip |
| [Batch CIA 3DS Decryptor Redux](https://github.com/xxmichibxx/Batch-CIA-3DS-Decryptor-Redux) | 1.0.6.3 | MIT | Decrypt 3DS | yes |
| [Project_CTR](https://github.com/3DSGuy/Project_CTR) (ctrtool, makerom) | in the above | MIT | Decrypt 3DS | yes |

The addresses and checksums are in [`manifest.py`](src/aynthor/core/tools/manifest.py). [SECURITY.md](SECURITY.md) explains how they're checked and why DolphinTool has no checksum.

`seeddb.bin` was put together by the 3DS homebrew community and comes with Batch CIA 3DS Decryptor Redux.

## Icons

The toolbar icons are from Microsoft's [Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons).

```
MIT License

Copyright (c) 2020 Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Python packages

| Package | Licence |
|---|---|
| [PySide6](https://www.qt.io/qt-for-python) | LGPL-3.0 |
| [nsz](https://github.com/nicoboss/nsz) | MIT |
| [zstandard](https://github.com/indygreg/python-zstandard) | BSD-3-Clause |

The exe contains PySide6, unmodified, under the LGPL.

## References

- Folder names: [ES-DE-Directories](https://github.com/retrogamecorps/ES-DE-Directories)
- 3DS files: [3dbrew](https://www.3dbrew.org/)
- Switch files: [switchbrew](https://switchbrew.org/)
- DS files: [GBATEK](https://problemkaputt.de/gbatek.htm)
- ZCCI files: [zstd seekable format](https://github.com/facebook/zstd/blob/dev/contrib/seekable_format/zstd_seekable_compression_format.md)
