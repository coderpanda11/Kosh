# Kosh

Offline portable catalog for files and folders on a Windows computer. *Kosh* (कोश) is Hindi for a collection or treasury.

Kosh is a metadata index and launcher, not a replacement for File Explorer. Original files stay where they are. Registering, editing, or removing an item only changes Kosh’s SQLite catalog.

## Overview

Office machines often accumulate desktop shortcuts, spreadsheet hyperlinks, and deep folder trees. Kosh keeps a searchable local index of locations you explicitly register. You open the original file with its associated application, or the original folder in Explorer.

The application is designed for restricted, potentially air-gapped offices:

- No internet, cloud, telemetry, accounts, or auto-update
- No administrator rights for ordinary use
- Data lives next to the program so the folder can be copied between PCs
- Low RAM and idle CPU: search is SQL, indexing is a user-started background thread

## Technology stack

- Python 3.12+ preferred (3.11 runs the current source)
- Tkinter / ttk
- SQLite (stdlib `sqlite3`)
- Standard library: `pathlib`, `os`, `threading`, `queue`, `logging`, `unittest`, …
- PyInstaller for optional one-directory packaging (not a runtime dependency)

There are no Electron, React, Django, Flask, or server-database dependencies.

## Architecture

```text
Tkinter GUI thread
  ├── search / filters  --> SQLite (GUI connection)
  ├── dialogs / open    --> os.startfile / explorer argv
  └── ScanManager
        └── worker thread --> os.scandir walk --> SQLite (worker connection)
                              progress via queue.Queue, drained with after()
```

**Why a catalog instead of walking the disk on every search:** a recursive filesystem walk is slow, blocks the UI, and cannot store tags or favorites. SQLite holds filesystem metadata plus user metadata; search is parameterized SQL with pagination.

**Why the production scanner is not `experiments/recursiv_path.py`:** the experiment uses recursive `pathlib.iterdir`, prints to the console, and follows whatever `Path.is_dir()` follows (including junctions). Production indexing is iterative `os.scandir`, skips reparse points, stays inside the registered root, and writes batched rows.

### Portable paths

| Role | Development | Frozen one-directory build |
|---|---|---|
| App root | parent of `src/` | folder containing `Kosh.exe` |
| Read-only assets | `assets/` | PyInstaller `_MEIPASS` / bundled `assets` |
| Writable data | `data/`, `backups/`, `logs/` beside the app root | same, beside the exe |

Writable paths never use the process working directory and never use PyInstaller’s temporary `_MEI*` extraction folder. If the portable folder is not writable, Kosh shows an error and exits. It does not silently copy the catalog to `%APPDATA%`.

### Threading model

- Tkinter stays on the GUI thread.
- Indexing runs in one background thread (`KoshScanner`).
- Progress is a `queue.Queue`; the GUI drains it with `after(50 ms)`.
- Each thread has its own SQLite connection (WAL + `foreign_keys=ON`).
- Only one scan or restore runs at a time.
- Cancel sets a `threading.Event`. Incomplete or failed scans do **not** mark unseen entries unavailable.
- Idle: no background scanning.

### Search

Queries run against SQLite, not the filesystem. The toolbar **Search in** list chooses the method:

| Method | What it matches |
|---|---|
| Names, tags & contents | File/folder names, paths, tags, descriptions, and extracted text |
| Names & paths | File and folder names and full paths |
| Names & tags | Names, paths, tags, and descriptions |
| File contents | Text extracted from allow-listed files during scan |

Filename matching is case-insensitive (`name_lower`). LIKE wildcards in the user’s text are escaped. Content search uses FTS5 when the bundled SQLite has it, otherwise a LIKE fallback on `entry_content`. Results are paged (200 rows). Sort is SQL (`name`, `size`, `type`, `mtime`, `indexed`).

Text extract is stdlib-only (`.txt`, `.md`, `.py`, `.json`, …). Office/PDF bodies are not parsed. Files over 2 MB are skipped. A synthetic 1,000-file index search completed in the measured time printed by `tests/test_performance.py`.

### Indexing workflow

1. User registers a file or folder (dialog or browse).
2. Duplicate normalized `path_key` is rejected.
3. Worker walks the tree, upserts `entries`, links `entry_registrations`, and extracts allow-listed text into `entry_content`.
4. On a **completed** scan, entries linked to that registration that were not seen in this generation are marked unavailable (not deleted), so favorites/tags survive.
5. If the root is inaccessible at start, the scan **fails** and existing rows stay.

