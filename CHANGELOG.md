# Changelog

Notable changes, newest first. Versions follow
[semantic versioning](https://semver.org/).

## 1.7.0

- **Adding a whole card is much faster.** 2,000 SNES games used to take about 10 seconds to appear in the queue, and now it's less than one. With a folder for each game it was 40 seconds.
- **The window is redesigned.** Every console has a tab in its own colour, like the label on the spine of a game, and the rest is out of the way. More games fit on the screen.
- **You can see how much each game shrank.** The bar in the Saved column is the old file, and the orange part is what's left of it.
- **You can see how a run is going.** Under the queue there's the current game, how much is done, about how long it still takes, and how much space you've saved. The percentage is in the window title too, so you can see it in the taskbar.
- **Headings show the console's name**, how many games it has, and how big they are.
- **New icons and a new app icon.**
- The setup guide lists what each program is for, and the buttons of the finish window are no longer cut off.
- **Games are sorted by console, wherever they come from.** Files from Downloads get a heading too. If you change a game's console, it moves to the right heading. Games run in the order you see them.
- **You can choose the ROMs folder on the handheld in the folder window again.** The app didn't recognise what you picked there.
- **DS games are trimmed.** Without a ROMs folder or a handheld as the destination, they were always skipped as already there.
- **An unfinished file never looks like a finished one.** A game only gets its real name once it's complete. Before, a conversion that failed, was cancelled or lost power left half a file, and the next Start skipped the game because of it. If you replace files, the old one is kept until the new one is done.
- **Cancel isn't a failure.** The game you stopped says Skipped and runs again on the next Start. You can also add `.7z` files after a cancel, which didn't work until the next run.
- **Sending a disc goes on where it stopped.** If the cable comes out halfway through a `.cue` with many tracks, the ones already on the handheld aren't refused or sent again.
- **Unzipped games no longer fill up your PC.** After sending one to the handheld, the unzipped copy stayed on the PC.
- **Unzip and Decompress are offered for the right files.** They were missing for some `.7z` files and shown for some that weren't compressed.
- **Size and Saved are right for discs.** A disc in a zip counted as a few bytes, and so did one that was decompressed to `.cue`.
- **A console preset only shows its own options.** After you looked at one console, the next one could show and save its options.
- **The setup guide selects your handheld** if it's plugged in.
- Settings, Tools and the destination are locked while games are running, and the Tools window stays open while it installs something.
- Console presets are written in words, such as "DVD, zlib, 2 KB blocks".
- The messages for a failed game are clearer, for example when the handheld can't be reached or the disk is full.
- Hidden files that macOS leaves on SD cards are no longer added.
- The CHD option "Overwrite existing" is gone. Settings > General decides that for every format.
- More > Report a problem opens the issue page.

## 1.6.0

- **Tools > Check for updates can install newer converters.** When a project has moved on, Update N tools downloads that build, hashes it, and keeps the hash next to the tool so the next open still trusts it. DolphinTool stays a hand copy because it has no checksum.
- **7-Zip is 26.06 and rom-converto is 0.24.0.** After you move from 1.5.0, Tools shows Needs update for the old copies; Install / Update replaces them with the pins in this release.
- **The ROMs folder on the handheld can be chosen.** The folder window lists a device that has no drive letter. Pick the handheld, its SD card, or the `ROMs` folder and games go there. A folder saved by an older build that showed up as a long `::{...}` id is ignored, so Add files works again.
- **Stop stops the tool that is running.** Cancel ends chdman, 7-Zip and the other programs instead of waiting them out. If you stop while a game is on its way to the handheld, the copy already there is left alone.
- **A file already on the handheld is not replaced by a different game.** Two discs that both list `track01.bin` no longer overwrite each other. `Game.chd` and `game.chd` in the same run no longer delete each other. A copy that arrives short is a failure, and the original on the PC is not deleted. A delete the device refuses is a failure too.
- **A full card is refused before the conversion.** The free space is checked first, so a batch does not spend the time converting and then fail to send.
- **Overwrite replaces an existing CHD.** That conflict setting now tells chdman to replace the file. A half-written CHD left by a stopped run is removed before the next Start.
- **Unzip onto the handheld sends the files inside the folder.**
- **Your folder names are kept.** A card that uses `genesis`, `sfc`, `neogeo`, `megacd` or `tg16` gets new games in those folders. A folder under `ROMs` that the app does not know is not filed as some other console. `Wii ISOs` is read as Wii.
- **A list matches the title you typed.** `Tekken 3` no longer matches Tekken 2. The `.cue` is queued, not the `.bin` beside it. Lines that say `genesis`, `sfc` or `fba` are kept.
- **Files that are already compressed stay that way.** `.zcci`, `.xcz`, `.zso` and `.dax` are copied. They are not expanded. Opening a PS2 or PSP CHD writes an `.iso`.
- **A zip with no ROM in it is left where it is.** A zip that holds one ROM keeps that ROM's name.
- **Switch games with similar names stay apart.** Bayonetta 2 is not filed as Bayonetta. An update or DLC still joins its own base game.
- **Game folders follow the checkbox.** With it off, new rows stay flat. Turning it off takes apart rows that were grouped only because the box was on. A folder that already exists on the card is left as it is.
- **The queue stays put during a run.** Rows cannot be deleted, renamed or retargeted until the batch finishes. Pressing Start again skips rows that already say Done. Dragging a row no longer deletes it. Dropping a file on a console heading uses that console's format. A file that did not shrink shows 0%, not a warning.
- **An update installs from a folder whose name has ü, ı or &.** The new copy starts afterwards. A download that stops early is reported as incomplete.
- **A tool that exits with an error is a failed row.** That covers 3DS decrypt and NDS trim. Zips that Windows wrote with Deflate64 are unpacked with 7-Zip. Accented names in a 7-Zip listing stay intact.

## 1.5.0

- **Send games straight to a handheld over USB.** Plug an Android handheld in,
  choose it as the destination, and each game is converted on the PC and then
  sent into its console's folder under `ROMs`. It works with the SD card and
  with internal storage, and it doesn't need a drive letter. A game already
  on the device is skipped, and one that fails to send is kept so the next
  Start sends it without converting it again.
- **Skipping happens when a game's turn comes, not when you add it.** A
  `.chd` or `.7z` that is already in the right format used to be turned away
  at the door, which meant it could never be moved to a card or a handheld.
  It's queued now. With nowhere else to go it reads "Already done", and once
  a destination is chosen it becomes a move.
- **Rows follow the destination.** Choose a card or a handheld and files that
  only need copying switch to Move; take it away and they switch back. A
  direction you picked by hand is left alone.
- **Cue sheets travel with their tracks.** Moving, sending or deleting a
  `.cue` or `.gdi` now does the same to every `.bin` it lists, and the Size
  column counts the whole disc instead of a 2 KB sheet. Converting a cue
  with "delete originals" on removes the tracks too.
- **Drag and drop works everywhere.** Files dragged from Explorer onto a
  queue that already has rows used to be turned away. They're added now,
  wherever in the window they land, and a file dropped on a game folder
  joins that game.
- **A cleaner window.** Each console folder in the queue is a heading band,
  the format each game becomes is a coloured tag, Skipped has its own mark,
  and sending to a device gets an arrow next to its bar. The toolbar above
  the queue loses its dashed box, and the destination at the bottom is a
  button you can see is a button.
- **A new logo:** a game card squashed flat, and pulling a face about it.
- The folder window lists drives with a letter again. 1.4.1 let it show a
  handheld under This PC, but a folder picked there could not be written to.
  Choose the handheld under "Straight onto my handheld" instead.

## 1.4.1

- The folder window now lists a handheld connected under This PC, such as the
  AYN Thor. The old window only showed drives with a letter.

## 1.4.0

Made for people who have never heard of CHD. Everything here is about getting
a first batch of games converted without opening the log.

- **A new look.** A new logo, line icons on every button, an empty window
  that lays the job out in three steps, a progress bar in each row while it
  converts, and a tick or a red Failed when it is done.
- **A setup guide on first launch.** Install the converter programs, choose
  your ROMs folder (on an SD card, a USB drive or this computer) or keep the
  results next to the originals, and point at `prod.keys` if you have Switch
  games. Every step can be skipped, and More > Setup guide opens it again.
- **Start checks first.** Missing programs, a missing `prod.keys`, and files
  whose console isn't known (which would land next to the original instead
  of in the ROMs folder) are listed before anything runs, each with a fix or
  a way to leave those files out. Skipped rows say "Skipped" and stay queued.
