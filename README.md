# Hosting Panel

Fondasi panel hosting multi-pengguna dengan Laravel, Vue, dan Inertia. Rancangan deployment saat ini menggunakan satu LXC Ubuntu di Proxmox: semua akun Linux berbagi batas total CPU/RAM LXC.

## Kebutuhan

- PHP 8.3+ dengan ekstensi Laravel yang diperlukan (PDO SQLite untuk pengembangan; PDO MySQL untuk produksi)
- Composer
- Node.js 24 LTS dan npm
- Ubuntu LXC untuk deployment; jangan gunakan environment produksi untuk pengembangan

## Instal dependensi sistem di Ubuntu 24.04 LXC

Workspace ini berjalan di Ubuntu 24.04 LXC, tetapi sandbox tidak mengizinkan perubahan paket sistem di luar `/root/app`. Karena itu saya tidak dapat menjalankan `apt install` langsung. Setelah meninjau skrip, jalankan sendiri di LXC sebagai root:

```sh
./scripts/install-dependencies.sh
```

Skrip memasang PHP 8.3/FPM dan ekstensi Laravel, Composer, MariaDB, Nginx, `cloudflared`, serta Node.js 24 LTS/npm. Skrip menambahkan repository NodeSource dan Cloudflare yang ditandatangani. Skrip tidak mengubah kredensial atau konfigurasi tunnel Anda.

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
php artisan hosting:create-admin admin@example.com "Administrator"
```

Perintah akan meminta kata sandi secara interaktif. Jangan memasukkan kata sandi melalui argumen shell.

## Status fitur

- Login panel, pembatasan login, dashboard, dan penggantian kata sandi.
- Admin dapat membuat akun panel. Jika worker tersedia, pembuatan user Linux, direktori akun, dan database langsung dijalankan; kredensial awal ditampilkan sekali dan akun wajib mengganti kata sandi panel saat masuk pertama kali.
- Pengguna dapat melihat status website, runtime, document root, serta nama dan username database pada halaman “Website saya”.
- Worker menyiapkan virtual host Nginx untuk situs statis/PHP dan pool PHP-FPM per akun. Situs publik baru berfungsi setelah wildcard Tunnel diarahkan ke Nginx dan file website diunggah.
- File manager, runtime Node.js, dan terminal belum dihubungkan.
- Jangan memberi proses web Laravel akses root. Worker hanya menerima operasi yang diizinkan melalui Unix socket.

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
