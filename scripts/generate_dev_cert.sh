#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERT_DIR="$ROOT_DIR/certs"
HOST_IP="${1:-10.20.100.26}"
CERT_PATH="$CERT_DIR/classmonitor-dev.crt"
KEY_PATH="$CERT_DIR/classmonitor-dev.key"
CONFIG_PATH="$CERT_DIR/classmonitor-dev.openssl.cnf"

mkdir -p "$CERT_DIR"

cat > "$CONFIG_PATH" <<EOF
[req]
default_bits = 2048
prompt = no
default_md = sha256
distinguished_name = dn
x509_extensions = v3_req

[dn]
CN = ClassMonitor Dev Server
O = ClassMonitor Local Development

[v3_req]
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = localhost
IP.1 = 127.0.0.1
IP.2 = ${HOST_IP}
EOF

openssl req \
  -x509 \
  -newkey rsa:2048 \
  -nodes \
  -days 825 \
  -keyout "$KEY_PATH" \
  -out "$CERT_PATH" \
  -config "$CONFIG_PATH" \
  >/dev/null 2>&1

chmod 600 "$KEY_PATH"

echo "Created development certificate:"
echo "$CERT_PATH"
echo
echo "Created private key:"
echo "$KEY_PATH"
echo
echo "Trust the certificate on teacher/student test Macs before using HTTPS clients."