- **Failures explain themselves.** Click "Failed", or right-click and pick
  "What went wrong?", for a plain explanation and a button that fixes it:
  open Tools, choose the keys, open the folder, or get 7-Zip. The converter's
  own text is under "Show technical details".
- **A summary when a batch ends:** how many games finished, how much space
  was saved, what failed, and a button that opens the folder. The taskbar
  button flashes if the window is behind something else.
- **Plainer words everywhere.** The bottom bar says where games will go and
  counts the files that could not be added. Rows read Ready, Working... and
  Done. A file with no known console says Choose... in the Platform column,
  and every column header and Becomes cell explains itself on hover.
- **Tools and Settings are easier to read.** Tools lists each program as
  Ready, Not installed or Needs update, with what it is for; versions and
  licences are behind "Show details". Settings puts the ROMs folder first and
  files the format pages under "Advanced (optional)".
- Every converter reports a missing program in the same words, so the
  explanation can always point at Tools.
- The file sizes and savings in the queue were drawn in a tiny font. They are
  readable now.
- Running the UI tests on Windows no longer wipes the app's saved settings.

## 1.3.3

- **Part is clickable.** Base, Update and DLC are guessed from the filename
  and that guess is sometimes wrong. Click the Part cell (or the row menu)
  to set it. The game folder follows the file you mark as Base.
