#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=/dev/null
source "${script_dir}/lib-distro.sh"

APP_DIR="${HOSTING_APP_DIR:-/var/www/html}"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --app-dir) APP_DIR="${2:?Missing value for --app-dir}"; shift 2 ;;
        -h|--help)
            echo "Usage: ./scripts/healthcheck.sh [--app-dir /var/www/html]"
            exit 0
            ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

pass_count=0
warn_count=0
fail_count=0

ok()   { pass_count=$((pass_count + 1)); printf '[ OK ] %s\n' "$1"; }
warn() { warn_count=$((warn_count + 1)); printf '[WARN] %s\n' "$1"; }
fail() { fail_count=$((fail_count + 1)); printf '[FAIL] %s\n' "$1"; }

detect_distro_info
detect_system_bins
detect_nginx_layout
detect_cron_service

echo "=== Hosting Panel Healthcheck ==="
echo "OS           : ${OS_PRETTY} (family: ${OS_FAMILY})"
echo "Nginx layout : ${NGINX_LAYOUT}"

if [[ "$(ps -p 1 -o comm= 2>/dev/null || true)" == "systemd" ]]; then
    ok "systemd berjalan sebagai PID 1"
else
    fail "systemd bukan PID 1 (provisioning worker membutuhkan systemd)"
fi

if detect_web_identity 2>/dev/null; then
    ok "User/grup web server terdeteksi: ${WEB_USER}:${WEB_GROUP}"
else
    fail "User/grup Nginx tidak terdeteksi"
fi

preferred_php="$(grep -E '^Environment=PHP_FPM_VERSION=' /etc/systemd/system/hosting-provisioner.service 2>/dev/null | head -n 1 | cut -d= -f3 || echo '8.3')"
if detect_php_runtime "${preferred_php:-8.3}" 2>/dev/null; then
    ok "PHP-FPM aktif terdeteksi: PHP ${PHP_VER} (${PHP_FPM_SERVICE}, pool: ${PHP_FPM_POOL_DIR})"
else
    fail "Tidak ditemukan runtime PHP-FPM terpasang"
fi

# Check core systemd services
check_service() {
    local svc="$1"
    local required="${2:-yes}"
    if [[ ! -x "${SYSTEMCTL_BIN}" ]]; then
        fail "systemctl tidak ditemukan"
        return
    fi
    if "${SYSTEMCTL_BIN}" is-active --quiet "${svc}"; then
        ok "Service ${svc} aktif"
    elif [[ "${required}" == "yes" ]]; then
        fail "Service ${svc} tidak aktif"
    else
        warn "Service ${svc} belum aktif (opsional jika belum dikonfigurasi)"
    fi
}

check_service "mariadb" "yes"
check_service "nginx" "yes"
[[ -n "${PHP_FPM_SERVICE:-}" ]] && check_service "${PHP_FPM_SERVICE}" "yes"
check_service "${CRON_SERVICE}" "yes"
check_service "hosting-provisioner" "yes"
check_service "cloudflared" "no"

# Validate Nginx & PHP-FPM syntax
if [[ -x "${NGINX_BIN}" ]] && "${NGINX_BIN}" -t >/dev/null 2>&1; then
    ok "Konfigurasi Nginx valid (${NGINX_BIN} -t)"
else
    fail "Konfigurasi Nginx bermasalah (${NGINX_BIN} -t)"
fi

if [[ -n "${PHP_FPM_BIN:-}" && -x "${PHP_FPM_BIN}" ]] && "${PHP_FPM_BIN}" -t >/dev/null 2>&1; then
    ok "Konfigurasi PHP-FPM valid (${PHP_FPM_BIN} -t)"
else
    fail "Konfigurasi PHP-FPM bermasalah (${PHP_FPM_BIN:-unknown} -t)"
fi

# Check MariaDB local socket auth
if [[ -x "${MARIADB_BIN}" ]] && "${MARIADB_BIN}" --protocol=socket --user=root -e 'SELECT 1;' >/dev/null 2>&1; then
    ok "MariaDB root unix_socket berfungsi (${MARIADB_BIN})"
else
    fail "MariaDB root unix_socket gagal"
fi

# Check provisioner socket & UID alignment
sock_path="/run/hosting-provisioner.sock"
if [[ -S "${sock_path}" ]]; then
    ok "Socket provisioner tersedia di ${sock_path}"
else
    fail "Socket provisioner tidak ditemukan di ${sock_path}"
fi

if id hosting-panel >/dev/null 2>&1 && [[ -r /etc/default/hosting-provisioner ]]; then
    expected_uid="$(id -u hosting-panel)"
    configured_uid="$(read_env_value /etc/default/hosting-provisioner PROVISIONER_ALLOWED_UID)"
    if [[ "${expected_uid}" == "${configured_uid}" ]]; then
        ok "PROVISIONER_ALLOWED_UID cocok dengan UID hosting-panel (${expected_uid})"
    else
        fail "PROVISIONER_ALLOWED_UID (${configured_uid:-kosong}) tidak cocok dengan UID hosting-panel (${expected_uid})"
    fi
