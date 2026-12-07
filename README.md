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

## Instal otomatis 1 perintah (lintas distro Linux)

Untuk server/VPS/LXC baru (Debian/Ubuntu, RHEL/Rocky/Alma/Fedora, Arch/Manjaro, atau openSUSE/SLES), cukup jalankan satu perintah sebagai root:

```sh
./scripts/setup-server.sh --domain DOMAIN_ANDA
```

Skrip `scripts/setup-server.sh` otomatis menjalankan `scripts/install-dependencies.sh`, membuat user `hosting-panel` & database MariaDB, menghasilkan `.env` produksi, build Laravel + Vite, memasang **phpMyAdmin 5.2+ resmi** lengkap dengan Dual-Login SSO, membuat pool PHP-FPM & vhost Nginx sesuai layout distro, memasang `hosting-provisioner.service`, membuat admin pertama, lalu menjalankan `scripts/healthcheck.sh`.

Skrip operasional lain yang tersedia di `scripts/`:
- `./scripts/install-dependencies.sh` — hanya memasang paket sistem & multi-versi PHP/Node.js.
- `./scripts/setup-node.sh` — memasang VPS khusus Worker Node (Nginx, PHP/Node, MariaDB, phpMyAdmin SSO, `hosting-node-agent.service`) untuk arsitektur Multi-VPS.
- `./scripts/ansible-deploy.sh` — otomatisasi deployment & update lintas VPS dari VPS Master menggunakan Ansible (`deploy/ansible/`).
- `./scripts/update-app.sh` — memperbarui aplikasi produksi secara aman (sync source, Composer/Vite, migrasi, pulihkan ACL, sinkronkan `worker.py`, reload service).
- `./scripts/healthcheck.sh` — memeriksa kesehatan seluruh layanan, socket provisioner, MariaDB, ACL, SELinux, dan endpoint Nginx/phpMyAdmin.

Panduan deployment berdasarkan arsitektur yang dipilih:
- [panduan-arsitektur-deploy.md](panduan-arsitektur-deploy.md) — perbandingan & ringkasan seluruh opsi deployment.
- [panduan-1-vps-1-domain.md](panduan-1-vps-1-domain.md) — panduan langsung **1 VPS, 1 Domain**.
- [panduan-1-vps-banyak-domain.md](panduan-1-vps-banyak-domain.md) — panduan langsung **1 VPS, Banyak Domain**.
- [panduan-multi-vps-ansible.md](panduan-multi-vps-ansible.md) — panduan langsung **1 Master + Banyak VPS (Setiap VPS 1 Domain)** dengan otomatisasi Ansible + WireGuard/Tailscale.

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
- **Log Viewer** (`/akun/logs`): pantau **PHP Error Log**, **Cron Job Log**, dan **Node.js App Log** (`journalctl`) dengan filter teks, auto-refresh, salin, dan tombol bersihkan log.
- **Kuota Disk & Penangguhan Akun (Suspend/Unsuspend)**: admin dapat mengatur kuota disk/domain/database per akun, memantau pemakaian disk real-time (file `public_html` + database MariaDB) dengan penegakan kuota otomatis di File Manager, serta menangguhkan/mengaktifkan kembali akun di level sistem (halaman 503 Nginx, menghentikan Node.js & cron job, dan memblokir sesi portal).
- **Web Terminal Terisolasi** (`/akun/terminal`): jalankan `composer install/update`, `npm install`, `npm run build`, `php artisan migrate`, `git`, dan perintah CLI lainnya sebagai user Linux masing-masing (dibatasi di dalam `public_html`, `ulimit`, dan timeout 180 detik).
- Jangan memberi proses web Laravel akses root. Worker (`provisioner/worker.py`) hanya menerima operasi tervalidasi melalui Unix socket dengan pemeriksaan `SO_PEERCRED`.

Untuk deployment di VPS/LXC baru (termasuk Nginx, phpMyAdmin Dual-Login, & Cloudflare Tunnel):
- **Instalasi Otomatis (Disarankan):** [panduan-instalasi-otomatis.md](panduan-instalasi-otomatis.md)
- **Instalasi Manual (Langkah demi Langkah):** [panduan-instalasi.md](panduan-instalasi.md)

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
