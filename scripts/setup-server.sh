#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source_root="$(cd -- "${script_dir}/.." && pwd)"

# shellcheck source=/dev/null
source "${script_dir}/lib-distro.sh"

usage() {
    cat <<'EOF'
Usage: ./scripts/setup-server.sh [OPTIONS]

One-command end-to-end installer for Hosting Panel across systemd Linux distros
(Debian/Ubuntu + derivatives, RHEL/Rocky/Alma/CentOS/Oracle/Fedora, Arch/Manjaro, openSUSE/SLES).

Options:
  --domain DOMAIN          Primary panel/hosting domain (e.g. hostingku.my.id)
  --root-domains LIST      Comma-separated root domains for tenant subdomains (default: DOMAIN)
  --app-dir DIR            Production install path (default: /var/www/html)
  --php-version VER        Preferred PHP-FPM version for panel (default: 8.3)
  --pma-version VER        Official phpMyAdmin 5.2.x version (default: latest from phpmyadmin.net)
  --skip-deps              Skip running install-dependencies.sh
  --skip-phpmyadmin        Skip installing phpMyAdmin + Dual-Login SSO
  --skip-admin             Skip interactive admin account creation
  --admin-username USER    Admin username for initial creation (default: admin)
  --admin-name NAME        Admin display name (default: Administrator)
  --admin-email EMAIL      Admin email (default: admin@DOMAIN)
  -y, --yes                Non-interactive mode (requires --domain)
  -h, --help               Show this help message
EOF
}

DOMAIN="${HOSTING_DOMAIN:-}"
ROOT_DOMAINS="${HOSTING_ROOT_DOMAINS:-}"
APP_DIR="${HOSTING_APP_DIR:-/var/www/html}"
PREFERRED_PHP="${PHP_DEFAULT_VERSION:-8.3}"
PMA_VERSION="${PHPMYADMIN_VERSION:-}"
SKIP_DEPS="no"
SKIP_PMA="no"
SKIP_ADMIN="no"
NON_INTERACTIVE="no"
ADMIN_USER="admin"
ADMIN_NAME="Administrator"
ADMIN_EMAIL=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --domain)         DOMAIN="${2:?Missing value for --domain}"; shift 2 ;;
        --root-domains)   ROOT_DOMAINS="${2:?Missing value for --root-domains}"; shift 2 ;;
        --app-dir)        APP_DIR="${2:?Missing value for --app-dir}"; shift 2 ;;
        --php-version)    PREFERRED_PHP="${2:?Missing value for --php-version}"; shift 2 ;;
        --pma-version)    PMA_VERSION="${2:?Missing value for --pma-version}"; shift 2 ;;
        --skip-deps)      SKIP_DEPS="yes"; shift ;;
        --skip-phpmyadmin) SKIP_PMA="yes"; shift ;;
        --skip-admin)     SKIP_ADMIN="yes"; shift ;;
        --admin-username) ADMIN_USER="${2:?Missing value for --admin-username}"; shift 2 ;;
        --admin-name)     ADMIN_NAME="${2:?Missing value for --admin-name}"; shift 2 ;;
        --admin-email)    ADMIN_EMAIL="${2:?Missing value for --admin-email}"; shift 2 ;;
        -y|--yes)         NON_INTERACTIVE="yes"; shift ;;
        -h|--help)        usage; exit 0 ;;
        *)                echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

if [[ ${EUID} -ne 0 ]]; then
    echo "Error: Run this script as root." >&2
    exit 1
fi

if ! command -v systemctl >/dev/null 2>&1 || [[ "$(ps -p 1 -o comm= 2>/dev/null || true)" != "systemd" ]]; then
    echo "Error: systemd must be PID 1 to run Hosting Panel and its provisioning worker." >&2
    exit 1
fi

if [[ -z "${DOMAIN}" ]]; then
    if [[ "${NON_INTERACTIVE}" == "yes" || ! -t 0 ]]; then
        echo "Error: --domain is required in non-interactive mode." >&2
        exit 1
    fi
    read -r -p "Masukkan domain utama panel (contoh: hostingku.my.id): " DOMAIN
fi

