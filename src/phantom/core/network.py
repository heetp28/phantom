import socket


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
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips and not ip.startswith("169.254."):
                ips.append(ip)
    except OSError:
        pass

    return ips if ips else ["127.0.0.1"]
