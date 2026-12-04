"""Self-signed TLS certificate for serving the demo over HTTPS.  python scripts/make_cert.py [--host NAME]

Writes data/tls/cert.pem and data/tls/key.pem (data/ is git-ignored) for localhost, 127.0.0.1 and any
--host names/IPs given (e.g. the laptop's LAN address). Browsers warn about a self-signed certificate; accept
it once, or use a certificate from your institution / Let's Encrypt behind a reverse proxy in a real deployment.
Run by run_demo.sh / run_demo.ps1 when MEDISCAN_HTTPS=1 and no certificate exists yet.
"""
import argparse
import datetime as dt
import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

OUT = Path(__file__).resolve().parents[1] / "data" / "tls"


def make(hosts: list[str], out: Path = OUT, days: int = 825) -> tuple[Path, Path]:
    key = ec.generate_private_key(ec.SECP256R1())
    names: list[x509.GeneralName] = []
    for h in ["localhost", "127.0.0.1", *hosts]:
        try:
            names.append(x509.IPAddress(ipaddress.ip_address(h)))
        except ValueError:
            names.append(x509.DNSName(h))
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MediScan AI demo")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName(names), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    out.mkdir(parents=True, exist_ok=True)
    cert_path, key_path = out / "cert.pem", out / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    key_path.chmod(0o600)
    return cert_path, key_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", action="append", default=[], help="extra host name or IP the certificate covers")
    ap.add_argument("--if-missing", action="store_true", help="do nothing when a certificate already exists")
    a = ap.parse_args()
    if a.if_missing and (OUT / "cert.pem").is_file() and (OUT / "key.pem").is_file():
        raise SystemExit(0)
    c, k = make(a.host)
    print(f"wrote {c} and {k}")