- **An XCI cart stays the base game.** A title like "Party Pack" was read as
  DLC, and a cart with no title id did not join the NSP update that had one,
  so the same game became two folders. The cart is Base unless its title id
  or an explicit `[Update]` / `[DLC]` tag says otherwise, and it shares a
  folder with the NSP update and DLC.

## 1.3.2

Bug fixes. I went back over 1.3.1 and found these. Every one of them has a
test now.

- A cue sheet and its `.bin` tracks came in as four rows. Three handed a raw
  track to chdman and all four wrote the same CHD, so only the last one
  survived. Just the sheet gets a row now.
- An archive holding several games named them all after the archive, so they
  all wrote to one file. Two games out of three were gone.
- Two rows could claim the same output path. Rename didn't stop it, which is
  the one thing rename is for.
- Saturn, Sega CD, PC Engine CD, Neo Geo CD, 3DO and PC-FX discs were written
  into `ROMs/psx`, and a Mega Drive cartridge was handed to chdman.
- Dropping a `.cso` queued it for compression to CHD. `.dax` could be written
  and then not read back.
- Picking a format in the menu changed rows that couldn't take it, so a SNES
  cartridge could end up at chdman.
- Switch DLC never joined its base game, and a base game with "pack" in its
  name was read as DLC. The Jackbox Party Pack got merged with the next one.
- NSZ wrote a file nobody had agreed on, and on rename it wrote over the file
  the conflict policy had just stepped around.
- A file joined to a folder already on the card was given the name of the ROM
  sitting in there.
- A zero-padded `(Disc 01)` wasn't read as disc one, so the folder had nothing
  ES-DE could launch.
- Delete the source never fired on a Move. The log claimed the output was
  already there.
- A copy that ran out of room left a half-written ROM at the destination, and
  skip meant you never heard about it again.
