# Stream Voice Launcher

A small local Windows app that lets you configure streaming website URLs and open them in fullscreen by voice command.

## Features

- System tray app with start/stop voice listening
- Offline wake word detection via [openWakeWord](https://github.com/dscripka/openWakeWord)
- Offline command recognition via [Vosk](https://alphacephei.com/vosk/)
- Fuzzy channel matching for mis-hearings
- System volume control by voice (up, down, mute, set level)
- Local config UI at `http://127.0.0.1:8765`
- Fullscreen browser app windows via Edge or Chrome
- RAI Italian TV via Rai Play (automatic Proton WireGuard to Italy)

## Requirements

- Windows 10/11
- Python 3.11+
- Microphone access
- Microsoft Edge or Google Chrome

## Setup

1. Open a terminal in this folder.

2. Create and activate a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

3. Install dependencies:

```powershell
pip install -r requirements.txt
playwright install msedge
```

4. Download openWakeWord models (one-time, ~30 MB):

```powershell
python -c "from openwakeword.utils import download_models; download_models(model_names=['hey_jarvis'])"
```

The app also tries to download these automatically on first listen. If that fails (e.g. permission error writing to site-packages), run the command above in an elevated terminal or reinstall openWakeWord inside your project venv.

5. Download the Vosk speech model (~50 MB, one-time):

```powershell
python scripts\download_vosk_model.py
```

The app also downloads this automatically on first listen if it is missing.

6. One-time Fox Sports login (for World Cup streams):

```powershell
python scripts\setup_fox_login.py
```

Or use **Set up Fox login** from the system tray. Sign in with FOX One or your TV provider in the browser window that opens. Your session is saved in `browser-profile/`.

7. Run the app:

```powershell
python main.py
```

For development, auto-restart when Python code changes:

```powershell
python main.py --reload
```

Or:

```powershell
python scripts/dev_daemon.py
```

A tray icon appears. Right-click it and choose **Configure channels**, or open `http://127.0.0.1:8765`.

### Admin dashboard

Open `http://127.0.0.1:8765/admin` (or **Admin dashboard** from the tray menu) to:

- See live listening status and open stream windows
- Browse a log of voice commands and outcomes
- Start/stop listening or close all streams remotely

For access from another device on your network, set in `config.json`:

```json
"ui_host": "0.0.0.0",
"admin_token": "choose-a-long-random-token"
```

Then open `http://YOUR_PC_IP:8765/admin` and enter the token when prompted.

## Usage

1. Add your streaming sites in the config page (name, URL, optional aliases).
2. Click **Start listening** (or use the tray menu).
3. Say the wake word model you selected (default: **hey jarvis**), then the channel name.

Example:

- Wake word: `hey jarvis`
- Command: `cnn`

The app opens the matching site in a dedicated fullscreen browser window. Switching channels closes the previous stream window.

### Volume commands

After the wake word, you can control **system volume** (affects the whole PC, including the stream):

| Say | Action |
|-----|--------|
| `volume up` / `louder` | Raise volume 10% |
| `volume down` / `quieter` | Lower volume 10% |
| `mute` | Mute |
| `unmute` | Unmute |
| `volume 30` | Set volume to 30% |

Adjust step size with `volume_step` in `config.json` (default 10).

### World Cup (Fox Sports + Playwright)

| Say | Action |
|-----|--------|
| `world cup` / `fox world cup` | Opens Fox World Cup coverage hub |
| `watch argentina` / `usa game` / `show me france` | Opens Fox schedule, clicks the match card for that country, then tries **Watch/Live** |

Team names use the 2026 World Cup roster. Run Fox login setup once so streams work without re-entering credentials.

### RAI Italian news

Say **rai news**, **rai uno**, **notizie**, etc. Italy access uses **Proton WireGuard** (configured once by the installer). Viewers never manage VPN.

Setup: [`config/INSTALLER.md`](config/INSTALLER.md) → `python scripts/setup_proton.py`

| Say | Channel |
|-----|---------|
| `rai news` / `rainews` / `notizie` | Rainews24 |
| `rai uno` / `rai 1` | RAI 1 |
| `rai due` / `rai 2` | RAI 2 |
| `rai tre` / `rai 3` | RAI 3 |

## Wake word models

Built-in openWakeWord models you can choose in settings:

- `hey_jarvis` (default)
- `hey_mycroft`
- `hey_rhasspy`
- `alexa`

Lower the wake word sensitivity if it triggers too often; raise it if it misses you.

## Troubleshooting

### Microphone permission

Allow microphone access for Python/Terminal in **Settings > Privacy & security > Microphone**.

### Vosk model missing

If voice listening shows an error about the Vosk model, confirm the extracted model folder exists under `models/`.

### Site login required

Streaming sites open in your normal browser profile. Log in once in a regular browser window; cookies usually carry over to app-mode windows.

### Wake word not detected

- Move closer to the microphone
- Lower the wake word threshold in settings
- Try a different wake word model

## Project layout

```
stream-voice-launcher/
├── main.py
├── config/
├── voice/
├── launcher/
├── ui/
├── models/          # Vosk model (not committed)
└── config.json      # your saved channels (not committed)
```

## License

MIT
