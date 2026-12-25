# GUI Guide

HARMONI includes a modern desktop GUI application built with PySide6. This guide covers all features of the graphical interface.

## Launching the GUI

**From Python:**
```bash
python gui_main.py
```

**From executable:**
```bash
./HARMONI.exe     # Windows
./HARMONI         # Linux/macOS
```

---

## Home Screen

![Home Screen](../images/gui_main.png)

The home screen provides the easiest way to get started with HARMONI using Exportify.

### Using Exportify (Recommended)

Exportify is a free website that exports your Spotify playlists to CSV files. This is the simplest method - no Spotify API setup required.

**Steps:**

1. **Go to exportify.net** - Open your web browser and visit [exportify.net](https://exportify.net)
2. **Log in with Spotify** - Click the green button to connect your Spotify account
3. **Export your playlist** - Click "Export" next to any playlist to download a CSV file
4. **Drag and drop** - Drag the CSV file into HARMONI or click the drop zone to browse

HARMONI will automatically parse the CSV and queue all tracks for download.

---

## YouTube Tab

![YouTube Tab](../images/gui_youtube.png)

Download music directly from YouTube by URL or search query.

### Add one song

1. Enter a YouTube URL or search query (e.g., "Artist - Song Name")
2. Click **Add to Queue**
3. The track will be added to the download queue

### Add several songs

1. Enter multiple search queries, one per line
2. Format: `Artist - Track Name`
3. Click **Add All to Queue**

**Tips:**
- For best results, use the format: `Artist - Track Name`
- YouTube URLs are also supported (paste the full URL)
- The search will find the first matching result on YouTube

---

## Downloads Tab

![Downloads Tab](../images/gui_downloads.png)

Monitor and manage your download queue.

The queue is saved while you work. If you close HARMONI, it comes back the next time you open it, and **Start Downloads** carries on where it stopped.

### Queue Statistics

The top-right shows:
- **Pending** - Tracks waiting to download
- **Completed** - Successfully downloaded tracks
- **Failed** - Tracks that couldn't be downloaded

### Controls

| Button | Action |
|--------|--------|
| **Start Downloads** | Begin processing the queue |
| **Pause** | Pause downloads (can resume) |
| **Cancel** | Stop all downloads |
| **Retry Failed** | Re-attempt failed downloads |
| **Clear Done** | Remove completed items from list |
| **Clear All** | Clear the entire queue |

### Download Status

Each track shows:
- **Artist** - Track artist
- **Track** - Song name
- **Source** - Playlist or source name
- **Status** - Pending, Downloading, Completed, or Failed
- **Progress** - Download progress bar

### Filters

**Show** limits the list to one status, such as **Failed only**. The box next to it narrows the list by artist, track or source. Filters only change what you see. Every waiting track still downloads.

### Choosing a Video Yourself

A failed track has a **Choose Video** button. It opens a YouTube search for the track inside HARMONI:

1. Look through the results, or change the search. Clicking a result plays it, so you can check it first.
2. Click **Use this video** on the one you want.

Tick **Go to next automatically** to work through every failed track without going back to the list. **Remove Song** takes the track out of the queue instead.

HARMONI downloads that video, whatever its length, and gives the file the track's usual tags and cover.

---

## Settings Tab

![Settings Tab](../images/gui_settings.png)

Configure HARMONI to your preferences.

### FFmpeg Status

Shows whether FFmpeg is installed and its location. FFmpeg is required for audio conversion.

- **Installed** - Shows the FFmpeg path
- **Not Found** - Click "Install FFmpeg" to download automatically

### Music folder

| Setting | Description |
|---------|-------------|
| **Output Directory** | Where downloaded music is saved |
| **Audio Format** | Output format (mp3, m4a, opus, flac, wav) |

### Spotify Settings

For direct Spotify API access (optional):

| Setting | Description |
|---------|-------------|
| **Client ID** | Your Spotify app client ID |
| **Redirect URI** | OAuth callback URL (default: `http://127.0.0.1:8888/callback`) |

**Getting a Spotify Client ID:**
1. Go to [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)
2. Create a new app
3. Add `http://127.0.0.1:8888/callback` to Redirect URIs
4. Copy the Client ID

### Downloads

| Setting | Description |
|---------|-------------|
| **Memory limit** | Most memory HARMONI and its downloads may use. New songs wait while it is reached, but one song can always download |
| **Sleep Between (sec)** | Delay between downloads to avoid rate limiting |
| **Retry Attempts** | Number of times to retry failed downloads |

---

## Spotify Tab

Connect directly to Spotify to browse your playlists and liked songs.

### Connecting to Spotify

1. Enter your Spotify Client ID in Settings
2. Go to the Spotify tab
3. Click **Connect to Spotify**
4. Complete the OAuth flow in your browser

### Browsing Your Library

Once connected:
- View all your playlists
- Browse your liked songs
- Select tracks to download

---

## Status Bar

The bottom status bar shows:
- **Ready/Downloading** - Current application state
- **Queue count** - Number of items in download queue
- **Spotify status** - Connection status (Connected/Not connected)

---

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+Q` | Quit application |
| `Ctrl+,` | Open settings |

---

## Troubleshooting

### Downloads failing

1. Check your internet connection
2. Update yt-dlp: `pip install --upgrade yt-dlp`
3. Increase retry attempts in Settings
4. Try increasing sleep between downloads

### FFmpeg not found

1. Click "Install FFmpeg" in Settings, or
2. Install manually and add to system PATH

### Spotify connection issues

1. Verify your Client ID is correct
2. Ensure redirect URI matches in Spotify dashboard
3. Check that no firewall is blocking port 8888

---

## Next Steps

- [Configuration Reference](configuration.md) - Advanced settings
- [Spotify Setup](spotify-setup.md) - Detailed Spotify API setup
- [CLI Guide](cli.md) - Command-line alternative