DOMAIN="$(printf '%s' "${DOMAIN}" | tr '[:upper:]' '[:lower:]' | xargs)"
if [[ ! "${DOMAIN}" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]; then
    echo "Error: Domain tidak valid: '${DOMAIN}'." >&2
    exit 1
fi

ROOT_DOMAINS="${ROOT_DOMAINS:-${DOMAIN}}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@${DOMAIN}}"

detect_distro_info
echo "=== Hosting Panel Universal Setup ==="
echo "OS           : ${OS_PRETTY} (family: ${OS_FAMILY})"
echo "Domain       : ${DOMAIN}"
echo "Root Domains : ${ROOT_DOMAINS}"
echo "App Dir      : ${APP_DIR}"
echo

# 1. Install system dependencies (unless skipped)
if [[ "${SKIP_DEPS}" != "yes" ]]; then
    echo "[1/10] Memasang dependensi sistem & runtime multi-versi..."
    "${script_dir}/install-dependencies.sh"
else
    echo "[1/10] Melewati instalasi dependensi sistem (--skip-deps)."
fi

detect_system_bins
detect_web_identity
detect_nginx_layout
detect_cron_service
detect_php_runtime "${PREFERRED_PHP}"

echo "Runtime terdeteksi:"
echo "  Web Server : ${WEB_USER}:${WEB_GROUP} (Nginx layout: ${NGINX_LAYOUT})"
echo "  PHP-FPM    : PHP ${PHP_VER} (${PHP_FPM_BIN}, service: ${PHP_FPM_SERVICE}, pool: ${PHP_FPM_POOL_DIR})"
echo "  PHP CLI    : ${PHP_CLI_BIN}"
echo "  MariaDB    : ${MARIADB_BIN}"
echo

# 2. Create panel service user & hosting root directory
echo "[2/10] Menyiapkan user layanan hosting-panel & direktori /srv/hosting..."
if ! getent group hosting-panel >/dev/null 2>&1; then
    groupadd --system hosting-panel
fi
if ! id hosting-panel >/dev/null 2>&1; then
    useradd --system --no-create-home --home-dir /var/lib/hosting-panel \
        --shell "${NOLOGIN_BIN}" --gid hosting-panel hosting-panel
fi
install -d -o hosting-panel -g hosting-panel -m 0750 /var/lib/hosting-panel
install -d -o root -g root -m 0711 /srv/hosting

# 3. Prepare MariaDB database & credentials for panel
echo "[3/10] Menyiapkan database MariaDB untuk panel..."
"${SYSTEMCTL_BIN}" enable --now mariadb
if ! "${MARIADB_BIN}" --protocol=socket --user=root -e 'SELECT 1;' >/dev/null 2>&1; then
    echo "Error: Autentikasi unix_socket MariaDB untuk root gagal. Pastikan MariaDB mengizinkan root lokal via socket." >&2
    exit 1
fi

existing_env="${APP_DIR}/.env"
DB_NAME="hosting_panel"
DB_USER="hosting_panel"
DB_PASS="$(read_env_value "${existing_env}" "DB_PASSWORD")"
if [[ -z "${DB_PASS}" || "${DB_PASS}" == "Admin123!@#" || "${DB_PASS}" == "GANTI_DENGAN_PASSWORD_KUAT" ]]; then
    DB_PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(30))')"
fi

escaped_db_pass="${DB_PASS//\'/\'\'}"
"${MARIADB_BIN}" --protocol=socket --user=root <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${escaped_db_pass}';
ALTER USER '${DB_USER}'@'localhost' IDENTIFIED BY '${escaped_db_pass}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL

# 4. Sync application code & write production .env
echo "[4/10] Menyiapkan kode aplikasi di ${APP_DIR} dan menulis .env..."
install -d -o hosting-panel -g hosting-panel -m 0750 "${APP_DIR}"
src_real="$(realpath "${source_root}")"
app_real="$(realpath "${APP_DIR}")"
if [[ "${src_real}" != "${app_real}" ]]; then
    rsync -a --delete \
        --exclude='.git' \
        --exclude='.env' \
        --exclude='vendor' \
        --exclude='node_modules' \
        --exclude='public/build' \
        --exclude='storage/framework/sessions/*' \
        --exclude='storage/framework/views/*' \
        --exclude='storage/framework/cache/*' \
        --exclude='storage/logs/*' \
        "${source_root}/" "${APP_DIR}/"
