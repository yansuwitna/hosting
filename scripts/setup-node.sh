#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source_root="$(cd -- "${script_dir}/.." && pwd)"

# shellcheck source=/dev/null
source "${script_dir}/lib-distro.sh"

usage() {
    cat <<'EOF'
Usage: ./scripts/setup-node.sh [OPTIONS]

Configures a dedicated Hosting Worker Node (VPS 2, VPS 3, ...) in a Multi-VPS cluster.
Installs Nginx, multi-version PHP-FPM & Node.js, MariaDB, official phpMyAdmin 5.2+
with Dual-Login SSO linked to the Master Panel, and the remote hosting-node-agent daemon.

Options:
  --node-domain DOMAIN        Primary hosting domain served by this node (e.g. domain1.my.id)
  --root-domains LIST         Comma-separated root domains served by this node (default: NODE_DOMAIN)
  --panel-url URL             Master Panel URL (e.g. https://panel.utama.my.id)
  --listen ADDR:PORT          Private IP:port for remote agent (default: 127.0.0.1:8443; use WireGuard/Tailscale IP)
  --agent-token TOKEN         Shared Bearer token (>=32 chars; auto-generated if omitted)
  --php-version VER           Preferred PHP-FPM version (default: 8.3)
  --pma-version VER           Official phpMyAdmin version (default: latest)
  --skip-deps                 Skip install-dependencies.sh
  --skip-phpmyadmin           Skip phpMyAdmin installation
  -h, --help                  Show this help message
EOF
}

NODE_DOMAIN=""
ROOT_DOMAINS=""
PANEL_URL=""
LISTEN_ADDR="127.0.0.1:8443"
AGENT_TOKEN=""
PREFERRED_PHP="${PHP_DEFAULT_VERSION:-8.3}"
PMA_VERSION="${PHPMYADMIN_VERSION:-}"
SKIP_DEPS="no"
SKIP_PMA="no"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --node-domain)     NODE_DOMAIN="${2:?Missing --node-domain}"; shift 2 ;;
        --root-domains)    ROOT_DOMAINS="${2:?Missing --root-domains}"; shift 2 ;;
        --panel-url)       PANEL_URL="${2:?Missing --panel-url}"; shift 2 ;;
        --listen)          LISTEN_ADDR="${2:?Missing --listen}"; shift 2 ;;
        --agent-token)     AGENT_TOKEN="${2:?Missing --agent-token}"; shift 2 ;;
        --php-version)     PREFERRED_PHP="${2:?Missing --php-version}"; shift 2 ;;
        --pma-version)     PMA_VERSION="${2:?Missing --pma-version}"; shift 2 ;;
        --skip-deps)       SKIP_DEPS="yes"; shift ;;
        --skip-phpmyadmin) SKIP_PMA="yes"; shift ;;
        -h|--help)         usage; exit 0 ;;
        *)                 echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

if [[ ${EUID} -ne 0 ]]; then
    echo "Error: Run this script as root." >&2
    exit 1
fi

if ! command -v systemctl >/dev/null 2>&1 || [[ "$(ps -p 1 -o comm= 2>/dev/null || true)" != "systemd" ]]; then
    echo "Error: systemd must be PID 1." >&2
    exit 1
fi