- 7-Zip merged into an existing archive instead of replacing it.
- Renaming a game folder could stop halfway and leave it unlaunchable.
- Turning on game folders made every already-correct ROM on a card fail.
- Adding a file collapsed the whole queue tree.
- A result for a row you had removed was painted onto some other row.
- Files already on the card were counted in the footer as work.
- Master System, Game Gear, PC Engine, 32X and SG-1000 had a preset and no
  extension that reached it.
- A folder on the way down could beat the real platform folder, so a ps2 ISO
  under a folder called Steam lost its platform.
- A list saved from Notepad as Unicode imported nothing, and one with a BOM
  lost its first line.
- A RAR that opened fine but held nothing useful told you to install 7-Zip.
- A file whose name starts with a dash was read as a switch by 7-Zip and the
  extraction was refused.
- A title with a full stop in it lost everything after it when matched against
  the card.

## 1.3.1

- **CI fixes for the 1.3.0 suite.** Import sort in the unpack test, a UTF-8
  BOM on `test_place.py`, and UI smoke isolation so one test's
  `game_folders=True` no longer leaks into later windows. Files that only
  need placing into a game folder now queue as Move.

## 1.3.0

- **Switch Update/DLC stay under an XCI base.** When the base is
  `Game.xci/Game.xci`, same-game `.nsp` updates and DLC no longer invent a
  sibling `Game.nsp/` folder; they write into the base tree.
- **RAR/7z members with `[title id]` extract correctly.** 7-Zip treated
  `[0100…]` as a wildcard and unpacked nothing; Move now selects by title id
  (or falls back to a full extract) so Switch update RARs no longer fail after
  unpacking.
- **In-place game folders work on Windows.** Folding `Game.chd` into
  `Game.chd/Game.chd` no longer fails with "Cannot create a file when that
  file already exists"; the file is moved aside, the folder is created, then
  the ROM is moved in.
- **Rename updates the primary ROM too.** Renaming a game folder also
  renames `Old.nsp/Old.nsp` to `New.nsp/New.nsp`, so ES-DE can still launch it.
- **Queue sizes use the ROM, not the archive.** A peeked zip/rar row shows
  (and saves against) the member's size, not the whole archive's. On-disk
  seed rows count toward the footer total.
- **Settings stays on screen.** The dialog is capped to the available
  desktop area; tall pages scroll inside instead of growing past the display.
- **Game-folder Becomes is multi-select.** Click Becomes (or Platform) on a
  tree folder to change every child; several selected folders apply together.
  Choosing Move also renames the folder from `.nsz` to `.nsp` so the label
  matches what will actually be written.
- **Large Moves no longer sit on 99%.** After a RAR/zip unpack finishes, the
  copy into the game folder reports its own progress instead of freezing the
  bar until a silent 14 GB copy ends.
- **Move from zip/rar writes once.** The member goes straight into the game
  folder, with no sibling `.aynthor-unpack-*` holding a second copy.
- **Each game can go in a folder named like its primary file.** Settings >
  General has "Put each game in its own folder", which writes
  `psx/Final Fantasy VIII.chd/Final Fantasy VIII.chd` (extra discs, updates and
  DLC sit beside it). That is how ES-DE and Cocoon find a title when they
  search subfolders. The older Switch-only grouping is this, for every
  platform; anyone who had that on keeps it.
- **A zip that holds a ROM is opened, not re-archived.** Adding `Game.zip`
  that contains `Game.iso` used to queue "compress to 7z", which nested an ISO
  inside a zip inside a 7z. The zip is listed first, the ROM inside decides
  the format, and at run time the archive is unpacked, converted, then
  discarded. Arcade romsets are left alone.
- **Adding a folder shows the folder in the queue.** The File column reads
  `psx/Game.chd/Game.cue` rather than a bare filename, so you can see where
  each row came from. Files added one at a time still show only their name.