else
    rm -f "${APP_DIR}/index.nginx-debian.html"
fi

existing_app_key="$(read_env_value "${existing_env}" "APP_KEY")"
if [[ "${existing_app_key}" == "base64:6jOIVCMFRn+ULqomBgOvLbBt4xp+PmglyREgH93Sn+I=" ]]; then
    existing_app_key=""
fi

cat > "${existing_env}" <<EOF
APP_NAME="Hosting Panel"
APP_ENV=production
APP_KEY=${existing_app_key}
APP_DEBUG=false
APP_URL=https://${DOMAIN}

HOSTING_DOMAIN=${DOMAIN}
HOSTING_ROOT_DOMAINS=${ROOT_DOMAINS}
HOSTING_ROOT=/srv/hosting
HOSTING_PUBLIC_ROOT=/home
PHPMYADMIN_URL=https://db.${DOMAIN}
PROVISIONER_SOCKET=/run/hosting-provisioner.sock

APP_LOCALE=id
APP_FALLBACK_LOCALE=id
APP_FAKER_LOCALE=id_ID

LOG_CHANNEL=stack
LOG_LEVEL=warning

DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=${DB_NAME}
DB_USERNAME=${DB_USER}
DB_PASSWORD='${DB_PASS}'

SESSION_DRIVER=file
SESSION_COOKIE=hosting_shared_session
SESSION_LIFETIME=60
SESSION_ENCRYPT=true
SESSION_SECURE_COOKIE=true
SESSION_PATH=/
SESSION_DOMAIN=.${DOMAIN}

CACHE_STORE=file
QUEUE_CONNECTION=sync
EOF

chown -R hosting-panel:hosting-panel "${APP_DIR}"
chmod 0600 "${existing_env}"

# 5. Install Composer/npm dependencies, build Vite assets & run migrations as hosting-panel
echo "[5/10] Memasang dependensi PHP/JS, build frontend, dan migrasi database..."
php_cli_dir="$(dirname -- "${PHP_CLI_BIN}")"
node_bin_dir="$(dirname -- "${NODE_BIN}")"
run_path="${php_cli_dir}:${node_bin_dir}:/usr/local/bin:/usr/bin:/bin"

sudo -u hosting-panel -H env "HOME=/var/lib/hosting-panel" "PATH=${run_path}" bash -c "
set -euo pipefail
cd '${APP_DIR}'
'${PHP_CLI_BIN}' '${COMPOSER_BIN}' install --no-dev --optimize-autoloader --no-interaction
if [[ -f package-lock.json ]]; then
    '${NPM_BIN}' ci --no-audit --no-fund || '${NPM_BIN}' install --no-audit --no-fund
else
    '${NPM_BIN}' install --no-audit --no-fund
fi
'${NPM_BIN}' run build
if ! grep -Eq '^APP_KEY=base64:.+' .env; then
    '${PHP_CLI_BIN}' artisan key:generate --force
fi
'${PHP_CLI_BIN}' artisan migrate --force
'${PHP_CLI_BIN}' artisan optimize:clear
"

# 6. Harden file permissions & apply web server ACL
echo "[6/10] Mengamankan kepemilikan file & ACL untuk ${WEB_USER}..."
chown -R root:hosting-panel "${APP_DIR}"
find "${APP_DIR}" -type d -exec chmod 0750 {} +
find "${APP_DIR}" -type f -exec chmod 0640 {} +
chmod 0600 "${existing_env}"
chown hosting-panel:hosting-panel "${existing_env}"
chown -R hosting-panel:hosting-panel "${APP_DIR}/storage" "${APP_DIR}/bootstrap/cache"
chmod -R u+rwX,g+rwX "${APP_DIR}/storage" "${APP_DIR}/bootstrap/cache"

"${SETFACL_BIN}" -m "u:${WEB_USER}:--x" "${APP_DIR}"
"${SETFACL_BIN}" -m "u:${WEB_USER}:--x" "${APP_DIR}/public"
"${SETFACL_BIN}" -R -m "u:${WEB_USER}:rX" "${APP_DIR}/public/build"

