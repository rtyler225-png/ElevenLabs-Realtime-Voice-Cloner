"""
ElevenLabs Voice Cloner – Build 4.2
 • Async + FLAC/WAV selectable
 • Color UI via Colorama
 • Fixed logging newline collisions
"""

import os, sys, io, json, time, threading, queue, subprocess, logging, shutil, wave
import numpy as np, sounddevice as sd, requests, keyboard
from dotenv import load_dotenv
from colorama import init, Fore, Style

# ── COLORAMA INIT ──────────────────────────────────────────────────
init(autoreset=True)

# ── CONFIG ─────────────────────────────────────────────────────────
load_dotenv()
API_KEY       = os.getenv("ELEVEN_API_KEY") or sys.exit(Fore.RED + "❌ Missing ELEVEN_API_KEY")
GAIN          = float(os.getenv("GAIN", "1.0"))
MODEL_ID      = os.getenv("MODEL_ID", "eleven_multilingual_sts_v2")
VOICE_FILE    = os.getenv("VOICE_MAP_PATH", "voices.json")
DEFAULT_V     = os.getenv("DEFAULT_VOICE")
ENCODE_FORMAT = os.getenv("ENCODE_FORMAT", "flac").lower()

# ── BANNER & HELP ──────────────────────────────────────────────────
def print_header():
    bar = Fore.CYAN + "=" * 50
    print(bar)
    print(Fore.CYAN + Style.BRIGHT + "🎙️  ElevenLabs Voice Cloner Build 1.4.2".center(50))
    print(bar)
    print(Style.BRIGHT + Fore.MAGENTA + "Controls:")
    print(f"  {Fore.YELLOW}F9{Style.RESET_ALL} Hold – record & send")
    print(f"  {Fore.YELLOW}F10{Style.RESET_ALL} → next voice    {Fore.YELLOW}Shift+F10{Style.RESET_ALL} ← prev voice")
    print(f"  {Fore.YELLOW}Ctrl+F10{Style.RESET_ALL} List all voices")
    print()

# ── VOICE LOADING ────────────────────────────────────────────────────
def load_voices():
    try:
        with open(VOICE_FILE, encoding="utf-8") as f:
            v = json.load(f)
            if not v or not isinstance(v, dict): raise ValueError
            return v
    except Exception as e:
        sys.exit(Fore.RED + f"❌ Failed loading {VOICE_FILE}: {e}")

voices      = load_voices()
voice_names = list(voices.keys())
if DEFAULT_V not in voices:
    DEFAULT_V = voice_names[0]
voice_idx = voice_names.index(DEFAULT_V)
def cur_vid(): return voices[voice_names[voice_idx]]

# ── LOGGING SETUP ───────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger()

def info(msg, *a, **kwargs):
    print(Fore.WHITE + msg.format(*a), **kwargs)
def success(msg, *a, **kwargs):
    print(Fore.GREEN + msg.format(*a), **kwargs)
def warn(msg, *a, **kwargs):
    print(Fore.YELLOW + msg.format(*a), **kwargs)
def error(msg, *a, **kwargs):
    print(Fore.RED + msg.format(*a), **kwargs)

# ── AUDIO / DEVICES ──────────────────────────────────────────────────
SR, FRAME = 16000, 0.2
IN_DEV, OUT_DEF = sd.default.device
OUT_DEV = next((i for i,d in enumerate(sd.query_devices())
               if "CABLE Input" in d.get("name","")), OUT_DEF)
info("🔊 Output → device #{0}", OUT_DEV)
ffmpeg = shutil.which("ffmpeg") or sys.exit(error("❌ ffmpeg not on PATH"))
play_q = queue.Queue()

# ── HOTKEY CALLBACKS ─────────────────────────────────────────────────
def announce_voice():
    success("🔈  Voice = {0}  [id={1}]", voice_names[voice_idx], cur_vid())

