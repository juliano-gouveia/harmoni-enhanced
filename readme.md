
![HARMONI Main Window](gui/resources/icons/app/app_icon.ico)
# HARMONI Enhanced

A Python tool for downloading music from Spotify and YouTube using **yt-dlp**. Available as a standalone executable, desktop GUI application, or command-line interface.

![HARMONI Main Window](images/gui_main.png)

Built for downloading very large libraries, such as filling an iPod with thousands of songs. This is an improved version of [HARMONI by Ssenseii](https://github.com/Ssenseii/harmoni).

## What's new compared to the original

| | Original | Enhanced |
|---|---|---|
| **Songs at once** | 1 | As many as you want, with live progress for each and a warning before YouTube blocks you |
| **Closing the app** | The queue is lost | The queue is saved and carries on where it stopped |
| **When a song can't be found** | Retry only | Pick the right YouTube video inside the app |
| **Finding songs in the queue** | Scroll | Search, or show only failed, waiting or finished songs |
| **Folders** | Everything in one folder | Optionally one folder per playlist, and a song in several playlists is downloaded once |
| **Song details** | Basic tags | Cover, album, album artist, track number, year, genre, label and more, ready for iPods |
| **Big queues** | Slow with thousands of songs | Several times faster, with about half the memory |
| **Keeping your PC usable** | - | Memory limit, and downloads make way for your other programs |
| **Look** | - | New dark design with album covers and a sound wave that fills as you download, or a Spotify-style theme |

It also retries downloads YouTube refuses with a 403 error, finds songs uploaded under just their title by checking the channel name, finds songs YouTube hides from short searches, and stops with a clear message when a setting is wrong instead of failing every song. The [changelog](changelog.md) has the full list.

## Features

- **Desktop GUI** - Modern graphical interface with drag-and-drop Exportify support
- **Spotify Integration** - Download from your playlists and liked songs via OAuth
- **YouTube Downloads** - Download from links or search by artist/song
- **Parallel Downloads** - Download as many songs at once as you want, with live progress and a warning when YouTube may block you
- **Matching Profiles** - Exact, Normal or Loose matching of the title, artist and length. When several videos fit, the one with more views wins
- **Themes** - The HARMONI look, or black and green like the Spotify app ([screenshot](images/gui_spotify_theme.png))
- **Queue That Survives a Restart** - Close the app and carry on later, even with thousands of songs
- **Pick the Video Yourself** - When a song fails, choose the right YouTube video inside the app
- **Queue Filters** - Show only failed, waiting or finished songs, pick which playlists to show, or search the queue
- **A Folder per Playlist** - Optionally save each source to its own folder. Songs in several playlists are downloaded once and copied
- **Exportify Support** - Import playlists from CSV exports (easiest method!)
- **Full Metadata** - Artist, album, cover art, track number, year, genre and more, written so music players such as iPods can read them
- **Library Management** - Duplicate detection, cleanup, and organization

## Installation Options

### Option 1: Standalone Executable (Easiest)

Download from the [Releases](https://github.com/juliano-gouveia/harmoni-enhanced/releases) page:

- **Windows installer**: `HARMONI-Enhanced-Setup.exe` — adds a Start menu shortcut and an uninstaller, and needs no administrator rights
- **Windows without installing**: `HARMONI-Enhanced-Windows.zip` — unzip it anywhere and double-click `HARMONI.exe`
- **Ubuntu 24.04, Debian 13 or newer**: `harmoni-enhanced_amd64.deb` — install it with `sudo apt install ./harmoni-enhanced_amd64.deb`
- **Other Linux**: `Harmoni-Linux.tar.gz`
- **macOS**: there is no ready-made app yet, so use the Python installation below

No Python installation required. FFmpeg, yt-dlp and Deno are bundled. Windows may warn about an unknown publisher because the app is not signed.

See [Standalone Guide](docs/guides/standalone.md) for details.

### Option 2: Python Installation

```bash
# Clone and install
git clone https://github.com/juliano-gouveia/harmoni-enhanced.git
cd harmoni-enhanced
pip install -r requirements.txt

# Run the GUI
python gui_main.py

# Or run the CLI
python main.py
```

### Option 3: Docker

The command-line version, from [GitHub Packages](https://github.com/juliano-gouveia/harmoni-enhanced/pkgs/container/harmoni-enhanced):

```bash
docker run --rm -it -p 8888:8888 \
  -v harmoni-data:/app/data -v harmoni-music:/app/music \
  ghcr.io/juliano-gouveia/harmoni-enhanced
```

See the [Docker Guide](docs/guides/docker.md) to use your own folders and settings, or to build it yourself.

### Option 4: Build macOS from Source

On any Mac with Python 3.12+ and Homebrew:

```bash
chmod +x build-macos.sh
./build-macos.sh
```

This produces a `HARMONI-macos-<arch>.dmg` with ffmpeg bundled.

## Quick Start

### GUI (Recommended)

The easiest way to download your Spotify music:

1. Launch HARMONI (exe, app, or `python gui_main.py`)
2. Go to [exportify.net](https://exportify.net) and log in with Spotify
3. Export your playlists as CSV files
4. Drag and drop the CSV into HARMONI

No Spotify API setup required!

### Command Line

```bash
python main.py
# or
./start.sh
```

See [CLI Guide](docs/guides/cli.md) for all available commands.

## Screenshots

| Home | Downloads |
|------|-----------|
| ![Home](images/gui_main.png) | ![Downloads](images/gui_downloads.png) |

| YouTube Search | Settings |
|----------------|----------|
| ![YouTube](images/gui_youtube.png) | ![Settings](images/gui_settings.png) |

## Requirements

- **Standalone EXE/DMG**: None (ffmpeg bundled)
- **Python version**: Python 3.9+ and ffmpeg

## Documentation

See the [docs/](docs/) folder for detailed guides:

- [Installation Guide](docs/guides/installation.md) - Full setup instructions
- [GUI Guide](docs/guides/gui.md) - Using the desktop application
- [CLI Guide](docs/guides/cli.md) - Command-line interface reference
- [Standalone Guide](docs/guides/standalone.md) - Using the executable
- [Spotify Setup](docs/guides/spotify-setup.md) - Connect your Spotify account
- [Configuration](docs/guides/configuration.md) - Settings reference
- [Docker](docs/guides/docker.md) - Container deployment

## License

MIT License - see [LICENSE](LICENSE) for details. HARMONI was created by [Ssenseii](https://github.com/Ssenseii/harmoni).

## Disclaimer

This tool is for **personal use only**. Respect copyright laws and YouTube's terms of service.