# 7. Configure dedicated PHP-FPM pools (hosting-panel & hosting-phpmyadmin)
echo "[7/10] Menyiapkan pool PHP-FPM panel & phpMyAdmin di ${PHP_FPM_POOL_DIR}..."
install -d -m 0755 "${PHP_FPM_SOCKET_DIR}"
PANEL_FPM_SOCK="${PHP_FPM_SOCKET_DIR}/php${PHP_VER}-fpm-hosting-panel.sock"
PMA_FPM_SOCK="${PHP_FPM_SOCKET_DIR}/php${PHP_VER}-fpm-phpmyadmin.sock"

cat > "${PHP_FPM_POOL_DIR}/hosting-panel.conf" <<EOF
[hosting-panel]
user = hosting-panel
group = hosting-panel
listen = ${PANEL_FPM_SOCK}
listen.owner = hosting-panel
listen.group = ${WEB_GROUP}
listen.mode = 0660
pm = ondemand
pm.max_children = 4
pm.process_idle_timeout = 10s
pm.max_requests = 500
clear_env = yes
php_admin_flag[display_errors] = off
php_admin_flag[log_errors] = on
php_admin_value[memory_limit] = 256M
php_admin_value[max_execution_time] = 190
php_admin_value[upload_max_filesize] = 20M
php_admin_value[post_max_size] = 25M
EOF
chmod 0644 "${PHP_FPM_POOL_DIR}/hosting-panel.conf"

if [[ "${SKIP_PMA}" != "yes" ]]; then
    cat > "${PHP_FPM_POOL_DIR}/hosting-phpmyadmin.conf" <<EOF
[hosting-phpmyadmin]
user = ${WEB_USER}
group = ${WEB_GROUP}
listen = ${PMA_FPM_SOCK}
listen.owner = ${WEB_USER}
listen.group = ${WEB_GROUP}
listen.mode = 0660
pm = ondemand
pm.max_children = 4
pm.process_idle_timeout = 10s
pm.max_requests = 500
clear_env = yes
php_admin_flag[display_errors] = off
php_admin_flag[log_errors] = on
php_admin_value[memory_limit] = 192M
php_admin_value[upload_max_filesize] = 25M
php_admin_value[post_max_size] = 30M
EOF
    chmod 0644 "${PHP_FPM_POOL_DIR}/hosting-phpmyadmin.conf"
fi

