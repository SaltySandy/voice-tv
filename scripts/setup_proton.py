"""Verify Proton + WireGuard setup for RAI streams."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.store import load_config
from launcher.italy_route import (
    connect_proton_italy,
    disconnect_proton_italy,
    is_italy_route_configured,
)


def main() -> None:
    config = load_config()
    conf = ROOT / "config" / "proton-italy.conf"

    print("Proton WireGuard setup check")
    print("=" * 40)

    if not conf.exists():
        print(f"\nMissing: {conf}")
        print(
            "\n1. Open https://account.protonvpn.com/downloads\n"
            "2. WireGuard configuration → choose Italy (IT)\n"
            "3. Download the .conf file\n"
            f"4. Save it as: {conf}\n"
        )
        sys.exit(1)

    if not is_italy_route_configured(config):
        print("WireGuard or config path is not valid.")
        sys.exit(1)

    print(f"Config file: {conf}")
    print("Connecting Italy tunnel...")
    try:
        connect_proton_italy(config)
        print("Connected. Italy routing is active.")
        print("Run: python scripts/setup_rai_login.py  (one-time Rai Play login)")
    except Exception as exc:
        print(f"Failed: {exc}")
        sys.exit(1)
    finally:
        answer = input("\nDisconnect test tunnel now? [Y/n] ").strip().lower()
        if answer in ("", "y", "yes"):
            disconnect_proton_italy(config)
            print("Disconnected.")


if __name__ == "__main__":
    main()
