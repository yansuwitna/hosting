#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Jalankan script ini sebagai root." >&2
    exit 1
fi

if ! command -v cloudflared >/dev/null 2>&1; then
    echo "Error: cloudflared belum terpasang. Jalankan ./scripts/install-dependencies.sh terlebih dahulu." >&2
    exit 1
fi

DOMAIN=""
TUNNEL_NAME="hosting-lxc"
ORIGIN_URL="http://127.0.0.1:8000"

usage() {
    cat <<'EOF'
Penggunaan:
  ./scripts/setup-cloudflared.sh <domain> [--tunnel <nama-tunnel>] [--origin <url>]
  ./scripts/setup-cloudflared.sh --domain <domain> [--tunnel <nama-tunnel>] [--origin <url>]

Contoh:
  ./scripts/setup-cloudflared.sh tkj-smkn1abang.my.id
  ./scripts/setup-cloudflared.sh tkj-smkn1abang.my.id --tunnel hosting-lxc
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --domain)
            DOMAIN="${2:-}"
            shift 2
            ;;
        --tunnel)
            TUNNEL_NAME="${2:-}"
            shift 2
            ;;
        --origin)
            ORIGIN_URL="${2:-}"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        -*)
            echo "Opsi tidak dikenal: $1" >&2
            usage >&2
            exit 1
            ;;
        *)
            if [[ -z "${DOMAIN}" ]]; then
                DOMAIN="$1"
                shift
            else
                echo "Argumen tidak dikenal: $1" >&2
                usage >&2
                exit 1
            fi
            ;;
    esac
done

if [[ -z "${DOMAIN}" ]]; then
    echo "Error: domain wajib diisi." >&2
    usage >&2
    exit 1
fi

# Strip leading http(s):// or trailing slash if accidentally provided
DOMAIN="${DOMAIN#http://}"
DOMAIN="${DOMAIN#https://}"
DOMAIN="${DOMAIN%%/*}"

echo "=== Setup Cloudflare Tunnel ==="
echo "Domain : ${DOMAIN}"
echo "Tunnel : ${TUNNEL_NAME}"
echo "Origin : ${ORIGIN_URL}"
echo

# Cari UUID tunnel dari cloudflared tunnel list
TUNNEL_UUID="$(cloudflared tunnel list 2>/dev/null | awk -v name="${TUNNEL_NAME}" '$2 == name { print $1; exit }')"

if [[ -z "${TUNNEL_UUID}" ]]; then
    echo "Error: Tunnel '${TUNNEL_NAME}' tidak ditemukan di akun Cloudflare." >&2
    echo "Jalankan dulu:" >&2
    echo "  cloudflared tunnel login" >&2
    echo "  cloudflared tunnel create ${TUNNEL_NAME}" >&2
    exit 1
fi

CRED_SRC="/root/.cloudflared/${TUNNEL_UUID}.json"
CRED_DST="/etc/cloudflared/${TUNNEL_UUID}.json"

if [[ ! -f "${CRED_SRC}" ]]; then
    if [[ -f "${CRED_DST}" ]]; then
        echo "Info: File kredensial sudah ada di ${CRED_DST}."
    else
        echo "Error: File kredensial ${CRED_SRC} tidak ditemukan." >&2
        echo "Jika tunnel '${TUNNEL_NAME}' dibuat di server lain, hapus lalu buat ulang:" >&2
        echo "  cloudflared tunnel delete ${TUNNEL_NAME}" >&2
        echo "  cloudflared tunnel create ${TUNNEL_NAME}" >&2
        exit 1
    fi
else
    echo "[1/5] Menyalin file kredensial tunnel (${TUNNEL_UUID})..."
    install -d -o root -g root -m 0700 /etc/cloudflared
    install -o root -g root -m 0600 "${CRED_SRC}" "${CRED_DST}"
fi

echo "[2/5] Menambahkan DNS route untuk ${DOMAIN}, db.${DOMAIN}, dan *.${DOMAIN}..."
cloudflared tunnel route dns --overwrite-dns "${TUNNEL_NAME}" "${DOMAIN}" || true
cloudflared tunnel route dns --overwrite-dns "${TUNNEL_NAME}" "db.${DOMAIN}" || true
cloudflared tunnel route dns --overwrite-dns "${TUNNEL_NAME}" "*.${DOMAIN}" || true

echo "[3/5] Membuat /etc/cloudflared/config.yml..."
cat > /etc/cloudflared/config.yml <<EOF
tunnel: ${TUNNEL_UUID}
credentials-file: ${CRED_DST}

ingress:
  - hostname: ${DOMAIN}
    service: ${ORIGIN_URL}
  - hostname: "*.${DOMAIN}"
    service: ${ORIGIN_URL}
  - service: http_status:404
EOF

chown root:root /etc/cloudflared/config.yml
chmod 0600 /etc/cloudflared/config.yml

echo "[4/5] Memvalidasi ingress..."
cloudflared tunnel ingress validate
cloudflared tunnel ingress rule "https://${DOMAIN}"
cloudflared tunnel ingress rule "https://db.${DOMAIN}"

echo "[5/5] Mengaktifkan service systemd cloudflared..."
if [[ ! -f /etc/systemd/system/cloudflared.service ]]; then
    cloudflared service install || true
fi
systemctl daemon-reload
systemctl enable --now cloudflared
systemctl restart cloudflared

echo
echo "=== Selesai! ==="
echo "Tunnel UUID : ${TUNNEL_UUID}"
echo "Config      : /etc/cloudflared/config.yml"
echo "Cek status  : systemctl status cloudflared --no-pager"