- **The queue is a tree of game folders.** Base, update, DLC and extra discs
  sit under a folder named like the primary ROM (`Game.chd/Game.chd`). A file
  the app could not group can be dragged onto that folder; the primary file is
  always renamed to match the folder exactly. Empty `Game.chd/` directories
  show up as drop targets when Settings > General > "Show empty folders in
  the queue" is on (off by default) and sit at the bottom of each tree
  level so filled titles stay in view.
- **Adding a folder shows the directory tree, even with no ROMs.** An ES-DE
  `ROMs/` folder full of empty `psx/`, `snes/` and friends now appears in
  the queue as drop targets. The Platform cell lists every ES-DE folder
  (grouped by family), not only the formats that match the current file.
- **A zip of several discs is one game.** Four ISOs or cue sheets in one
  archive become four rows under one folder, the archive is unpacked once
  for the whole set, and the zip is not deleted until every disc has
  finished. A cue sheet wins over an ISO of the same disc.
- **A zip in a cartridge folder is no longer treated as an arcade romset.**
  `snes/Mario.zip` follows the SNES preset (becomes 7z) instead of being
  skipped as "already a zip". Arcade folders (`fbneo`, `mame`, `arcade`)
  still leave romsets alone.
- **Add files shows zip archives.** The Windows picker was given every
  extension in one long filter; it truncated the list from the end, so
  `.7z` still appeared and `.zip` did not. ZIP, 7z and RAR are now the
  first (short) filter group.
- **A RAR is opened like a zip.** Switch dumps that arrive as `.rar` are
  listed with full 7-Zip (`7z.exe`; `7za` cannot read RAR), the ROM
  inside is queued (an NSP becomes NSZ), and the archive is unpacked at
  run time. The ROM inside can be any recognised dump, not only NSP.
- **RAR/ZIP members unpack even when folder names disagree.** After peek, the
  row is the ROM inside. Use Move or convert to NSZ, not a separate Unzip.
  Extraction finds the file by exact path, basename, or fuzzy name (spaces vs
  underscores) when 7-Zip’s listing and the folder Windows wrote differ.
- **Join files to a game folder already on the card.** When a destination
  ROMs folder is set and a matching game folder exists, adding a file asks
  whether to put it there. The queue shows files already on the card as
  “Already on card” (not converted). Drag one game tree onto another to
  merge (target name kept). Right-click a game folder and pick Rename to edit the
  stem and renames the folder on disk too. Matching is by title header
  across every platform; not by words like dlc/update.
- **Switch: one base title, one tree.** After a base is known, every file
  whose name starts with that title joins the same folder. Underscores are
  read as spaces so `pack_dlc` is detected as DLC, not Base.

- **Larger type and expand/collapse.** Queue text is a step bigger, and
  Expand all / Collapse all sit on the drop strip once there is a tree.

## 1.2.1

- **Decrypting a CIA failed with "Unsupported CIA type", every time.** The
  crypto key was read from ctrtool's output with a pattern that expected a
  colon, and the ctrtool this app ships prints the line without one. The key
  therefore always came back empty: a CIA could never be recognised as
  encrypted, and a `.3ds` that was already decrypted was quietly repacked
  by makerom instead of being refused. Both read the key now, and a test
  runs each path against the tool's real output.

## 1.2.0

### Security

A pass over every trust boundary in the app: what crosses it, and what checks it.

- **An imported list could choose where the converter wrote.** The Switch
  grouping folder is the game name, and for an imported list that name is a
  line from a text file somebody handed the user. `../../../Startup` walked out
  of the output folder, and on Windows `C:/Windows/Temp` replaced it outright,
  because joining an absolute path discards everything to its left. The name is
  reduced to one folder component now.
- **The app left a permanent copy of your `prod.keys`.** nsz reads its keys
  from its working directory, so the file was copied to the app's data folder
  as `keys.txt` and never removed. It exists for the length of one conversion
  now and is deleted afterwards, including when the conversion fails.
