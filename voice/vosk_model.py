import zipfile
from pathlib import Path
from urllib.request import urlretrieve

VOSK_MODEL_NAME = "vosk-model-small-en-us-0.15"
VOSK_MODEL_URL = f"https://alphacephei.com/vosk/models/{VOSK_MODEL_NAME}.zip"


def _download_progress(block_num: int, block_size: int, total_size: int) -> None:
    if total_size <= 0:
        return
    downloaded = block_num * block_size
    percent = min(100, downloaded * 100 // total_size)
    if block_num % 50 == 0:
        print(f"\rDownloading Vosk model... {percent}%", end="", flush=True)


def ensure_vosk_model(project_root: Path) -> Path:
    target = project_root / "models" / VOSK_MODEL_NAME
    if target.exists():
        return target

    models_dir = project_root / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    alt_dirs = sorted(models_dir.glob("vosk-model*"))
    if alt_dirs and alt_dirs[0].is_dir():
        return alt_dirs[0]

    zip_path = models_dir / f"{VOSK_MODEL_NAME}.zip"
    print(f"Downloading {VOSK_MODEL_URL} ...")
    urlretrieve(VOSK_MODEL_URL, zip_path, _download_progress)
    print()

    with zipfile.ZipFile(zip_path, "r") as archive:
        archive.extractall(models_dir)

    zip_path.unlink(missing_ok=True)

    if target.exists():
        return target

    extracted = sorted(models_dir.glob("vosk-model*"))
    if extracted:
        return extracted[0]

    raise FileNotFoundError(f"Vosk model extraction failed in {models_dir}")