Overlapping roots share entry rows (many-to-many). Removing one registration only deletes entries that have no remaining links.

Identity is the normalized path. Renames on disk appear as a removal plus a new entry unless you use **Remap path** on the registration.

## Project layout

```text
Kosh/
  src/                 application
  tests/               unittest, synthetic trees only
  experiments/         original path.py and recursiv_path.py
  assets/              logo.png, logo.jpg, branding.json
  data/                kosh.db (or legacy filehub.db), settings.json
  backups/             catalog backups
  logs/                rotating kosh.log
  build.ps1            PyInstaller one-directory build
  requirements.txt     packaging-only: PyInstaller
  PROGRESS.md          implementation checklist
```

## Branding (forks)

Replace these files; no Python edits are required for a name/logo change:

- `assets/logo.png` (preferred; Tk loads PNG) or `assets/logo.jpg`
- `assets/branding.json` — `app_name`, `tagline`, `logo`, `logo_fallback`, `accent`

```json
{
  "app_name": "Kosh",
  "tagline": "A local collection of files",
  "logo": "logo.png",
  "logo_fallback": "logo.jpg",
  "accent": "#1F6F8B"
}
```

## Database

SQLite file: `data/kosh.db` (WAL sidecar files may appear). An existing `data/filehub.db` from earlier builds is still opened until a `kosh.db` exists.

Main tables:

- `registrations` — user-chosen roots/files
- `entries` — indexed files/folders (`size_bytes` and unix timestamps stored raw)
- `entry_registrations` — overlapping-root links
- `entry_user_data` — description, category, favorite (not overwritten by rescans)
- `categories`, `tags`, `entry_tags`
- `scans` — generation, status, counts
- `entry_content` — extracted plain text for content search
- `entry_fts` — FTS5 index when SQLite was built with it
- `recent_access`, `settings`, `backup_history`, `schema_migrations`

Human-readable sizes and dates are formatted in the UI (`src/utils.py`), continuing the idea from the original `path.py` `format_size` helper.

The catalog is **not encrypted**. Backups contain filenames, paths, tags, and descriptions.

## Development setup

1. Windows 10/11, Python 3.12+ with Tkinter (3.11 is sufficient for this source).
2. No pip packages are required to run from source.
3. From the project root:

```text
python src\main.py
```

or:

```text
py -3.12 src\main.py
```

Writable folders `data`, `backups`, and `logs` are created next to the project root.

## Testing

Synthetic trees only. Tests do not scan Documents/Desktop and do not launch real files (open APIs are mocked).

```text
python -m unittest discover -s tests -v
```

Last executed result on this machine (Python 3.11.0):

- `python -m unittest discover -s tests -v` — 30 tests, OK
- Measured synthetic tree (`tests/test_performance.py`): 1000 files indexed in 0.085 s, search for `file_010` in 0.002 s (40 hits), catalog 880,640 bytes after WAL checkpoint. These numbers are from that run only.

## Convert Kosh into an `.exe`

The running app does not need PyInstaller. You only install it on the **build PC**, then copy the output folder to other machines. Those machines do not need Python.

Preferred result is a **one-directory** build (`Kosh.exe` plus `_internal/`). It starts faster and is easier to troubleshoot offline than a single-file exe.

### 1. Prerequisites

- Windows 10 or 11
- Python 3.12+ with Tkinter (this source also runs on 3.11)
- Internet **only** on the build PC, unless you already have a PyInstaller wheel

Confirm Python:

```text
python --version
python -c "import tkinter; print('tkinter ok')"
```

### 2. Install PyInstaller (build PC only)

From the project root:

```text
python -m pip install -r requirements.txt
```

That installs `pyinstaller` from `requirements.txt`. It is not used when you run `python src\main.py`.

Air-gapped build PC (wheels already downloaded into `.\wheels`):

```text
python -m pip install --no-index --find-links .\wheels pyinstaller
```

### 3. Build with the script (recommended)

In PowerShell, from the project root:

```text
Set-ExecutionPolicy -Scope Process Bypass
.\build.ps1
```

`build.ps1` prefers `py -3.12` / `py -3.13`, then `python`, and fails if it cannot find Python 3.12+ or PyInstaller.

