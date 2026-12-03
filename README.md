# FileHub

Offline portable catalog for files and folders on a Windows computer.

FileHub is a metadata index and launcher, not a replacement for File Explorer. Original files stay where they are. Registering, editing, or removing an item only changes FileHub’s SQLite catalog.

## Overview

Office machines often accumulate desktop shortcuts, spreadsheet hyperlinks, and deep folder trees. FileHub keeps a searchable local index of locations you explicitly register. You open the original file with its associated application, or the original folder in Explorer.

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
| App root | parent of `src/` | folder containing `FileHub.exe` |
| Read-only assets | `assets/` | PyInstaller `_MEIPASS` / bundled `assets` |
| Writable data | `data/`, `backups/`, `logs/` beside the app root | same, beside the exe |

Writable paths never use the process working directory and never use PyInstaller’s temporary `_MEI*` extraction folder. If the portable folder is not writable, FileHub shows an error and exits. It does not silently copy the catalog to `%APPDATA%`.

### Threading model

- Tkinter stays on the GUI thread.
- Indexing runs in one background thread (`FileHubScanner`).
- Progress is a `queue.Queue`; the GUI drains it with `after(50 ms)`.
- Each thread has its own SQLite connection (WAL + `foreign_keys=ON`).
- Only one scan or restore runs at a time.
- Cancel sets a `threading.Event`. Incomplete or failed scans do **not** mark unseen entries unavailable.
- Idle: no background scanning.

### Search

Queries run against SQLite, not the filesystem. Filename matching is case-insensitive (`name_lower`). LIKE wildcards in the user’s text are escaped. Results are paged (200 rows). Sort is SQL (`name`, `size`, `type`, `mtime`, `indexed`).

FTS5 is **not** enabled. A synthetic 1,000-file index search completed in the measured time printed by `tests/test_performance.py`. If a much larger catalog becomes slow, evaluate FTS5 on the bundled SQLite before adding it.

### Indexing workflow

1. User registers a file or folder (dialog or browse).
2. Duplicate normalized `path_key` is rejected.
3. Worker walks the tree, upserts `entries`, links `entry_registrations`.
4. On a **completed** scan, entries linked to that registration that were not seen in this generation are marked unavailable (not deleted), so favorites/tags survive.
5. If the root is inaccessible at start, the scan **fails** and existing rows stay.

Overlapping roots share entry rows (many-to-many). Removing one registration only deletes entries that have no remaining links.

Identity is the normalized path. Renames on disk appear as a removal plus a new entry unless you use **Remap path** on the registration.

## Project layout

```text
FileHub/
  src/                 application
  tests/               unittest, synthetic trees only
  experiments/         original path.py and recursiv_path.py
  assets/              bundled resources (icons are drawn in code)
  data/                filehub.db, settings.json (created at runtime)
  backups/             catalog backups
  logs/                rotating filehub.log
  build.ps1            PyInstaller one-directory build
  requirements.txt     packaging-only: PyInstaller
  PROGRESS.md          implementation checklist
```

## Database

SQLite file: `data/filehub.db` (WAL sidecar files may appear).

Main tables:

- `registrations` — user-chosen roots/files
- `entries` — indexed files/folders (`size_bytes` and unix timestamps stored raw)
- `entry_registrations` — overlapping-root links
- `entry_user_data` — description, category, favorite (not overwritten by rescans)
- `categories`, `tags`, `entry_tags`
- `scans` — generation, status, counts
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

## Packaging (portable Windows build)

Runtime of the app does not need PyInstaller. The build machine does.

```text
py -3.12 -m pip install pyinstaller
.\build.ps1
```

Air-gapped install from a wheel folder:

```text
py -3.12 -m pip install --no-index --find-links .\wheels pyinstaller
.\build.ps1
```

Output layout:

```text
dist/FileHub/
  FileHub.exe
  _internal/
  data/
  backups/
  logs/
  assets/
```

Copy the **entire** `FileHub` folder. One-file mode is not the default (slower start, harder to debug offline).

**Packaging status on the development machine used for this repo:** `build.ps1` was not executed. `py -3.12` points at a missing `Python312\python.exe`. Treat the portable exe as **unverified** until you run `build.ps1` on a complete Python 3.12+ install.

## Using FileHub after moving the folder

Registered paths are absolute Windows paths. After copying FileHub to another PC, those locations may be unavailable. Use **Registered Locations → Remap path** to change a drive letter or root folder without dropping tags and favorites, then rescan.

## Security

Non-negotiable catalog behavior:

- FileHub never deletes, moves, renames, or rewrites original files
- Removing an item only deletes SQLite rows
- No drive-wide scan unless the user registers that path
- Symlinks, junctions, and other reparse points are not followed
- Paths are bound as SQL parameters; LIKE wildcards in search text are escaped
- Files are opened with `os.startfile` or `subprocess` argument lists — never `shell=True`
- Executables/scripts prompt before launch
- Logs are local rotating files; they record scan counts and errors, not a per-file dump
- Ordinary SQLite is not encryption at rest

Treat filenames, descriptions, and tags as untrusted text. The database and backups may be sensitive.

## Known limitations

- Path identity, not file hashes: a rename looks like delete + add unless you remap the registered root
- LIKE substring search may slow down on very large catalogs (FTS5 not on)
- Tk Treeview shows one page at a time (by design)
- Junction skip is tested with a mocked reparse attribute; creating a real junction is environment-dependent
- Long-path `\\?\` prefix is applied when walking paths that already exceed MAX_PATH-ish length
- Python 3.12 was specified; this tree also runs on 3.11
- Packaged `FileHub.exe` has not been produced in this workspace

## Troubleshooting

| Symptom | What to check |
|---|---|
| “cannot write” at startup | Move FileHub out of a read-only network share or CD-style folder |
| Search empty after register | Wait for the scan to finish; status bar shows progress |
| Items marked unavailable | Path missing or drive offline; remap if the letter changed |
| Scan cancelled and files “came back” | Expected: cancel does not purge unseen rows |
| Restore failed | FileHub creates a `pre-restore-*.db` snapshot in `backups/` first |
| GUI looks default / grey | Theme is ttk `clam`; switch Light/Dark in Settings |

## Experiments

`experiments/path.py` and `experiments/recursiv_path.py` are the original CLI helpers. They are not imported by the application. Run them from `experiments/` if you want the console tree printer.
