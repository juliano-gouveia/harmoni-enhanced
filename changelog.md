# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

## [1.6.1] - 2026-12-26

### Added
- **Windows installer** with a Start menu shortcut and an uninstaller. It needs no administrator rights.
- **Linux package** (`.deb`) for Ubuntu 24.04, Debian 13 and newer.
- **Docker image** of the command-line version on GitHub Packages, now with Deno.

### Changed
- **Installed copies** keep their settings and queue in your user folder and save to your Music folder. The zip version still keeps everything next to the app.

## [1.6.0] - 2026-12-26

### Added
- **Spotify theme**: Settings has a choice between the HARMONI look and one like the Spotify app, with black and dark gray, green and round buttons.

### Changed
- **View count**: When several YouTube videos fit a song, the one with more views is preferred. Spanish and Portuguese live versions are recognized too.

## [1.5.1] - 2026-12-25

### Changed
- **Finding songs**: Songs are first looked up by their ISRC, the code of the exact recording. This finds songs whose name brings up other videos on YouTube. A search with the names in quotes is the last try.

## [1.5.0] - 2026-12-25

### Added
- **Matching profiles**: Settings has Exact, Normal and Loose for how closely a YouTube video has to match a song. Loose has an adjustable length difference.
- **Right-click menu** for songs in the queue: play, show in Explorer, retry, choose video, copy the name or remove.
- **No cap on songs at once**: Any number up to 100, or no limit. The Downloads page warns when that is more than YouTube allows, going by the size of the queue and whether you are signed in.

### Changed
- **Finding songs**: Titles and channels are always compared now, so the right recording is picked over a music video or live version of similar length.
- **Name**: The app now calls itself HARMONI Enhanced in its title bar, window title and Home page.
- **Queue columns** always fill the window. Dragging a border takes the room from the columns to its right.

### Fixed
- **Mouse pointer**: The resize arrows no longer stay on after the mouse crosses the window border.
- **Songs cut off while converting** are now always downloaded again on Linux too.
- **Artists such as D:Ream** no longer fail on Windows, which took the start of the file name for a drive.

## [1.4.0] - 2026-12-25

### Added
- **Parallel downloads**: "Songs at once" on the Downloads page downloads 1 to 8 songs together (4 by default).
- **Saved queue**: The download queue is kept on disk and restored when the app opens. Songs cut off by closing the app are downloaded again.
- **Choose Video**: A failed song can be matched by hand on YouTube inside the app. Remove Song and "Go to next automatically" help with going through many failures.
- **Queue filters**: Show songs by status, or filter by artist, track or source.
- **Source dropdown**: Choose which playlists the queue shows from a checklist with the number of songs in each.
- **Resizable columns**: Drag the column borders in the queue, as in a spreadsheet. The widths are remembered.
- **Source folders**: "Save in source folders" puts each playlist in its own folder. A song that is in several playlists is downloaded once and copied to the others.
- **Full metadata**: Downloads get album, album artist, track number, year, genre, ISRC, label and cover art where Spotify or the CSV provides them.
- **Better song matching**: when no video in the first search results has the right length, HARMONI looks at more results and compares the title, the channel and the length. This finds songs uploaded under just their title on the artist's own channel, and allows 5 seconds more difference in length.
- **Memory limit**: Settings has a limit for how much memory HARMONI and its downloads may use (2 GB by default). New songs wait while it is reached. Downloading and converting also run at a lower priority, so the computer stays responsive.
- **Live progress**: Each running download shows how far it is.

### Changed
- **New look**: Darker colors taken from the app icon, line icons, album covers in the queue, a sound wave that fills as the queue downloads, and a simpler Home page that starts with the drop area.
- **Large queues**: With about 7,400 songs, opening the app, adding playlists and Clear Done are several times faster, and memory use is about half.
- **Window layout**: Buttons on the Downloads page and in the sidebar no longer cut off their text, and Settings fits the window width.

### Fixed
- **Wrong yt-dlp arguments or unreadable cookies** stop the queue with a message and keep the songs waiting, instead of failing every song.
- **Saved settings** now apply to downloads that are already running.
- **YouTube refusing downloads in the ready-made apps**: Deno is now included, which yt-dlp needs to download from YouTube reliably.
- **HTTP 403 errors** are retried with a fresh link, and searches YouTube hides are tried again with a longer query.
- **yt-dlp installed with pip** is found without activating the virtual environment.

## [1.3.0] - 2026-11-05

### Added
- **Spotify setup guidance**: When Spotify is not configured, a step-by-step guide opens the Spotify dashboard, lets you copy the redirect URI, and takes you to the Client ID field, instead of silently switching to Exportify.
- **Sidebar quick actions**: Start Downloads, Retry Failed and Open Music Folder are always one click away, with queue counts.
- **Failure reasons**: Failed downloads show why they failed in the queue, including when a track is age-restricted and needs browser cookies.
- **Open any public Spotify link**: Paste a playlist, album or track link on the Spotify page and it loads without a Spotify developer app. Playlists you follow but don't own load the same way. Spotify's public page lists up to 100 tracks and no album names.
- **Notice bar**: Confirmations like "added to queue" and "settings saved" show in a bar that fades out instead of a popup you have to close.
- **CI tests and secret scanning**: Every push and pull request runs the unit tests and a gitleaks scan, and release builds only start when both pass. A gitleaks pre-commit hook is included.
- **Example data files**: `data/tracks.example.json` and `data/playlists.example.json` show the expected formats.

