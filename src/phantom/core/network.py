import os
from pathlib import Path
import socket
import subprocess

from phantom.core.config import DEFAULT_API_PORT


def get_local_ip() -> str:
    """Return the primary local IPv4 address of this machine on the active LAN."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def get_all_lan_ips() -> list[str]:
    """Return list of all non-loopback IPv4 addresses assigned to this PC."""
    ips: list[str] = []
    primary = get_local_ip()
    if primary and primary != "127.0.0.1":
        ips.append(primary)

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            ip = info[4][0]
            if ":" not in ip and not ip.startswith("127.") and ip not in ips:
                if not ip.startswith("169.254."):  # Exclude APIPA
                    ips.append(ip)
    except Exception:
        pass

    return ips if ips else ["127.0.0.1"]


def is_firewall_rule_active() -> bool:
    """Check if the Phantom Companion API inbound rule exists in Windows Defender Firewall."""
    try:
        res = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", 'name=Phantom Companion API'],
            capture_output=True,
            text=True,
            timeout=2,
        )
        return res.returncode == 0
    except Exception:
        return False


def trigger_allow_firewall() -> tuple[bool, str]:
    """Launch Allow_Firewall.bat or elevate PowerShell to open port 8765 in Windows Firewall."""
    bat_path = Path("Allow_Firewall.bat").resolve()
    if bat_path.is_file():
        try:
            os.startfile(str(bat_path))
            return True, "Launched Allow_Firewall.bat with Administrator elevation. Please confirm the Windows prompt."
        except Exception as exc:
            pass

    # Fallback to direct PowerShell Start-Process
    try:
        cmd = (
            'netsh advfirewall firewall delete rule name=\\"Phantom Companion API\\" & '
            f'netsh advfirewall firewall add rule name=\\"Phantom Companion API\\" dir=in action=allow protocol=TCP localport={DEFAULT_API_PORT}'
        )
        subprocess.Popen([
            "powershell",
            "-NoProfile",
            "-Command",
            f'Start-Process cmd -ArgumentList "/c {cmd} & pause" -Verb RunAs',
        ])
        return True, "Administrator elevation requested. Please click 'Yes' on the Windows prompt on your screen."
    except Exception as exc:
        return False, str(exc)
