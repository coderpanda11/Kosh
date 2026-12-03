# Kosh development checklist

Status is based on code that exists in this repository and tests that have been executed.

## 1. Inspect existing source and architecture — done

- Existing CLI helpers moved to `experiments/path.py` and `experiments/recursiv_path.py`.
- Production scanner is iterative `os.scandir` (not the experimental recursive pathlib walk).

## 2. Configuration and portable paths — done

- `src/paths.py` distinguishes development root, frozen exe directory, bundled resources, and writable `data/`, `backups/`, `logs/`.
- Missing write access fails with an error dialog instead of falling back to `%APPDATA%`.

## 3. SQLite schema — done

- Versioned schema, WAL, foreign keys, indexes, user metadata separated from filesystem columns.

## 4. Registration and metadata — done

- File and folder registration, categories, tags, descriptions, favorites, duplicate `path_key` rejection.

## 5. Recursive indexing — done

- Iterative walk, reparse-point skip, containment check, access-error counting.

## 6. Database-backed search — done (Phase 1)

- Parameterized LIKE with escaped wildcards, filters, pagination, SQL sort.
- User-chosen method: names/paths, names & tags, file contents, or all three.
- Scan extracts allow-listed text into `entry_content`; FTS5 when SQLite provides it.

## 7. Windows file operations — done

- `os.startfile` and `explorer /select,` argument lists. Executable warning. Catalog delete does not touch files.

## 8. Background indexing — done

- Worker thread, queue, `after()` pump, cancel event, one-scan lock, shutdown join.

## 9. Main GUI and navigation — done

- Sidebar, search bar, Add File / Add Folder / Refresh, status bar, wired views.

## 10. Dashboard and results — done

- Summary cards, recent items, location cards, paginated Treeview (not one card per result).

## 11. Categories, tags, favorites — done

- Persist across rescans. Category delete does not delete files.

## 12. Synchronization and remap — done

- Rescan one/all, unavailable marking only after complete scans, overlapping roots via M2M, root remap.

## 13. Settings, backup, restore — done

- Theme, recent-items toggle, executable warning, sqlite backup API, restore with recovery snapshot.

## 14. Automated tests — done (executed)

- `python -m unittest discover -s tests -v` — 30 tests, OK.
- Synthetic-tree timing printed by `test_performance` (not invented).

## 15. Performance and security review — done (lightweight)

- See README security section. Content index + FTS5 (LIKE fallback). LIKE was fast enough on the 1000-file synthetic tree.

## 16. Portable packaging — scripts ready, build unverified on this machine

- `build.ps1` and `requirements.txt` prepared.
- PyInstaller not run here: this environment has Python 3.11; the `py -3.12` registration points at a missing interpreter. Packaging is **prepared, not executed**.

## 17. Documentation — done

- `README.md` (this checklist, architecture, launch, packaging, limitations).

## 18. Branding as Kosh — done

- App name Kosh, replaceable `assets/logo.png` / `logo.jpg` and `assets/branding.json`.