- **The 7z extractor fell back to whatever was first on `PATH`.** That is an
  unverified executable, run to unpack the archives every other tool arrives
  in. Only the verified copy runs; a test fails if `shutil.which` reappears.
- **A ROM named like an option was one.** The converters take files as
  positional arguments and none supports `--`, so a file called `-o` reached
  chdman's command line as a flag. Every path is absolute before it gets there.
- **A file could expand until the disk filled.** The Z3DS decoder wrote until
  the input ran out and compared the size afterwards; a four-byte field could
  also ask for a four gigabyte allocation. Both are bounded by what the
  container itself declares.
- **The conflict policy was skipped whenever a converter re-derived the output
  name.** Opening a generic `.z3ds` took its extension from the header, and the
  CIA to CCI step wrote a path nobody had checked, so `Skip` could still
  destroy an existing file. Both refuse instead.
- **The 3DS tools were staged by file size.** They are copied to a fixed,
  user-writable folder and run from there, so anything of the right length sat
  in it forever and no amount of verifying `tools/` noticed. Compared by
  content now.
- **Delete-source proved an output existed, not that this run wrote it.** With
  overwrite selected a leftover from an earlier run satisfied every guard.
- **Archives are bounded before extraction**, which happens before the archive
  has been hashed, and the updater refuses a checksum that is not 64 hex
  characters, an asset listed twice with different hashes, and an install path
  a batch file cannot carry.

### Other

- **Output path rules moved into `core`.** They decide where a converted file
  lands and they touch no Qt, but they lived in the queue widget, so the tests
  for them had to import a widget module and the engine suite, which CI runs
  with PySide6 not installed, could not load them. A test now fails if any file
  outside the interface suite imports Qt or `aynthor.ui` at all.

## 1.1.3

- **The output can go straight into an ES-DE ROMs folder.** Set it under
  Settings > General and a converted file is written into the platform
  folder it belongs in, rather than beside its input. That is what someone
  converting a fresh download wants: the file lands where the emulator looks
  for it instead of in a pile to be sorted afterwards.
- **The queue has a Platform column**, left of Becomes and clickable the same
  way. A file in a card's `ps2` folder fills it in by itself; a download sitting
  in `Downloads` has nothing to go on, so this is where you say what it is.
  Picking a platform also applies that platform's format and flags to the row.
- **Changing a row's format no longer carries the old format's settings.**
  `level` means 5 to DolphinTool and 9 to 7-Zip, so a GameCube row switched to
  7z was archiving at level 5 and saying nothing. A format change now reloads
  that format's own settings and keeps only the row's game grouping. A test
  fails if another option key ever ends up shared between two formats.
- **`audit_folders` returned a dictionary its own type annotation described
  wrongly**, holding two mappings and a string together. It returns a small
  record now, which is what the reader and the type checker both needed.
- **The ES-DE folder is resolved once, not once per file.** Working out whether
  the chosen folder was the ROMs folder or the one above it reads the disk, and
  the queue asked per row; a two thousand file card asked two thousand times.
- **The bundled copy of a tool no longer overwrites one you just updated.**
  The frozen build unpacks its tools next to the exe and compared them by size,
  so pressing *Update outdated* fixed a tool and the next launch put the old one
  back, leaving the row outdated forever. It only fills a gap now; replacing a
  tool is the Tools window's job, and that checks hashes.

## 1.1.2

- **A pinned tool that moved now actually gets replaced.** The app only asked
  whether a converter's file existed, so a copy installed under an older pin sat
  in `tools/` forever, reported as installed, and no amount of bumping the
  manifest ever reached it. The files are hashed against the manifest now: the
  Tools window shows such a row as **outdated** and the button replaces it. That
  closes the loop the updater was missing, since the app updates itself from a
  GitHub release, the release carries the manifest, and the manifest is what
  decides which converter build the machine ends up running.