def cycle(n):
    global voice_idx, voices
    voices.update(load_voices())
    voice_names[:] = list(voices.keys())
    voice_idx = (voice_idx + n) % len(voice_names)
    announce_voice()

keyboard.add_hotkey('f10',       lambda: cycle(+1))
keyboard.add_hotkey('shift+f10', lambda: cycle(-1))
keyboard.add_hotkey('ctrl+f10',  lambda: info("🗣 All voices: {0}", ", ".join(voice_names)))

# ── ENCODING ─────────────────────────────────────────────────────────
def pcm_to_flac(pcm: bytes) -> bytes:
    return subprocess.run(
        [ffmpeg, "-loglevel", "error",
         "-f", "s16le", "-ar", str(SR), "-ac", "1",
         "-i", "pipe:0", "-f", "flac", "pipe:1"],
        input=pcm, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=True
    ).stdout

def pcm_to_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(pcm)
    return buf.getvalue()

# ── NETWORK (async) ───────────────────────────────────────────────────
def send_clip(audio: bytes, mime: str, dur: float):
    url    = f"https://api.elevenlabs.io/v1/speech-to-speech/{cur_vid()}"
    params = {"output_format":"mp3_44100_128","file_format":mime.split("/")[-1]}
    files  = {"audio":(f"clip.{mime.split('/')[-1]}", audio, mime)}
    headers= {"xi-api-key":API_KEY}
    t0 = time.time()
    try:
        r = requests.post(url, headers=headers, params=params,
                          data={"model_id":MODEL_ID}, files=files, timeout=60)
        r.raise_for_status()
    except Exception as e:
        return error("❌ API failed: {}", e)
    success("✅ {0} kB in {1:.2f}s  (rec {2:.2f}s)",
            len(r.content)//1024, time.time()-t0, dur)
    play_q.put(r.content)

def send_async(audio, mime, dur):
    threading.Thread(target=send_clip, args=(audio,mime,dur), daemon=True).start()

# ── RECORD LOOP ───────────────────────────────────────────────────────
def record_and_send():
    frames = int(SR * FRAME)
    with sd.InputStream(samplerate=SR, channels=1, dtype='int16',
                        blocksize=frames, device=IN_DEV) as stream:
        info("▶ Hold F9 ≥1s → record & send (GAIN x{:.1f})", GAIN)
        while True:
            keyboard.wait('f9')
            info(Fore.CYAN + "🎙 Recording…")  # always newline
            t0, buf = time.time(), bytearray()
            while keyboard.is_pressed('f9'):
                data,_ = stream.read(frames)
                buf.extend(data.tobytes())
            dur = time.time() - t0

            if dur < 0.9:
                warn("⏩ Held {0:.2f}s (<1s) – ignored", dur)
                continue

            try:
                if ENCODE_FORMAT == "flac":
                    flac = pcm_to_flac(buf)
                    send_async(flac, "audio/flac", dur)
                else:
                    raise RuntimeError()
            except Exception:
                warn("⚠️ FLAC failed – falling back to WAV")
                wav = pcm_to_wav(buf)
                send_async(wav, "audio/wav", dur)

# ── PLAYBACK THREAD ───────────────────────────────────────────────────
def player():
    while True:
        mp3 = play_q.get()
        pcm = subprocess.run(
            [ffmpeg, "-loglevel","quiet","-i","pipe:0",
             "-f","s16le","-ar",str(SR),"-ac","1","pipe:1"],
            input=mp3, stdout=subprocess.PIPE, check=True
        ).stdout
        samples = np.clip(np.frombuffer(pcm, np.int16)*GAIN, -32768,32767).astype(np.int16)
        with sd.OutputStream(samplerate=SR, channels=1, dtype='int16', device=OUT_DEV) as out:
            out.write(samples.reshape(-1,1))

# ── MAIN ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print_header()
    threading.Thread(target=player, daemon=True).start()
    record_and_send()
