"""Makes a self-signed HTTPS certificate for this computer (NFR-SEC-02).

The connection is encrypted, but browsers show a warning the first time because no
authority has signed the certificate. Put a real one in SSL_CERTFILE and SSL_KEYFILE
(.env) if the system is used by more than a test group.
"""

import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def _addresses() -> set[str]:
    found = {"127.0.0.1"}
    try:
        found |= {info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        pass
    return found


def make_certificate(folder: Path) -> tuple[str, str]:
    """Return (certificate, key). An existing certificate is used until it is about to expire."""
    cert_file, key_file = folder / "forensic-ai.crt", folder / "forensic-ai.key"
    now = datetime.now(timezone.utc)
    if cert_file.exists() and key_file.exists():
        current = x509.load_pem_x509_certificate(cert_file.read_bytes())
        if current.not_valid_after_utc > now + timedelta(days=7):
            return str(cert_file), str(key_file)

    folder.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Forensic AI"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Forensic AI (self-signed)")])
    names: list[x509.GeneralName] = [x509.DNSName("localhost"), x509.DNSName(socket.gethostname())]
    names += [x509.IPAddress(ipaddress.ip_address(a)) for a in sorted(_addresses())]
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(hours=1)).not_valid_after(now + timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(key, hashes.SHA256()))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    return str(cert_file), str(key_file)
