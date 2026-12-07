#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Run this script as root inside a systemd-based Linux VPS/LXC." >&2
    exit 1
fi

if [[ ! -r /etc/os-release ]]; then
    echo "Cannot identify this operating system (/etc/os-release missing)." >&2
    exit 1
fi

# shellcheck disable=SC1091
source /etc/os-release
os_id="${ID:-}"
os_id_like="${ID_LIKE:-}"
os_version="${VERSION_ID:-}"
os_codename="${VERSION_CODENAME:-}"
ubuntu_codename="${UBUNTU_CODENAME:-}"
debian_codename="${DEBIAN_CODENAME:-}"

app_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

# Detect CPU architecture across all distros
raw_arch="$(uname -m)"
case "${raw_arch}" in
    x86_64|amd64)
        deb_arch="amd64"
        rpm_arch="x86_64"
        node_arch="x64"
        ;;
    aarch64|arm64)
        deb_arch="arm64"
        rpm_arch="aarch64"
        node_arch="arm64"
        ;;
    *)
        echo "Unsupported CPU architecture: ${raw_arch} (requires x86_64/amd64 or aarch64/arm64)." >&2
        exit 1
        ;;
esac

# Automatically classify distro family using ID, ID_LIKE, and available package manager
os_family=""
deb_subfamily=""
id_tokens=" ${os_id,,} ${os_id_like,,} "

if [[ "${os_id,,}" == "ubuntu" ]] || [[ "${id_tokens}" == *" ubuntu "* ]]; then
    os_family="debian"
    deb_subfamily="ubuntu"
elif [[ "${os_id,,}" == "debian" ]] || [[ "${id_tokens}" == *" debian "* ]] || [[ "${id_tokens}" == *" raspbian "* ]]; then
    os_family="debian"
    deb_subfamily="debian"
elif [[ "${id_tokens}" == *" fedora "* ]] || [[ "${id_tokens}" == *" rhel "* ]] || [[ "${id_tokens}" == *" centos "* ]] || [[ "${id_tokens}" == *" rocky "* ]] || [[ "${id_tokens}" == *" almalinux "* ]] || [[ "${id_tokens}" == *" ol "* ]] || [[ "${id_tokens}" == *" amzn "* ]]; then
    os_family="rhel"
elif [[ "${id_tokens}" == *" arch "* ]] || [[ "${id_tokens}" == *" manjaro "* ]] || [[ "${id_tokens}" == *" endeavouros "* ]] || [[ "${id_tokens}" == *" cachyos "* ]]; then
    os_family="arch"
elif [[ "${id_tokens}" == *" suse "* ]] || [[ "${id_tokens}" == *" opensuse"* ]] || [[ "${id_tokens}" == *" sles "* ]]; then
    os_family="suse"
elif command -v apt-get >/dev/null 2>&1; then
    os_family="debian"
    deb_subfamily="debian"
elif command -v dnf >/dev/null 2>&1 || command -v yum >/dev/null 2>&1; then
    os_family="rhel"
elif command -v pacman >/dev/null 2>&1; then
    os_family="arch"
elif command -v zypper >/dev/null 2>&1; then
    os_family="suse"
else
    echo "Unsupported Linux distribution: ${PRETTY_NAME:-unknown}." >&2
    echo "Supported families: Debian/Ubuntu (apt), RHEL/Rocky/Alma/Fedora (dnf/yum), Arch/Manjaro (pacman), openSUSE/SLES (zypper) with systemd." >&2
    exit 1
fi

echo "Detected OS: ${PRETTY_NAME:-${os_id} ${os_version}} | Family: ${os_family}${deb_subfamily:+ (${deb_subfamily})} | Arch: ${raw_arch}"

# Configurable multi-version defaults (override via env if needed)
PHP_VERSIONS="${PHP_VERSIONS:-8.1 8.2 8.3 8.4 8.5}"
PHP_DEFAULT_VERSION="${PHP_DEFAULT_VERSION:-8.3}"
NODE_DEFAULT_MAJOR="${NODE_DEFAULT_MAJOR:-24}"
NODE_EXTRA_MAJORS="${NODE_EXTRA_MAJORS:-20 22}"

