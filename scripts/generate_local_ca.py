"""Generate a local development Root CA and SAN-enabled HTTPS certificate.

Why this exists:
  Chromium and Android Chrome allow Camera/Mic after accepting a throwaway
  self-signed certificate, but STRICTLY block Service Worker registration
  (and therefore Airplane Mode offline loading) on untrusted certificates.

  Installing `instance/certs/fieldgenius-dev-ca.crt` once as a local CA on your
  Android test phone (or using `adb reverse tcp:5000 tcp:5000` over USB) makes
  `https://<LAN_IP>:5000` fully trusted so Service Worker + Airplane Mode work.

All generated keys and certificates are stored under `instance/certs/` which is
excluded from Git via `.gitignore`.
"""

from __future__ import annotations

import argparse
import datetime
import ipaddress
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

BASE_DIR = Path(__file__).resolve().parent.parent
CERTS_DIR = BASE_DIR / "instance" / "certs"


def detect_lan_ip() -> str:
    """Best-effort detection of the primary local Wi-Fi/LAN IPv4 address."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.168.1.1", 80))
        return sock.getsockname()[0]
    except Exception:
        return "192.168.1.5"
    finally:
        sock.close()


def generate_local_ca_and_server_cert(lan_ips: list[str]) -> tuple[Path, Path, Path]:
    """Create a local Dev Root CA + X.509v3 SAN server cert inside instance/certs/."""
    CERTS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc)

    # 1. Local Development Root CA
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_subject = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "FIELDGENIUS Local Dev"),
            x509.NameAttribute(NameOID.COMMON_NAME, "FIELDGENIUS Local Dev Root CA"),
        ]
    )
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    # 2. Server Certificate with SANs (localhost, 127.0.0.1, and LAN IPv4 addresses)
    srv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    primary_cn = lan_ips[0] if lan_ips else "localhost"
    srv_subject = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "FIELDGENIUS Local Dev"),
            x509.NameAttribute(NameOID.COMMON_NAME, primary_cn),
        ]
    )

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    for ip_str in lan_ips:
        try:
            addr = ipaddress.ip_address(ip_str.strip())
            if x509.IPAddress(addr) not in san_entries:
                san_entries.append(x509.IPAddress(addr))
        except ValueError:
            if ip_str.strip():
                san_entries.append(x509.DNSName(ip_str.strip()))

    srv_cert = (
        x509.CertificateBuilder()
        .subject_name(srv_subject)
        .issuer_name(ca_subject)
        .public_key(srv_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=395))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    ca_cert_path = CERTS_DIR / "fieldgenius-dev-ca.crt"
    ca_key_path = CERTS_DIR / "fieldgenius-dev-ca.key"
    srv_cert_path = CERTS_DIR / "server.crt"
    srv_key_path = CERTS_DIR / "server.key"

    ca_cert_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    ca_key_path.write_bytes(
        ca_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    srv_cert_path.write_bytes(srv_cert.public_bytes(serialization.Encoding.PEM))
    srv_key_path.write_bytes(
        srv_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )

    return ca_cert_path, srv_cert_path, srv_key_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate local dev CA and SAN TLS certificate for Android LAN HTTPS testing."
    )
    parser.add_argument(
        "--ip",
        action="append",
        default=[],
        help="LAN IPv4 address to include in certificate SAN (repeatable). Defaults to detected LAN IP.",
    )
    args = parser.parse_args()
    ips = args.ip if args.ip else [detect_lan_ip()]
    ca_p, cert_p, key_p = generate_local_ca_and_server_cert(ips)
    print(f"Generated Local Dev CA : {ca_p}")
    print(f"Generated Server Cert  : {cert_p} (SANs: localhost, 127.0.0.1, {', '.join(ips)})")
    print(f"Generated Server Key   : {key_p}")
    print("\nTo trust on Android for full Service Worker + Airplane Mode testing over Wi-Fi:")
    print("  1. Copy instance/certs/fieldgenius-dev-ca.crt to your Android phone.")
    print("  2. Android Settings -> Security -> Encryption & credentials -> Install a certificate -> CA certificate.")
    print("  3. Restart FIELDGENIUS with: .\\.venv\\Scripts\\python.exe app.py --host 0.0.0.0 --port 5000 --https")
