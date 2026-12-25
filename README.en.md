# Bird Recorder

[简体中文](README.md) | English

A local-first Windows desktop application for keeping birding records. It brings field sightings, species checklists, conservation status, time trends, and detailed species dossiers into one interface, with all personal data stored in a local SQLite database.

The current interface is built with **Python, pywebview (Edge WebView2), HTML, CSS, and JavaScript**. It no longer uses Qt for rendering. The repository still contains the legacy PyQt5 implementation for compatibility and historical reference.

![Bird Recorder main interface](docs/images/web-records-verified.png)

## Current Status

- `dist/BirdRecorderWeb_v1.3.exe` is the latest versioned desktop executable in the release directory.
- It has the same SHA-256 hash as the v1.2 artifact documented on 2026-11-03; the two names refer to the same build.
- The source build script outputs `dist/BirdRecorderWeb.exe` by default and does not overwrite versioned files.
- Older handoff documents may still refer to v1.1 or v1.2. The current feature status is defined by this README, the source code, and `docs/UNIFIED-CATALOGUE-FIXES-2026-11-03.md`.

## Features

### Birding Records

- Create, edit, delete, and view trips with location, date, camera equipment, field notes, and observed species.
- Read capture dates and equipment from photo EXIF metadata without copying photo files.
- Sort records by location, date, species, or equipment, and search by location or species.
- Support whole-page scrolling on the records view, wherever the mouse wheel is used.
- Display three summary cards: recorded species, latest birding date, and total birding days from the earliest valid record through today, including both endpoints.

### Bird Checklist Search

- Search and select species by Chinese name, English name, or scientific name.
- Merge AviList with China's Bird List v12.0, preserving supplementary Chinese names, aliases, protection levels, and IUCN statuses from both sources.
- Normalize synonyms, historical names, variant characters, and whitespace. Statistics, life-list checks, and species dossiers all use the same identity key.

### Statistics

- Show historical species count, trip count, and the numbers of recorded national first- and second-class protected species.
- View species discovery trends by day, month, quarter, or year.
- Plot cumulative species as a line and new discoveries in the period as light-colored bars. Hover above a data point to see the date, newly recorded species in that period, and cumulative species count.
- Sort species records and display national protection levels and IUCN statuses as rounded badges that match the bird name in font size and color.

### One-Bird-One-Profile Dossiers

- Open a species dossier by clicking a species name or status badge on the statistics page.
- Summarize first and latest observations, record count, number of locations, encounter history, and related trips.
- Include short Chinese explanations for national protection levels and IUCN categories, along with the metadata scope and source.

### Interface and Assets

- Use a light theme with small corner radii and a consistent soft green palette.
- Use one pixel-art Fairy Pitta avatar across the application icon, window icon, website favicon, and interface avatar.
- Store interface assets in `bird_app/frontend/`; no frontend build tool is required.

## Architecture

```text
bird_app/frontend/      Native HTML/CSS/JavaScript UI and SVG charts
        │ pywebview js_api
        ▼
bird_app/web_service.py Local service and JSON bridge
        │
        ├── bird_app/checklist.py       Loading and merging the two bird checklists
        ├── bird_app/species_profile.py Species dossiers and status explanations
        ├── bird_app/database.py        SQLite storage, statistics, and deduplication
        └── bird_app/desktop.py         Desktop window entry point
```

Core dependencies are listed in `requirements-web.txt`:

- `pywebview` and Edge WebView2 host the desktop interface and Python bridge.
- `xlrd` reads the Chinese bird checklist `.xls` file.
- `ExifRead` and `resources/exiftool.exe` read photo metadata.
- `PyInstaller` builds the single-file Windows executable.

The interface does not depend on React, Vue, a Node build pipeline, or online services. Node.js is used only for automated verification of the packaged desktop application.

## Data and Logs

The application uses SQLite, with `records` and `record_species` as its main tables. The database location depends on how the application is run:

| Run Mode | Location of `bird_records.db` |
| --- | --- |
| Packaged EXE | Same directory as `BirdRecorderWeb*.exe` |
| Running from source | Project root |

Fully exit the application and back up `bird_records.db` before upgrading or moving it. Photos are read only for capture date and equipment metadata and are not stored in the database.

Runtime logs are written to `%LOCALAPPDATA%\BirdRecorder\logs\desktop.log`. Each log is capped at 1 MB, with three rotated backups.

## Checklist Merge Rules

Checklist resources:

- `resources/avilist-basic-33698-taxa.csv`
- `中国观鸟年报-中国鸟类名录_v12.0.xls`
- `resources/avilist-provenance.md`

The current merged catalogue contains 11,172 AviList species-level names and 32 supplementary names from China's Bird List v12.0, for 11,204 searchable names in total. This is a count of names, not a count of distinct taxa.

Key rules:

1. Treat entries as the same species only under strict conditions such as a unique scientific-name match. Do not propagate statuses through fuzzy name similarity.
2. Prefer a valid AviList IUCN status. Fall back to the legacy checklist only when AviList is missing that value and the entry is confirmed to be the same species. Never invent `LC` when both sources lack a valid status.
3. Take China's national first- and second-class protection levels from China's Bird List.
4. `AviList 2026` is the display label used by the application. The supplied CSV has no independent version date column, and the application does not update checklists or statuses online.
5. Historical records keep their original bird names and are not renamed or migrated in bulk. Search, cumulative counts, life-list checks, and dossiers group them through the shared identity key.

