#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Run this script as root inside a Debian (11+) or Ubuntu (20.04+) VPS/LXC." >&2
    exit 1
fi

if [[ ! -r /etc/os-release ]]; then
    echo "Cannot identify this operating system (/etc/os-release missing)." >&2
    exit 1
fi

# shellcheck disable=SC1091
source /etc/os-release
os_id="${ID:-}"
os_version="${VERSION_ID:-}"
os_codename="${VERSION_CODENAME:-}"

case "${os_id}" in
    ubuntu)
        if [[ -z "${os_version}" ]] || ! dpkg --compare-versions "${os_version}" ge "20.04"; then
            echo "Unsupported Ubuntu version: ${PRETTY_NAME:-unknown} (requires Ubuntu 20.04 LTS or newer)." >&2
            exit 1
        fi
        ;;
    debian)
        if [[ -n "${os_version}" ]] && ! dpkg --compare-versions "${os_version}" ge "11"; then
            echo "Unsupported Debian version: ${PRETTY_NAME:-unknown} (requires Debian 11 Bullseye or newer)." >&2
            exit 1
        fi
        ;;
    *)
        echo "This installer supports Debian (11+) and Ubuntu (20.04+); detected ${PRETTY_NAME:-unknown}." >&2
        exit 1
        ;;
esac

echo "Detected OS: ${PRETTY_NAME:-${os_id} ${os_version}} (codename: ${os_codename:-unknown})"

architecture="$(dpkg --print-architecture)"
app_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ${architecture} == amd64 ]]; then
    node_arch="x64"
elif [[ ${architecture} == arm64 ]]; then
    node_arch="arm64"
else
    echo "Unsupported architecture for Node.js: ${architecture}." >&2
    exit 1
fi

# Configurable multi-version defaults (override via env if needed)
PHP_VERSIONS="${PHP_VERSIONS:-8.1 8.2 8.3 8.4}"
PHP_DEFAULT_VERSION="${PHP_DEFAULT_VERSION:-8.3}"
NODE_DEFAULT_MAJOR="${NODE_DEFAULT_MAJOR:-24}"
NODE_EXTRA_MAJORS="${NODE_EXTRA_MAJORS:-20 22}"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    apt-transport-https \
    ca-certificates \
    curl \
    gnupg \
    lsb-release \
    xz-utils

if [[ -z "${os_codename}" ]]; then
    os_codename="$(lsb_release -sc 2>/dev/null || true)"
fi

install -d -m 0755 /etc/apt/keyrings

# Download an APT GPG key and dearmor it automatically if ASCII-armored
install_apt_key() {
    local url="$1"
    local dest="$2"
    local tmp_key
    tmp_key="$(mktemp)"
    trap 'rm -f "${tmp_key}"' RETURN
    curl -fsSL "${url}" -o "${tmp_key}"
    if grep -q "BEGIN PGP PUBLIC KEY BLOCK" "${tmp_key}" 2>/dev/null; then
        gpg --dearmor --yes -o "${dest}" "${tmp_key}"
    else
        install -m 0644 "${tmp_key}" "${dest}"
    fi
    chmod 0644 "${dest}"
}

# 1. Multi-version PHP repository (Ondrej PPA on Ubuntu, Sury APT repo on Debian)
if [[ "${os_id}" == "ubuntu" ]]; then
    apt-get install -y --no-install-recommends software-properties-common
    add-apt-repository -y ppa:ondrej/php
else
    if [[ -z "${os_codename}" ]]; then
        echo "Cannot determine Debian release codename for packages.sury.org." >&2
        exit 1
    fi
    install_apt_key "https://packages.sury.org/php/apt.gpg" /etc/apt/keyrings/sury-php.gpg
    rm -f /etc/apt/sources.list.d/php.list /etc/apt/sources.list.d/sury-php.list
    cat > /etc/apt/sources.list.d/sury-php.sources <<EOF
Types: deb
URIs: https://packages.sury.org/php/
Suites: ${os_codename}
Components: main
Architectures: ${architecture}
Signed-By: /etc/apt/keyrings/sury-php.gpg
EOF
fi

# 2. NodeSource repository for default system Node.js (24 LTS)
install_apt_key "https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key" /etc/apt/keyrings/nodesource.gpg
rm -f /etc/apt/sources.list.d/nodesource.list
cat > /etc/apt/sources.list.d/nodesource.sources <<EOF
Types: deb
URIs: https://deb.nodesource.com/node_${NODE_DEFAULT_MAJOR}.x
Suites: nodistro
Components: main
Architectures: ${architecture}
Signed-By: /etc/apt/keyrings/nodesource.gpg
EOF