- **7-Zip is pinned to 26.03 and rom-converto to 0.21.0.** Both checksums were
  re-derived from the extracted files, and rom-converto 0.21.0 was checked
  against the flags this app passes it: `ctr compress` still takes a positional
  input and output with `--force`, `-l/--level` and `--allow-encrypted`, `wup
  compress` still takes `-o`, `-l` and `--key`, and `--no-update-check` is still
  there.

## 1.1.1

- **The ES-DE folder list was missing most of the disc and arcade folders.**
  Checked against ES-DE's own `es_systems.xml`: nothing it knew was wrong, but
  `arcade`, `neogeo` and the `cps` folders were unknown, and so were `saturn`,
  `segacd`, `pcenginecd`, `neogeocd`, `3do` and `pcfx`. A `.iso` in `ROMs/saturn`
  therefore fell through to the PlayStation 2 guess and picked up `createdvd`
  and hunk 2048, which are there for NetherSX2 and mean nothing to a Saturn
  core. Twelve platforms were added, along with `snesna`, `megadrivejp`,
  `mastersystem`, `gamegear`, `sega32x`, `pcengine` and `sg-1000`. A test now
  fails if the app lists a folder ES-DE does not ship, or a platform with no
  preset behind it.

- **The arcade preset was writing a ZIP into a file called `.7z`.** 7-Zip was
  told `-tzip`, which is right, but the name always came out `.7z`. FBNeo and
  MAME look for `game.zip` and never open a `.7z`, so the romset was there
  under a name those cores do not read. maxcso had the same bug: `--format=zso`
  or `dax` still produced a file called `.cso`. The name now follows the
  container the options asked for.
- **The Becomes cell names the container it will actually write.** It showed
  the format's family name, so a `.cia` said `ZCCI` while the file on disk came
  out `.zcia`, and an arcade row said `7z / ZIP` for either. It now reads
  `ZCIA`, `ZIP`, `ZSO` and so on.
- **A file already in its platform's container is skipped with a reason.** A
  `.zip` in an arcade folder had nothing to do and would have been queued to
  write over itself.

## 1.1.0

- **A file that is already compressed is added as an expand, not a compress.**
  Dropping a `.chd` in queued it as "compress to CHD", which made the output
  path the input path: depending on the conflict policy it overwrote the file or
  was silently skipped, and neither said why. `.chd`, `.rvz`, `.cso`, `.zso`,
  `.nsz`, `.xcz` and the ZCCI containers now arrive as **(decompress)** rows and
  write the original back out. Cartridge `.7z` and `.zip` files still arrive as
  archives, because that is the form RetroArch and MAME read them in; the row
  menu offers *Unzip instead of convert* for the exceptions.
- **Each direction is named after what it does.** Every reverse used to be
  called "Open", which covered unzipping an archive and decompressing a CHD and
  described neither. A row now reads `7z / ZIP (unzip)` or `CHD (decompress)`,
  and the menu entry matches.
- **The version is in the title bar**, not only in About, because that is the
  first thing a bug report asks for.
- **Help now opens the changelog** instead of a `docs/` folder.
- A support link, in the About box and as the repository's Sponsor button.

## 1.0.0

First public release.

- Converts ROMs to the formats emulators expect: CHD, RVZ, CSO/ZSO, ZCCI/Z3DS,
  NSZ/XCZ, WUA, trimmed NDS, 7z and ZIP.
- Picks the target format from the file's platform, and lets you change it per
  row. The defaults are visible and editable under Settings > Platform presets.
- Reads a list of titles and queues the matching files off an SD card; there is
  an example in [examples/](examples/sample-list.txt).
- Installs the converters it needs on demand. Each one is pinned to a version
  and checked against a SHA-256 before it is used; see [SECURITY.md](SECURITY.md).
- Checks GitHub for a newer build of this app and can replace itself with one,
  after verifying it against the `SHA256SUMS.txt` published with the release.
  Nothing runs on a timer.