installed_php_versions=()
php_fpm_services=()
cron_service="cron"

# Download an APT GPG key and dearmor it automatically if ASCII-armored
install_apt_key() {
    local url="$1"
    local dest="$2"
    local tmp_key
    tmp_key="$(mktemp)"
    trap 'rm -f "${tmp_key:-}"; trap - RETURN' RETURN
    curl -fsSL "${url}" -o "${tmp_key}"
    if grep -q "BEGIN PGP PUBLIC KEY BLOCK" "${tmp_key}" 2>/dev/null; then
        gpg --dearmor --yes -o "${dest}" "${tmp_key}"
    else
        install -m 0644 "${tmp_key}" "${dest}"
    fi
    chmod 0644 "${dest}"
}

# Install an official Node.js LTS binary into /opt/node-<major> (verified via SHASUMS256)
install_node_tarball() {
    local major="$1"
    local make_default="${2:-no}"
    local base_url="https://nodejs.org/dist/latest-v${major}.x"
    local shasums
    shasums="$(curl -fsSL "${base_url}/SHASUMS256.txt")"
    local line
    line="$(printf '%s\n' "${shasums}" | grep -E " node-v${major}\.[0-9]+\.[0-9]+-linux-${node_arch}\.tar\.xz$" | head -n 1)"
    if [[ -z "${line}" ]]; then
        echo "Could not find Node.js v${major} linux-${node_arch} release in SHASUMS256.txt" >&2
        return 1
    fi
    local expected_sha tarball
    expected_sha="$(awk '{print $1}' <<< "${line}")"
    tarball="$(awk '{print $2}' <<< "${line}")"

    local tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "${tmp_dir:-}"; trap - RETURN' RETURN
    curl -fsSL "${base_url}/${tarball}" -o "${tmp_dir}/${tarball}"
    printf '%s  %s\n' "${expected_sha}" "${tmp_dir}/${tarball}" | sha256sum -c -

    local target="/opt/node-${major}"
    rm -rf "${target}.new"
    mkdir -p "${target}.new"
    tar -xJf "${tmp_dir}/${tarball}" --strip-components=1 -C "${target}.new"
    rm -rf "${target}"
    mv "${target}.new" "${target}"
    chown -R root:root "${target}"
    chmod -R a+rX "${target}"

    if [[ "${make_default}" == "yes" ]]; then
        ln -sfn "${target}/bin/node" /usr/local/bin/node
        ln -sfn "${target}/bin/npm" /usr/local/bin/npm
        ln -sfn "${target}/bin/npx" /usr/local/bin/npx
        if [[ -x "${target}/bin/corepack" ]]; then
            ln -sfn "${target}/bin/corepack" /usr/local/bin/corepack
        fi
    fi
    echo "Installed Node.js ${major}: $("${target}/bin/node" -v)"
}

# Install official Composer 2 into /usr/local/bin/composer (verified via SHA-384)
install_composer() {
    local php_bin="$1"
    local expected_sig actual_sig tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "${tmp_dir:-}"; trap - RETURN' RETURN
    expected_sig="$(curl -fsSL https://composer.github.io/installer.sig)"
    curl -fsSL https://getcomposer.org/installer -o "${tmp_dir}/composer-setup.php"
    actual_sig="$("${php_bin}" -r "echo hash_file('sha384', '${tmp_dir}/composer-setup.php');")"
    if [[ "${expected_sig}" != "${actual_sig}" ]]; then
        echo "Error: Composer installer SHA-384 checksum mismatch." >&2
        return 1
    fi
    "${php_bin}" "${tmp_dir}/composer-setup.php" --2 --install-dir=/usr/local/bin --filename=composer --quiet
    chmod 0755 /usr/local/bin/composer
}

# Ensure /etc/nginx/conf.d/*.conf is included inside http {} in nginx.conf
ensure_nginx_confd_include() {
    mkdir -p /etc/nginx/conf.d
    local nginx_conf="/etc/nginx/nginx.conf"
    if [[ -f "${nginx_conf}" ]] && ! grep -Eq 'include\s+(/etc/nginx/)?conf\.d/\*\.conf;' "${nginx_conf}"; then
        python3 - "${nginx_conf}" <<'PY'
import pathlib, re, sys
path = pathlib.Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
updated, count = re.subn(r"(http\s*\{)", r"\1\n    include /etc/nginx/conf.d/*.conf;", text, count=1)
if count:
    path.write_text(updated, encoding="utf-8")
PY
    fi
}

