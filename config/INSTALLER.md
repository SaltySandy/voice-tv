# Italy routing (installer)

End users never manage VPN. Pick one mode in `config/defaults.json` or `config.json`:

## Manual — Proton app already connected (simplest)

Use this when Italy is connected in the **Proton VPN desktop app** before (or while) using RAI:

```json
"italy_route": {
  "provider": "manual"
}
```

Nothing else to add. No WireGuard config file. RAI channels are already in `channels`.

One-time Rai Play login (optional, saves cookies):

```powershell
python scripts\setup_rai_login.py
```

## Automatic — Proton WireGuard config file

Use when the app should connect Italy itself (no Proton GUI).

1. Install WireGuard: https://www.wireguard.com/install/
2. Download Italy `.conf` from https://account.protonvpn.com/downloads
3. Save as `config/proton-italy.conf`
4. Set:

```json
"italy_route": {
  "provider": "proton_wireguard",
  "wireguard_config": "config/proton-italy.conf",
  "wireguard_tunnel": "proton-italy",
  "settle_seconds": 3
}
```

5. Test: `python scripts\setup_proton.py`

## Notes

- Requires a **paid Proton VPN** plan for Italy server selection (free tier may be limited).  
- The tunnel is brought up only when a RAI channel is opened, not for Fox/World Cup streams.  
- While RAI is playing, traffic uses the Italy tunnel (WireGuard is system-wide for the active tunnel).
