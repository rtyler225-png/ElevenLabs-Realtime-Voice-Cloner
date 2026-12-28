# ElevenLabs Realtime Voice Cloner

Push-to-talk speech-to-speech voice changer powered by the ElevenLabs API. Records from your default microphone while holding a hotkey, encodes audio with `ffmpeg` (FLAC or WAV), converts it through ElevenLabs, and plays it back to a virtual audio cable (VB-Cable `CABLE Input` if present, otherwise the default output device).

## Requirements

- Python 3.10+
- `ffmpeg` on `PATH`
- An ElevenLabs API key
- Optional: VB-Cable (`CABLE Input`) to route converted audio into Discord/games

## Setup

```powershell
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set `ELEVEN_API_KEY` (and optionally `DEFAULT_VOICE`, `MODEL_ID`, `GAIN`, `VOICE_MAP_PATH`, `ENCODE_FORMAT`).

## Run

```powershell
python eleven_pipe.py
```

## Controls

- **Hold `F9`** (>= 1s): record and send clip
- **`F10`**: next voice in `voices.json`
- **`Shift+F10`**: previous voice in `voices.json`
- **`Ctrl+F10`**: list all configured voices

Voices are defined as `"Display Name": "elevenlabs_voice_id"` entries in `voices.json` and hot-reloaded when cycling voices.
