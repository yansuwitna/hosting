# Panduan Instalasi Hosting Panel

Panduan ini memasang fondasi panel pada **Ubuntu 24.04 LXC di Proxmox**. Satu LXC memiliki batas total CPU, RAM, dan disk; semua akun hosting berbagi batas tersebut. Contoh 4 CPU dan RAM 5 GB berarti gabungan 20 akun tidak dapat memakai lebih dari batas LXC itu.

> Panel dan worker provisioning sudah mendukung pembuatan user Linux, direktori akun, manajemen domain/subdomain (PHP & statis), manajemen database MariaDB, **File Manager**, **Deploy GitHub**, dan **phpMyAdmin Dual-Login (Login Manual + Panel SSO)**. Runtime Node.js dan terminal web masih dalam pengembangan. LXC juga berbagi kernel host Proxmox; batasi akses pengguna dan jangan berikan akses Proxmox atau sudo kepada akun hosting.

## 1. Prasyarat

- Ubuntu Server 24.04 LTS di LXC Proxmox, sebaiknya unprivileged dan memakai systemd.
- Domain yang dikelola Cloudflare, tunnel yang sudah dibuat, dan akses administrator ke konfigurasi tunnel/DNS.
- Resource LXC ditetapkan di Proxmox. Batas CPU/RAM ini berlaku untuk seluruh LXC, bukan per akun.
- Akses root pada LXC untuk memasang paket dan membuat service worker.
- Snapshot/backup LXC sebelum instalasi.

