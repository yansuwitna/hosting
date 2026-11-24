#!/usr/bin/env bash
# Shared cross-distro detection helpers for Hosting Panel scripts.
# Supports Debian/Ubuntu (+ derivatives), RHEL/Rocky/Alma/CentOS/Oracle/Fedora,
# Arch/Manjaro/EndeavourOS, and openSUSE/SLES.

resolve_first_bin() {
    local candidate
    for candidate in "$@"; do
        if [[ -x "${candidate}" ]]; then
            printf '%s\n' "${candidate}"
            return 0
        fi
    done
    printf '%s\n' "$1"
    return 1
}

detect_distro_info() {
    OS_ID="unknown"
    OS_ID_LIKE=""
    OS_VERSION=""
    OS_PRETTY="Linux"
    OS_FAMILY="unknown"

    if [[ -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        source /etc/os-release
        OS_ID="${ID:-unknown}"
        OS_ID_LIKE="${ID_LIKE:-}"
        OS_VERSION="${VERSION_ID:-}"
        OS_PRETTY="${PRETTY_NAME:-${OS_ID} ${OS_VERSION}}"
    fi

    local tokens=" ${OS_ID,,} ${OS_ID_LIKE,,} "
    if [[ "${OS_ID,,}" == "ubuntu" ]] || [[ "${tokens}" == *" ubuntu "* ]] || [[ "${OS_ID,,}" == "debian" ]] || [[ "${tokens}" == *" debian "* ]] || [[ "${tokens}" == *" raspbian "* ]]; then
        OS_FAMILY="debian"
    elif [[ "${tokens}" == *" fedora "* ]] || [[ "${tokens}" == *" rhel "* ]] || [[ "${tokens}" == *" centos "* ]] || [[ "${tokens}" == *" rocky "* ]] || [[ "${tokens}" == *" almalinux "* ]] || [[ "${tokens}" == *" ol "* ]] || [[ "${tokens}" == *" amzn "* ]]; then
        OS_FAMILY="rhel"
    elif [[ "${tokens}" == *" arch "* ]] || [[ "${tokens}" == *" manjaro "* ]] || [[ "${tokens}" == *" endeavouros "* ]] || [[ "${tokens}" == *" cachyos "* ]]; then
        OS_FAMILY="arch"
    elif [[ "${tokens}" == *" suse "* ]] || [[ "${tokens}" == *" opensuse"* ]] || [[ "${tokens}" == *" sles "* ]]; then
        OS_FAMILY="suse"
    elif command -v apt-get >/dev/null 2>&1; then
        OS_FAMILY="debian"
    elif command -v dnf >/dev/null 2>&1 || command -v yum >/dev/null 2>&1; then
        OS_FAMILY="rhel"
    elif command -v pacman >/dev/null 2>&1; then
        OS_FAMILY="arch"
    elif command -v zypper >/dev/null 2>&1; then
        OS_FAMILY="suse"
    fi
}

detect_system_bins() {
    NGINX_BIN="$(resolve_first_bin /usr/sbin/nginx /usr/bin/nginx /sbin/nginx || true)"
    MARIADB_BIN="$(resolve_first_bin /usr/bin/mariadb /usr/bin/mysql || true)"
    NOLOGIN_BIN="$(resolve_first_bin /usr/sbin/nologin /sbin/nologin /usr/bin/nologin || true)"
    SETFACL_BIN="$(resolve_first_bin /usr/bin/setfacl /bin/setfacl || true)"
    SYSTEMCTL_BIN="$(resolve_first_bin /usr/bin/systemctl /bin/systemctl || true)"
    COMPOSER_BIN="$(resolve_first_bin /usr/local/bin/composer /usr/bin/composer || true)"
    NODE_BIN="$(resolve_first_bin /usr/local/bin/node /usr/bin/node || true)"
    NPM_BIN="$(resolve_first_bin /usr/local/bin/npm /usr/bin/npm || true)"
}

detect_web_identity() {
    WEB_USER=""
    WEB_GROUP=""
    local candidates=()

    if [[ -n "${HOSTING_WEB_USER:-}" ]]; then
        candidates+=("${HOSTING_WEB_USER}:${HOSTING_WEB_GROUP:-${HOSTING_WEB_USER}}")
    fi

    if [[ -r /etc/nginx/nginx.conf ]]; then
        local nginx_user_line u g
        nginx_user_line="$(grep -E '^[[:space:]]*user[[:space:]]+[A-Za-z0-9_.-]+' /etc/nginx/nginx.conf | head -n 1 || true)"
        if [[ -n "${nginx_user_line}" ]]; then
            nginx_user_line="${nginx_user_line%%;*}"
            read -r _ u g <<< "${nginx_user_line}"
            if [[ -n "${u:-}" ]]; then
                candidates+=("${u}:${g:-${u}}")
            fi
        fi
    fi

    candidates+=(
        "www-data:www-data"
        "nginx:nginx"
        "http:http"
        "wwwrun:www"
        "wwwrun:wwwrun"
        "apache:apache"
    )

    local pair cand_u cand_g
    for pair in "${candidates[@]}"; do
        cand_u="${pair%%:*}"
        cand_g="${pair#*:}"
        if id "${cand_u}" >/dev/null 2>&1; then
            WEB_USER="${cand_u}"
            if getent group "${cand_g}" >/dev/null 2>&1; then
                WEB_GROUP="${cand_g}"
            else
                WEB_GROUP="$(id -gn "${cand_u}")"
            fi
            return 0
        fi
    done

    echo "Error: Could not detect Nginx web server user/group on this system." >&2
    return 1
}

detect_nginx_layout() {
    if [[ -d /etc/nginx/sites-available && -d /etc/nginx/sites-enabled ]]; then
        NGINX_LAYOUT="sites"
    else
        NGINX_LAYOUT="confd"
        mkdir -p /etc/nginx/conf.d
    fi
}

install_nginx_vhost() {
    local filename="$1"
    local tmp_src="$2"
    detect_nginx_layout
    if [[ "${NGINX_LAYOUT}" == "sites" ]]; then
        install -o root -g root -m 0644 "${tmp_src}" "/etc/nginx/sites-available/${filename}"
        ln -sfn "/etc/nginx/sites-available/${filename}" "/etc/nginx/sites-enabled/${filename}"
        echo "/etc/nginx/sites-available/${filename}"
    else
        install -o root -g root -m 0644 "${tmp_src}" "/etc/nginx/conf.d/${filename}"
        echo "/etc/nginx/conf.d/${filename}"
    fi
}

detect_cron_service() {
    CRON_SERVICE="cron"
    if [[ -x "${SYSTEMCTL_BIN:-/usr/bin/systemctl}" ]]; then
        local unit
        for unit in cron crond cronie; do
            if "${SYSTEMCTL_BIN:-/usr/bin/systemctl}" list-unit-files "${unit}.service" 2>/dev/null | grep -q "^${unit}\.service"; then
                CRON_SERVICE="${unit}"
                return 0
            fi
        done
    fi
}

detect_php_runtime() {
    local preferred="${1:-8.3}"
    PHP_VER=""
    PHP_FPM_BIN=""
    PHP_FPM_POOL_DIR=""
    PHP_FPM_SERVICE=""
    PHP_FPM_SOCKET_DIR=""
    PHP_CLI_BIN=""

    # 1. Debian / Ubuntu multi-version layout (/etc/php/<ver>/fpm/pool.d)
    if [[ -d /etc/php ]]; then
        local try_vers=("${preferred}")
        local d v
        for d in /etc/php/*/fpm/pool.d; do
            [[ -d "${d}" ]] || continue
            v="$(basename "$(dirname "$(dirname "${d}")")")"
            if [[ "${v}" =~ ^[0-9]+\.[0-9]+$ && "${v}" != "${preferred}" ]]; then
                try_vers+=("${v}")
            fi
        done
        # Sort non-preferred descending so highest PHP is chosen if preferred missing
        local ordered=("${preferred}")
        if (( ${#try_vers[@]} > 1 )); then
            while IFS= read -r v; do
                [[ -n "${v}" ]] && ordered+=("${v}")
            done < <(printf '%s\n' "${try_vers[@]:1}" | sort -Vr)
        fi
        for v in "${ordered[@]}"; do
            if [[ -x "/usr/sbin/php-fpm${v}" && -d "/etc/php/${v}/fpm/pool.d" ]]; then
                PHP_VER="${v}"
                PHP_FPM_BIN="/usr/sbin/php-fpm${v}"
                PHP_FPM_POOL_DIR="/etc/php/${v}/fpm/pool.d"
                PHP_FPM_SERVICE="php${v}-fpm"
                PHP_FPM_SOCKET_DIR="/run/php"
                PHP_CLI_BIN="$(resolve_first_bin "/usr/bin/php${v}" /usr/bin/php || true)"
                return 0
            fi
        done
    fi

    # 2. RHEL / Rocky / Alma / Fedora Remi SCL multi-version layout
    if [[ -d /etc/opt/remi ]]; then
        local pref_slug="php${preferred/./}"
        local slugs=()
        if [[ -d "/etc/opt/remi/${pref_slug}/php-fpm.d" ]]; then
            slugs+=("${pref_slug}")
        fi
        local s
        while IFS= read -r s; do
            [[ -n "${s}" && "${s}" != "${pref_slug}" ]] && slugs+=("${s}")
        done < <(find /etc/opt/remi -maxdepth 1 -mindepth 1 -type d -name 'php[0-9]*' -printf '%f\n' 2>/dev/null | sort -Vr)

        for s in "${slugs[@]}"; do
            if [[ "${s}" =~ ^php([0-9])([0-9]+)$ ]] && [[ -x "/opt/remi/${s}/root/usr/sbin/php-fpm" && -d "/etc/opt/remi/${s}/php-fpm.d" ]]; then
                PHP_VER="${BASH_REMATCH[1]}.${BASH_REMATCH[2]}"
                PHP_FPM_BIN="/opt/remi/${s}/root/usr/sbin/php-fpm"
                PHP_FPM_POOL_DIR="/etc/opt/remi/${s}/php-fpm.d"
                PHP_FPM_SERVICE="${s}-php-fpm"
                if [[ -d "/var/opt/remi/${s}/run/php-fpm" ]]; then
                    PHP_FPM_SOCKET_DIR="/var/opt/remi/${s}/run/php-fpm"
                else
                    PHP_FPM_SOCKET_DIR="/run/php-fpm"
                fi
                PHP_CLI_BIN="$(resolve_first_bin "/opt/remi/${s}/root/usr/bin/php" /usr/local/bin/php /usr/bin/php || true)"
                return 0
            fi
        done
    fi

    # 3. Single-version distro layout (RHEL/Fedora default, Arch Linux, openSUSE)
    local bin
    for bin in /usr/sbin/php-fpm /usr/bin/php-fpm; do
        if [[ -x "${bin}" ]]; then
            local ver_out
            ver_out="$("${bin}" -v 2>/dev/null | head -n 1 || true)"
            if [[ "${ver_out}" =~ PHP[[:space:]]+([0-9]+\.[0-9]+)\.[0-9]+ ]]; then
                PHP_VER="${BASH_REMATCH[1]}"
            else
                PHP_VER="${preferred}"
            fi
            PHP_FPM_BIN="${bin}"
            local pd
            for pd in /etc/php-fpm.d /etc/php/php-fpm.d /etc/php8/fpm/php-fpm.d /etc/php/fpm/pool.d; do
                if [[ -d "${pd}" ]]; then
                    PHP_FPM_POOL_DIR="${pd}"
                    break
                fi
            done
            PHP_FPM_POOL_DIR="${PHP_FPM_POOL_DIR:-/etc/php-fpm.d}"
            PHP_FPM_SERVICE="php-fpm"
            if [[ -d /run/php-fpm ]]; then
                PHP_FPM_SOCKET_DIR="/run/php-fpm"
            elif [[ -d /run/php ]]; then
                PHP_FPM_SOCKET_DIR="/run/php"
            else
                PHP_FPM_SOCKET_DIR="/run/php-fpm"
            fi
            PHP_CLI_BIN="$(resolve_first_bin /usr/local/bin/php /usr/bin/php || true)"
            return 0
        fi
    done

    echo "Error: Could not find any installed PHP-FPM runtime on this system." >&2
    return 1
}

read_env_value() {
    local file="$1"
    local key="$2"
    [[ -r "${file}" ]] || return 0
    local line val
    line="$(grep -E "^${key}=" "${file}" | head -n 1 || true)"
    [[ -n "${line}" ]] || return 0
    val="${line#*=}"
    val="${val%\"}"
    val="${val#\"}"
    val="${val%\'}"
    val="${val#\'}"
    printf '%s' "${val}"
}
