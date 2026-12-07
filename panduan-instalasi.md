# Panduan Instalasi Manual Hosting Panel

> **Ingin instalasi cepat & otomatis?** Gunakan [panduan-instalasi-otomatis.md](panduan-instalasi-otomatis.md) (`setup-server.sh` + `setup-cloudflared.sh`). Dokumen ini adalah panduan **manual langkah demi langkah**.

Panduan ini memasang fondasi panel pada **VPS/LXC Linux berbasis `systemd`** (Debian/Ubuntu & turunannya, RHEL/Rocky/Alma/CentOS/Oracle/Fedora, Arch/Manjaro, serta openSUSE/SLES). Satu LXC memiliki batas total CPU, RAM, dan disk; semua akun hosting berbagi batas tersebut. Contoh 4 CPU dan RAM 5 GB berarti gabungan 20 akun tidak dapat memakai lebih dari batas LXC itu.

> Panel dan worker provisioning sudah mendukung pembuatan user Linux, direktori akun, manajemen domain/subdomain (**PHP multi-versi**, **Node.js terisolasi**, dan **Statis**), manajemen database MariaDB, **File Explorer** (terbuka di tab baru, upload hingga 20 MB, ZIP/Extract, preview gambar, editor kode), **Deploy GitHub**, **Cron Job**, **Web Terminal terisolasi** (`composer`, `npm`, `php artisan`), dan **phpMyAdmin Dual-Login (Login Manual + Panel SSO)**. LXC berbagi kernel host Proxmox; batasi akses pengguna dan jangan berikan akses Proxmox atau sudo kepada akun hosting.

## 1. Prasyarat

- **Server/VPS/LXC Linux berbasis `systemd`** (`x86_64`/`amd64` atau `aarch64`/`arm64`):
  - **Debian / Ubuntu family**: Debian 11/12/13+, Ubuntu 20.04/22.04/24.04/26.04+, serta turunan seperti Armbian, Raspberry Pi OS, Linux Mint, Pop!_OS.
  - **RHEL / Fedora family**: RHEL 8/9/10, Rocky Linux, AlmaLinux, CentOS Stream, Oracle Linux, Fedora.
  - **Arch family**: Arch Linux, Manjaro, EndeavourOS, CachyOS.
  - **SUSE family**: openSUSE Leap, Tumbleweed, SLES.
  - *(Distro non-systemd seperti Alpine/OpenRC tidak didukung karena worker memerlukan `systemd-run`, `systemctl`, dan `journalctl`.)*
- Domain yang dikelola Cloudflare, tunnel yang sudah dibuat, dan akses administrator ke konfigurasi tunnel/DNS.
- Resource LXC ditetapkan di Proxmox. Batas CPU/RAM ini berlaku untuk seluruh LXC, bukan per akun.
- Akses root pada LXC untuk memasang paket dan membuat service worker.
- Snapshot/backup LXC sebelum instalasi.