# ==============================================================================
# 1. Debian / Ubuntu family (apt-get)
# ==============================================================================
install_debian_family() {
    cron_service="cron"
    if [[ "${os_id,,}" == "ubuntu" ]] && [[ -n "${os_version}" ]]; then
        if ! dpkg --compare-versions "${os_version}" ge "20.04"; then
            echo "Unsupported Ubuntu version: ${PRETTY_NAME:-unknown} (requires Ubuntu 20.04 or newer)." >&2
            exit 1
        fi
    elif [[ "${os_id,,}" == "debian" ]] && [[ -n "${os_version}" ]]; then
        if ! dpkg --compare-versions "${os_version}" ge "11"; then
            echo "Unsupported Debian version: ${PRETTY_NAME:-unknown} (requires Debian 11 or newer)." >&2
            exit 1
        fi
    fi

    export DEBIAN_FRONTEND=noninteractive

    # Remove any malformed NodeSource repo file (e.g. node_.x from an earlier failed run) before apt-get update
    for repo_file in /etc/apt/sources.list.d/nodesource.list /etc/apt/sources.list.d/nodesource.sources; do
        if [[ -f "${repo_file}" ]] && grep -q 'deb\.nodesource\.com/node_\.x' "${repo_file}" 2>/dev/null; then
            echo "Removing malformed NodeSource repo file: ${repo_file}"
            rm -f "${repo_file}"
        fi
    done

    apt-get update
    apt-get install -y --no-install-recommends \
        apt-transport-https \
        ca-certificates \
        curl \
        gnupg \
        lsb-release \
        xz-utils

    local effective_codename=""
    if [[ "${deb_subfamily}" == "ubuntu" ]]; then
        effective_codename="${ubuntu_codename:-${os_codename:-$(lsb_release -sc 2>/dev/null || true)}}"
    else
        effective_codename="${debian_codename:-${os_codename:-$(lsb_release -sc 2>/dev/null || true)}}"
    fi

    install -d -m 0755 /etc/apt/keyrings

    # Multi-version PHP repository
    if [[ "${deb_subfamily}" == "ubuntu" ]]; then
        if [[ "${os_id,,}" == "ubuntu" ]] && apt-cache show software-properties-common >/dev/null 2>&1; then
            apt-get install -y --no-install-recommends software-properties-common
            add-apt-repository -y ppa:ondrej/php
        else
            # Ubuntu derivative (e.g. Linux Mint, Pop!_OS): add Ondrej PPA directly with UBUNTU_CODENAME
            if [[ -z "${effective_codename}" ]]; then
                echo "Cannot determine Ubuntu base codename for Ondrej PHP PPA." >&2
                exit 1
            fi
            install_apt_key "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x4F4EA0AAE5267A6C" /etc/apt/keyrings/ondrej-php.gpg
            cat > /etc/apt/sources.list.d/ondrej-php.sources <<EOF
Types: deb
URIs: https://ppa.launchpadcontent.net/ondrej/php/ubuntu
Suites: ${effective_codename}
Components: main
Architectures: ${deb_arch}
Signed-By: /etc/apt/keyrings/ondrej-php.gpg
EOF
        fi
    else
        if [[ -z "${effective_codename}" ]]; then
            echo "Cannot determine Debian release codename for packages.sury.org." >&2
            exit 1
        fi
        install_apt_key "https://packages.sury.org/php/apt.gpg" /etc/apt/keyrings/sury-php.gpg
        rm -f /etc/apt/sources.list.d/php.list /etc/apt/sources.list.d/sury-php.list
        cat > /etc/apt/sources.list.d/sury-php.sources <<EOF
Types: deb
URIs: https://packages.sury.org/php/
Suites: ${effective_codename}
Components: main
Architectures: ${deb_arch}
Signed-By: /etc/apt/keyrings/sury-php.gpg
EOF
    fi

    # NodeSource repository for default system Node.js
    install_apt_key "https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key" /etc/apt/keyrings/nodesource.gpg
    rm -f /etc/apt/sources.list.d/nodesource.list
    cat > /etc/apt/sources.list.d/nodesource.sources <<EOF
Types: deb
URIs: https://deb.nodesource.com/node_${NODE_DEFAULT_MAJOR}.x
Suites: nodistro
Components: main
Architectures: ${deb_arch}
Signed-By: /etc/apt/keyrings/nodesource.gpg
EOF

    # Cloudflare Tunnel repository
    install -d -m 0755 /usr/share/keyrings
    install_apt_key "https://pkg.cloudflare.com/cloudflare-main.gpg" /usr/share/keyrings/cloudflare-main.gpg
    cat > /etc/apt/sources.list.d/cloudflared.list <<'EOF'
deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main
EOF

    apt-get update

    local php_packages=()
    for ver in ${PHP_VERSIONS}; do
        if ! apt-cache show "php${ver}-fpm" >/dev/null 2>&1; then
            echo "Warning: php${ver}-fpm is not available in APT repositories for ${PRETTY_NAME:-${os_id}}; skipping PHP ${ver}." >&2
            continue
        fi
        installed_php_versions+=("${ver}")
        php_fpm_services+=("php${ver}-fpm")
        php_packages+=(
            "php${ver}-bcmath"
            "php${ver}-cli"
            "php${ver}-curl"
            "php${ver}-fpm"
            "php${ver}-gd"
            "php${ver}-intl"
            "php${ver}-mbstring"
            "php${ver}-mysql"
            "php${ver}-sqlite3"
            "php${ver}-xml"
            "php${ver}-zip"
        )
        if apt-cache show "php${ver}-opcache" >/dev/null 2>&1; then
            php_packages+=("php${ver}-opcache")
        fi
    done

    if [[ ${#installed_php_versions[@]} -eq 0 ]]; then
        echo "Warning: None of the requested PHP versions (${PHP_VERSIONS}) were found; auto-detecting available php*-fpm packages..." >&2
        local detected_ver
        while IFS= read -r detected_ver; do
            [[ -z "${detected_ver}" ]] && continue
            installed_php_versions+=("${detected_ver}")
            php_fpm_services+=("php${detected_ver}-fpm")
            php_packages+=(
                "php${detected_ver}-bcmath"
                "php${detected_ver}-cli"
                "php${detected_ver}-curl"
                "php${detected_ver}-fpm"
                "php${detected_ver}-gd"
                "php${detected_ver}-intl"
                "php${detected_ver}-mbstring"
                "php${detected_ver}-mysql"
                "php${detected_ver}-sqlite3"
                "php${detected_ver}-xml"
                "php${detected_ver}-zip"
            )
            if apt-cache show "php${detected_ver}-opcache" >/dev/null 2>&1; then
                php_packages+=("php${detected_ver}-opcache")
            fi
        done < <(apt-cache pkgnames 2>/dev/null | grep -Eo '^php[0-9]+\.[0-9]+-fpm$' | sed -E 's/^php([0-9]+\.[0-9]+)-fpm$/\1/' | sort -Vu)
    fi

    if [[ ${#installed_php_versions[@]} -eq 0 ]]; then
        echo "Error: None of the requested PHP versions (${PHP_VERSIONS}) are available for ${PRETTY_NAME:-${os_id}}." >&2
        exit 1
    fi

    apt-get install -y \
        acl \
        cloudflared \
        cron \
        git \
        mariadb-client \
        mariadb-server \
        nginx \
        nodejs \
        openssh-client \
        python3 \
        rsync \
        sudo \
        "${php_packages[@]}"

    # Pin default CLI php binary
    if [[ -x "/usr/bin/php${PHP_DEFAULT_VERSION}" ]]; then
        update-alternatives --set php "/usr/bin/php${PHP_DEFAULT_VERSION}" || true
    else
        local fallback_php
        fallback_php="$(printf '%s\n' "${installed_php_versions[@]}" | sort -V | tail -n 1)"
        if [[ -n "${fallback_php}" && -x "/usr/bin/php${fallback_php}" ]]; then
            echo "Warning: PHP ${PHP_DEFAULT_VERSION} was not installed; pinning default CLI PHP to ${fallback_php}." >&2
            update-alternatives --set php "/usr/bin/php${fallback_php}" || true
        fi
    fi

    install_composer "/usr/bin/php"

    for major in ${NODE_EXTRA_MAJORS}; do
        if [[ "${major}" == "${NODE_DEFAULT_MAJOR}" ]]; then
            continue
        fi
        install_node_tarball "${major}" "no"
    done
}

# ==============================================================================
# 2. RHEL / Rocky / AlmaLinux / CentOS Stream / Oracle / Fedora family (dnf/yum)
# ==============================================================================
install_rhel_family() {
    cron_service="crond"
    local pkg_mgr="dnf"
    if ! command -v dnf >/dev/null 2>&1; then
        pkg_mgr="yum"
    fi

    local major_ver="${os_version%%.*}"
    local is_fedora="no"
    if [[ "${os_id,,}" == "fedora" ]]; then
        is_fedora="yes"
    fi

    "${pkg_mgr}" install -y \
        acl \
        ca-certificates \
        cronie \
        curl \
        git \
        mariadb \
        mariadb-server \
        nginx \
        openssh-clients \
        python3 \
        rsync \
        sudo \
        tar \
        xz

    # Configure Remi repository for multi-version PHP SCL (php81, php82, php83, php84)
    local remi_enabled="no"
    if [[ "${is_fedora}" == "yes" ]]; then
        if "${pkg_mgr}" install -y "https://rpms.remirepo.net/fedora/remi-release-${major_ver}.rpm" 2>/dev/null; then
            remi_enabled="yes"
        fi
    elif [[ "${major_ver}" =~ ^[0-9]+$ ]] && (( major_ver >= 8 )); then
        "${pkg_mgr}" install -y epel-release || true
        if "${pkg_mgr}" install -y "https://rpms.remirepo.net/enterprise/remi-release-${major_ver}.rpm" 2>/dev/null; then
            remi_enabled="yes"
        fi
    fi

    if [[ "${remi_enabled}" == "yes" ]]; then
        for ver in ${PHP_VERSIONS}; do
            local slug="php${ver/./}"
            if ! "${pkg_mgr}" info "${slug}-php-fpm" >/dev/null 2>&1; then
                echo "Warning: ${slug}-php-fpm not available in Remi repo; skipping PHP ${ver}." >&2
                continue
            fi
            local pkgs=(
                "${slug}-php-bcmath"
                "${slug}-php-cli"
                "${slug}-php-fpm"
                "${slug}-php-gd"
                "${slug}-php-intl"
                "${slug}-php-mbstring"
                "${slug}-php-mysqlnd"
                "${slug}-php-pdo"
                "${slug}-php-xml"
                "${slug}-php-zip"
            )
            if "${pkg_mgr}" info "${slug}-php-opcache" >/dev/null 2>&1; then
                pkgs+=("${slug}-php-opcache")
            fi
            "${pkg_mgr}" install -y "${pkgs[@]}"
            installed_php_versions+=("${ver}")
            php_fpm_services+=("${slug}-php-fpm")
        done
    fi

    # Fallback to distro default php-fpm if Remi was unavailable
    if [[ ${#installed_php_versions[@]} -eq 0 ]]; then
        echo "Falling back to distribution default PHP-FPM packages." >&2
        "${pkg_mgr}" install -y \
            php \
            php-bcmath \
            php-cli \
            php-fpm \
            php-gd \
            php-intl \
            php-mbstring \
            php-mysqlnd \
            php-opcache \
            php-pdo \
            php-xml \
            php-zip || "${pkg_mgr}" install -y php php-cli php-fpm php-mbstring php-mysqlnd php-pdo php-xml
        local detected_ver
        detected_ver="$(php -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;' 2>/dev/null || echo '8.3')"
        installed_php_versions+=("${detected_ver}")
        php_fpm_services+=("php-fpm")
    else
        # Expose default PHP CLI as /usr/local/bin/php so Composer & Artisan use PHP_DEFAULT_VERSION
        local default_slug="php${PHP_DEFAULT_VERSION/./}"
        if [[ -x "/opt/remi/${default_slug}/root/usr/bin/php" ]]; then
            ln -sfn "/opt/remi/${default_slug}/root/usr/bin/php" /usr/local/bin/php
        else
            local fallback_ver
            fallback_ver="$(printf '%s\n' "${installed_php_versions[@]}" | sort -V | tail -n 1)"
            local fb_slug="php${fallback_ver/./}"
            if [[ -x "/opt/remi/${fb_slug}/root/usr/bin/php" ]]; then
                ln -sfn "/opt/remi/${fb_slug}/root/usr/bin/php" /usr/local/bin/php
            fi
        fi
    fi

    # Install Cloudflare Tunnel via official Cloudflare RPM repo
    curl -fsSL https://pkg.cloudflare.com/cloudflared-ascii.repo -o /etc/yum.repos.d/cloudflared.repo
    "${pkg_mgr}" install -y cloudflared

    # Install default and extra Node.js LTS binaries (verified via SHASUMS256)
    install_node_tarball "${NODE_DEFAULT_MAJOR}" "yes"
    for major in ${NODE_EXTRA_MAJORS}; do
        if [[ "${major}" == "${NODE_DEFAULT_MAJOR}" ]]; then
            continue
        fi
        install_node_tarball "${major}" "no"
    done

    local cli_php="/usr/local/bin/php"
    if [[ ! -x "${cli_php}" ]]; then
        cli_php="$(command -v php)"
    fi
    install_composer "${cli_php}"
    ensure_nginx_confd_include

    # Configure SELinux booleans if SELinux is active so Nginx can proxy Node.js & read tenant homes
    if command -v getenforce >/dev/null 2>&1 && [[ "$(getenforce 2>/dev/null || true)" != "Disabled" ]]; then
        if command -v setsebool >/dev/null 2>&1; then
            setsebool -P httpd_can_network_connect 1 || true
            setsebool -P httpd_read_user_content 1 || true
            setsebool -P httpd_enable_homedirs 1 || true
            echo "Applied SELinux booleans for Nginx reverse proxy and user home directories."
        fi
    fi
}

# ==============================================================================
# 3. Arch Linux / Manjaro / EndeavourOS family (pacman)
# ==============================================================================
install_arch_family() {
    cron_service="cronie"
    pacman -Syu --noconfirm --needed \
        acl \
        cloudflared \
        cronie \
        curl \
        git \
        mariadb \
        nginx \
        nodejs \
        npm \
        openssh \
        php \
        php-fpm \
        php-gd \
        php-intl \
        php-sqlite \
        python \
        rsync \
        sudo \
        tar \
        xz

    # Enable required PHP extensions in /etc/php/php.ini (commented out by default on Arch)
    if [[ -f /etc/php/php.ini ]]; then
        for ext in bcmath gd iconv intl mysqli pdo_mysql pdo_sqlite sqlite3 zip; do
            sed -i -E "s|^;extension=${ext}\b|extension=${ext}|" /etc/php/php.ini
        done
    fi

    # Initialize MariaDB system database if fresh Arch installation
    if [[ ! -d /var/lib/mysql/mysql ]] && command -v mariadb-install-db >/dev/null 2>&1; then
        mariadb-install-db --user=mysql --basedir=/usr --datadir=/var/lib/mysql
    fi

    local detected_ver
    detected_ver="$(php -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;' 2>/dev/null || echo '8.3')"
    installed_php_versions+=("${detected_ver}")
    php_fpm_services+=("php-fpm")

    install_composer "/usr/bin/php"

    # Install requested LTS Node.js versions into /opt/node-<major>
    local system_node_major
    system_node_major="$(node -v | sed -E 's/^v([0-9]+).*/\1/' || true)"
    for major in ${NODE_DEFAULT_MAJOR} ${NODE_EXTRA_MAJORS}; do
        if [[ "${major}" == "${system_node_major}" ]]; then
            continue
        fi
        install_node_tarball "${major}" "no"
    done

    ensure_nginx_confd_include
}

# ==============================================================================
# 4. openSUSE Leap / Tumbleweed / SLES family (zypper)
# ==============================================================================
install_suse_family() {
    cron_service="cron"
    zypper --non-interactive refresh
    zypper --non-interactive install --no-recommends \
        acl \
        ca-certificates \
        cron \
        curl \
        git \
        mariadb \
        mariadb-client \
        nginx \
        openssh \
        php8 \
        php8-bcmath \
        php8-cli \
        php8-curl \
        php8-fpm \
        php8-gd \
        php8-intl \
        php8-mbstring \
        php8-mysql \
        php8-opcache \
        php8-pdo \
        php8-sqlite \
        php8-xmlreader \
        php8-xmlwriter \
        php8-zip \
        php8-zlib \
        python3 \
        rsync \
        sudo \
        tar \
        xz

    # openSUSE ships php-fpm.conf.default instead of php-fpm.conf
    if [[ ! -f /etc/php8/fpm/php-fpm.conf && -f /etc/php8/fpm/php-fpm.conf.default ]]; then
        cp /etc/php8/fpm/php-fpm.conf.default /etc/php8/fpm/php-fpm.conf
    fi
    if [[ ! -f /etc/php8/fpm/php-fpm.d/www.conf && -f /etc/php8/fpm/php-fpm.d/www.conf.default ]]; then
        cp /etc/php8/fpm/php-fpm.d/www.conf.default /etc/php8/fpm/php-fpm.d/www.conf
    fi

    # Install Cloudflare Tunnel via official Cloudflare RPM repo
    rpm --import https://pkg.cloudflare.com/cloudflare-main.gpg || true
    zypper --non-interactive addrepo -f https://pkg.cloudflare.com/cloudflared-rpm/ cloudflared 2>/dev/null || true
    zypper --non-interactive --gpg-auto-import-keys refresh cloudflared || true
    zypper --non-interactive install cloudflared || {
        echo "Warning: cloudflared repo install failed; installing binary directly from Cloudflare GitHub release." >&2
        local cf_bin="cloudflared-linux-${deb_arch}"
        curl -fsSL "https://github.com/cloudflare/cloudflared/releases/latest/download/${cf_bin}" -o /usr/local/bin/cloudflared
        chmod 0755 /usr/local/bin/cloudflared
    }

    local detected_ver
    detected_ver="$(php -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;' 2>/dev/null || echo '8.3')"
    installed_php_versions+=("${detected_ver}")
    php_fpm_services+=("php-fpm")

    install_node_tarball "${NODE_DEFAULT_MAJOR}" "yes"
    for major in ${NODE_EXTRA_MAJORS}; do
        if [[ "${major}" == "${NODE_DEFAULT_MAJOR}" ]]; then
            continue
        fi
        install_node_tarball "${major}" "no"
    done

    install_composer "$(command -v php)"
    ensure_nginx_confd_include
}

case "${os_family}" in
    debian) install_debian_family ;;
    rhel)   install_rhel_family ;;
    arch)   install_arch_family ;;
    suse)   install_suse_family ;;
esac

install -o root -g root -m 0644 "${app_root}/provisioner/hosting-default.conf" /etc/nginx/conf.d/hosting-default.conf

if command -v systemctl >/dev/null && [[ $(ps -p 1 -o comm= 2>/dev/null || true) == systemd ]]; then
    systemctl enable --now "${cron_service}" mariadb nginx "${php_fpm_services[@]}"
else
    echo "Packages installed; this container does not expose systemd, so services were not started."
fi

echo
echo "=== Installation Summary (${PRETTY_NAME:-${os_id}}) ==="
echo "Distro family: ${os_family}${deb_subfamily:+ (${deb_subfamily})}"
echo "Installed PHP versions: ${installed_php_versions[*]}"
echo "PHP-FPM services: ${php_fpm_services[*]}"
echo "Default CLI PHP: $(php --version | head -n 1)"
COMPOSER_ALLOW_SUPERUSER=1 /usr/local/bin/composer --version
echo "Default Node.js: $(node --version) (npm $(npm --version))"
for dir in /opt/node-*; do
    if [[ -x "${dir}/bin/node" ]]; then
        echo "  ${dir}/bin/node: $("${dir}/bin/node" --version)"
    fi
done
echo
echo "Base packages and multi-version runtimes are installed. Continue with panduan-instalasi.md."