# 3. Cloudflare Tunnel repository
install -d -m 0755 /usr/share/keyrings
install_apt_key "https://pkg.cloudflare.com/cloudflare-main.gpg" /usr/share/keyrings/cloudflare-main.gpg
cat > /etc/apt/sources.list.d/cloudflared.list <<'EOF'
deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main
EOF

apt-get update

# Build PHP package list dynamically based on versions available for this distro
php_packages=()
installed_php_versions=()
for ver in ${PHP_VERSIONS}; do
    if ! apt-cache show "php${ver}-fpm" >/dev/null 2>&1; then
        echo "Warning: php${ver}-fpm is not available in APT repositories for ${PRETTY_NAME:-${os_id}}; skipping PHP ${ver}." >&2
        continue
    fi
    installed_php_versions+=("${ver}")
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

# Pin default CLI php binary to PHP_DEFAULT_VERSION (or highest installed fallback)
if [[ -x "/usr/bin/php${PHP_DEFAULT_VERSION}" ]]; then
    update-alternatives --set php "/usr/bin/php${PHP_DEFAULT_VERSION}" || true
else
    fallback_php="$(printf '%s\n' "${installed_php_versions[@]}" | sort -V | tail -n 1)"
    if [[ -n "${fallback_php}" && -x "/usr/bin/php${fallback_php}" ]]; then
        echo "Warning: PHP ${PHP_DEFAULT_VERSION} was not installed; pinning default CLI PHP to ${fallback_php}." >&2
        update-alternatives --set php "/usr/bin/php${fallback_php}" || true
    fi
fi

# 4. Install official Composer 2 into /usr/local/bin/composer (avoids old distro Composer & extra PHP deps)
install_composer() {
    local expected_sig actual_sig tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "${tmp_dir}"' RETURN
    expected_sig="$(curl -fsSL https://composer.github.io/installer.sig)"
    curl -fsSL https://getcomposer.org/installer -o "${tmp_dir}/composer-setup.php"
    actual_sig="$(php -r "echo hash_file('sha384', '${tmp_dir}/composer-setup.php');")"
    if [[ "${expected_sig}" != "${actual_sig}" ]]; then
        echo "Error: Composer installer SHA-384 checksum mismatch." >&2
        return 1
    fi
    php "${tmp_dir}/composer-setup.php" --2 --install-dir=/usr/local/bin --filename=composer --quiet
    chmod 0755 /usr/local/bin/composer
}
install_composer

# 5. Install additional Node.js LTS binaries into /opt/node-<major> (verified via SHASUMS256)
install_extra_node() {
    local major="$1"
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
    trap 'rm -rf "${tmp_dir}"' RETURN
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
    echo "Installed Node.js ${major}: $("${target}/bin/node" -v)"
}

for major in ${NODE_EXTRA_MAJORS}; do
    if [[ "${major}" == "${NODE_DEFAULT_MAJOR}" ]]; then
        continue
    fi
    install_extra_node "${major}"
done

install -o root -g root -m 0644 "${app_root}/provisioner/hosting-default.conf" /etc/nginx/conf.d/hosting-default.conf

if command -v systemctl >/dev/null && [[ $(ps -p 1 -o comm= 2>/dev/null || true) == systemd ]]; then
    fpm_services=()
    for ver in "${installed_php_versions[@]}"; do
        fpm_services+=("php${ver}-fpm")
    done
    systemctl enable --now cron mariadb nginx "${fpm_services[@]}"
else
    echo "Packages installed; this container does not expose systemd, so services were not started."
fi

echo
echo "Installed PHP versions:"
for ver in "${installed_php_versions[@]}"; do
    if [[ -x "/usr/bin/php${ver}" ]]; then
        "/usr/bin/php${ver}" --version | head -n 1
    fi
done
echo "Default CLI PHP: $(php --version | head -n 1)"
COMPOSER_ALLOW_SUPERUSER=1 /usr/local/bin/composer --version
echo
echo "Installed Node.js versions:"
echo "  default (/usr/bin/node): $(node --version) (npm $(npm --version))"
for major in ${NODE_EXTRA_MAJORS}; do
    if [[ -x "/opt/node-${major}/bin/node" ]]; then
        echo "  /opt/node-${major}/bin/node: $("/opt/node-${major}/bin/node" --version)"
    fi
done
echo
echo "Base packages and multi-version runtimes are installed. Continue with panduan-instalasi.md."
