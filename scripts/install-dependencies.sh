#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Run this script as root inside the Ubuntu LXC." >&2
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
if [[ ${architecture} != amd64 && ${architecture} != arm64 ]]; then
    echo "Unsupported architecture for the configured Node.js repository: ${architecture}." >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg

install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor --yes -o /etc/apt/keyrings/nodesource.gpg
chmod 0644 /etc/apt/keyrings/nodesource.gpg

cat > /etc/apt/sources.list.d/nodesource.sources <<EOF
Types: deb
URIs: https://deb.nodesource.com/node_24.x
Suites: nodistro
Components: main
Architectures: ${architecture}
Signed-By: /etc/apt/keyrings/nodesource.gpg
EOF

curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
    -o /usr/share/keyrings/cloudflare-main.gpg
chmod 0644 /usr/share/keyrings/cloudflare-main.gpg
cat > /etc/apt/sources.list.d/cloudflared.list <<'EOF'
deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main
EOF

apt-get update
apt-get install -y \
    acl \
    cloudflared \
    composer \
    git \
    mariadb-client \
    mariadb-server \
    nginx \
    nodejs \
    php8.3-bcmath \
    php8.3-cli \
    php8.3-curl \
    php8.3-fpm \
    php8.3-gd \
    php8.3-intl \
    php8.3-mbstring \
    php8.3-mysql \
    php8.3-opcache \
    php8.3-sqlite3 \
    php8.3-xml \
    php8.3-zip \
    rsync

install -o root -g root -m 0644 "${app_root}/provisioner/hosting-default.conf" /etc/nginx/conf.d/hosting-default.conf

if command -v systemctl >/dev/null && [[ $(ps -p 1 -o comm= 2>/dev/null || true) == systemd ]]; then
    systemctl enable --now mariadb nginx php8.3-fpm
else
    echo "Packages installed; this container does not expose systemd, so services were not started."
fi

echo
echo "Installed versions:"
php --version | head -n 1
composer --version
node --version
npm --version
echo
echo "Base packages are installed. Continue with README.md to configure the app and provisioner."