See `resources/avilist-provenance.md` and `docs/UNIFIED-CATALOGUE-FIXES-2026-11-03.md` for detailed provenance, coverage, and verification evidence.

## Run from Source

### Requirements

- Windows 10 or Windows 11
- Python 3.10 (the build script prefers `C:\Program Files\Python310\python.exe`)
- Microsoft Edge WebView2 Runtime

Install dependencies:

```powershell
python -m pip install -r requirements-web.txt
```

Start the application:

```powershell
python bird_app\desktop.py
```

When running from source, the database is `bird_records.db` in the project root. On first launch, the application creates an empty database if the file does not exist.

## Build a Release

```powershell
powershell -ExecutionPolicy Bypass -File .\build-web.ps1
```

Output:

```text
dist\BirdRecorderWeb.exe
```

The build embeds frontend assets, both bird checklists, `exiftool.exe`, and the pixel-art icon. Keep `build-web.ps1` and `build.ps1` ASCII-only for compatibility with the Windows PowerShell 5.1 script encoding.

Before publishing, copy the executable to a temporary directory for verification, then decide whether to rename and replace the release file:

```powershell
Copy-Item .\dist\BirdRecorderWeb.exe .\dist\BirdRecorderWeb_v1.x.exe
```

Verify the EXE with a copy of the database so temporary test records do not enter production data.

The legacy Qt application can still be built as `dist\BirdRecorder.exe` with `build.ps1`, but it is no longer the main development target.

## Tests and Verification

### Python Regression Tests

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

Key test files:

- `tests/test_regressions.py`: historical regressions, statistics definitions, UI boundaries, and legacy data compatibility.
- `tests/test_avilist.py`: AviList parsing, legacy checklist merging, IUCN fallback, aliases, and candidate search.
- `tests/test_species_profile.py`: species dossiers, protection-level explanations, and badges.
- `tests/test_data_consistency.py`: date handling, deduplication, and statistics consistency.
- `tests/test_web_service.py`: local service endpoints and total birding-day calculation.

### Packaged Desktop End-to-End Verification

The verification script requires Node.js 22+. It launches the real packaged EXE with a temporary copy of the database and inspects the interface through the WebView2 debugging protocol. By default, it verifies `dist/BirdRecorderWeb.exe`:

```powershell
node scripts\verify-web-desktop.mjs --unified
```

To verify a renamed release file:

```powershell
node scripts\verify-web-desktop.mjs --unified --exe=dist\BirdRecorderWeb_v1.3.exe
```

The command updates `docs/UNIFIED-CATALOGUE-VERIFICATION-2026-11-03.json` and the corresponding screenshots under `docs/images/`. It does not modify the production database copied for the test.

## Project Layout

```text
bird_app/
  desktop.py              pywebview desktop entry point
  web_service.py          Local data and application service API
  database.py             SQLite schema, queries, statistics, and life-list checks
  checklist.py            Checklist loading, merging, and search index
  species_profile.py      Species dossiers and status explanations
  names.py                Bird-name normalization and identity keys
  dates.py                Date normalization
  exif_reader.py          Photo metadata extraction
  frontend/               Light web UI, charts, and pixel-art avatar
  ui/                     Legacy PyQt5 implementation (not the main UI)
resources/                Checklists, icon, EXIF tool, and provenance notes
tests/                    Unit and regression tests
scripts/                  Icon build and packaged desktop verification scripts
docs/                     Handoffs, fix logs, verification reports, and screenshots
dist/                     Release executables and user database
```

## Development Notes

- All species statistics, life-list checks, and dossier aggregation must reuse `checklist.identity_key`, `names.species_key`, and `Database(..., identity_key=...)`. Do not create a separate name-equality rule in the UI.
- When changing checklist merge rules, add tests for field provenance, conflict constraints, and missing values. Never default a missing status to `LC` or Least Concern.
- Back up the database before manually editing historical records. The application supplements metadata while reading, but opening a record does not rewrite historical bird names or cached fields in bulk.
- Keep the existing native module structure for the frontend. After adding interactions, run the Python regression suite and packaged EXE end-to-end verification.
- Older fix logs, screenshots, and numbers in `docs/` are historical snapshots. They do not replace the current source code, latest handoff documents, or verification results.

## Handoff Documents

- `docs/UNIFIED-CATALOGUE-FIXES-2026-11-03.md`: detailed handoff for checklist merging, IUCN fallback, protection-level counts, and shared species identity.
- `docs/UNIFIED-CATALOGUE-VERIFICATION-2026-11-03.json`: end-to-end verification report for the real EXE.
- `docs/MERGED-CATALOGUE-FIXES-2026-11-03.md`: earlier fix record for protection-level counts and legacy checklist candidates.
- `docs/LUNA-UI-HANDOFF-2026-10-02.md`: handoff for the light interface rewrite.
- `docs/CODE-REVIEW-2026-10-01.md`: early code review record.
