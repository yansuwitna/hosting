#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Run this script as root inside the Ubuntu 24.04 VPS/LXC." >&2
    exit 1
fi

if [[ ! -r /etc/os-release ]]; then
    echo "Cannot identify this operating system." >&2
    exit 1
fi

# shellcheck disable=SC1091
source /etc/os-release
if [[ ${ID:-} != ubuntu || ${VERSION_ID:-} != "24.04" ]]; then
    echo "This installer targets Ubuntu 24.04 LTS; detected ${PRETTY_NAME:-unknown}." >&2
    exit 1
fi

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
    ca-certificates \
    curl \
    gnupg \
    software-properties-common \
    xz-utils

# 1. Ondrej PHP PPA for multi-version PHP (8.1, 8.2, 8.3, 8.4)
add-apt-repository -y ppa:ondrej/php

# 2. NodeSource repository for default system Node.js (24 LTS)
install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor --yes -o /etc/apt/keyrings/nodesource.gpg
chmod 0644 /etc/apt/keyrings/nodesource.gpg

cat > /etc/apt/sources.list.d/nodesource.sources <<EOF
Types: deb
URIs: https://deb.nodesource.com/node_${NODE_DEFAULT_MAJOR}.x
Suites: nodistro
Components: main
Architectures: ${architecture}
Signed-By: /etc/apt/keyrings/nodesource.gpg
EOF

# 3. Cloudflare Tunnel repository
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
    -o /usr/share/keyrings/cloudflare-main.gpg
chmod 0644 /usr/share/keyrings/cloudflare-main.gpg
cat > /etc/apt/sources.list.d/cloudflared.list <<'EOF'
deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main
EOF

apt-get update

php_packages=()
for ver in ${PHP_VERSIONS}; do
    php_packages+=(
        "php${ver}-bcmath"
        "php${ver}-cli"
        "php${ver}-curl"
        "php${ver}-fpm"
        "php${ver}-gd"
        "php${ver}-intl"
        "php${ver}-mbstring"
        "php${ver}-mysql"
        "php${ver}-opcache"
        "php${ver}-sqlite3"
        "php${ver}-xml"
        "php${ver}-zip"
    )
done

apt-get install -y \
    acl \
    cloudflared \
    composer \
    cron \
    git \
    mariadb-client \
    mariadb-server \
    nginx \
    nodejs \
    openssh-client \
    rsync \
    "${php_packages[@]}"

# Pin default CLI php binary to PHP_DEFAULT_VERSION if installed
if [[ -x "/usr/bin/php${PHP_DEFAULT_VERSION}" ]]; then
    update-alternatives --set php "/usr/bin/php${PHP_DEFAULT_VERSION}" || true
fi

# 4. Install additional Node.js LTS binaries into /opt/node-<major> (verified via SHASUMS256)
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
    for ver in ${PHP_VERSIONS}; do
        fpm_services+=("php${ver}-fpm")
    done
    systemctl enable --now cron mariadb nginx "${fpm_services[@]}"
else
    echo "Packages installed; this container does not expose systemd, so services were not started."
fi

echo
echo "Installed PHP versions:"
for ver in ${PHP_VERSIONS}; do
    if [[ -x "/usr/bin/php${ver}" ]]; then
        "/usr/bin/php${ver}" --version | head -n 1
    fi
done
echo "Default CLI PHP: $(php --version | head -n 1)"
COMPOSER_ALLOW_SUPERUSER=1 composer --version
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
