# LiveTranslate

Simple, real-time **two-way voice transcription and translation** desktop app for Windows — designed for effortless conversations between **Burmese (`မြန်မာ`)**, **Chinese (`简体中文` / `繁體中文`)**, **English**, and 30+ languages.

## Features

- **Two-Way Conversation Mode (`Language A ⇄ Language B`)**: Whoever speaks — via **Speaker** (system audio loopback) or **Microphone** — both the spoken words and the reciprocal translation appear side by side.
- **Always-on-Top Floating Captions**: Resizable dark overlay window with a one-click `Pin Top` toggle, large readable fonts, and original-text toggle.
- **Offline & Cloud AI Engines**:
  - **Local Offline** (`Faster-Whisper` INT8 + `NLLB-200` 600M INT8) — runs 100% offline with built-in model downloader, or **Hybrid** (local Whisper + cloud translation).
  - **Gemini** (Google AI Studio), **OpenAI**, and **Custom API** (OpenAI-compatible or Gemini-compatible endpoints).
- **Multilingual UI**: Instant interface switching between `English`, `မြန်မာ`, `简体中文`, and `繁體中文`.
- **Export**: Copy transcript or save as `.txt`, `.srt`, `.md`, or `.json`.

## Download (Windows 64-bit)

Download the standalone **`LiveTranslate.exe`** from [Releases (v0.1.0)](https://github.com/vibecode-ting/livetranslate/releases/tag/v0.1.0) and run it directly — no installation required.

> Settings are saved next to `LiveTranslate.exe` in `data/` (or `%APPDATA%\LiveTranslate` if run from a temp/read-only folder). To share pre-downloaded offline models without internet, copy `data\models\` next to `LiveTranslate.exe`.

## Run from Source

```powershell
git clone https://github.com/vibecode-ting/livetranslate.git
cd livetranslate
.\run.ps1
```

Or double-click **`run.bat`**.

## Build Standalone `.exe`

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

Outputs a single standalone **`dist\LiveTranslate.exe`**.

## Credits

Created by **Htet Aung Hlaing** ([@vibecode-ting](https://github.com/vibecode-ting)).

## License

Released under the [MIT License](LICENSE).
