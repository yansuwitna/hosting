# Hosting Panel

Fondasi panel hosting multi-pengguna dengan Laravel, Vue, dan Inertia. Rancangan deployment saat ini menggunakan satu LXC Ubuntu di Proxmox: semua akun Linux berbagi batas total CPU/RAM LXC.

## Kebutuhan

- PHP 8.3+ dengan ekstensi Laravel yang diperlukan (PDO SQLite untuk pengembangan; PDO MySQL untuk produksi)
- Composer 2
- Node.js 24 LTS dan npm
- Server/VPS/LXC Linux berbasis `systemd`:
  - **Debian / Ubuntu** & turunannya (`apt`: Debian 11+, Ubuntu 20.04+, Linux Mint, Pop!_OS, Armbian, Raspberry Pi OS)
  - **RHEL / Fedora** & turunannya (`dnf`/`yum`: RHEL 8+, Rocky Linux, AlmaLinux, CentOS Stream, Oracle Linux, Fedora)
  - **Arch Linux** & turunannya (`pacman`: Arch, Manjaro, EndeavourOS, CachyOS)
  - **openSUSE / SLES** (`zypper`: Leap, Tumbleweed, SLES)

## Instal dependensi sistem (otomatis lintas distro Linux)

Skrip `scripts/install-dependencies.sh` otomatis mendeteksi keluarga distro Linux (`ID` & `ID_LIKE` di `/etc/os-release`), manajer paket (`apt`, `dnf`/`yum`, `pacman`, `zypper`), serta arsitektur CPU (`x86_64` / `aarch64`). Jalankan di VPS/LXC sebagai root:

```sh
./scripts/install-dependencies.sh
```

Skrip memasang PHP-FPM (multi-versi di Debian/Ubuntu via Sury/Ondřej dan di RHEL/Fedora via Remi SCL; atau PHP-FPM distro di Arch/openSUSE), Composer 2 resmi (`/usr/local/bin/composer`), MariaDB, Nginx, `cloudflared`, Python 3, serta Node.js 24 LTS + 20/22 LTS (`/opt/node-*`). Worker (`provisioner/worker.py`) dan `RuntimeCatalog` juga otomatis menyesuaikan user web (`www-data`/`nginx`/`http`/`wwwrun`), layout Nginx (`sites-enabled` vs `conf.d`), dan layout PHP-FPM per distro. Skrip tidak mengubah kredensial atau konfigurasi tunnel Anda.

## Menjalankan lokal

```sh
composer install
cp .env.example .env
php artisan key:generate
mkdir -p database
touch database/database.sqlite
php artisan migrate
npm install
npm run dev
```

Di terminal lain jalankan `php artisan serve`. Buat admin pertama dengan:

```sh
php artisan hosting:create-admin admin "Administrator" admin@example.com
```

Perintah akan meminta kata sandi secara interaktif. Jangan memasukkan kata sandi melalui argumen shell.

## Status fitur

- Autentikasi admin (`/admin`) & portal pengguna (`/akun`), pembatasan login, dashboard, profil, dan penggantian kata sandi.
- Manajemen pengguna oleh admin lengkap dengan provisioning user Linux terisolasi (`/home/<user>/public_html`), ACL File Manager, dan akun MariaDB.
- Manajemen domain/subdomain dengan pilihan runtime **PHP** (PHP-FPM terisolasi per versi), **Node.js** (systemd service terisolasi + reverse proxy Nginx/WebSocket + tombol Restart App), dan **Statis**, cek ketersediaan, serta ubah folder/runtime.
- Manajemen database MariaDB (buat/hapus database, ganti password) dan **phpMyAdmin Dual-Login** (bisa **Login Manual** dengan username/password di `db.<domain>` maupun **Panel SSO** via menu sidebar tab baru; pembuatan/penghapusan database di phpMyAdmin dinonaktifkan agar kuota panel sinkron).
- **File Explorer** terpisah (terbuka di tab baru dengan tampilan full-screen 3-pane: pohon folder, mode List/Grid, drag & drop multi-upload hingga 20 MB, editor kode `Ctrl+S`, preview gambar, Compress/Extract ZIP aman dari Zip Slip, bulk delete, copy/move/rename, dengan proteksi path traversal & symlink).
- **Integrasi GitHub + SSH Key + Webhook Auto-Pull** (`/akun/github`): dukungan **Public & Private Key SSH** (input manual atau generate Ed25519 otomatis) untuk clone/pull repo publik (HTTPS) maupun privat (SSH), serta **Webhook URL + Secret (HMAC-SHA256)** per repository agar setiap `git push` langsung melakukan `git pull` otomatis.
- **Cron Job Scheduler** (`/akun/cronjobs`): buat, edit, aktif/nonaktifkan, uji jalan langsung, dan hapus cron job per akun (disinkronkan otomatis ke `/etc/cron.d/hosting-<user>`).
- **Web Terminal Terisolasi** (`/akun/terminal`): jalankan `composer install/update`, `npm install`, `npm run build`, `php artisan migrate`, `git`, dan perintah CLI lainnya sebagai user Linux masing-masing (dibatasi di dalam `public_html`, `ulimit`, dan timeout 180 detik).
- Jangan memberi proses web Laravel akses root. Worker (`provisioner/worker.py`) hanya menerima operasi tervalidasi melalui Unix socket dengan pemeriksaan `SO_PEERCRED`.

