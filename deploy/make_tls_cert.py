"""Create a self-signed TLS certificate for running the terminal over HTTPS on a LAN.

    python deploy/make_tls_cert.py            -> <data_dir>/secrets/tls_cert.pem + tls_key.pem
    python -m uvicorn server.app:app --port 8600 --ssl-certfile <cert> --ssl-keyfile <key>

For anything beyond a LAN demo use a certificate from a real CA (or a reverse proxy such as nginx / Caddy).
"""
import datetime as dt, ipaddress, os, socket, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from astraquant.inst import core

d = core.data_dir() / "secrets"
key = ec.generate_private_key(ec.SECP256R1())
host = socket.gethostname()
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
san = x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.DNSName(host), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))])
now = dt.datetime.now(dt.timezone.utc)
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now).not_valid_after(now + dt.timedelta(days=365)).add_extension(san, critical=False).sign(key, hashes.SHA256()))
(d / "tls_key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
(d / "tls_cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
try:
    os.chmod(d / "tls_key.pem", 0o600)
except OSError:
    pass
print(f"certificate: {d / 'tls_cert.pem'}\nkey:         {d / 'tls_key.pem'}")
