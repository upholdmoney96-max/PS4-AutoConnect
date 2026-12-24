#!/usr/bin/env python3
"""Keep Chiaki's proven packet-loss policy while verifying native recovery remains enabled.

A lower packet-loss threshold can trigger profile downgrade sooner and reduce picture quality.
Keep the upstream 5% default until measurements on the target TV justify changing it.
"""
from pathlib import Path
import sys


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-network-receive.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    session = (root / "src/chiaki/session_real.c").read_text(encoding="utf-8")
    if session.count("info.packet_loss_max = 0.05;") != 2:
        raise RuntimeError("Expected the upstream 5% packet-loss threshold for both LAN and PSN")
    if session.count("info.video_profile_auto_downgrade = true;") != 2:
        raise RuntimeError("Automatic video profile recovery must remain enabled for LAN and PSN")
    if session.count("info.enable_idr_on_fec_failure = true;") != 2:
        raise RuntimeError("IDR-on-FEC-failure recovery must remain enabled for LAN and PSN")
    if "STREAM_RCVBUF (4 * 1024 * 1024)" not in session:
        raise RuntimeError("The requested UDP receive buffer was changed unexpectedly")
    if "SO_RCVBUF" not in session or "stream_socket_drops" not in session:
        raise RuntimeError("Socket tuning or UDP drop diagnostics are missing")
    print("Play network safety: upstream 5% threshold preserved; FEC, IDR, profile downgrade and UDP diagnostics verified.")


if __name__ == "__main__":
    main()
