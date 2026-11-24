#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source_root="$(cd -- "${script_dir}/.." && pwd)"

# shellcheck source=/dev/null
source "${script_dir}/lib-distro.sh"

usage() {
    cat <<'EOF'
Usage: ./scripts/update-app.sh [OPTIONS]

Safely deploys updated Hosting Panel code to production across any supported Linux distro:
syncs source, runs Composer/Vite/migrations as hosting-panel, restores permissions & ACLs,
syncs provisioner worker + phpMyAdmin SSO scripts, and reloads services.

Options:
  --source DIR      Source repository path (default: parent of scripts/)
  --app-dir DIR     Production install path (default: /var/www/html)
  --git-pull        Run 'git pull --ff-only' in source repository before syncing
  --skip-composer   Skip composer install
  --skip-npm        Skip npm install & build
  -h, --help        Show this help message
EOF
}

APP_DIR="${HOSTING_APP_DIR:-/var/www/html}"
DO_GIT_PULL="no"
SKIP_COMPOSER="no"
SKIP_NPM="no"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --source)        source_root="${2:?Missing value for --source}"; shift 2 ;;
        --app-dir)       APP_DIR="${2:?Missing value for --app-dir}"; shift 2 ;;
        --git-pull)      DO_GIT_PULL="yes"; shift ;;
        --skip-composer) SKIP_COMPOSER="yes"; shift ;;
        --skip-npm)      SKIP_NPM="yes"; shift ;;
        -h|--help)       usage; exit 0 ;;
        *)               echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

if [[ ${EUID} -ne 0 ]]; then
    echo "Error: Run this script as root." >&2
    exit 1
fi

if [[ ! -d "${APP_DIR}" || ! -f "${APP_DIR}/.env" ]]; then
    echo "Error: Production app not found at ${APP_DIR} (missing .env). Run setup-server.sh first." >&2
    exit 1
fi

detect_distro_info
detect_system_bins
detect_web_identity

preferred_php="$(grep -E '^Environment=PHP_FPM_VERSION=' /etc/systemd/system/hosting-provisioner.service 2>/dev/null | head -n 1 | cut -d= -f3 || echo '8.3')"
detect_php_runtime "${preferred_php:-8.3}"

if [[ "${DO_GIT_PULL}" == "yes" ]]; then
    echo "[1/6] Menarik pembaruan terbaru dari Git (${source_root})..."
    git -C "${source_root}" pull --ff-only
else
    echo "[1/6] Memakai kode lokal dari ${source_root}..."
fi

echo "[2/6] Menyinkronkan source ke ${APP_DIR}..."
src_real="$(realpath "${source_root}")"
app_real="$(realpath "${APP_DIR}")"
if [[ "${src_real}" != "${app_real}" ]]; then
    rsync -a --delete \
        --exclude='.git' \
        --exclude='.env' \
        --exclude='vendor' \
        --exclude='node_modules' \
        --exclude='public/build' \
        --exclude='storage' \
        --exclude='bootstrap/cache/*' \
        "${source_root}/" "${APP_DIR}/"
else
    echo "  Source dan direktori produksi sama (${APP_DIR}); melewati rsync."
fi

chown -R hosting-panel:hosting-panel "${APP_DIR}"

php_cli_dir="$(dirname -- "${PHP_CLI_BIN}")"
node_bin_dir="$(dirname -- "${NODE_BIN}")"
run_path="${php_cli_dir}:${node_bin_dir}:/usr/local/bin:/usr/bin:/bin"

echo "[3/6] Menjalankan Composer, Vite build, dan migrasi sebagai hosting-panel..."
sudo -u hosting-panel -H env "HOME=/var/lib/hosting-panel" "PATH=${run_path}" bash -c "
set -euo pipefail
cd '${APP_DIR}'
if [[ '${SKIP_COMPOSER}' != 'yes' ]]; then
    '${PHP_CLI_BIN}' '${COMPOSER_BIN}' install --no-dev --optimize-autoloader --no-interaction
fi
if [[ '${SKIP_NPM}' != 'yes' ]]; then
    if [[ -f package-lock.json ]]; then
        '${NPM_BIN}' ci --no-audit --no-fund || '${NPM_BIN}' install --no-audit --no-fund
    else
        '${NPM_BIN}' install --no-audit --no-fund
    fi
    '${NPM_BIN}' run build
fi
'${PHP_CLI_BIN}' artisan migrate --force
'${PHP_CLI_BIN}' artisan optimize:clear
"

echo "[4/6] Memulihkan permission & ACL (${WEB_USER})..."
chown -R root:hosting-panel "${APP_DIR}"
find "${APP_DIR}" -type d -exec chmod 0750 {} +
find "${APP_DIR}" -type f -exec chmod 0640 {} +
chown hosting-panel:hosting-panel "${APP_DIR}/.env"
chmod 0600 "${APP_DIR}/.env"
chown -R hosting-panel:hosting-panel "${APP_DIR}/storage" "${APP_DIR}/bootstrap/cache"
chmod -R u+rwX,g+rwX "${APP_DIR}/storage" "${APP_DIR}/bootstrap/cache"

"${SETFACL_BIN}" -m "u:${WEB_USER}:--x" "${APP_DIR}"
"${SETFACL_BIN}" -m "u:${WEB_USER}:--x" "${APP_DIR}/public"
if [[ -d "${APP_DIR}/public/build" ]]; then
    "${SETFACL_BIN}" -R -m "u:${WEB_USER}:rX" "${APP_DIR}/public/build"
fi

echo "[5/6] Menyinkronkan worker provisioning & skrip phpMyAdmin SSO..."
install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0755 "${source_root}/provisioner/worker.py" /usr/local/libexec/hosting-provisioner.py
install -o root -g root -m 0755 "${source_root}/provisioner/hosting-node-runner.sh" /usr/local/libexec/hosting-node-runner.sh

if [[ -d /etc/phpmyadmin/conf.d ]]; then
    install -o root -g root -m 0644 "${source_root}/provisioner/phpmyadmin-hosting-sso.conf.php" /etc/phpmyadmin/conf.d/hosting-sso.php
fi
if [[ -d /usr/share/phpmyadmin ]]; then
    install -o root -g root -m 0644 "${source_root}/provisioner/phpmyadmin-hosting-signon.php" /usr/share/phpmyadmin/hosting-signon.php
fi

echo "[6/6] Mereload layanan..."
"${NGINX_BIN}" -t
"${PHP_FPM_BIN}" -t
"${SYSTEMCTL_BIN}" restart hosting-provisioner
"${SYSTEMCTL_BIN}" reload "${PHP_FPM_SERVICE}" nginx

echo
echo "Pembaruan selesai. Menjalankan healthcheck..."
"${script_dir}/healthcheck.sh" --app-dir "${APP_DIR}"