# 8. Install official phpMyAdmin 5.2+ (distro-independent) + Dual-Login SSO
install_official_phpmyadmin() {
    local target="/usr/share/phpmyadmin"
    local ver="${PMA_VERSION}"
    if [[ -z "${ver}" ]]; then
        ver="$(curl -fsSL https://www.phpmyadmin.net/home_page/version.json 2>/dev/null \
            | python3 -c 'import json,sys; print(json.load(sys.stdin).get("version",""))' 2>/dev/null || true)"
    fi
    ver="${ver:-5.2.2}"

    local tarball="phpMyAdmin-${ver}-all-languages.tar.xz"
    local base_url="https://files.phpmyadmin.net/phpMyAdmin/${ver}"
    local tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "${tmp_dir}"' RETURN

    echo "  Mengunduh phpMyAdmin ${ver} resmi..."
    curl -fsSL "${base_url}/${tarball}" -o "${tmp_dir}/${tarball}"
    if curl -fsSL "${base_url}/${tarball}.sha256" -o "${tmp_dir}/${tarball}.sha256" 2>/dev/null; then
        local expected_sha
        expected_sha="$(awk '{print $1}' "${tmp_dir}/${tarball}.sha256")"
        if [[ -n "${expected_sha}" ]]; then
            printf '%s  %s\n' "${expected_sha}" "${tmp_dir}/${tarball}" | sha256sum -c -
        fi
    fi

    mkdir -p "${tmp_dir}/extract"
    tar -xJf "${tmp_dir}/${tarball}" --strip-components=1 -C "${tmp_dir}/extract"

    # Preserve existing blowfish_secret if upgrading
    local blowfish=""
    if [[ -r "${target}/config.inc.php" ]]; then
        blowfish="$(grep -Eo "blowfish_secret'\]\s*=\s*'[^']+'" "${target}/config.inc.php" | sed -E "s/.*'([^']+)'$/\1/" | head -n 1 || true)"
    fi
    if [[ ${#blowfish} -lt 32 ]]; then
        blowfish="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
    fi

    rm -rf "${target}.new"
    mv "${tmp_dir}/extract" "${target}.new"
    rm -rf "${target}.new/setup"
    install -d -o "${WEB_USER}" -g "${WEB_GROUP}" -m 0750 "${target}.new/tmp"

    cat > "${target}.new/config.inc.php" <<EOF
<?php
declare(strict_types=1);

\$cfg['blowfish_secret'] = '${blowfish}';
\$cfg['TempDir'] = '/usr/share/phpmyadmin/tmp';

foreach (glob('/etc/phpmyadmin/conf.d/*.php') ?: [] as \$extraConfig) {
    if (is_file(\$extraConfig)) {
        include \$extraConfig;
    }
}
EOF

    chown -R root:root "${target}.new"
    chown -R "${WEB_USER}:${WEB_GROUP}" "${target}.new/tmp"
    chmod 0644 "${target}.new/config.inc.php"

    rm -rf "${target}.old"
    if [[ -e "${target}" ]]; then
        mv "${target}" "${target}.old"
    fi
    mv "${target}.new" "${target}"
    rm -rf "${target}.old"

    install -d -o root -g root -m 0755 /etc/phpmyadmin/conf.d
    install -o root -g root -m 0644 "${source_root}/provisioner/phpmyadmin-hosting-sso.conf.php" /etc/phpmyadmin/conf.d/hosting-sso.php
    install -o root -g root -m 0644 "${source_root}/provisioner/phpmyadmin-hosting-signon.php" "${target}/hosting-signon.php"
}

if [[ "${SKIP_PMA}" != "yes" ]]; then
    echo "[8/10] Memasang phpMyAdmin 5.2+ resmi + Dual-Login SSO..."
    install_official_phpmyadmin
else
    echo "[8/10] Melewati instalasi phpMyAdmin (--skip-phpmyadmin)."
fi

# 9. Configure Nginx vhosts (catch-all, panel, phpMyAdmin)
echo "[9/10] Menyiapkan Virtual Host Nginx (${NGINX_LAYOUT})..."
if [[ -L /etc/nginx/sites-enabled/default || -f /etc/nginx/sites-enabled/default ]]; then
    rm -f /etc/nginx/sites-enabled/default
fi
install -o root -g root -m 0644 "${source_root}/provisioner/hosting-default.conf" /etc/nginx/conf.d/hosting-default.conf

tmp_nginx_dir="$(mktemp -d)"
trap 'rm -rf "${tmp_nginx_dir}"' EXIT

cat > "${tmp_nginx_dir}/hosting-panel.conf" <<EOF
server {
    listen 127.0.0.1:8000;
    server_name ${DOMAIN} panel.${DOMAIN};
    root ${APP_DIR}/public;
    index index.php;
    server_tokens off;
    autoindex off;
    client_max_body_size 25M;

    location / {
        try_files \$uri \$uri/ /index.php?\$query_string;
    }

    location ~ \.php$ {
        try_files \$uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME \$document_root\$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_read_timeout 190s;
        fastcgi_pass unix:${PANEL_FPM_SOCK};
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }

    location ~* \.(?:bak|conf|dist|env|ini|log|sh|sql|swp)$ {
        deny all;
    }
}
EOF
install_nginx_vhost "hosting-panel.conf" "${tmp_nginx_dir}/hosting-panel.conf" >/dev/null

if [[ "${SKIP_PMA}" != "yes" ]]; then
    cat > "${tmp_nginx_dir}/db.${DOMAIN}.conf" <<EOF
server {
    listen 127.0.0.1:8000;
    server_name db.${DOMAIN};
    root /usr/share/phpmyadmin;
    index index.php;
    server_tokens off;
    client_max_body_size 25M;

    location ^~ /setup {
        deny all;
    }

    location = /hosting-signon.php {
        access_log off;
        try_files \$uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME \$document_root\$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_param HOSTING_PANEL_HOST "${DOMAIN}";
        fastcgi_param HOSTING_PANEL_ORIGIN "http://127.0.0.1:8000";
        fastcgi_pass unix:${PMA_FPM_SOCK};
    }

    location / {
        try_files \$uri \$uri/ =404;
    }

    location ~ \.php$ {
        try_files \$uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME \$document_root\$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_param HOSTING_PANEL_URL "https://${DOMAIN}";
        fastcgi_param PHPMYADMIN_BASE_URL "https://db.${DOMAIN}";
        fastcgi_pass unix:${PMA_FPM_SOCK};
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }
}
EOF
    install_nginx_vhost "db.${DOMAIN}.conf" "${tmp_nginx_dir}/db.${DOMAIN}.conf" >/dev/null
fi

"${PHP_FPM_BIN}" -t
"${NGINX_BIN}" -t
"${SYSTEMCTL_BIN}" enable --now "${PHP_FPM_SERVICE}" nginx "${CRON_SERVICE}"
"${SYSTEMCTL_BIN}" reload "${PHP_FPM_SERVICE}" nginx

# 10. Install provisioning worker & systemd service
echo "[10/10] Memasang worker provisioning & service systemd..."
install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0755 "${source_root}/provisioner/worker.py" /usr/local/libexec/hosting-provisioner.py
install -o root -g root -m 0755 "${source_root}/provisioner/hosting-node-runner.sh" /usr/local/libexec/hosting-node-runner.sh
install -o root -g root -m 0644 "${source_root}/provisioner/hosting-provisioner.service" /etc/systemd/system/hosting-provisioner.service

sed -i "s|^Environment=HOSTING_DOMAIN=.*|Environment=HOSTING_DOMAIN=${DOMAIN}|" /etc/systemd/system/hosting-provisioner.service
sed -i "s|^Environment=HOSTING_ENV_FILE=.*|Environment=HOSTING_ENV_FILE=${existing_env}|" /etc/systemd/system/hosting-provisioner.service
sed -i "s|^Environment=PHP_FPM_VERSION=.*|Environment=PHP_FPM_VERSION=${PHP_VER}|" /etc/systemd/system/hosting-provisioner.service

cat > /etc/default/hosting-provisioner <<EOF
PROVISIONER_ALLOWED_UID=$(id -u hosting-panel)
HOSTING_WEB_USER=${WEB_USER}
HOSTING_WEB_GROUP=${WEB_GROUP}
EOF
chown root:root /etc/default/hosting-provisioner
chmod 0600 /etc/default/hosting-provisioner

"${SYSTEMCTL_BIN}" daemon-reload
"${SYSTEMCTL_BIN}" enable --now hosting-provisioner
"${SYSTEMCTL_BIN}" restart hosting-provisioner

# Optional interactive admin creation
if [[ "${SKIP_ADMIN}" != "yes" && "${NON_INTERACTIVE}" != "yes" && -t 0 ]]; then
    echo
    read -r -p "Buat akun admin pertama sekarang (${ADMIN_USER} / ${ADMIN_EMAIL})? [Y/n]: " create_adm
    if [[ ! "${create_adm}" =~ ^[Nn]$ ]]; then
        sudo -u hosting-panel -H env "HOME=/var/lib/hosting-panel" "PATH=${run_path}" \
            bash -c "cd '${APP_DIR}' && '${PHP_CLI_BIN}' artisan hosting:create-admin '${ADMIN_USER}' '${ADMIN_NAME}' '${ADMIN_EMAIL}'"
    fi
fi

echo
echo "Menjalankan healthcheck..."
"${script_dir}/healthcheck.sh" --app-dir "${APP_DIR}" || true

echo
echo "=== Setup Hosting Panel Selesai ==="
echo "Panel URL      : https://${DOMAIN}"
echo "phpMyAdmin URL : https://db.${DOMAIN}"
echo "App Directory  : ${APP_DIR}"
echo
echo "Langkah berikutnya:"
echo "  1. Jika belum membuat admin:"
echo "     sudo -u hosting-panel bash -c 'cd ${APP_DIR} && ${PHP_CLI_BIN} artisan hosting:create-admin admin \"Administrator\" admin@${DOMAIN}'"
echo "  2. Hubungkan domain & wildcard (*.${DOMAIN}) ke http://127.0.0.1:8000 via Cloudflare Tunnel (lihat panduan-instalasi.md bagian 12)"
echo "     ATAU reverse proxy HTTPS (port 443 -> 127.0.0.1:8000) dengan Certbot jika VPS ber-IP publik langsung."