Laravel 13 memerlukan PHP 8.3 atau lebih baru. [Persyaratan resmi Laravel](https://laravel.com/framework/docs/13.x/deployment)

## 1.5 Instalasi Cepat 1 Perintah (Direkomendasikan — Semua Distro Linux)

Jika ingin melewati langkah manual bagian 2–11 (berlaku untuk Debian/Ubuntu, RHEL/Rocky/Alma/CentOS/Oracle/Fedora, Arch/Manjaro, maupun openSUSE/SLES), salin proyek ini ke `/var/www/html` lalu jalankan satu perintah sebagai `root`:

```sh
cd /var/www/html
./scripts/setup-server.sh --domain DOMAIN_ANDA
```

Skrip `setup-server.sh` otomatis menjalankan:
1. `install-dependencies.sh` (deteksi distro, PHP-FPM, Node.js multi-versi, Composer 2, MariaDB, Nginx, `cloudflared`, SELinux boolean).
2. Pembuatan user `hosting-panel`, database MariaDB + password acak kuat, `.env` produksi, build Laravel + Vite, migrasi, dan ACL sesuai user web distro (`www-data`/`nginx`/`http`/`wwwrun`).
3. Instalasi **phpMyAdmin 5.2+ resmi** ke `/usr/share/phpmyadmin` + Dual-Login SSO & pool PHP-FPM terpisah (`hosting-panel` dan `hosting-phpmyadmin`).
4. Konfigurasi vhost Nginx (`sites-enabled` di Debian/Ubuntu atau `conf.d` di RHEL/Fedora/Arch/openSUSE), worker provisioning (`hosting-provisioner.service`), pembuatan admin pertama, dan verifikasi otomatis lewat `./scripts/healthcheck.sh`.

Setelah selesai, Anda tinggal melanjutkan ke **Bagian 12 (Hubungkan Cloudflare Tunnel)** (atau memasang reverse proxy HTTPS ke `127.0.0.1:8000` jika memakai IP publik langsung). Untuk pembaruan kode ke depan, cukup jalankan `./scripts/update-app.sh` (atau `./scripts/update-app.sh --git-pull`).

> **Ingin memilih arsitektur 1 VPS 1 Domain, 1 VPS Banyak Domain, atau Banyak VPS (VPS 1 Master + VPS 2/3 Worker Nodes) dengan otomatisasi Ansible?** Ikuti panduan lengkapnya di [panduan-arsitektur-deploy.md](panduan-arsitektur-deploy.md).

---

## 2. Pasang paket sistem (Manual)

Salin proyek ini ke LXC pada `/var/www/html`, lalu jalankan skrip sebagai root:

```sh
cd /var/www/html
./scripts/install-dependencies.sh
```

Skrip otomatis mendeteksi keluarga distro Linux (`apt`, `dnf`/`yum`, `pacman`, atau `zypper`) dan arsitektur CPU, lalu memasang **PHP-FPM** (multi-versi 8.1–8.4 di Ubuntu/Debian via Ondřej/Sury dan di RHEL/Fedora via Remi SCL; atau PHP-FPM distro di Arch/openSUSE), **Composer 2** resmi di `/usr/local/bin/composer`, **multi-versi Node.js (20 LTS, 22 LTS di `/opt/node-*`, dan 24 LTS default sistem)**, `git`, `openssh-client`, `cron`/`cronie`, `acl`, `rsync`, `python3`, `sudo`, MariaDB, Nginx, dan `cloudflared` (serta mengatur boolean SELinux otomatis di RHEL/Fedora). Jika ingin memilih versi tertentu saja saat instalasi, Anda bisa mengisi variabel environment sebelum menjalankan skrip, misalnya:

```sh
PHP_VERSIONS="8.2 8.3 8.4" NODE_EXTRA_MAJORS="20 22" ./scripts/install-dependencies.sh
```

Periksa bahwa layanan aktif:

```sh
systemctl status mariadb nginx cron php8.1-fpm php8.2-fpm php8.3-fpm php8.4-fpm
```

Jika systemd tidak berjalan di LXC, hentikan proses instalasi di sini dan benahi konfigurasi LXC. Worker provisioning membutuhkan systemd untuk memuat ulang Nginx dan PHP-FPM.

## 3. Siapkan MariaDB

Buat database khusus untuk data panel dan user database panel. Ganti nilai contoh dengan kata sandi acak yang kuat; jangan menyimpan rahasia di repository.

```sh
mariadb
```

Di prompt MariaDB:

```sql
CREATE DATABASE hosting_panel CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'hosting_panel'@'localhost' IDENTIFIED BY '123456';
GRANT ALL PRIVILEGES ON hosting_panel.* TO 'hosting_panel'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

Worker memakai akun MariaDB `root` melalui Unix socket lokal untuk membuat database per akun. Pastikan autentikasi socket lokal MariaDB untuk root berfungsi:

```sh
mariadb --protocol=socket --user=root -e 'SELECT 1;'
```

Jangan membuka port MariaDB ke internet. Website pengguna memakai user database masing-masing yang hanya memiliki hak pada databasenya.

## 4. Buat user layanan panel

User PHP-FPM panel harus berbeda dari `www-data` dan berbeda dari user website. Worker hanya menerima koneksi dari UID user panel ini.

```sh
groupadd --system hosting-panel
useradd --system --no-create-home --home-dir /var/lib/hosting-panel \
  --shell /usr/sbin/nologin --gid hosting-panel hosting-panel
install -d -o root -g root -m 0711 /srv/hosting
```

## 5. Pasang kode aplikasi

Contoh ini mengasumsikan source berada di `/var/www/html`. Aplikasi diletakkan di `/var/www/html`, agar Nginx dapat mengaksesnya tanpa melewati direktori privat `/root`.

```sh
install -d -o hosting-panel -g hosting-panel -m 0750 /var/www/html
rsync -a \
  --exclude='.git' \
  --exclude='.env' \
  --exclude='vendor' \
  --exclude='node_modules' \
  --exclude='public/build' \
  /var/www/html/ /var/www/html/
chown -R hosting-panel:hosting-panel /var/www/html
```

Salin konfigurasi awal dan edit `.env`:

```sh
cp /var/www/html/.env.example /var/www/html/.env
chown hosting-panel:hosting-panel /var/www/html/.env
chmod 0600 /var/www/html/.env
```

Atur paling sedikit nilai berikut:

```dotenv
APP_ENV=production
APP_DEBUG=false
APP_URL=https://tkj-smkn1abang.my.id
APP_LOCALE=id

HOSTING_DOMAIN=tkj-smkn1abang.my.id
HOSTING_ROOT_DOMAINS=tkj-smkn1abang.my.id
HOSTING_ROOT=/srv/hosting
HOSTING_PUBLIC_ROOT=/home
PHPMYADMIN_URL=https://db.tkj-smkn1abang.my.id
PROVISIONER_SOCKET=/run/hosting-provisioner.sock

DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=hosting_panel
DB_USERNAME=hosting_panel
DB_PASSWORD=GANTI_DENGAN_PASSWORD_KUAT

SESSION_DRIVER=file
SESSION_ENCRYPT=true
SESSION_SECURE_COOKIE=true
SESSION_DOMAIN=.tkj-smkn1abang.my.id
CACHE_STORE=file
QUEUE_CONNECTION=sync
```

Ganti `tkj-smkn1abang.my.id`, `panel.tkj-smkn1abang.my.id`, dan kata sandi dengan nilai milik Anda.

## 6. Pasang dependensi dan inisialisasi Laravel

Jalankan Composer, npm, dan Artisan sebagai user panel, bukan root:

```sh
sudo -u hosting-panel -- bash -c '
  cd /var/www/html &&
  composer install --no-dev --optimize-autoloader &&
  npm install &&
  npm run build &&
  php artisan key:generate &&
  php artisan migrate --force
'
```

Kembalikan kode aplikasi ke root-owned agar proses panel tidak dapat mengubah source. Beri user panel hak tulis hanya pada storage dan cache Laravel:

```sh
chown -R root:hosting-panel /var/www/html
find /var/www/html -type d -exec chmod 0750 {} +
find /var/www/html -type f -exec chmod 0640 {} +
chown -R hosting-panel:hosting-panel \
  /var/www/html/storage \
  /var/www/html/bootstrap/cache
chmod -R u+rwX,g+rwX \
  /var/www/html/storage \
  /var/www/html/bootstrap/cache
```

Nginx perlu membaca asset statis di `public`, tetapi tidak perlu membaca source PHP panel. Beri akses baca ke user Nginx hanya pada `public`:

```sh
setfacl -m u:www-data:--x /var/www/html
setfacl -m u:www-data:--x /var/www/html/public
setfacl -R -m u:www-data:rX /var/www/html/public/build
```

Jika build frontend diulang, terapkan kembali ACL pada `public/build`. ACL ini memberi Nginx akses ke asset hasil build tanpa memberi akses baca ke source PHP panel.

## 7. Buat admin pertama

Format perintah adalah `hosting:create-admin {username} {name} {email}` (3 argumen):

```sh
sudo -u hosting-panel -- bash -c \
  'cd /var/www/html && php artisan hosting:create-admin admin "Administrator" admin@DOMAIN_ANDA'
```

Perintah meminta kata sandi (minimal 12 karakter) secara interaktif di terminal. Setelah selesai, buka `https://DOMAIN_ANDA/login`.

## 8. Siapkan PHP-FPM untuk panel

Buat `/etc/php/8.3/fpm/pool.d/hosting-panel.conf`:

```ini
[hosting-panel]
user = hosting-panel
group = hosting-panel
listen = /run/php/php8.3-fpm-hosting-panel.sock
listen.owner = hosting-panel
listen.group = www-data
listen.mode = 0660
pm = ondemand
pm.max_children = 2
pm.process_idle_timeout = 10s
pm.max_requests = 500
clear_env = yes
php_admin_flag[display_errors] = off
php_admin_flag[log_errors] = on
php_admin_value[memory_limit] = 192M
php_admin_value[max_execution_time] = 190
php_admin_value[upload_max_filesize] = 20M
php_admin_value[post_max_size] = 25M
```

Jangan masukkan user panel ke grup `www-data`. Socket FPM dapat dimiliki oleh `hosting-panel` dan memakai grup `www-data` agar Nginx dapat mengaksesnya.

## 9. Siapkan Nginx untuk panel & default catch-all

Pertama, pasang catch-all `default_server` pada port **`127.0.0.1:8000`** (harus sama dengan port Nginx & Cloudflared, **jangan** memakai port lain seperti `8080`) agar subdomain yang tidak terdaftar langsung mengembalikan `404` dan tidak jatuh ke vhost lain seperti phpMyAdmin:

```sh
install -o root -g root -m 0644 /var/www/html/provisioner/hosting-default.conf \
  /etc/nginx/conf.d/hosting-default.conf
```

Selanjutnya buat `/etc/nginx/sites-available/hosting-panel.conf` (ganti `DOMAIN_ANDA` dengan domain VPS Anda):

```nginx
server {
    listen 127.0.0.1:8000;
    server_name DOMAIN_ANDA panel.DOMAIN_ANDA;
    root /var/www/html/public;
    index index.php;
    server_tokens off;
    autoindex off;
    client_max_body_size 25M;

    location / {
        try_files $uri $uri/ /index.php?$query_string;
    }

    location ~ \.php$ {
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_read_timeout 190s;
        # WAJIB diarahkan ke pool khusus hosting-panel, BUKAN pool user tenant!
        fastcgi_pass unix:/run/php/php8.3-fpm-hosting-panel.sock;
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }

    location ~* \.(?:bak|conf|dist|env|ini|log|sh|sql|swp)$ {
        deny all;
    }
}
```

Aktifkan site dan periksa konfigurasi:

```sh
ln -sfn /etc/nginx/sites-available/hosting-panel.conf \
  /etc/nginx/sites-enabled/hosting-panel.conf
php-fpm8.3 -t
nginx -t
systemctl reload php8.3-fpm nginx
```

> **Penting:** Pastikan `fastcgi_pass` pada vhost panel **selalu** menunjuk ke `unix:/run/php/php8.3-fpm-hosting-panel.sock`. Jika salah menunjuk ke socket milik user tenant, panel akan menghasilkan error `404 Primary script unknown` dan panggilan ke worker provisioning ditolak karena UID tidak cocok dengan `PROVISIONER_ALLOWED_UID`.

## 10. Pasang phpMyAdmin (Dual-Login: Manual + Panel SSO)

Bagian ini menerbitkan phpMyAdmin di `https://db.DOMAIN_ANDA` melalui Nginx dan Cloudflare Tunnel dengan **dua mode login yang berjalan berdampingan tanpa saling mengganggu**:

- **Server 1 (`Login Manual` — default):** Memakai `auth_type = 'cookie'`. Saat seseorang membuka `https://db.DOMAIN_ANDA` secara langsung, phpMyAdmin menampilkan form login **username & password** MariaDB standar (tidak me-redirect ke panel).
- **Server 2 (`Panel SSO`):** Memakai `auth_type = 'signon'` dengan sesi terpisah (`HostingPanelPmaSSO`). Ketika pengguna menekan menu **phpMyAdmin** di sidebar panel, browser langsung membuka tab baru ke `/akun/phpmyadmin/open`, membuat token sekali pakai (60 detik), lalu masuk otomatis ke `/index.php?server=2`.
- **Pembatasan Pembuatan & Penghapusan Database:** `hosting-sso.php` menonaktifkan form buat/hapus database di UI phpMyAdmin (`ShowCreateDb = false`, `AllowUserDropDatabase = false`, `UserprefsDisallow = ['ShowCreateDb']`), dan di sisi MariaDB setiap user hosting hanya memiliki `USAGE` secara global sehingga `CREATE DATABASE` ditolak di level database (pembuatan/penghapusan database wajib lewat menu **Database** di panel agar kuota tetap sinkron). Semua operasi lain di dalam database (tabel, CRUD data, SQL, import/export, view, trigger, routine) tetap berjalan penuh.

### 10.1 Pasang paket phpMyAdmin

```sh
apt update
apt install -y phpmyadmin
```

Saat dialog paket muncul, jangan pilih Apache sebagai web server karena situs akan dilayani Nginx. Konfigurasi database internal phpMyAdmin melalui `dbconfig-common` boleh diaktifkan.

### 10.2 Pasang konfigurasi Dual-Login & skrip Sign-On

Salin kedua file bawaan dari repository proyek:

```sh
install -o root -g root -m 0644 \
  /var/www/html/provisioner/phpmyadmin-hosting-sso.conf.php \
  /etc/phpmyadmin/conf.d/hosting-sso.php

install -o root -g root -m 0644 \
  /var/www/html/provisioner/phpmyadmin-hosting-signon.php \
  /usr/share/phpmyadmin/hosting-signon.php
```

Kedua file PHP tersebut membaca parameter domain dari Nginx (`fastcgi_param`), sehingga **tidak perlu mengubah kode PHP** saat berpindah ke VPS atau domain lain.

### 10.3 Pasang Virtual Host Nginx phpMyAdmin

Salin template dari repository dan sesuaikan `DOMAIN_ANDA` (misalnya `tkj-smkn1abang.my.id`):

```sh
cp /var/www/html/provisioner/phpmyadmin.conf /etc/nginx/sites-available/db.DOMAIN_ANDA.conf
sed -i 's/tkj-smkn1abang\.my\.id/DOMAIN_ANDA/g' /etc/nginx/sites-available/db.DOMAIN_ANDA.conf
```

Isi konfigurasi `/etc/nginx/sites-available/db.DOMAIN_ANDA.conf`:

```nginx
server {
    listen 127.0.0.1:8000;
    server_name db.DOMAIN_ANDA;
    root /usr/share/phpmyadmin;
    index index.php;
    server_tokens off;
    client_max_body_size 25M;

    location ^~ /setup {
        deny all;
    }

    location = /hosting-signon.php {
        access_log off;
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_param HOSTING_PANEL_HOST "DOMAIN_ANDA";
        fastcgi_param HOSTING_PANEL_ORIGIN "http://127.0.0.1:8000";
        fastcgi_pass unix:/run/php/php8.3-fpm.sock;
    }

    location / {
        try_files $uri $uri/ =404;
    }

    location ~ \.php$ {
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_param HOSTING_PANEL_URL "https://DOMAIN_ANDA";
        fastcgi_param PHPMYADMIN_BASE_URL "https://db.DOMAIN_ANDA";
        fastcgi_pass unix:/run/php/php8.3-fpm.sock;
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }
}
```

Aktifkan site dan verifikasi kedua mode login:

```sh
ln -sfn /etc/nginx/sites-available/db.DOMAIN_ANDA.conf \
  /etc/nginx/sites-enabled/db.DOMAIN_ANDA.conf
nginx -t
systemctl reload nginx

# 1. Akses langsung HARUS HTTP 200 (form login username & password)
curl -i -H 'Host: db.DOMAIN_ANDA' http://127.0.0.1:8000/ | head -n 15

# 2. Server 2 tanpa sesi SSO HARUS HTTP 302 ke halaman phpMyAdmin di panel
curl -i -H 'Host: db.DOMAIN_ANDA' 'http://127.0.0.1:8000/index.php?server=2' | grep -iE '^(HTTP/|Location:)'

# 3. Endpoint sign-on dengan token dummy HARUS HTTP 401 (membuktikan koneksi internal ke API panel berjalan)
curl -i -H 'Host: db.DOMAIN_ANDA' \
  'http://127.0.0.1:8000/hosting-signon.php?token=0000000000000000000000000000000000000000000000000000000000000000' | head -n 10
```

Pastikan ingress wildcard Tunnel `*.DOMAIN_ANDA` meneruskan request ke `http://127.0.0.1:8000` dan `.env` panel sudah mengatur `PHPMYADMIN_URL=https://db.DOMAIN_ANDA`. Gunakan user MariaDB milik database masing-masing untuk login manual; jangan gunakan akun `root` MariaDB untuk penggunaan rutin.

## 11. Pasang worker provisioning

Worker berjalan sebagai root, tetapi hanya menerima operasi provisioning yang diizinkan melalui Unix socket. Pastikan source proyek tersedia di `/var/www/html` pada LXC. Semua path perintah di bawah ini diawali `/`, sehingga tetap benar meski direktori aktif shell Anda adalah `/etc/cloudflared` atau direktori lain.

```sh
groupadd --system hosting-panel 2>/dev/null || true
test -f /var/www/html/provisioner/worker.py || {
  echo 'File /var/www/html/provisioner/worker.py tidak ditemukan. Sesuaikan lokasi source proyek.' >&2
  exit 1
}
install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0755 /var/www/html/provisioner/worker.py /usr/local/libexec/hosting-provisioner.py
install -o root -g root -m 0755 /var/www/html/provisioner/hosting-node-runner.sh /usr/local/libexec/hosting-node-runner.sh
install -o root -g root -m 0644 /var/www/html/provisioner/hosting-provisioner.service /etc/systemd/system/hosting-provisioner.service
id -u hosting-panel
```

Buat `/etc/default/hosting-provisioner` milik root dengan mode `0600`. Isi `PROVISIONER_ALLOWED_UID` dengan UID yang ditampilkan oleh perintah terakhir:

```sh
printf 'PROVISIONER_ALLOWED_UID=%s\n' "$(id -u hosting-panel)" \
  > /etc/default/hosting-provisioner
chown root:root /etc/default/hosting-provisioner
chmod 0600 /etc/default/hosting-provisioner
```

Sesuaikan `HOSTING_DOMAIN` dan `HOSTING_ENV_FILE` pada `/etc/systemd/system/hosting-provisioner.service` agar cocok dengan domain dan lokasi instalasi aplikasi di VPS Anda (`/var/www/html/.env`), lalu aktifkan worker:

```sh
sed -i 's|^Environment=HOSTING_DOMAIN=.*|Environment=HOSTING_DOMAIN=DOMAIN_ANDA|' \
  /etc/systemd/system/hosting-provisioner.service
sed -i 's|^Environment=HOSTING_ENV_FILE=.*|Environment=HOSTING_ENV_FILE=/var/www/html/.env|' \
  /etc/systemd/system/hosting-provisioner.service
systemctl daemon-reload
systemctl enable --now hosting-provisioner
systemctl status hosting-provisioner
```

Worker menyiapkan user Linux tanpa login SSH, direktori `/home/<user>/public_html` (beserta ACL File Manager), database MariaDB privat, virtual host Nginx, pool PHP-FPM (untuk runtime **PHP**), serta systemd service `hosting-node-<domain_id>.service` + reverse proxy Nginx (untuk runtime **Node.js**).

### 11.1 (Opsional) Menambah Multi-Versi PHP & Node.js

Halaman **Domain & Subdomain** otomatis mendeteksi semua versi PHP-FPM dan Node.js yang terpasang di VPS:

- **Menambah versi PHP lain (misalnya PHP 8.2 / 8.4):**
  Jika `install-dependencies.sh` sudah pernah dijalankan, repository PHP (`ppa:ondrej/php` di Ubuntu atau `packages.sury.org/php` di Debian) sudah aktif sehingga cukup jalankan:
  ```sh
  apt update
  apt install -y php8.2-fpm php8.2-cli php8.2-mysql php8.2-mbstring php8.2-xml php8.2-curl php8.2-zip
  systemctl enable --now php8.2-fpm
  ```
  Setelah `php8.2-fpm` aktif, **PHP 8.2** otomatis muncul di dropdown pilihan versi PHP.
- **Menambah versi Node.js lain (misalnya Node.js 20 / 22):**
  Ekstrak rilis resmi binary Node.js ke `/opt/node-20/` atau `/opt/node-22/` sehingga file eksekusinya ada di `/opt/node-20/bin/node`. Panel dan worker akan otomatis mendeteksi dan menampilkannya di pilihan versi Node.js.

## 12. Hubungkan Cloudflare Tunnel

Bagian ini memakai **locally-managed tunnel**: konfigurasi tunnel disimpan di LXC dan `cloudflared` meneruskan semua request domain ke Nginx lokal pada `127.0.0.1:8000`. Jangan membuat published application route di dashboard yang mengarahkan hostname yang sama ke origin lain.

### 12.1 Buat tunnel di LXC

Pastikan paket `cloudflared` dari langkah 2 sudah terpasang. Jalankan login sebagai root; perintah menampilkan URL untuk mengotorisasi akun Cloudflare. Buka URL itu pada browser Anda dan pilih `DOMAIN_ANDA`:

```sh
cloudflared tunnel login
cloudflared tunnel create hosting-lxc
cloudflared tunnel list
/root/.cloudflared/
```

Jika muncul error `tunnel with name already exists` (misalnya karena tunnel `hosting-lxc` lama masih terdaftar di akun Cloudflare tetapi sudah tidak dipakai), hapus dulu tunnel lama lalu buat ulang:

```sh
cloudflared tunnel delete hosting-lxc
cloudflared tunnel create hosting-lxc
cloudflared tunnel list
ls /root/.cloudflared/
```

Simpan UUID tunnel yang ditampilkan. Perintah login membuat `cert.pem` di `/root/.cloudflared/`; perintah create membuat file kredensial `<UUID>.json` di direktori itu. Jangan membagikan atau memasukkan kedua file tersebut ke repository.

> **Cara cepat (otomatis):** Setelah tunnel dibuat, Anda dapat menjalankan satu script berikut untuk menyalin kredensial, mengatur DNS (`DOMAIN_ANDA` & `*.DOMAIN_ANDA`), membuat `/etc/cloudflared/config.yml`, memvalidasi ingress, serta memasang dan menjalankan service `cloudflared` sekaligus (menggantikan langkah salin kredensial, 12.2, 12.3, dan 12.4):
>
> ```sh
> chmod +x scripts/setup-cloudflared.sh
> ./scripts/setup-cloudflared.sh DOMAIN_ANDA
> ```
>
> Jika menggunakan nama tunnel selain `hosting-lxc`, tambahkan `--tunnel NAMA_TUNNEL`.

Salin file kredensial ke direktori konfigurasi service:

```sh
install -d -o root -g root -m 0700 /etc/cloudflared
install -o root -g root -m 0600 \
  /root/.cloudflared/UUID_TUNNEL.json /etc/cloudflared/UUID_TUNNEL.json
```

Ganti `UUID_TUNNEL` pada nama file dengan UUID yang sebenarnya.

### 12.2 Atur DNS domain ke tunnel

Buat record DNS tunnel untuk domain utama (apex) dan wildcard subdomain (mencakup `db.DOMAIN_ANDA`, `panel.DOMAIN_ANDA`, serta seluruh subdomain akun hosting):

```sh
cloudflared tunnel route dns hosting-lxc DOMAIN_ANDA
cloudflared tunnel route dns hosting-lxc '*.DOMAIN_ANDA'
```

Jika perintah wildcard tidak membuat record, buka **Cloudflare Dashboard → DNS → Records** dan buat record `CNAME` dengan nama `*` yang menunjuk ke `<UUID_TUNNEL>.cfargotunnel.com`, dengan proxy Cloudflare aktif. Pastikan zone `DOMAIN_ANDA` aktif di akun Cloudflare dan tidak ada record yang bertabrakan. Wildcard ini mencakup `akun1.DOMAIN_ANDA` dan `db.DOMAIN_ANDA`; tidak mencakup hostname bertingkat seperti `blog.akun1.DOMAIN_ANDA`.

### 12.3 Buat konfigurasi ingress

Buat `/etc/cloudflared/config.yml`, ganti `UUID_TUNNEL` dan `DOMAIN_ANDA`:

```yaml
tunnel: UUID_TUNNEL
credentials-file: /etc/cloudflared/UUID_TUNNEL.json

ingress:
  - hostname: DOMAIN_ANDA
    service: http://127.0.0.1:8000
  - hostname: "*.DOMAIN_ANDA"
    service: http://127.0.0.1:8000
  - service: http_status:404
```

Lindungi konfigurasi dan validasi bahwa hostname cocok ke origin lokal:

```sh
chown root:root /etc/cloudflared/config.yml
chmod 0600 /etc/cloudflared/config.yml
cloudflared tunnel ingress validate
cloudflared tunnel ingress rule https://DOMAIN_ANDA
cloudflared tunnel ingress rule https://db.DOMAIN_ANDA
cloudflared tunnel ingress rule https://akun1.DOMAIN_ANDA
```

Domain utama harus berada sebelum wildcard, dan rule `http_status:404` harus menjadi rule terakhir.

### 12.4 Jalankan tunnel sebagai service

Pasang dan aktifkan service systemd:

```sh
cloudflared service install
systemctl enable --now cloudflared
systemctl status cloudflared
journalctl -u cloudflared -n 50 --no-pager
```

Pastikan status tunnel **Healthy** pada **Cloudflare Dashboard → Networking → Tunnels**. Kalau `cloudflared service install` menyatakan service sudah terpasang, periksa bahwa service membaca `/etc/cloudflared/config.yml`, lalu jalankan `systemctl restart cloudflared`.

Cloudflare Tunnel membuat koneksi keluar dari LXC; origin Nginx tidak perlu dibuka langsung ke internet. Lihat [panduan tunnel lokal Cloudflare](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/create-local-tunnel/) dan [aturan ingress](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/configuration-file/).

## 13. Pemeriksaan awal & perawatan pembaruan

Periksa layanan dan origin lokal:

```sh
systemctl status mariadb nginx php8.3-fpm hosting-provisioner cloudflared
curl -i -H 'Host: DOMAIN_ANDA' http://127.0.0.1:8000/up
curl -i -H 'Host: db.DOMAIN_ANDA' http://127.0.0.1:8000/ | head -n 10
curl -i -H 'Host: tidakada.DOMAIN_ANDA' http://127.0.0.1:8000/ | head -n 5
```

Setelah DNS/Tunnel aktif, buka `https://DOMAIN_ANDA/login`. Masuk dengan admin yang dibuat sebelumnya, lalu buat satu akun percobaan dan uji:
1. Pembuatan subdomain (**PHP**, **Node.js**, atau **Statis**), ubah document root/runtime, serta **Restart App** untuk Node.js.
2. Pembuatan database MariaDB, buka phpMyAdmin via menu sidebar **phpMyAdmin** (SSO tab baru) maupun **Login Manual** di `https://db.DOMAIN_ANDA`.
3. Buka **File Manager** (tab baru File Explorer): unggah file >1 MB, edit kode, Compress/Extract ZIP.
4. Uji **GitHub** (generate/simpan SSH Key, clone repo HTTPS/SSH, pasang Webhook URL + Secret untuk auto-pull), **Cron Job**, dan **Web Terminal** (`composer`, `npm`, `php artisan`).

### Checklist penting saat memperbarui kode di VPS
1. **Sinkronkan worker & Node runner setiap kali file di `provisioner/` berubah:**
   ```sh
   install -o root -g root -m 0755 /var/www/html/provisioner/worker.py /usr/local/libexec/hosting-provisioner.py
   install -o root -g root -m 0755 /var/www/html/provisioner/hosting-node-runner.sh /usr/local/libexec/hosting-node-runner.sh
   systemctl restart hosting-provisioner
   ```
2. **Jalankan migrasi, build frontend, dan clear cache (gunakan user `hosting-panel` untuk `artisan`):**
   ```sh
   cd /var/www/html
   sudo -u hosting-panel php artisan migrate --force
   npm run build
   setfacl -R -m u:www-data:rX /var/www/html/public/build
   sudo -u hosting-panel php artisan optimize:clear
   ```
   Jika telanjur menjalankan `php artisan` sebagai `root`, pulihkan kepemilikan:
   ```sh
   chown -R hosting-panel:hosting-panel /var/www/html/storage /var/www/html/bootstrap/cache
   ```

## 14. Catatan keamanan & kontrol resource

- **Kuota Disk & Pemantauan Resource**: admin dapat mengatur kuota disk (MB), domain, dan database per akun. Panel menghitung pemakaian disk real-time (`public_html` + database MariaDB) dan menegakkan batas kuota otomatis di File Manager (upload, edit, copy, compress, extract ZIP).
- **Penangguhan Akun (Suspend / Unsuspend)**: saat akun ditangguhkan oleh admin, worker otomatis mengganti vhost Nginx domain menjadi halaman `503 Akun Ditangguhkan`, menghentikan layanan Node.js dan cron job user, serta memblokir akses portal secara langsung.
- **Log Viewer**: pengguna dapat memantau log error PHP (`~/logs/php-error.log`), log cron (`~/logs/cron.log`), dan log aplikasi Node.js (`journalctl`) di menu `/akun/logs`.
- Batas CPU/RAM per Node.js unit (`MemoryMax=512M`/`CPUQuota=80%`) dan Web Terminal (`MemoryMax=1536M`, `ulimit`, timeout 180 detik) diterapkan per eksekusi, sementara batas total tetap pada tingkat LXC/VPS.

Jangan membuka pendaftaran umum tanpa verifikasi admin pada satu LXC bersama.

## 15. Ringkasan cepat pindah ke VPS & domain lain

Anda **tidak perlu mengubah kode PHP, Vue, maupun Python** saat memasang proyek ini pada VPS baru dengan domain baru (misalnya `hostingku.my.id`). Cukup sesuaikan **5 file konfigurasi** berikut:

| No | File di VPS Baru | Yang Diganti ke `DOMAIN_ANDA` |
|---|---|---|
| 1 | `/var/www/html/.env` | `APP_URL=https://DOMAIN_ANDA`, `HOSTING_DOMAIN=DOMAIN_ANDA`, `HOSTING_ROOT_DOMAINS=DOMAIN_ANDA`, `PHPMYADMIN_URL=https://db.DOMAIN_ANDA`, `SESSION_DOMAIN=.DOMAIN_ANDA` |
| 2 | `/etc/nginx/sites-available/hosting-panel.conf` | `server_name DOMAIN_ANDA panel.DOMAIN_ANDA;`, `root /var/www/html/public;` |
| 3 | `/etc/nginx/sites-available/db.DOMAIN_ANDA.conf` | Salin dari `provisioner/phpmyadmin.conf` lalu jalankan `sed -i 's/tkj-smkn1abang\.my\.id/DOMAIN_ANDA/g' /etc/nginx/sites-available/db.DOMAIN_ANDA.conf` *(file PHP SSO tidak perlu diedit)* |
| 4 | `/etc/systemd/system/hosting-provisioner.service` | `Environment=HOSTING_DOMAIN=DOMAIN_ANDA` dan `Environment=HOSTING_ENV_FILE=/var/www/html/.env` |
| 5 | `/etc/cloudflared/config.yml` & DNS Cloudflare | Route DNS & ingress untuk `DOMAIN_ANDA` dan `*.DOMAIN_ANDA` ke `http://127.0.0.1:8000` |

### Opsi VPS dengan IP publik langsung (tanpa Cloudflare Tunnel)

Jika VPS baru memiliki IP publik langsung dan Anda tidak memakai `cloudflared`:
1. Arahkan DNS `A` record untuk `@` (`DOMAIN_ANDA`) dan `*` (`*.DOMAIN_ANDA`) ke IP publik VPS.
2. Pada `hosting-default.conf`, `hosting-panel.conf`, `db.DOMAIN_ANDA.conf`, serta `worker.py` (`listen 127.0.0.1:8000;`), ganti port ke `listen 80;` (atau pasang reverse proxy TLS di port `443` dengan Certbot wildcard SSL yang meneruskan ke `http://127.0.0.1:8000` — opsi reverse proxy `443 -> 127.0.0.1:8000` paling direkomendasikan karena **tidak perlu mengubah `worker.py` maupun template vhost**!).
3. Pastikan HTTPS aktif agar cookie `SESSION_SECURE_COOKIE=true` dan SSO phpMyAdmin (`HostingPanelPmaSSO`) berfungsi normal di browser.
