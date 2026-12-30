"""Generate a local self-signed TLS certificate for PROTO-X-ROVA LAN HTTPS.

Why this exists:
    Mobile browsers (Chrome/Safari) require HTTPS to allow microphone & webcam
    capture (`getUserMedia`) on non-localhost LAN IPs such as 192.168.137.1.

Usage:
    python software/tools/generate_cert.py
    python software/tools/generate_cert.py --ip 192.168.137.1 --ip 192.168.1.50
"""

from __future__ import annotations

import argparse
import datetime
import ipaddress
import socket
from pathlib import Path


def detect_local_ips() -> list[str]:
    """Best-effort discovery of non-loopback local IPv4 addresses."""
    ips: set[str] = {"127.0.0.1"}

    # Primary outbound interface IP
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ips.add(s.getsockname()[0])
    except OSError:
        pass

    # All addresses bound to local hostname
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            addr = info[4][0]
            if not addr.startswith("169.254."):
                ips.add(addr)
    except OSError:
        pass

    # Common Windows Mobile Hotspot gateway IP
    ips.add("192.168.137.1")
    return sorted(ips)


def generate_self_signed_cert(out_dir: Path, extra_ips: list[str], days: int) -> tuple[Path, Path]:
    """Create certs/cert.pem and certs/key.pem with SANs for localhost and LAN IPs."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError as exc:
        raise SystemExit(
            "Missing 'cryptography' package. Install dependencies with:\n"
            "  pip install -r software/requirements.txt"
        ) from exc

    out_dir.mkdir(parents=True, exist_ok=True)
    cert_path = out_dir / "cert.pem"
    key_path = out_dir / "key.pem"

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PROTO-X-ROVA Local Dev"),
            x509.NameAttribute(NameOID.COMMON_NAME, "rova.local"),
        ]
    )

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName("rova.local"),
    ]
    all_ips = sorted(set(detect_local_ips()) | set(extra_ips))
    for ip_str in all_ips:
        san_entries.append(x509.IPAddress(ipaddress.ip_address(ip_str)))

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=days))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(private_key, hashes.SHA256())
    )

    key_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))

    print(f"[OK] Generated TLS certificate: {cert_path}")
    print(f"[OK] Generated private key    : {key_path}")
    print(f"     Valid for DNS: localhost, rova.local")
    print(f"     Valid for IPs: {', '.join(all_ips)}")
    return cert_path, key_path


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Generate local self-signed HTTPS certs for ROVA.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root / "certs",
        help="Output directory (default: <repo>/certs)",
    )
    parser.add_argument(
        "--ip",
        action="append",
        default=[],
        help="Additional LAN IPv4 address to include in SAN (repeatable)",
    )
    parser.add_argument("--days", type=int, default=365, help="Validity period in days (default: 365)")
    args = parser.parse_args()
    generate_self_signed_cert(args.out_dir, args.ip, args.days)


if __name__ == "__main__":
    main()