NODE_DOMAIN="$(printf '%s' "${NODE_DOMAIN}" | tr '[:upper:]' '[:lower:]' | xargs)"
if [[ -z "${NODE_DOMAIN}" || ! "${NODE_DOMAIN}" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]; then
    echo "Error: Valid --node-domain is required (e.g. domain1.my.id)." >&2
    exit 1
fi

ROOT_DOMAINS="${ROOT_DOMAINS:-${NODE_DOMAIN}}"
PANEL_URL="${PANEL_URL:-https://${NODE_DOMAIN}}"
PANEL_URL="${PANEL_URL%/}"
PANEL_HOST="$(printf '%s' "${PANEL_URL}" | sed -E 's|^https?://([^/:]+).*|\1|')"

detect_distro_info
echo "=== Hosting Worker Node Setup ==="
echo "OS           : ${OS_PRETTY} (family: ${OS_FAMILY})"
echo "Node Domain  : ${NODE_DOMAIN}"
echo "Root Domains : ${ROOT_DOMAINS}"
echo "Master Panel : ${PANEL_URL}"
echo "Agent Listen : http://${LISTEN_ADDR}"
echo

if [[ "${SKIP_DEPS}" != "yes" ]]; then
    echo "[1/6] Memasang dependensi sistem & runtime multi-versi..."
    "${script_dir}/install-dependencies.sh"
else
    echo "[1/6] Melewati instalasi dependensi (--skip-deps)."
fi

detect_system_bins
detect_web_identity
detect_nginx_layout
detect_cron_service
detect_php_runtime "${PREFERRED_PHP}"

echo "[2/6] Menyiapkan direktori /srv/hosting & grup hosting-panel..."
if ! getent group hosting-panel >/dev/null 2>&1; then
    groupadd --system hosting-panel
fi
if ! id hosting-panel >/dev/null 2>&1; then
    useradd --system --no-create-home --home-dir /var/lib/hosting-panel \
        --shell "${NOLOGIN_BIN}" --gid hosting-panel hosting-panel
fi
install -d -o root -g root -m 0711 /srv/hosting

echo "[3/6] Memastikan MariaDB aktif..."
"${SYSTEMCTL_BIN}" enable --now mariadb
if ! "${MARIADB_BIN}" --protocol=socket --user=root -e 'SELECT 1;' >/dev/null 2>&1; then
    echo "Error: MariaDB root unix_socket authentication failed." >&2
    exit 1
fi

# Dedicated phpMyAdmin PHP-FPM pool + official phpMyAdmin 5.2+
install -d -m 0755 "${PHP_FPM_SOCKET_DIR}"
PMA_FPM_SOCK="${PHP_FPM_SOCKET_DIR}/php${PHP_VER}-fpm-phpmyadmin.sock"

if [[ "${SKIP_PMA}" != "yes" ]]; then
    echo "[4/6] Memasang phpMyAdmin 5.2+ resmi + Dual-Login SSO ke Master Panel..."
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

    target="/usr/share/phpmyadmin"
    ver="${PMA_VERSION}"
    if [[ -z "${ver}" ]]; then
        ver="$(curl -fsSL https://www.phpmyadmin.net/home_page/version.json 2>/dev/null \
            | python3 -c 'import json,sys; print(json.load(sys.stdin).get("version",""))' 2>/dev/null || true)"
    fi
    ver="${ver:-5.2.2}"
    tarball="phpMyAdmin-${ver}-all-languages.tar.xz"
    base_url="https://files.phpmyadmin.net/phpMyAdmin/${ver}"
    tmp_pma="$(mktemp -d)"
    trap 'rm -rf "${tmp_pma}"' EXIT

    curl -fsSL "${base_url}/${tarball}" -o "${tmp_pma}/${tarball}"
    if curl -fsSL "${base_url}/${tarball}.sha256" -o "${tmp_pma}/${tarball}.sha256" 2>/dev/null; then
        expected_sha="$(awk '{print $1}' "${tmp_pma}/${tarball}.sha256")"
        [[ -n "${expected_sha}" ]] && printf '%s  %s\n' "${expected_sha}" "${tmp_pma}/${tarball}" | sha256sum -c -
    fi
    mkdir -p "${tmp_pma}/extract"
    tar -xJf "${tmp_pma}/${tarball}" --strip-components=1 -C "${tmp_pma}/extract"

    blowfish=""
    if [[ -r "${target}/config.inc.php" ]]; then
        blowfish="$(grep -Eo "blowfish_secret'\]\s*=\s*'[^']+'" "${target}/config.inc.php" | sed -E "s/.*'([^']+)'$/\1/" | head -n 1 || true)"
    fi
    [[ ${#blowfish} -lt 32 ]] && blowfish="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"

    rm -rf "${target}.new"
    mv "${tmp_pma}/extract" "${target}.new"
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
    [[ -e "${target}" ]] && mv "${target}" "${target}.old"
    mv "${target}.new" "${target}"
    rm -rf "${target}.old"

    install -d -o root -g root -m 0755 /etc/phpmyadmin/conf.d
    install -o root -g root -m 0644 "${source_root}/provisioner/phpmyadmin-hosting-sso.conf.php" /etc/phpmyadmin/conf.d/hosting-sso.php
    install -o root -g root -m 0644 "${source_root}/provisioner/phpmyadmin-hosting-signon.php" "${target}/hosting-signon.php"

    cat > "${tmp_pma}/db.${NODE_DOMAIN}.conf" <<EOF
server {
    listen 127.0.0.1:8000;
    server_name db.${NODE_DOMAIN};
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
        fastcgi_param HOSTING_PANEL_HOST "${PANEL_HOST}";
        fastcgi_param HOSTING_PANEL_ORIGIN "${PANEL_URL}";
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
        fastcgi_param HOSTING_PANEL_URL "${PANEL_URL}";
        fastcgi_param PHPMYADMIN_BASE_URL "https://db.${NODE_DOMAIN}";
        fastcgi_pass unix:${PMA_FPM_SOCK};
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }
}
EOF
    install_nginx_vhost "db.${NODE_DOMAIN}.conf" "${tmp_pma}/db.${NODE_DOMAIN}.conf" >/dev/null
else
    echo "[4/6] Melewati phpMyAdmin (--skip-phpmyadmin)."
fi

echo "[5/6] Menyiapkan Nginx catch-all & reload layanan..."
install -o root -g root -m 0644 "${source_root}/provisioner/hosting-default.conf" /etc/nginx/conf.d/hosting-default.conf
"${PHP_FPM_BIN}" -t
"${NGINX_BIN}" -t
"${SYSTEMCTL_BIN}" enable --now "${PHP_FPM_SERVICE}" nginx "${CRON_SERVICE}"
"${SYSTEMCTL_BIN}" reload "${PHP_FPM_SERVICE}" nginx

echo "[6/6] Memasang hosting-node-agent.service (Remote Agent)..."
if [[ -z "${AGENT_TOKEN}" ]]; then
    if [[ -r /etc/default/hosting-node-agent ]]; then
        AGENT_TOKEN="$(read_env_value /etc/default/hosting-node-agent PROVISIONER_API_TOKEN)"
    fi
    if [[ ${#AGENT_TOKEN} -lt 32 ]]; then
        AGENT_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    fi
fi

install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0755 "${source_root}/provisioner/worker.py" /usr/local/libexec/hosting-provisioner.py
install -o root -g root -m 0755 "${source_root}/provisioner/hosting-node-runner.sh" /usr/local/libexec/hosting-node-runner.sh
install -o root -g root -m 0644 "${source_root}/provisioner/hosting-node-agent.service" /etc/systemd/system/hosting-node-agent.service

cat > /etc/default/hosting-node-agent <<EOF
PROVISIONER_LISTEN_HTTP=${LISTEN_ADDR}
PROVISIONER_API_TOKEN=${AGENT_TOKEN}
HOSTING_DOMAIN=${NODE_DOMAIN}
HOSTING_ROOT_DOMAINS=${ROOT_DOMAINS}
PHP_FPM_VERSION=${PHP_VER}
HOSTING_WEB_USER=${WEB_USER}
HOSTING_WEB_GROUP=${WEB_GROUP}
EOF
chown root:root /etc/default/hosting-node-agent
chmod 0600 /etc/default/hosting-node-agent

"${SYSTEMCTL_BIN}" daemon-reload
"${SYSTEMCTL_BIN}" enable --now hosting-node-agent
"${SYSTEMCTL_BIN}" restart hosting-node-agent

sleep 1
if curl -fsS -H "Authorization: Bearer ${AGENT_TOKEN}" "http://${LISTEN_ADDR}/health" >/dev/null 2>&1; then
    echo "[ OK ] Remote Node Agent aktif di http://${LISTEN_ADDR}/health"
else
    echo "[WARN] Agent berjalan tetapi belum merespons di http://${LISTEN_ADDR}/health (cek journalctl -u hosting-node-agent)" >&2
fi

echo
echo "=== Setup Worker Node Selesai ==="
echo "Node Domain  : ${NODE_DOMAIN} (root_domains: ${ROOT_DOMAINS})"
echo "phpMyAdmin   : https://db.${NODE_DOMAIN}"
echo "Agent URL    : http://${LISTEN_ADDR}"
echo "Token file   : /etc/default/hosting-node-agent (mode 0600)"
echo "Langkah berikutnya: hubungkan *.${NODE_DOMAIN} ke http://127.0.0.1:8000 via Cloudflare Tunnel di VPS ini."
