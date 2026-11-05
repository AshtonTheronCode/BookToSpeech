# BookToSpeech

A local desktop app for reading and listening at the same time. Put your books on a virtual bookshelf, attach the audiobook and the PDF, and the page turns when the narrator reaches the next page. Everything stays on your own computer. No accounts and no internet needed.

> **Status:** Planning. This README is both the user guide and the step-by-step build guide. Tick features off in the [Roadmap](#roadmap) as you go.

---

## Table of contents

1. [What it does](#what-it-does)
2. [Using the app](#using-the-app)
3. [Tech stack and why](#tech-stack-and-why)
4. [How the pieces fit together](#how-the-pieces-fit-together)
5. [Colour palette](#colour-palette)
6. [Getting started (developer setup)](#getting-started-developer-setup)
7. [Project structure](#project-structure)
8. [Data model](#data-model)
9. [How audio-page sync works](#how-audio-page-sync-works)
10. [Step-by-step build guide](#step-by-step-build-guide)
11. [Design principles and key questions](#design-principles-and-key-questions)
12. [Git workflow](#git-workflow)
13. [Supported formats](#supported-formats)
14. [Roadmap](#roadmap)
15. [Licences and copyright](#licences-and-copyright)

---

## What it does

- **Bookshelf library** laid out in rows and columns, showing each book's cover.
- **Add box:** an empty book silhouette at the end of the shelf. Click it to upload an audiobook, a book file, or both.
- **Four tabs:** `ALL`, `NEW`, `STARTED`, `FINISHED`.
- **Remembers where you are:** the current page and the exact audio position are saved for every book.
- **Audio-page sync:** as the audio moves, the page follows. Flip the page, and the audio can jump to match.
- **Book note:** one running note per book for thoughts, characters, cities, anything.
- **Mark as finished:** happens automatically at the end of the book or audio, or by hand with a button.

A book can be:

| Type | Has audio | Has book file | Sync available |
|---|---|---|---|
| Combined (main use) | Yes | Yes | Yes |
| Audio only | Yes | No | No |
| Read only | No | Yes | No |

---

## Using the app

### Adding a book
1. Open BookToSpeech by double-clicking it.
2. On the bookshelf, click the **empty box** at the end of the shelf.
3. Choose the files:
   - **Book file:** PDF (EPUB later).
   - **Audio:** one or more files (mp3, m4b, m4a and more). If the audiobook is split into chapters, select all of them. You can drag them into the right order.
   - **Cover art (optional):** a jpg or png. If you skip it, the app tries the cover embedded in the audio file, then the first page of the PDF.
4. Check the title and author, which are filled in from the file metadata where possible, and click **Add to shelf**.

### Reading and listening
1. Click a book on the shelf to open the reader.
2. The PDF shows on the left and the audio player at the bottom.
3. Press play. Your page and audio position save automatically every few seconds and whenever you close the book.

### Teaching the app where pages start (manual sync markers)
1. Play the audio. When the narrator starts reading a new page, click **Mark page start**.
2. The app saves "page X starts at time Y".
3. After a few markers, the app estimates the pages in between. The more markers you add, the more accurate the sync becomes.
4. Turn on **Follow audio** to make the pages turn on their own.
5. Later versions will create markers automatically using Whisper. See [How audio-page sync works](#how-audio-page-sync-works).

### Book note
Open the **Note** panel in the reader. It is one note that belongs to the whole book. Use it for anything, for example:

```
## Characters
- Ilsa - captain of the ship, introduced p.12

## Cities
- Varn - port city, p.40
```

### Tabs and finishing a book
- **NEW:** never opened, no progress.
- **STARTED:** some progress on the page or the audio.
- **FINISHED:** you reached the last page or the end of the audio, or clicked **Mark as finished**. Use **Mark as unfinished** to move it back.

---

## Tech stack and why

| Layer | Tool | Why this one |
|---|---|---|
| Frontend (what you see) | **Angular** (TypeScript) | You already know Angular, so you can focus your learning on Python and sync logic. |
| PDF viewer | **ngx-extended-pdf-viewer** (built on Mozilla's PDF.js) | An Angular wrapper around the PDF engine Firefox uses. It has a `pageChange` event and a `page` input, which is exactly what sync needs. It also has built-in highlighting for later. |
| Audio player | HTML5 `<audio>` element | Built into every browser engine. Plays mp3, m4a/m4b, ogg, wav and more with no library. |
| Backend (logic and files) | **Python 3.12+** with **FastAPI** | Python is where the speech recognition tools live. FastAPI is modern, fast, and auto-generates API docs at `/docs`. |
| Web server | **Uvicorn** | Runs the FastAPI app. |
| Database | **SQLite** via **SQLModel** | SQLite is a whole database in one file, perfect for a local app. SQLModel was written by FastAPI's author, so the two fit together. Think of it as Entity Framework for Python. |
| Audio metadata and covers | **mutagen** | Reads mp3/m4b tags: title, author, duration, embedded cover art. |
| PDF metadata | **pypdfium2** | Page count, text per page (needed for Whisper alignment), and rendering the first page as a cover. Permissive licence. |
| Desktop window | **pywebview** | Opens a native window that shows the Angular app, with no browser chrome. |
| Packaging | **PyInstaller** | Bundles everything into a single `.exe` you can double-click. |
| Speech recognition (later) | **faster-whisper** | A faster version of OpenAI's Whisper that turns audio into text with word timestamps. |
| Text matching (later) | **rapidfuzz** | Fuzzy-matches the transcript against the PDF text. |

### Coming from C# and MVC? Here's a translation table

| C# / .NET | Python / this project |
|---|---|
| ASP.NET Core Web API | FastAPI |
| Controller | Router (`APIRouter`) |
| Entity Framework model | SQLModel class |
| `appsettings.json` | `config.py` / environment variables |
| NuGet | pip (`requirements.txt`) |
| `dotnet run` | `uvicorn app.main:app --reload` |
| Data annotations `[Required]` | Type hints + Pydantic validation |

---

## How the pieces fit together

```mermaid
flowchart LR
    U[You] --> W[pywebview desktop window]
    W --> A[Angular app<br/>bookshelf, reader, note]
    A -- HTTP requests --> F[FastAPI backend<br/>Python]
    F --> DB[(SQLite database<br/>positions, markers, notes)]
    F --> L[Library folder<br/>PDFs, audio, covers]
    F -. later .-> WH[faster-whisper<br/>auto alignment]
```

1. **pywebview** starts FastAPI in the background and opens a window pointing at it.
2. **FastAPI** serves the built Angular files, plus an API under `/api/...`.
3. **Angular** shows the shelf and reader and calls the API to load books, save positions and upload files.
4. **Files** are copied into a library folder on your computer. Only the file paths and metadata go into SQLite.

---

## Colour palette

Violet to Dusk, dark theme.

| Role | Hex | Swatch use |
|---|---|---|
| Page background | `#502D55` | App background, reader surround |
| Shelf and book cards | `#935073` | Shelf rows, cards, panels |
| Buttons and highlights | `#F6DBC0` | Buttons, active tab, progress bar |
| Text and headers | `#F8F4E9` | All text on violet or plum |

Define these once as CSS variables in `frontend/src/styles.scss`:

```scss
:root {
  --bts-bg:     #502D55; // page background
  --bts-card:   #935073; // shelf and cards
  --bts-accent: #F6DBC0; // buttons and highlights
  --bts-text:   #F8F4E9; // text and headers
}
```

> **Readability note:** cream text on the violet background and on the plum cards both pass the common accessibility contrast guideline. On peach buttons, use the **violet** (`#502D55`) for the button text, not cream, because cream on peach is too faint to read.

---

## Getting started (developer setup)

### 1. Install the tools

| Tool | Check it works | Notes |
|---|---|---|
| VS Code | - | Installed |
| Git + GitHub account | `git --version` | Installed |
| Python 3.12+ | `python --version` | Tick **"Add python.exe to PATH"** in the installer |
| Node.js (LTS) | `node --version` | Includes `npm` |
| Angular CLI | `ng version` | `npm install -g @angular/cli` |

Useful VS Code extensions: **Python** (Microsoft), **Pylance**, **Angular Language Service**, **GitLens**.

### 2. Clone and set up the backend

```bash
git clone https://github.com/<your-username>/booktospeech.git
cd booktospeech/backend

# Create a virtual environment: an isolated folder of packages for this project only
python -m venv .venv

# Activate it (Windows PowerShell)
.venv\Scripts\Activate.ps1
# (macOS/Linux: source .venv/bin/activate)

pip install -r requirements.txt
```

### 3. Set up the frontend

```bash
cd ../frontend
npm install
```

### 4. Run in development mode (two terminals)

```bash
# Terminal 1 - backend, restarts when you save a .py file
cd backend
uvicorn app.main:app --reload
# API docs: http://127.0.0.1:8000/docs

# Terminal 2 - frontend, reloads when you save a .ts file
cd frontend
ng serve
# App: http://localhost:4200
```

### 5. Run as a desktop app

```powershell
cd frontend
ng build                          # builds Angular into static files (frontend/dist)
cd ..\backend
.venv\Scripts\Activate.ps1
python -m desktop.launcher        # FastAPI serves those files; opens the pywebview window
```

### 6. Build the double-click `.exe`

```powershell
cd frontend
ng build                                     # always rebuild Angular first - its files get bundled
cd ..\backend
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt          # once: adds PyInstaller
pyinstaller booktospeech.spec --noconfirm    # about 1-2 minutes
# Output: backend\dist\BookToSpeech\BookToSpeech.exe (keep it next to its _internal folder)
```

The packaged app uses the same library and database as development (`%LOCALAPPDATA%\BookToSpeech`). Its log is `%LOCALAPPDATA%\BookToSpeech\logs\booktospeech.log`.

---

## Project structure

```
booktospeech/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app: entry point, mounts routers and Angular files
│   │   ├── config.py          # Paths (library folder, database file), settings
│   │   ├── database.py        # SQLite connection and session
│   │   ├── models.py          # Book, AudioTrack, SyncMarker, BookNote
│   │   ├── routers/
│   │   │   ├── books.py       # List, get, update status, delete
│   │   │   ├── uploads.py     # Add a book with files
│   │   │   ├── progress.py    # Save page and audio position
│   │   │   ├── sync.py        # Sync markers
│   │   │   └── notes.py       # The book note
│   │   └── services/
│   │       ├── storage.py     # Copying files into the library folder
│   │       ├── metadata.py    # mutagen and pypdfium2: titles, durations, covers
│   │       ├── sync_math.py   # Time to page, page to time (pure functions, easy to test)
│   │       └── alignment.py   # Later: Whisper auto-alignment
│   ├── desktop/
│   │   └── launcher.py        # pywebview window
│   ├── tests/
│   ├── requirements.txt
│   └── booktospeech.spec      # PyInstaller build recipe
├── frontend/                  # Angular app (ng new)
│   └── src/app/
│       ├── bookshelf/         # Grid, tabs, add box
│       ├── add-book/          # Upload dialog
│       ├── reader/            # PDF viewer + audio player + sync
│       ├── note-panel/
│       └── services/api.service.ts
├── .gitignore
└── README.md
```

---

## Data model

```mermaid
erDiagram
    BOOK ||--o{ AUDIO_TRACK : has
    BOOK ||--o{ SYNC_MARKER : has
    BOOK ||--o| BOOK_NOTE : has
    BOOK {
        int id
        string title
        string author
        string cover_path
        string book_file_path
        string book_format
        int page_count
        string status
        int current_page
        float audio_position_seconds
        datetime last_opened_at
    }
    AUDIO_TRACK {
        int id
        int book_id
        string file_path
        int order_index
        float duration_seconds
    }
    SYNC_MARKER {
        int id
        int book_id
        int page
        float audio_seconds
        string source
    }
    BOOK_NOTE {
        int book_id
        string content
        datetime updated_at
    }
```

- `status` is one of `new`, `started`, `finished`.
- `audio_position_seconds` is the position on the **whole-book timeline**. If chapter 1 is 600 seconds long, then 30 seconds into chapter 2 is stored as `630`. This keeps sync simple even with many audio files.
- `source` on a marker is `manual` or `auto`, so you can tell which ones Whisper made and which ones you placed.

---

## How audio-page sync works

### Stage 1: Manual markers

You create pairs like these:

| Page | Starts at |
|---|---|
| 1 | 0:00 |
| 10 | 12:00 |
| 20 | 26:00 |

**Audio to page.** At 18:00, find the last marker at or before 18:00, which is page 10 at 12:00. Then estimate how far through the gap to page 20 you are:

```
progress = (18:00 - 12:00) / (26:00 - 12:00) = 6 / 14 = 0.43
page     = 10 + 0.43 x (20 - 10) = 14.3  ->  page 14
```

**Page to audio** is the same sum in reverse, so two-way sync works with manual markers too, not just with Whisper.

Before you have any markers, the app can make a rough guess by spreading pages evenly across the total audio length. It will drift, but it gives you a starting point.

### Stage 2: Automatic alignment with Whisper

1. **Transcribe:** faster-whisper turns the audio into words with start and end times.
2. **Extract:** pypdfium2 pulls the text from each PDF page.
3. **Match:** for each page, find where its first few words appear in the transcript using fuzzy matching. Fuzzy matching tolerates small differences like "Mr." and "Mister".
4. **Save:** each match becomes a `SyncMarker` with `source = auto`.
5. **Correct:** any manual marker you add overrides nearby auto markers.

Transcription is slow, so it runs **once per book in the background** and the result is saved. Things that confuse it: scanned PDFs with no real text, narrated intros and credits, and abridged audiobooks.

---

## Step-by-step build guide

Each phase lists what to build, what you'll learn, and questions to ask yourself before you start. Commit to Git at the end of every phase, and ideally more often.

### Phase 0: Setup
- [x] Create a **private** GitHub repo `booktospeech` and clone it
- [x] Add `.gitignore` (see [Git workflow](#git-workflow))
- [x] Create `backend/` with a virtual environment, and `frontend/` with `ng new frontend --style=scss`
- **Learn:** virtual environments, `pip`, `requirements.txt`
- **Ask yourself:** Where on my computer will the library folder live? Hint: the app's data folder, not inside the code folder.

### Phase 1: Backend skeleton
- [x] A FastAPI "hello" endpoint, opened in the browser at `/docs`
- [x] SQLModel models + creating the SQLite database on startup
- [x] `GET /api/books` returning an empty list
- **Learn:** Python syntax, type hints, decorators (`@app.get`), how FastAPI compares to a C# controller
- **Ask yourself:** What does the frontend need to know about a book to draw it on the shelf? Only send that.

### Phase 2: Uploads and metadata
- [x] `POST /api/books` accepting a PDF, several audio files and an optional cover (multipart form)
- [x] Copy files into the library folder with safe, unique file names
- [x] Read title, author, duration and cover with mutagen. Read page count and first-page image with pypdfium2.
- **Learn:** file uploads, `pathlib`, working with binary files
- **Ask yourself:** What if two books have a file called `chapter1.mp3`? What if an upload fails halfway? Should the book be half-created?
- **Known issue:** Swagger (`/docs`) can't show file pickers for a *list* of files under OpenAPI 3.1, so `audio_files` appears as text boxes. Single files (`book_file`, `cover`) work there. Since Phase 3, use the bookshelf's **Add a book** dialog instead. To upload several audio files from the terminal, use `curl.exe` from the folder with the files:
  ```powershell
  $audio = Get-ChildItem *.mp3 | ForEach-Object { "-F"; "audio_files=@$($_.Name)" }
  curl.exe -F "title=Book Title" @audio http://127.0.0.1:8000/api/books
  ```

### Phase 3: Bookshelf UI
- [x] Angular bookshelf grid in rows and columns, using the colour palette
- [x] Tabs ALL / NEW / STARTED / FINISHED, filtering by `status`
- [x] The empty book silhouette "add" box that opens the upload dialog
- **Learn:** CSS Grid, Angular services calling a Python API, CORS (why the browser blocks requests between ports during development)
- **Ask yourself:** Should filtering happen in Angular or in the API? For a personal library, either works. Which is simpler?

### Phase 4: Reader and saved progress
- [x] Reader page with ngx-extended-pdf-viewer and an `<audio>` player
- [x] Play multiple audio files as one continuous timeline
- [x] Save `current_page` and `audio_position_seconds` every few seconds and on close
- [x] Auto-update status: `new` to `started` on first progress, `finished` at the end, plus the Mark as finished button
- **Learn:** Angular component lifecycle, audio events (`timeupdate`, `ended`), debouncing (not saving 60 times a minute)
- **Ask yourself:** If the app crashes, how much progress am I willing to lose? That decides how often you save.

### Phase 5: Manual sync markers
- [x] **Mark page start** button that saves a marker
- [x] `sync_math.py` with `time_to_page()` and `page_to_time()`, plus **unit tests**
- [x] **Follow audio** toggle: pages turn as audio plays, and page flips move the audio
- [x] The page follows the audio in **both directions**: going back (for example -30 s, or dragging the seek bar) onto the previous page turns the page back too. The player already reports every position change, including backwards jumps.
- **Learn:** pure functions, `pytest`, preventing feedback loops (the page changing the audio, which changes the page, which changes the audio...)
- **Ask yourself:** If I flip ahead just to peek, should the audio really jump? Maybe only when Follow audio is on.

### Phase 6: Book note
- [x] One note per book, autosaved, shown in a side panel
- **Learn:** autosave patterns, simple Markdown rendering

### Phase 7: Desktop app
- [x] `desktop/launcher.py`: start FastAPI in a background thread and open a pywebview window
- [x] Have FastAPI serve the built Angular files
- [x] Build the `.exe` with PyInstaller and test it on a clean folder
- **Learn:** threads, packaging, where a packaged app stores its data
- **Ask yourself:** Tip - try a tiny packaging test early, even in Phase 1, so packaging surprises don't all arrive at the end.
- **Note:** add `pywebview>=6` to `requirements.txt`, not plain `pywebview`, otherwise pip can silently install an old 3.x version.

### Phase 8: Automatic alignment (Whisper)
- [x] Background job: transcribe the audio with faster-whisper, using a progress indicator
- [x] Match transcript words to PDF page text with rapidfuzz, and save auto markers
- [x] Let manual markers override auto ones
- **Learn:** background tasks, caching expensive results, fuzzy matching
- **Ask yourself:** Which Whisper model size gives "good enough" accuracy on my laptop in a reasonable time?

### Phase 9: Extras
- [ ] Highlights in several colours, like browser PDF viewers
- [ ] EPUB support
- [ ] Note sections for characters and cities, with page links
- [ ] Idea: upload a book as one zip file
- [x] ~~Idea: import the saved position from Smart AudioBook Player (`.sabp.xml`)~~ - covered: the idea was saving positions, which the app does itself since Phase 4
- [ ] Idea: narrator field
- [ ] Edit a book's title, author and narrator
- [ ] Delete a book (with its markers, note, highlights and library folder)
- [ ] Reading progress shown on the shelf
- [ ] App icon for the .exe, the window and the browser tab
- [x] Replace mutagen (GPL-2.0) with tinytag (MIT), so the whole app can be MIT-licensed
- [ ] Make the repo public

---

## Design principles and key questions

These are the questions to ask while designing each part. Write your answers in this section as you decide.

**1. Local first and private**
- Everything stays on the user's machine. Does any feature need the internet? If yes, can it work offline instead?

**2. Never lose the user's place**
- Saving progress is the app's most important job. What happens on a crash, a power cut, or a deleted file?

**3. Separate files from facts**
- Big files go in a folder, and small facts go in the database. Why not store the mp3 inside SQLite?

**4. Keep the hard logic pure**
- `sync_math.py` takes numbers in and gives numbers out, with no database and no UI. Why does that make it easy to test?

**5. Manual first, automatic second**
- Automatic features should *suggest*, and the user should always be able to correct them. How does the UI show which markers are auto and which are manual?

**6. One timeline per book**
- Many audio files behave as one long recording. Where in the code does the "file + offset" to "global seconds" conversion live, and is it only in one place?

**7. Build in thin slices**
- Every phase ends with something you can run. What is the smallest version of this feature I could demo today?

**8. Respect copyright**
- Books and audiobooks are never committed to Git. Only DRM-free files that you own are supported.

### Decisions log

| Date | Decision | Why |
|---|---|---|
| 2026-10-14 | Library and database live in `%LOCALAPPDATA%\BookToSpeech` | Keeps books out of the repo and works the same in the `.exe` |
| 2026-10-14 | Python 3.14 for the venv | All planned packages install on it. Re-check faster-whisper when Phase 8 runs a real transcription. |
| 2026-10-14 | pywebview pinned as `pywebview>=6` in Phase 7 | Stops pip silently installing an old version |
| 2026-10-14 | Library folder is created in the FastAPI lifespan, not when `config.py` is imported | Importing config has no side effects, and the database setup in Phase 1 can go in the same place |
| 2026-10-14 | Database file is `booktospeech.db` next to `library/`, not inside it | `library/` holds only the user's books, audio and covers |
| 2026-10-14 | Book fields that some book types lack are optional (author, cover, book file, format, page count, last opened) | Audio-only books have no PDF, and file metadata may have no author |
| 2026-10-14 | `status` is a `BookStatus` enum (`new`, `started`, `finished`) | Typos fail early, and `/docs` shows the allowed values |
| 2026-10-14 | File paths are stored relative to the library folder | The data still works if the folder moves or the Windows username changes |
| 2026-10-14 | Books are sorted by title case-insensitively (`LOWER(title)`) | SQLite's default sort puts lowercase titles after all uppercase ones |
| 2026-10-15 | One folder per book in the library | Two books can both have a `chapter1.mp3` without clashing, and deleting a book means deleting one folder |
| 2026-10-15 | Uploads are all-or-nothing, with rollback | A failed upload never leaves a half-created book or stray files behind |
| 2026-10-15 | Audio files are ordered by file name using a natural sort | `Part2` comes before `Part10`, which a plain text sort gets wrong |
| 2026-10-15 | Cover, title, audio files and PDF are uploaded as separate fields (no zip) | Simpler to build and check. Zip upload is a Phase 9 idea. |
| 2026-10-15 | Title priority: typed title, then audio tags, then PDF metadata, then file name | What the user types always wins, and every book still gets a title |
| 2026-10-15 | `AudioTrack.duration_seconds` is optional | An unreadable file or a failed metadata read shouldn't block an upload |
| 2026-10-15 | Each book's folder is named after its title (`Book.folder_name`, unique) and never renamed, even if the title changes | Readable in File Explorer. Renaming would break stored paths and fails if a file inside is open. |
| 2026-10-15 | SQLite foreign keys are turned on for every connection (`PRAGMA foreign_keys = ON`) | SQLite ignores them by default, so a track could point to a book that doesn't exist |
| 2026-10-15 | Folder names: forbidden characters become `_`, duplicates get ` (2)`, max 100 characters | Any title becomes a valid Windows folder name, and paths stay under the 260-character limit |
| 2026-10-15 | Uploads are saved to `BookToSpeech\tmp` first, then renamed into `library/` | The rename is instant on the same drive, and `library/` only ever contains finished books |
| 2026-10-15 | `storage.py` takes plain file objects, not FastAPI's `UploadFile` | It can be tested on its own with ordinary files |
| 2026-10-15 | At least one PDF or audio file is required (400 otherwise) | A book with nothing to read or listen to is useless |
| 2026-10-15 | Only the README formats are accepted, checked by file extension. `.jpeg` counts as jpg. | Unsupported files fail early, before anything is saved |
| 2026-10-15 | Until step 4, the title is the typed title, else the PDF file name, else the first audio file name | Audio files are often named like `Part01`, while a PDF is usually named after the book |
| 2026-10-15 | Leftover folders in `BookToSpeech\tmp` are deleted on startup | A crash halfway through an upload can't leave junk behind forever |
| 2026-10-15 | The book title comes from the audio `album` tag, not `title` | In audiobooks, `title` is usually the chapter or part name |
| 2026-10-15 | Author: album artist, then artist, then PDF Author. Junk PDF authors (Owner, User, Admin...) are ignored. | PDF-only books get an author too, without showing the Windows account name |
| 2026-10-15 | Junk PDF titles are ignored ("Untitled", "Microsoft Word - ...", titles ending in `.doc`/`.docx`/`.pdf`) | These describe the software or file, not the book |
| 2026-10-15 | Full title priority: typed title, album tag, PDF title, PDF file name, first audio file name | Refines the step 3 rule now that metadata is read |
| 2026-10-15 | Cover priority: uploaded cover, then art embedded in the first audio file, then page 1 of the PDF rendered as a 600 px wide JPEG | Every book gets the best cover available without extra work |
| 2026-10-15 | A metadata failure never fails the upload. The field stays empty and a warning is logged. | A damaged tag shouldn't stop you adding a book you own |
| 2026-10-15 | Metadata is read in the tmp folder, before the folder is renamed | The title from metadata decides the folder name |
| 2026-10-15 | Pillow added to `requirements.txt` | pypdfium2 needs it to save a rendered page as a JPEG |
| 2026-10-15 | Covers are served by `GET /api/books/{id}/cover` (404 if none), not a static mount of the library folder | Only covers are reachable, and the URL doesn't reveal folder names |
| 2026-10-15 | `GET` and `POST /api/books` return a `BookRead` model (id, title, author, status, page_count, current_page, audio_position_seconds, last_opened_at, cover_url, total_duration_seconds, has_audio, has_book) | The client gets exactly what the bookshelf needs |
| 2026-10-15 | Internal fields (folder_name, cover_path, book_file_path, audio file paths) are never sent to the client | File layout is a backend detail and can change without breaking Angular |
| 2026-10-15 | `cover_url` is null when there is no cover | Angular shows a placeholder instead of a broken image |
| 2026-10-15 | One read model for now. A `BookDetail` with tracks comes in Phase 4. | The shelf doesn't need tracks. Build it when the reader needs it. |
| 2026-10-15 | `Book` is mapped to `BookRead` by an explicit `BookRead.from_book()` method, not computed fields | Every field is visible in one place and easy to debug |
| 2026-10-15 | `total_duration_seconds` is null if any track's duration is unknown (and for books without audio) | A partial total would make progress and "time left" quietly wrong |
| 2026-10-15 | `GET /api/books` loads tracks with `selectinload` | One extra query for all books instead of one per book (the N+1 problem) |
| 2026-11-05 | During development, `ng serve` forwards `/api` to FastAPI with a dev proxy (`proxy.conf.json`), and Angular uses relative URLs | No CORS setup needed, `cover_url` works as-is, and the same URLs work in Phase 7 when FastAPI serves Angular |
| 2026-11-05 | The ALL / NEW / STARTED / FINISHED tabs filter in Angular, not in the API | One request loads the shelf, and switching tabs is instant |
| 2026-11-05 | The upload form is a modal using the browser's built-in `<dialog>` | No library needed: the browser handles the backdrop, Esc and keyboard focus |
| 2026-11-05 | Component state uses signals (`signal`, `computed`). HttpClient results are stored in signals. | Reads like normal properties and updates the page automatically, with little RxJS to learn |
| 2026-11-05 | The upload dialog shows a progress bar, and Esc can't close it mid-upload | Big audiobooks take a while, so the user can see something is happening |
| 2026-11-05 | After an upload, the shelf reloads the list from the API | The sort order lives in one place (the API) |
| 2026-11-05 | Books without a cover show a placeholder with the title; the UI uses system fonts | Every book is recognisable, and nothing is downloaded, so the app works offline |
| 2026-11-05 | Progress is saved every 5 seconds while it changes, 1 second after you stop turning pages, when you leave the reader, and when the window closes (`fetch` with `keepalive`) | At most 5 seconds lost on a crash, and no requests while paused |
| 2026-11-05 | A custom whole-book player drives one hidden `<audio>`: play/pause, -30 s / +30 s, one seek bar for the whole book, "Part x of y", speed 0.75x to 2x | The browser's controls only know the current file, not the whole book |
| 2026-11-05 | Converting between whole-book seconds and "file + seconds into it" happens only in `frontend/src/app/reader/timeline.ts` (pure functions) | Design principle 6: one place, easy to test. Phase 5 builds on it. |
| 2026-11-05 | Tracks with an unknown duration count as 0 seconds on the timeline | Known limitation; metadata reads durations fine for normal files |
| 2026-11-05 | `GET /api/books/{id}` returns a `BookDetail` (BookRead + `pdf_url` + ordered tracks with `audio_url`). PDF and audio are streamed with `FileResponse` (supports Range requests); `.m4a`/`.m4b` are sent as `audio/mp4`. | The player can jump into the middle of an hour-long file without downloading it all |
| 2026-11-05 | Status changes via `PUT /api/books/{id}/status`. "Mark as unfinished" sets `started`. | One endpoint, validated by the `BookStatus` enum |
| 2026-11-05 | A book becomes `finished` automatically only when progress *arrives* at the last page or the last 2 seconds of audio | Otherwise "Mark as unfinished" on the last page would be undone by the next save |
| 2026-11-05 | `last_opened_at` is stored as a timezone-aware UTC datetime | SQLModel refuses datetimes without a timezone |
| 2026-11-05 | The reader page is lazy-loaded, and the PDF viewer's editing tools are hidden | The viewer is about 1 MB, so the shelf stays fast. Highlights come in Phase 9. |
| 2026-11-05 | Sync maths lives only in `backend/app/services/sync_math.py`. The API sends a page map (`page_starts`) and Angular only looks pages up in it. | One place for the maths, tested with pytest. Checked to agree with Angular's lookup on 5,264 moments. |
| 2026-11-05 | Fixed anchors: page 1 starts at 0:00, and the audio ends where the page after the last one would start. Pages between two anchors share the time equally. | With no markers, pages are spread evenly over the audio as a first rough guess (README) |
| 2026-11-05 | The marker button says "Page X starts now": it marks the *next* page at the current audio time and turns to it | One click while reading along, and it works with Follow audio on or off |
| 2026-11-05 | Newest marker wins: a marker on the same page is replaced, and older markers that contradict the new one are removed | Manual first: marking again is how you correct a mistake |
| 2026-11-05 | Follow audio is on by default and remembered in the browser (`localStorage`) | A per-viewer setting, not book data |
| 2026-11-05 | Feedback loop: the reader sets its own page first, so the viewer's report of that page is an echo and is ignored. Only a page the user turns moves the audio, and only while Follow audio is on. | Prevents audio -> page -> audio loops, and lets you peek at other pages with Follow audio off |
| 2026-11-05 | `pytest` goes in `requirements-dev.txt` (which includes `requirements.txt`) | Test tools aren't part of the app, like npm's devDependencies |
| 2026-11-05 | `SyncMarker.source` is `manual` or `auto` | Ready for Whisper's markers in Phase 8, and manual ones can be told apart |
| 2026-11-05 | The PDF shows one page at a time (`pageViewMode="single"`), with large < > arrows beside the page and the Left/Right arrow keys | Reads like a digital book. Instant turns suit Follow audio turning pages by itself. |
| 2026-11-05 | Arrows and arrow keys only turn pages - they never create markers. The viewer's own arrow keys are switched off (`ignoreKeys`) so one key press can't turn two pages. | The first test showed the marker button being used to flip pages, which placed 19 wrong markers in 16 seconds |
| 2026-11-05 | After each marker an "Undo" appears for 8 seconds. A Markers panel lists every marker with Remove, plus "Clear all" (with a confirmation). New endpoints: `DELETE /api/books/{id}/markers/{marker_id}` and `DELETE /api/books/{id}/markers`. | Design principle 5: the user can always correct. Undo removes the new marker only; markers it replaced aren't brought back. |
| 2026-11-05 | `BookNote` uses `book_id` as its primary key (and foreign key). `GET /api/books/{id}/note` returns empty text before the first save; `PUT` creates or replaces it (an "upsert"). Notes are limited to 1,000,000 characters. | The database itself guarantees one note per book |
| 2026-11-05 | The note autosaves 1 second after you stop typing, when the panel closes, when you leave the reader, and when the window closes. It never saves before the note has loaded. | No Save button to forget, and a failed load can't overwrite a real note with an empty one |
| 2026-11-05 | Markdown is rendered with `marked` (MIT), with single line breaks kept (`breaks: true`). The HTML is shown through Angular's `[innerHTML]`, which strips anything dangerous like `<script>`. | marked converts but doesn't filter, so Angular's sanitizer is the safety net |
| 2026-11-05 | The note opens in a right-side panel (360 px) from a "Note" button, with Edit and Preview. Open/closed is remembered in the browser. Below 800 px wide, the panel covers the page instead. | Read and write side by side, as the README layout describes |
| 2026-11-05 | FastAPI serves the built Angular files (`StaticFiles`) with an SPA fallback: unknown paths get `index.html`, except `/api/...`, which stays a real 404. Only when a build exists, so development still uses `ng serve`. | One server, one address in the desktop app; deep links like `/books/1` work |
| 2026-11-05 | `.mjs` files are served as `text/javascript` (`mimetypes.add_type`) | Windows didn't know `.mjs`, so the PDF viewer's worker was sent as `text/plain` and wouldn't have run |
| 2026-11-05 | The desktop launcher runs uvicorn in a daemon thread on a free port chosen by Windows, then opens a pywebview window; closing the window stops the server | Never clashes with the dev server on 8000 or another program |
| 2026-11-05 | The first window close is cancelled, the page is asked to fire `pagehide` (its last saves), and the window closes 0.5 s later | Closing doesn't reliably fire `pagehide`, and waiting for JavaScript inside the `closing` handler would freeze the window |
| 2026-11-05 | pywebview runs with `private_mode=False` and storage in `%LOCALAPPDATA%\BookToSpeech\webview` | Its default private mode would forget Follow audio and the note panel setting on every start |
| 2026-11-05 | The packaged app writes its output to `%LOCALAPPDATA%\BookToSpeech\logs\booktospeech.log` (replaced on each start) | A windowed .exe has no console - printing would crash it, and the log helps find problems |
| 2026-11-05 | PyInstaller "onedir" (a folder with `BookToSpeech.exe` + `_internal`), windowed, built from `backend/booktospeech.spec`. Uvicorn gets the app object with plain asyncio/h11. PyInstaller goes in `requirements-dev.txt`. | Fast start and fewer antivirus false alarms than one big .exe; no dynamic imports for PyInstaller to miss |
| 2026-11-05 | Re-check done: faster-whisper runs on Python 3.14, with `av<19` pinned | faster-whisper 1.2.1 passes `av.open(metadata_errors=...)`, which PyAV 19 removed; PyAV 18 works |
| 2026-11-05 | Whisper model: `base`. Measured on this laptop with 2 minutes of the real audiobook: 26x real time on the GPU, 15x on the CPU (about 26 / 45 minutes for 11 hours). `small` was 2-3x slower. | Matching only needs the first words of each page, fuzzily; base found the same words at the same times as small |
| 2026-11-05 | GPU (`cuda`, float16) when an NVIDIA GPU is available, otherwise CPU (`int8`, half the cores). A GPU failure, when loading or mid-transcription, falls back to the CPU. | On this laptop the CUDA libraries come from HP's OMEN software, so other PCs may not have them |
| 2026-11-05 | The model downloads once (about 150 MB) to `%LOCALAPPDATA%\BookToSpeech\models`; after that it loads with `local_files_only` | Design principle 1: after the first download, auto-sync works offline |
| 2026-11-05 | Transcripts are cached per audio file as `transcript_001.json` next to `audio_001.mp3` (with the model name inside) | Transcribing is the slow part: a re-run took 5 s instead of 246 s, and a cancelled job keeps its finished parts |
| 2026-11-05 | Matching: the first 8 words of each page, rapidfuzz `ratio` of at least 80, windows of 7-9 words (Whisper splits and merges words), searching forward only, up to 4,000 words past the previous match. Pages with fewer than 4 words are skipped. | Tolerates misheard names; forward-only is fast and avoids false matches on repeated phrases. Tested: page 5 found at 0:23, where "Voices of the Past" is spoken. |
| 2026-11-05 | Auto-sync starts from a button in the Markers panel; one job at a time (409 otherwise); progress is polled every 2 s; Cancel stops after the current step (up to about 40 s while a part is being prepared) | Heavy work only when you choose; faster-whisper can't be interrupted while it decodes a file |
| 2026-11-05 | Re-running replaces all auto markers. Manual markers are never touched, and auto markers that contradict a manual one are dropped. | Design principle 5: automatic suggests, manual corrects |
| 2026-11-05 | faster-whisper is imported only inside the background job | It's a heavy import, and most app starts never use it |
| 2026-11-05 | The `.spec` bundles faster-whisper's voice-detection model and ctranslate2's DLLs (no PyInstaller hooks exist for them). The app folder grew from 79 MB to 302 MB. | Tested: auto-sync works inside the packaged .exe |
| 2026-11-05 | Dropped the Smart AudioBook Player import idea | The idea was saving positions in a file; the app saves positions itself since Phase 4 |
| 2026-11-05 | mutagen (GPL-2.0) replaced by **tinytag** (MIT) for tags and embedded covers; durations come from **PyAV** by adding up packet lengths without decoding | MIT for the whole app. tinytag's durations were about 3.3 s too long per VBR MP3 (about 35 s drift over 10 parts); PyAV is exact to 5 ms and takes about 0.35 s per hour of audio |
| 2026-11-05 | New `narrator` field, read from the "composer" tag (where audiobook tools usually put it) and editable | Audiobooks often have a narrator but the tags rarely say so clearly |
| 2026-11-05 | New columns on existing tables are added by a small hand-written migration (`ADDED_COLUMNS` in `database.py`, append-only, runs on every start and does nothing when up to date) | `create_all()` never adds columns; deleting the database is no longer an option now it holds real data |
| 2026-11-05 | `PATCH /api/books/{id}` changes only the fields sent; an empty author or narrator clears it; the title can't be empty; the folder keeps its name | PATCH means "change these fields", and the folder name rule from Phase 2 stays |
| 2026-11-05 | `DELETE /api/books/{id}` (204) removes the book's rows and then its library folder; refused (409) while auto-sync runs on it. Child rows are deleted and flushed before the book. | Files last, so a failed delete leaves a complete book. The flush is needed because the note and highlights have no relationship on `Book`, so SQLAlchemy didn't know to delete them first (the foreign keys caught it). |
| 2026-11-05 | The shelf shows a thin progress bar: by audio position when the book has audio, otherwise by page; full when finished, hidden when new | The audio position is the more precise measure |
| 2026-11-05 | In notes, `p.12`, `p. 12` and `page 12` become page links (a marked extension); clicking one turns the reader to that page (and moves the audio when Follow audio is on). An empty note offers a "Characters & Cities" outline. | The README's "note sections for characters and cities, with page links" |
| 2026-11-05 | Highlights use the viewer's own highlight tool (several colours). Each is stored in a `Highlight` table exactly as the viewer serializes it, plus `page` and `color` columns. `PUT` replaces a book's whole set. | The PDF file is never changed (Design principle 3) |
| 2026-11-05 | Highlights are restored per page when that page's editor layer is ready; a save combines the viewer's highlights with the saved ones for every page not opened this session; nothing is saved before the saved set has loaded | The viewer can only hold highlights for pages it has drawn, so saving "everything in the viewer" would silently delete highlights on unopened pages |
| 2026-11-05 | Zip upload (`book_zip`): files are read straight out of the archive. One PDF at most, all audio in natural order (folders included), cover = an image named cover/front/folder, else the first image; Mac junk and other files ignored; limits 2,000 files and 20 GB. Either a zip or separate files, not both. The zip's name is a title fallback, before the first audio file's name. | Same all-or-nothing pipeline as separate files; "The Hobbit.zip" says more than "Part01.mp3" |
| 2026-11-05 | The supported format lists live in `config.py` | Both the upload endpoint and the zip reader need them |
| 2026-11-05 | The app icon (a book in the palette) is drawn by `backend/desktop/make_icon.py` with Pillow, and used for the `.exe` and the browser tab | Reproducible: change a colour and run it again |
| 2026-11-05 | MIT licence (`LICENSE`); every library checked (table in "Licences and copyright"); PyAV's FFmpeg is the LGPL build; git history checked for private files | Ready to make the repository public |
| 2026-11-05 | Key presses inside the note panel are stopped there (`stopPropagation`) | Bug found in use: the viewer's highlight tool listens on the whole window and took Backspace/Delete (and Ctrl+Z, Ctrl+A) as highlight commands, because its check only exempts `<input>` boxes, not the note's `<textarea>` |

---

## Git workflow

- Keep the repo **private while building**, then make it public at the end. Commit from day one anyway: Git is your backup and your undo button.
- Commit small and often, with clear messages:
  ```
  git add .
  git commit -m "Add upload endpoint for PDF and audio"
  git push
  ```
- Optional: use a branch per phase (`git checkout -b phase-2-uploads`), then merge it into `main` when it works.

### `.gitignore`

```gitignore
# Python
.venv/
__pycache__/
*.pyc

# Node / Angular
node_modules/
frontend/dist/
.angular/

# Build output
backend/build/
backend/dist/

# Your library: never commit books or audio
library/
*.db
*.sqlite
*.mp3
*.m4a
*.m4b
*.pdf
*.epub

# OS / editor
.DS_Store
Thumbs.db
.vscode/*
!.vscode/extensions.json
```

---

## Supported formats

| Kind | Now | Later | Not supported |
|---|---|---|---|
| Audio | mp3, m4a, m4b, aac, ogg, wav, flac* | - | Audible `.aax`/`.aa` (DRM) |
| Books | PDF (with real text for auto-sync) | EPUB, TXT | Kindle `.azw`/`.azw3`/`.kfx` with DRM |
| Covers | jpg, png, embedded in audio, PDF first page | EPUB cover | - |

\* Playback support depends on the browser engine inside the pywebview window. mp3 and m4a/m4b are safe everywhere.

Primary language: English.

---

## Roadmap

- [x] Phase 0 - Setup
- [x] Phase 1 - Backend skeleton
- [x] Phase 2 - Uploads and metadata
- [x] Phase 3 - Bookshelf UI
- [x] Phase 4 - Reader and saved progress
- [x] Phase 5 - Manual sync markers
- [x] Phase 6 - Book note
- [x] Phase 7 - Desktop app
- [x] Phase 8 - Automatic alignment (Whisper)
- [ ] Phase 9 - Highlights, EPUB, character and city notes

---

## Licences and copyright

BookToSpeech is released under the **MIT licence** - see [LICENSE](LICENSE).

Every library it uses allows that. Checked in Phase 9:

| Library | Used for | Licence |
|---|---|---|
| FastAPI, SQLModel, SQLAlchemy | API and database | MIT |
| Uvicorn | web server | BSD-3-Clause |
| python-multipart, tokenizers, huggingface-hub | uploads; Whisper's tokenizer and model download | Apache-2.0 |
| **tinytag** | audio tags and embedded covers | MIT |
| PyAV (bundles FFmpeg) | exact audio durations, Whisper's decoder | BSD-3-Clause; its FFmpeg is the **LGPL** build (separate DLLs) |
| pypdfium2 (PDFium) | PDF pages, text and cover rendering | BSD-3-Clause / Apache-2.0 |
| Pillow | saving rendered covers, the app icon | MIT-CMU |
| faster-whisper, CTranslate2, onnxruntime | speech recognition | MIT |
| Whisper `base` model (downloaded on first use, not bundled) | speech recognition | MIT |
| rapidfuzz | fuzzy matching | MIT |
| pywebview, pythonnet | desktop window | BSD-3-Clause, MIT |
| PyInstaller (build tool only) | packaging | GPL-2.0 **with an exception** that lets you distribute the apps it builds under any licence |
| Angular, marked | frontend, Markdown | MIT |
| ngx-extended-pdf-viewer (PDF.js), RxJS | PDF viewer, Angular internals | Apache-2.0 |

- **mutagen was replaced by tinytag in Phase 9.** mutagen is GPL-2.0, which would have put the packaged `.exe` under the GPL. tinytag's durations were 3 s off per file on VBR MP3s, so durations come from PyAV instead (exact).
- pypdfium2 was chosen over PyMuPDF for the same reason: PyMuPDF is AGPL.
- Only use DRM-free books and audio that you own. Never upload them to GitHub.

### Going public checklist
- [x] Licence chosen (MIT) and every library checked
- [x] Git history checked: no books, audio, PDFs, databases or secrets were ever committed (`.gitignore` since commit 1)
- [ ] Make the repository public on GitHub: **Settings > General > Danger Zone > Change visibility**, or `gh repo edit --visibility public --accept-visibility-change-consequences`
- [ ] Optional: add screenshots to this README and a GitHub release with the zipped `BookToSpeech` folder
