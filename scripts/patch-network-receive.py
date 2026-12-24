#!/usr/bin/env python3
"""Make Chiaki respond earlier to sustained packet loss without bypassing native recovery.

This runs only in the isolated build checkout; no console or user settings are changed.
"""
from pathlib import Path
import sys


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-network-receive.py <hotaru-checkout>")
    root = Path(sys.argv[1]).resolve()
    session = root / "src/chiaki/session_real.c"
    source = session.read_text(encoding="utf-8")
    old = "info.packet_loss_max = 0.05;"
    if source.count(old) != 2:
        raise RuntimeError(f"{session}: expected both LAN and PSN loss thresholds, found {source.count(old)}")
    source = source.replace(
        old,
        "info.packet_loss_max = 0.03; /* earlier congestion response; native FEC/IDR remain enabled */",
    )
    session.write_text(source, encoding="utf-8")
    updated = session.read_text(encoding="utf-8")
    assert updated.count("info.packet_loss_max = 0.03;") == 2
    assert updated.count("info.video_profile_auto_downgrade = true;") == 2
    assert updated.count("info.enable_idr_on_fec_failure = true;") == 2
    assert "STREAM_RCVBUF (4 * 1024 * 1024)" in updated
    assert "SO_RCVBUF" in updated and "stream_socket_drops" in updated
    print("Play network receive: 3% congestion threshold; FEC, IDR, auto downgrade, UDP buffer and NDL preserved.")


if __name__ == "__main__":
    main()