Untuk langkah deployment lengkap di VPS/LXC baru (termasuk Nginx & phpMyAdmin Dual-Login), ikuti [panduan-instalasi.md](panduan-instalasi.md).

## Worker provisioning Linux

Worker ada di `provisioner/worker.py`. Sebelum mengaktifkannya pada LXC, tinjau kodenya dan sesuaikan UID PHP-FPM serta kebijakan permission dengan instalasi Anda. Worker berjalan sebagai root tetapi hanya menerima operasi `create_account`; ia memvalidasi username/runtime dan membuat user Linux tanpa login SSH, direktori akun, serta database privat. Worker memakai autentikasi socket lokal MariaDB sebagai root, sehingga MariaDB harus mengizinkan akun root melalui `unix_socket`.

Garis besar pemasangan pada Ubuntu LXC:

```sh
sudo groupadd --system hosting-panel
sudo useradd --system --no-create-home --home-dir /var/lib/hosting-panel --shell /usr/sbin/nologin --gid hosting-panel hosting-panel
sudo install -d -o root -g root -m 0711 /srv/hosting
sudo install -o root -g root -m 0755 provisioner/worker.py /usr/local/libexec/hosting-provisioner.py
```

Jalankan PHP-FPM panel sebagai user khusus `hosting-panel` (bukan `www-data` yang juga menjalankan Nginx); pool tersebut memakai group `hosting-panel`. Ambil UID-nya dengan `id -u hosting-panel`, lalu buat `/etc/default/hosting-provisioner` milik root mode `0600` dengan isi `PROVISIONER_ALLOWED_UID=<UID tersebut>`. Salin `provisioner/hosting-provisioner.service` ke `/etc/systemd/system/`, lalu jalankan `systemctl daemon-reload && systemctl enable --now hosting-provisioner`. Pastikan MariaDB root memakai autentikasi socket lokal. Setelah itu, pasang dependensi Laravel dan jalankan migrasi sebelum mencoba membuat akun.

Worker saat ini menyiapkan Linux user, direktori, database, konfigurasi Nginx, dan (untuk runtime PHP) pool PHP-FPM. Status `provisioned` belum menjamin situs dapat diakses sampai DNS wildcard dan konfigurasi Tunnel diarahkan ke `http://127.0.0.1:8000`.

Contoh konfigurasi Tunnel tersedia di `provisioner/cloudflared-config.yml.example`. Gabungkan ingress wildcard `*.tkj-smkn1abang.my.id` ke konfigurasi tunnel Anda, ganti domain dan UUID, validasi dengan `cloudflared tunnel ingress validate`, lalu arahkan wildcard DNS ke tunnel. Pastikan rule khusus panel yang mungkin sudah ada ditempatkan sebelum rule wildcard.

Cloudflare `cloudflared` memakai rule ingress hostname wildcard untuk meneruskan subdomain ke layanan lokal, dan konfigurasi ingress harus berakhir dengan rule catch-all. Ikuti [panduan Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/configuration-file/) untuk menggabungkan konfigurasi dengan tunnel yang sudah ada.

## Produksi

Atur `APP_ENV=production`, `APP_DEBUG=false`, HTTPS, `SESSION_SECURE_COOKIE=true`, database MariaDB, backup, permission file, dan secret yang berbeda dari development. Sebelum akun hosting dibuka untuk pengguna umum, implementasikan dan tinjau isolasi file, proses, database, terminal, serta pembatasan resource per user di dalam batas total LXC.