If your installed Python is 3.11, either install 3.12+ or run the manual command in step 4 (PyInstaller works on 3.11).

### 4. Build manually (same result)

From the project root:

```text
python -m PyInstaller --noconfirm --clean --onedir --windowed --name Kosh --distpath dist --workpath build --add-data "assets;assets" --hidden-import tkinter --hidden-import sqlite3 src\main.py
```

Then create the portable data folders next to the exe:

```text
mkdir dist\Kosh\data, dist\Kosh\backups, dist\Kosh\logs, dist\Kosh\assets
```

`--windowed` hides the console. Drop it if you want a terminal for debugging.

### 5. Where the exe is and how to use it

Output:

```text
dist\Kosh\
  Kosh.exe
  _internal\
  data\
  backups\
  logs\
  assets\
```

- Double-click `dist\Kosh\Kosh.exe` to run it.
- Copy the **entire** `Kosh` folder (exe + `_internal` + `data` / `backups` / `logs` / `assets`). Do not copy only `Kosh.exe`.
- Do not run the exe from inside PyInstaller’s temporary `_MEI*` folder.
- The catalog is stored in `data\kosh.db` beside the exe, so the folder stays portable.

### 6. Optional one-file exe

One-file is slower to start (it unpacks on every launch). If you still want it:

```text
python -m PyInstaller --noconfirm --clean --onefile --windowed --name Kosh --add-data "assets;assets" --hidden-import tkinter --hidden-import sqlite3 src\main.py
```

Keep `data`, `backups`, and `logs` **next to** that single exe, not inside `_MEI`. Kosh writes beside `Kosh.exe`, not into the temp extract directory.

### 7. After you move the folder to another PC

Python is not required there. If registered drive letters changed, use **Registered Locations → Remap path**, then rescan.

**Packaging status in this workspace:** `build.ps1` may not have been run on every machine. Treat a new `Kosh.exe` as unverified until you build it locally and launch it once.

## Using Kosh after moving the folder

Registered paths are absolute Windows paths. After copying Kosh to another PC, those locations may be unavailable. Use **Registered Locations → Remap path** to change a drive letter or root folder without dropping tags and favorites, then rescan.

## Security

Non-negotiable catalog behavior:

- Kosh never deletes, moves, renames, or rewrites original files
- Removing an item only deletes SQLite rows
- No drive-wide scan unless the user registers that path
- Symlinks, junctions, and other reparse points are not followed (including if the registered root itself is a link)
- Paths are bound as SQL parameters; LIKE wildcards in search text are escaped
- Files are opened with `os.startfile` or `subprocess` argument lists — never `shell=True`
- Executables/scripts prompt before launch
- Logs are local rotating files; they record scan counts and errors, not a per-file dump
- Ordinary SQLite is not encryption at rest

Treat filenames, descriptions, and tags as untrusted text. The database and backups may be sensitive.

## Known limitations

- Path identity, not file hashes: a rename looks like delete + add unless you remap the registered root
- Content search covers allow-listed text files only (no Office/PDF parsers in Phase 1)
- Tk Treeview shows one page at a time (by design)
- Junction skip is tested with a mocked reparse attribute; creating a real junction is environment-dependent
- Registering a drive root (for example `C:\`) requires an extra confirmation; Kosh still cannot exceed the Windows permissions of the logged-in user
- Long-path `\\?\` prefix is applied when walking paths that already exceed MAX_PATH-ish length
- Python 3.12 was specified; this tree also runs on 3.11
- Packaged `Kosh.exe` has not been produced in this workspace

## Troubleshooting

| Symptom | What to check |
|---|---|
| “cannot write” at startup | Move Kosh out of a read-only network share or CD-style folder |
| Search empty after register | Wait for the scan to finish; status bar shows progress |
| Items marked unavailable | Path missing or drive offline; remap if the letter changed |
| Scan cancelled and files “came back” | Expected: cancel does not purge unseen rows |
| Restore failed | Kosh creates a `pre-restore-*.db` snapshot in `backups/` first |
| GUI looks default / grey | Theme is ttk `clam`; switch Light/Dark in Settings |

## Experiments

`experiments/path.py` and `experiments/recursiv_path.py` are the original CLI helpers. They are not imported by the application. Run them from `experiments/` if you want the console tree printer.
