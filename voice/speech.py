import subprocess
import sys
import threading


def speak(text: str) -> None:
    if not text.strip():
        return
    try:
        escaped = text.replace("'", "''")
        command = (
            "Add-Type -AssemblyName System.Speech; "
            f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{escaped}')"
        )
        kwargs = {"check": False, "capture_output": True}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(["powershell", "-NoProfile", "-Command", command], **kwargs)
    except Exception:
        pass


def speak_async(text: str) -> None:
    if not text.strip():
        return
    threading.Thread(target=speak, args=(text,), daemon=True, name="voice-tts").start()