else
    fail "User hosting-panel atau /etc/default/hosting-provisioner belum siap"
fi

# Check application directory, .env & ACLs
DOMAIN=""
if [[ -r "${APP_DIR}/.env" ]]; then
    DOMAIN="$(read_env_value "${APP_DIR}/.env" HOSTING_DOMAIN)"
    ok "Aplikasi & .env ditemukan di ${APP_DIR} (domain: ${DOMAIN:-belum diatur})"
else
    fail "File ${APP_DIR}/.env tidak ditemukan"
fi

if [[ -n "${WEB_USER:-}" && -d "${APP_DIR}/public/build" ]]; then
    if sudo -u "${WEB_USER}" test -r "${APP_DIR}/public/build/manifest.json" 2>/dev/null; then
        ok "User web (${WEB_USER}) dapat membaca asset build (${APP_DIR}/public/build)"
    else
        fail "User web (${WEB_USER}) tidak dapat membaca ${APP_DIR}/public/build/manifest.json (cek setfacl)"
    fi
fi

if [[ "${APP_DIR}" == "/var/www/html" && -e /etc/nginx/sites-enabled/default ]]; then
    fail "Site bawaan /etc/nginx/sites-enabled/default masih aktif (hapus agar /var/www/html/.env tidak terekspos)"
fi

# Check SELinux booleans if SELinux is enforcing
if command -v getenforce >/dev/null 2>&1 && [[ "$(getenforce 2>/dev/null || true)" == "Enforcing" ]]; then
    if command -v getsebool >/dev/null 2>&1; then
        missing_sebools=()
        for b in httpd_can_network_connect httpd_read_user_content httpd_enable_homedirs; do
            if ! getsebool "${b}" 2>/dev/null | grep -q -- '--> on$'; then
                missing_sebools+=("${b}")
            fi
        done
        if [[ ${#missing_sebools[@]} -eq 0 ]]; then
            ok "SELinux Enforcing: seluruh boolean Nginx aktif"
        else
            warn "SELinux Enforcing: boolean belum aktif (${missing_sebools[*]})"
        fi
    fi
fi

# Local HTTP checks against Nginx 127.0.0.1:8000
if command -v curl >/dev/null 2>&1 && [[ -n "${DOMAIN}" ]]; then
    panel_code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: ${DOMAIN}" http://127.0.0.1:8000/up || echo '000')"
    if [[ "${panel_code}" == "200" ]]; then
        ok "Panel health endpoint HTTP 200 (Host: ${DOMAIN})"
    else
        fail "Panel health endpoint mengembalikan HTTP ${panel_code} (harus 200)"
    fi

    unknown_code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: unknown-healthcheck.${DOMAIN}" http://127.0.0.1:8000/ || echo '000')"
    if [[ "${unknown_code}" == "404" ]]; then
        ok "Catch-all subdomain tidak terdaftar mengembalikan HTTP 404"
    else
        warn "Catch-all subdomain mengembalikan HTTP ${unknown_code} (disarankan 404)"
    fi

    if [[ -d /usr/share/phpmyadmin ]]; then
        pma_code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: db.${DOMAIN}" http://127.0.0.1:8000/ || echo '000')"
        if [[ "${pma_code}" == "200" ]]; then
            ok "phpMyAdmin Login Manual HTTP 200 (Host: db.${DOMAIN})"
        else
            fail "phpMyAdmin Login Manual mengembalikan HTTP ${pma_code} (harus 200)"
        fi

        sso_code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: db.${DOMAIN}" 'http://127.0.0.1:8000/index.php?server=2' || echo '000')"
        if [[ "${sso_code}" == "302" || "${sso_code}" == "303" ]]; then
            ok "phpMyAdmin Panel SSO redirect HTTP ${sso_code}"
        else
            warn "phpMyAdmin Panel SSO mengembalikan HTTP ${sso_code} (biasanya 302/303)"
        fi

        signon_code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: db.${DOMAIN}" 'http://127.0.0.1:8000/hosting-signon.php?token=0000000000000000000000000000000000000000000000000000000000000000' || echo '000')"
        if [[ "${signon_code}" == "401" ]]; then
            ok "phpMyAdmin endpoint sign-on terhubung ke API panel (HTTP 401 untuk token dummy)"
        else
            fail "phpMyAdmin endpoint sign-on mengembalikan HTTP ${signon_code} (harus 401 untuk token dummy)"
        fi
    fi
fi

echo
echo "Ringkasan: ${pass_count} OK, ${warn_count} WARN, ${fail_count} FAIL"
if (( fail_count > 0 )); then
    exit 1
fi
