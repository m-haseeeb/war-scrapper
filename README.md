# War Scrapper

Names in → a **Persona library** of short official video clips and photos out, for
[WarStudio](https://github.com/m-haseeeb/war-studio). The two tools are separate; they share only a folder.

## Start

**Mac**
```
cd ~ && git clone https://github.com/m-haseeeb/war-scrapper
```
Double-click **`WarScrapper.command`** (installs `uv` / `ffmpeg` with Homebrew if missing).

**Windows 10/11**
1. Install Git once (PowerShell): `winget install --id Git.Git -e`
2. `cd %USERPROFILE%` then `git clone https://github.com/m-haseeeb/war-scrapper`
3. Double-click **`WarScrapper.bat`**. The first time it installs `uv` and `FFmpeg` with winget; if it says
   so, close the window and double-click it again.

The app opens at http://127.0.0.1:8770. Update later: `git pull` inside the folder.

Face / ticker checks: Apple Vision on Mac; on Windows OpenCV YuNet (face, model included) + RapidOCR (text).

1. **Settings** → paste `SERPER_API_KEY` (serper.dev) and choose the **Persona folder**
   (e.g. `/Users/you/war-studio/Persona`).
2. **Find** → type names, one per line (bulk: 15–20 at once is fine):
   ```
   Vladimir Putin | President of Russia
   Masoud Pezeshkian | President of Iran
   Pete Hegseth | Secretary of War | Hegseth, Secretary Hegseth
   ```
3. Each person gets **5 videos + 5 photos**. Hover a video to play its 5 s. Click tiles to select (any number),
   **+5 more** for more choices, then **Download selected** (all people at once).
4. In WarStudio → Settings → `persona_dir` = the same folder. When the script names a person, that beat uses
   their clips.

## Rules (LOCKED)
- **Videos only from official / government YouTube channels** (White House, Department of War/Defense, DVIDS,
  Kremlin, khamenei.ir, Ukraine President, Israel PM / GPO, NATO, UN …; list editable in Settings).
- **Nothing older than 10 years.** Videos: upload date checked, unknown date = dropped. Photos: Google's date
  filter (last 10 years).
- **5 s clips**, the moment chosen automatically: one clear main face, no ticker / subtitles (Apple Vision on Mac),
  saved 1920×1080, no sound.
- Photos: name in the title, no stock / watermark / social / meme / cartoon sites, big enough, one clear face.

## Folder layout (the contract with WarStudio)
```
Persona/<person-slug>/person.json   {"name", "role", "aliases"}
Persona/<person-slug>/clips.json    [{"file", "type": "video"|"image", "source_url", "credit", "upload_date", ...}]
Persona/<person-slug>/videos/Putin-001.mp4  5 s, 1920x1080
Persona/<person-slug>/images/Putin-002.jpg
```
File names always start with the name **as you typed it** (`Putin` -> `Putin-001.mp4`, `Vladimir Putin` ->
`Vladimir-Putin-001.mp4`), then one running number for videos and photos.
```
```
Every file keeps its source link in `clips.json` (for credits).

## Notes
- Uses `yt-dlp`; YouTube sometimes slows or blocks downloads - try again later if a search returns nothing.
- Government footage is mostly public domain / CC BY; news-agency photos from Google are not - prefer photos
  from official sites (they are listed first).
