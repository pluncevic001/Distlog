#!/usr/bin/env bash
#
# Generise self-signed TLS sertifikate za development.
# NE koristiti u produkciji - umesto ovoga koristiti pravi CA (Let's Encrypt itd).

set -euo pipefail

CERTS_DIR="$(cd "$(dirname "$0")" && pwd)"
DAYS=365
CA_SUBJ="/C=BA/ST=Sarajevo/O=DistLog/CN=DistLog CA"

NODES=("node-01" "node-02" "node-03")
AGENTS=("agent-01")

echo "Generisem TLS sertifikate"
echo ""

# Prvo Certificate Authority - sve ostalo se potpisuje sa njim.
echo "CA kljuc i sertifikat..."
openssl genrsa -out "${CERTS_DIR}/ca.key" 4096 2>/dev/null
openssl req -new -x509 \
    -key "${CERTS_DIR}/ca.key" \
    -out "${CERTS_DIR}/ca.crt" \
    -days ${DAYS} \
    -subj "${CA_SUBJ}" 2>/dev/null
echo "  ca.key, ca.crt"

# Za svaki cvor: privatni kljuc, CSR sa SAN-om (localhost + hostname), pa potpis CA-om.
for NODE in "${NODES[@]}"; do
    echo "Sertifikat za ${NODE}..."

    openssl genrsa -out "${CERTS_DIR}/${NODE}.key" 2048 2>/dev/null

    openssl req -new \
        -key "${CERTS_DIR}/${NODE}.key" \
        -out "${CERTS_DIR}/${NODE}.csr" \
        -subj "/C=BA/ST=Sarajevo/O=DistLog/CN=${NODE}" 2>/dev/null

    cat > "${CERTS_DIR}/${NODE}.ext" <<EOF
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth, clientAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = ${NODE}
DNS.2 = localhost
IP.1 = 127.0.0.1
EOF

    openssl x509 -req \
        -in "${CERTS_DIR}/${NODE}.csr" \
        -CA "${CERTS_DIR}/ca.crt" \
        -CAkey "${CERTS_DIR}/ca.key" \
        -CAcreateserial \
        -out "${CERTS_DIR}/${NODE}.crt" \
        -days ${DAYS} \
        -extfile "${CERTS_DIR}/${NODE}.ext" 2>/dev/null

    rm -f "${CERTS_DIR}/${NODE}.csr" "${CERTS_DIR}/${NODE}.ext"

    echo "  ${NODE}.key, ${NODE}.crt"
done

# Agent sertifikati - samo clientAuth, ne treba serverAuth.
for AGENT in "${AGENTS[@]}"; do
    echo "Sertifikat za ${AGENT}..."

    openssl genrsa -out "${CERTS_DIR}/${AGENT}.key" 2048 2>/dev/null

    openssl req -new \
        -key "${CERTS_DIR}/${AGENT}.key" \
        -out "${CERTS_DIR}/${AGENT}.csr" \
        -subj "/C=BA/ST=Sarajevo/O=DistLog/CN=${AGENT}" 2>/dev/null

    cat > "${CERTS_DIR}/${AGENT}.ext" <<EOF
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature
extendedKeyUsage = clientAuth
EOF

    openssl x509 -req \
        -in "${CERTS_DIR}/${AGENT}.csr" \
        -CA "${CERTS_DIR}/ca.crt" \
        -CAkey "${CERTS_DIR}/ca.key" \
        -CAcreateserial \
        -out "${CERTS_DIR}/${AGENT}.crt" \
        -days ${DAYS} \
        -extfile "${CERTS_DIR}/${AGENT}.ext" 2>/dev/null

    rm -f "${CERTS_DIR}/${AGENT}.csr" "${CERTS_DIR}/${AGENT}.ext"

    echo "  ${AGENT}.key, ${AGENT}.crt"
done

rm -f "${CERTS_DIR}/ca.srl"

echo ""
echo "Gotovo. Svi sertifikati su u: ${CERTS_DIR}/"
echo ""
echo "Generisani fajlovi:"
echo "  CA:        ca.key, ca.crt"
for NODE in "${NODES[@]}"; do
    echo "  ${NODE}:  ${NODE}.key, ${NODE}.crt"
done
for AGENT in "${AGENTS[@]}"; do
    echo "  ${AGENT}: ${AGENT}.key, ${AGENT}.crt"
done
echo ""
echo "Kako koristiti:"
echo "  - kopiraj ca.crt na sve cvorove i agente (za trust)"
echo "  - svaki cvor dobija svoj <node>.key i <node>.crt"
echo "  - agent dobija agent-XX.key i agent-XX.crt"
echo "  - putanje postavi kroz env vars ili config.py"
echo ""
echo "NAPOMENA: ovo su self-signed sertifikati samo za development."
echo "U produkciji koristiti pravi CA (Let's Encrypt itd)."
