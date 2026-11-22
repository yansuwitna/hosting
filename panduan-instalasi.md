# Panduan Instalasi Hosting Panel

Panduan ini memasang fondasi panel pada **Ubuntu 24.04 LXC di Proxmox**. Satu LXC memiliki batas total CPU, RAM, dan disk; semua akun hosting berbagi batas tersebut. Contoh 4 CPU dan RAM 5 GB berarti gabungan 20 akun tidak dapat memakai lebih dari batas LXC itu.

> Panel dan worker provisioning masih dalam tahap awal. Worker saat ini membuat user Linux, direktori, database, Nginx virtual host, dan pool PHP-FPM. phpMyAdmin dapat dipasang terpisah dengan panduan di bawah, tetapi belum terintegrasi ke panel. File manager, Node.js hosting, dan terminal web belum tersedia. LXC juga berbagi kernel host Proxmox; batasi akses pengguna dan jangan berikan akses Proxmox atau sudo kepada akun hosting.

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
CREATE USER 'hosting_panel'@'localhost' IDENTIFIED BY 'GANTI_DENGAN_KATA_SANDI_ACAK_PANJANG';
GRANT ALL PRIVILEGES ON hosting_panel.* TO 'hosting_panel'@'localhost';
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
APP_URL=https://panel.tkj-smkn1abang.my.id
APP_LOCALE=id

HOSTING_DOMAIN=tkj-smkn1abang.my.id
PROVISIONER_SOCKET=/run/hosting-provisioner.sock

DB_CONNECTION=mariadb
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=hosting_panel
DB_USERNAME=hosting_panel
DB_PASSWORD=GANTI_DENGAN_KATA_SANDI_DATABASE_PANEL

SESSION_DRIVER=file
SESSION_ENCRYPT=true
SESSION_SECURE_COOKIE=true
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

## 9. Siapkan Nginx untuk panel

Buat `/etc/nginx/sites-available/hosting-panel.conf`:

```nginx
server {
    listen 127.0.0.1:8000;
    server_name panel.tkj-smkn1abang.my.id;
    root /var/www/hosting-panel/public;
    index index.php;
    server_tokens off;

    location / {
        try_files $uri $uri/ /index.php?$query_string;
    }

    location ~ \.php$ {
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_pass unix:/run/php/php8.3-fpm-hosting-panel.sock;
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }
}
```

Aktifkan site dan periksa konfigurasi:

```sh
ln -s /etc/nginx/sites-available/hosting-panel.conf \
  /etc/nginx/sites-enabled/hosting-panel.conf
php-fpm8.3 -t
nginx -t
systemctl reload php8.3-fpm nginx
```

Skrip instalasi sudah menambahkan default virtual host lokal pada `127.0.0.1:8000` yang mengembalikan 404 jika hostname tidak cocok.

## 10. Pasang phpMyAdmin

Bagian ini menerbitkan phpMyAdmin di `https://db.tkj-smkn1abang.my.id` melalui Nginx dan Cloudflare Tunnel. Lindungi hostname ini dengan **Cloudflare Access** dan izinkan hanya akun administrator sebelum mengaktifkan DNS/route. Jangan membuka phpMyAdmin tanpa autentikasi Access ke internet.

Pasang paket:

```sh
apt update
apt install -y phpmyadmin
```

Saat dialog paket muncul, jangan pilih Apache sebagai web server karena situs akan dilayani Nginx. Konfigurasi database phpMyAdmin melalui `dbconfig-common` boleh diaktifkan; ini hanya menyiapkan penyimpanan internal phpMyAdmin. Login database tetap menggunakan user MariaDB masing-masing, bukan user internal tersebut.

Buat `/etc/nginx/sites-available/phpmyadmin.conf`:

```nginx
server {
    listen 127.0.0.1:8000;
    server_name db.tkj-smkn1abang.my.id;
    root /usr/share/phpmyadmin;
    index index.php;
    server_tokens off;

    location ^~ /setup {
        deny all;
    }

    location / {
        try_files $uri $uri/ =404;
    }

    location ~ \.php$ {
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_pass unix:/run/php/php8.3-fpm.sock;
    }

    location ~ /\.(?!well-known).* {
        deny all;
    }
}
```

Aktifkan dan periksa konfigurasinya:

```sh
ln -s /etc/nginx/sites-available/phpmyadmin.conf \
  /etc/nginx/sites-enabled/phpmyadmin.conf
nginx -t
systemctl reload nginx
curl -i -H 'Host: db.tkj-smkn1abang.my.id' http://127.0.0.1:8000/
```

Pastikan ingress wildcard Tunnel `*.tkj-smkn1abang.my.id` meneruskan request ke `http://127.0.0.1:8000` dan DNS hostname `db` diarahkan ke Tunnel. Jika memakai rule ingress khusus hostname, letakkan sebelum rule wildcard. Verifikasi login di `https://db.tkj-smkn1abang.my.id` setelah Access aktif. Gunakan user MariaDB yang hanya memiliki hak pada database terkait; jangan gunakan akun root untuk penggunaan rutin.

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

## 13. Pemeriksaan awal

Periksa layanan dan origin lokal:

```sh
systemctl status mariadb nginx php8.3-fpm hosting-provisioner
curl -i -H 'Host: panel.tkj-smkn1abang.my.id' http://127.0.0.1:8000/up
```

Setelah DNS/Tunnel aktif, buka `https://panel.tkj-smkn1abang.my.id/login`. Masuk dengan admin yang dibuat sebelumnya, lalu buat satu akun percobaan. Kredensial panel dan database akun ditampilkan sekali; salin dan sampaikan melalui kanal aman.

## 14. Fitur yang belum tersedia

- File manager untuk unggah dan mengelola file website.
- Runtime dan pengelolaan proses Node.js.
- Integrasi phpMyAdmin dan rotasi kredensial database dari panel.
- Terminal web.
- Kuota disk per akun dan pembagian CPU/RAM per akun. CPU/RAM hanya dibatasi bersama pada tingkat LXC.
- Penangguhan akun yang menghentikan runtime dan memblokir routing secara otomatis.

Jangan membuka pendaftaran umum atau terminal web sebelum fitur isolasi dan pembatasan tersebut selesai ditinjau.