Laravel 13 memerlukan PHP 8.3 atau lebih baru. [Persyaratan resmi Laravel](https://laravel.com/framework/docs/13.x/deployment)

## 2. Pasang paket sistem

Salin proyek ini ke LXC pada `/root/app`, lalu jalankan skrip sebagai root:

```sh
cd /root/app
./scripts/install-dependencies.sh
```

Skrip memasang PHP 8.3/FPM dan ekstensi yang diperlukan, Composer, MariaDB, Nginx, `cloudflared`, serta Node.js 24 LTS dan npm. Skrip menambahkan repository NodeSource dan Cloudflare dengan signing key; periksa isi skrip sebelum menjalankannya.

Periksa bahwa layanan aktif:

```sh
systemctl status mariadb nginx php8.3-fpm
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

Contoh ini mengasumsikan source berada di `/root/app`. Aplikasi diletakkan di `/var/www/hosting-panel`, agar Nginx dapat mengaksesnya tanpa melewati direktori privat `/root`.

```sh
install -d -o hosting-panel -g hosting-panel -m 0750 /var/www/hosting-panel
rsync -a \
  --exclude='.git' \
  --exclude='.env' \
  --exclude='vendor' \
  --exclude='node_modules' \
  --exclude='public/build' \
  /root/app/ /var/www/hosting-panel/
chown -R hosting-panel:hosting-panel /var/www/hosting-panel
```

Salin konfigurasi awal dan edit `.env`:

```sh
cp /var/www/hosting-panel/.env.example /var/www/hosting-panel/.env
chown hosting-panel:hosting-panel /var/www/hosting-panel/.env
chmod 0600 /var/www/hosting-panel/.env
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
  cd /var/www/hosting-panel &&
  composer install --no-dev --optimize-autoloader &&
  npm install &&
  npm run build &&
  php artisan key:generate &&
  php artisan migrate --force
'
```

Kembalikan kode aplikasi ke root-owned agar proses panel tidak dapat mengubah source. Beri user panel hak tulis hanya pada storage dan cache Laravel:

```sh
chown -R root:hosting-panel /var/www/hosting-panel
find /var/www/hosting-panel -type d -exec chmod 0750 {} +
find /var/www/hosting-panel -type f -exec chmod 0640 {} +
chown -R hosting-panel:hosting-panel \
  /var/www/hosting-panel/storage \
  /var/www/hosting-panel/bootstrap/cache
chmod -R u+rwX,g+rwX \
  /var/www/hosting-panel/storage \
  /var/www/hosting-panel/bootstrap/cache
```

Nginx perlu membaca asset statis di `public`, tetapi tidak perlu membaca source PHP panel. Beri akses baca ke user Nginx hanya pada `public`:

```sh
setfacl -m u:www-data:--x /var/www/hosting-panel
setfacl -m u:www-data:--x /var/www/hosting-panel/public
setfacl -R -m u:www-data:rX /var/www/hosting-panel/public/build
```

Jika build frontend diulang, terapkan kembali ACL pada `public/build`. ACL ini memberi Nginx akses ke asset hasil build tanpa memberi akses baca ke source PHP panel.

## 7. Buat admin pertama

```sh
sudo -u hosting-panel -- bash -c \
  'cd /var/www/hosting-panel && php artisan hosting:create-admin admin@tkj-smkn1abang.my.id "Administrator"'
```

Perintah meminta kata sandi di terminal. Setelah login, buka `https://panel.tkj-smkn1abang.my.id/login`.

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
php_admin_value[upload_max_filesize] = 16M
php_admin_value[post_max_size] = 20M
```

Jangan masukkan user panel ke grup `www-data`. Socket FPM dapat dimiliki oleh `hosting-panel` dan memakai grup `www-data` agar Nginx dapat mengaksesnya.

## 9. Siapkan Nginx untuk panel & default catch-all

Pertama, pasang catch-all `default_server` pada port **`127.0.0.1:8000`** (harus sama dengan port Nginx & Cloudflared, **jangan** memakai port lain seperti `8080`) agar subdomain yang tidak terdaftar langsung mengembalikan `404` dan tidak jatuh ke vhost lain seperti phpMyAdmin:

```sh
install -o root -g root -m 0644 /root/app/provisioner/hosting-default.conf \
  /etc/nginx/conf.d/hosting-default.conf
```

Selanjutnya buat `/etc/nginx/sites-available/hosting-panel.conf` (ganti `DOMAIN_ANDA` dengan domain VPS Anda):

```nginx
server {
    listen 127.0.0.1:8000;
    server_name DOMAIN_ANDA panel.DOMAIN_ANDA;
    root /var/www/hosting-panel/public;
    index index.php;
    server_tokens off;
    autoindex off;

    location / {
        try_files $uri $uri/ /index.php?$query_string;
    }

    location ~ \.php$ {
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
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
  /root/app/provisioner/phpmyadmin-hosting-sso.conf.php \
  /etc/phpmyadmin/conf.d/hosting-sso.php

install -o root -g root -m 0644 \
  /root/app/provisioner/phpmyadmin-hosting-signon.php \
  /usr/share/phpmyadmin/hosting-signon.php
```

Kedua file PHP tersebut membaca parameter domain dari Nginx (`fastcgi_param`), sehingga **tidak perlu mengubah kode PHP** saat berpindah ke VPS atau domain lain.

### 10.3 Pasang Virtual Host Nginx phpMyAdmin

Salin template dari repository dan sesuaikan `DOMAIN_ANDA` (misalnya `tkj-smkn1abang.my.id`):

```sh
cp /root/app/provisioner/phpmyadmin.conf /etc/nginx/sites-available/db.DOMAIN_ANDA.conf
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

Worker berjalan sebagai root, tetapi hanya menerima operasi provisioning yang diizinkan melalui Unix socket. Pastikan source proyek tersedia di `/root/app` pada LXC. Semua path perintah di bawah ini diawali `/`, sehingga tetap benar meski direktori aktif shell Anda adalah `/etc/cloudflared` atau direktori lain.

```sh
groupadd --system hosting-panel 2>/dev/null || true
test -f /root/app/provisioner/worker.py || {
  echo 'File /root/app/provisioner/worker.py tidak ditemukan. Sesuaikan lokasi source proyek.' >&2
  exit 1
}
install -d -o root -g root -m 0755 /usr/local/libexec
install -o root -g root -m 0755 /root/app/provisioner/worker.py /usr/local/libexec/hosting-provisioner.py
install -o root -g root -m 0644 /root/app/provisioner/hosting-provisioner.service /etc/systemd/system/hosting-provisioner.service
id -u hosting-panel
```

Buat `/etc/default/hosting-provisioner` milik root dengan mode `0600`. Isi `PROVISIONER_ALLOWED_UID` dengan UID yang ditampilkan oleh perintah terakhir:

```sh
printf 'PROVISIONER_ALLOWED_UID=%s\n' "$(id -u hosting-panel)" \
  > /etc/default/hosting-provisioner
chown root:root /etc/default/hosting-provisioner
chmod 0600 /etc/default/hosting-provisioner
```

Unit service sudah disalin dari proyek dan memakai `HOSTING_DOMAIN=tkj-smkn1abang.my.id`. Jika domain atau lokasi source berbeda, sesuaikan file unit tersebut sebelum menjalankan perintah berikut. Aktifkan worker:

```sh
systemctl daemon-reload
systemctl enable --now hosting-provisioner
systemctl status hosting-provisioner
```

Pembuatan akun PHP membutuhkan MariaDB, Nginx, dan PHP-FPM aktif. Worker membuat user Linux tanpa login SSH, direktori `public_html`, database privat, virtual host Nginx, dan pool PHP-FPM jika runtime PHP dipilih. Kuota disk yang diisi pada panel saat ini hanya dicatat dan belum ditegakkan.

## 12. Hubungkan Cloudflare Tunnel

Bagian ini memakai **locally-managed tunnel**: konfigurasi tunnel disimpan di LXC dan `cloudflared` meneruskan semua request domain ke Nginx lokal pada `127.0.0.1:8000`. Jangan membuat published application route di dashboard yang mengarahkan hostname yang sama ke origin lain.

### 11.1 Buat tunnel di LXC

Pastikan paket `cloudflared` dari langkah 2 sudah terpasang. Jalankan login sebagai root; perintah menampilkan URL untuk mengotorisasi akun Cloudflare. Buka URL itu pada browser Anda dan pilih domain `tkj-smkn1abang.my.id`:

```sh
cloudflared tunnel login
cloudflared tunnel create hosting-lxc
cloudflared tunnel list
```

Simpan UUID tunnel yang ditampilkan. Perintah login membuat `cert.pem` di `/root/.cloudflared/`; perintah create membuat file kredensial `<UUID>.json` di direktori itu. Jangan membagikan atau memasukkan kedua file tersebut ke repository.

Salin file kredensial ke direktori konfigurasi service:

```sh
install -d -o root -g root -m 0700 /etc/cloudflared
install -o root -g root -m 0600 \
  /root/.cloudflared/UUID_TUNNEL.json /etc/cloudflared/UUID_TUNNEL.json
```

Ganti `UUID_TUNNEL` pada nama file dengan UUID yang sebenarnya.

### 11.2 Atur DNS domain ke tunnel

Buat record DNS tunnel untuk hostname panel dan wildcard akun hosting:

```sh
cloudflared tunnel route dns hosting-lxc panel.tkj-smkn1abang.my.id
cloudflared tunnel route dns hosting-lxc '*.tkj-smkn1abang.my.id'
```

Jika perintah wildcard tidak membuat record, buka **Cloudflare Dashboard → DNS → Records** dan buat record `CNAME` dengan nama `*` yang menunjuk ke `<UUID_TUNNEL>.cfargotunnel.com`, dengan proxy Cloudflare aktif. Pastikan zone `tkj-smkn1abang.my.id` memang aktif di akun Cloudflare dan tidak ada record yang bertabrakan. Wildcard ini mencakup `akun1.tkj-smkn1abang.my.id`; tidak mencakup hostname bertingkat seperti `blog.akun1.tkj-smkn1abang.my.id`.

### 11.3 Buat konfigurasi ingress

Buat `/etc/cloudflared/config.yml`, ganti `UUID_TUNNEL` dengan UUID tunnel sebenarnya:

```yaml
tunnel: UUID_TUNNEL
credentials-file: /etc/cloudflared/UUID_TUNNEL.json

ingress:
  - hostname: panel.tkj-smkn1abang.my.id
    service: http://127.0.0.1:8000
  - hostname: "*.tkj-smkn1abang.my.id"
    service: http://127.0.0.1:8000
  - service: http_status:404
```

Lindungi konfigurasi dan validasi bahwa hostname cocok ke origin lokal:

```sh
chown root:root /etc/cloudflared/config.yml
chmod 0600 /etc/cloudflared/config.yml
cloudflared tunnel ingress validate
cloudflared tunnel ingress rule https://panel.tkj-smkn1abang.my.id
cloudflared tunnel ingress rule https://akun1.tkj-smkn1abang.my.id
```

Hostname panel harus berada sebelum wildcard, dan rule `http_status:404` harus menjadi rule terakhir. Wildcard ingress cocok untuk subdomain satu tingkat.

### 11.4 Jalankan tunnel sebagai service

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
curl -i -H 'Host: tidakada.DOMAIN_ANDA' http://127.0.0.1:8000/ | head -n 5
```

Setelah DNS/Tunnel aktif, buka `https://DOMAIN_ANDA/login`. Masuk dengan admin yang dibuat sebelumnya, lalu buat satu akun percobaan dan uji:
1. Pembuatan subdomain (PHP / Statis) dan ubah document root.
2. Pembuatan database MariaDB, buka phpMyAdmin via **SSO** maupun **Login Manual** di `https://db.DOMAIN_ANDA`.
3. Unggah/edit file di **File Manager** dan clone repo publik di menu **GitHub**.

### Checklist penting saat memperbarui kode di VPS
1. **Sinkronkan worker provisioning setiap kali `provisioner/worker.py` berubah:**
   ```sh
   install -o root -g root -m 0755 /root/app/provisioner/worker.py /usr/local/libexec/hosting-provisioner.py
   systemctl restart hosting-provisioner
   ```
2. **Jalankan `php artisan` sebagai user `hosting-panel`**, bukan `root`, agar file di `storage/framework/cache` dan `storage/logs` tidak terkunci permission-nya:
   ```sh
   sudo -u hosting-panel php artisan optimize:clear
   ```
   Jika telanjur menjalankan command sebagai `root`, pulihkan kepemilikan:
   ```sh
   chown -R hosting-panel:hosting-panel /root/app/storage /root/app/bootstrap/cache
   ```

## 14. Fitur yang belum tersedia

- Runtime dan pengelolaan proses Node.js.
- Terminal web (Web SSH).
- Kuota disk per akun dan pembagian CPU/RAM per akun (CPU/RAM saat ini dibatasi bersama pada tingkat LXC/VPS).
- Penangguhan akun yang menghentikan runtime dan memblokir routing secara otomatis.

Jangan membuka pendaftaran umum atau terminal web sebelum fitur isolasi dan pembatasan tersebut selesai ditinjau.
