"""One-time download of openWakeWord ONNX models."""

from openwakeword.utils import download_models

if __name__ == "__main__":
    for name in ("hey_jarvis", "hey_mycroft", "hey_rhasspy", "alexa"):
        print(f"Downloading {name}...")
        download_models(model_names=[name])
    print("Done.")