### Fixed
- **Spotify connection**: The automatic Exportify fallback is gone. Errors say what went wrong, the client is updated for the February 2026 Web API changes, and playlists you follow but do not own are marked as unreadable through the API, with a pointer to Exportify, instead of failing when you open them.
- **Downloads**: Cancel now stops the running download. The failed downloads list and resume work again. YouTube results are matched against the track duration so wrong versions are picked less often.
- **Downloads with cookies**: Signed-in YouTube needs a JavaScript runtime, so HARMONI now passes Deno or Node 20+ to yt-dlp automatically. Without one, every cookie download failed. Failed searches also retry with other YouTube clients and a simpler title.
- **Settings**: Scrolling no longer changes the format and template boxes, and the save bar stays visible at the bottom.
- **Data files**: JSON data is written atomically, so a crash can no longer leave a half-written file. Data and config paths are anchored to the app folder, so they no longer depend on the folder you launch from.
- **Startup**: The app starts faster and no longer flashes console windows on Windows.
- **Spotify and queue UI**: Playlists open with a single click, adding tracks says that downloads wait for Start Downloads, and selected rows no longer show Windows 11 accent bars.
- **Release builds**: Personal data from `data/` is no longer bundled into the release binaries, and a tag build fails if `version.py` does not match the tag.

### Why
- These changes address Ssenseii/harmoni#42, #44, #45 and #46.
- A silent Exportify fallback hid the real Spotify error, so users could not tell what to fix.
- Cancel, resume and the failed list are basic controls for long batch downloads, and they did not work reliably.
- Personal playlists and download history were tracked in git and shipped inside release builds. They are now ignored, and CI scans for secrets so tokens cannot be committed again.

## [1.2.0] - 2026-07-30

### Added
- **Custom yt-dlp / ffmpeg arguments**: You can now pass extra CLI flags straight through to yt-dlp and ffmpeg for every download:
  - New `ytdlp_extra_args` and `ffmpeg_extra_args` config fields (ffmpeg args are forwarded via yt-dlp's `--postprocessor-args`)
  - New "Extra yt-dlp arguments" / "Extra ffmpeg arguments" fields in the GUI Settings view, under Download Settings
  - Editable from the CLI config menu like any other setting
  - Applied consistently across all download paths: track/batch downloads, retries, and direct link/playlist downloads
- **Disconnect button for Spotify**: The Spotify view now has a "Disconnect" button next to Connect, so you can clear the cached token and re-auth without digging through files.

### Fixed
- **Duplicate-detection and metadata matching for special/reserved characters**: Filenames with characters yt-dlp sanitizes (`: * / \ < > | " ?`) or full-width unicode variants no longer cause tracks to be re-downloaded or fail metadata embedding. Matching is now done via a normalized key (`utils/filename_match.py`) instead of exact/prefix string comparison, in `downloader/metadata.py` and `utils/track_checker.py`.
- **Bundled yt-dlp binary was being stripped on macOS/Linux builds**, breaking every download on those platforms. The build workflow and `build-macos.sh` no longer strip it.

### Why
- Passing custom flags was the most requested missing feature: without something like `--cookies cookies.txt`, large playlist downloads get rate-limited/timed out by YouTube. Power users can now also tweak ffmpeg output (e.g. sample rate) without touching code.
- The filename-matching fix prevents silent re-downloads/duplicate work for tracks whose titles contain characters that get sanitized differently across yt-dlp versions/platforms.
- The macOS/Linux build fix was a release blocker — every download failed post-build until yt-dlp was no longer stripped.

### Compatibility
- Fully backward compatible with older `config.json` files. Missing keys are backfilled with empty defaults on load, so existing configs keep working unchanged and no extra arguments are applied unless explicitly set.

## [1.1.0] - 2026-03-03

### Added
- **yt-dlp Update Checker & Installer**: Implemented a comprehensive update system for yt-dlp with:
  - Automatic update detection through the update checker module
  - In-app notifications to alert users when updates are available
  - One-click installer for seamless yt-dlp updates
  - New `ytdlp_updater.py` worker module handling update logic in GUI thread

### Changed
- **Settings View**: Now automatically reloads configuration on save and updates the UI to reflect changes immediately
- **Spotify Integration**: Refactored token expiration checking to use the TokenManager, improving code maintainability and centralizing token lifecycle management
- **Main Window**: Updated to support the new yt-dlp update checker integration

### Why
These changes were made to improve user experience and code quality:
1. Users can now keep yt-dlp updated without manual intervention, ensuring access to the latest features and bug fixes
2. Settings changes take immediate effect without requiring app restart (I think you'll have to reload the app after installing yt-dlp because visually it shows not installed)
3. Centralized token management through TokenManager reduces duplication and potential bugs in token handling across different parts of the application
4. when you open the app, there will be some quick cli openings which is a bit scary but don't worry, it's just small scripts to check for things if they are there or not.

## [1.0.0] - 2026-01-01

### Added
- Initial stable release of Harmoni
- GUI version 1.0.0 with core features
- Initial yt-dlp update checker foundation
