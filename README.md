# Hosting Panel

Fondasi panel hosting multi-pengguna dengan Laravel, Vue, dan Inertia. Rancangan deployment saat ini menggunakan satu LXC Ubuntu di Proxmox: semua akun Linux berbagi batas total CPU/RAM LXC.

## Kebutuhan

- PHP 8.3+ dengan ekstensi Laravel yang diperlukan (PDO SQLite untuk pengembangan; PDO MySQL untuk produksi)
- Composer
- Node.js dan npm
- Ubuntu LXC untuk deployment; jangan gunakan environment produksi untuk pengembangan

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
- Website belum dipublikasikan: reverse proxy, pool PHP-FPM, runtime Node.js, file manager, dan terminal belum dihubungkan.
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

Worker saat ini menyiapkan Linux user dan database. Ia belum membuat virtual host atau menjalankan PHP-FPM/Node.js untuk situs; status `provisioned` berarti identitas dan database tersedia, bukan bahwa website sudah publik.

## Produksi

Atur `APP_ENV=production`, `APP_DEBUG=false`, HTTPS, `SESSION_SECURE_COOKIE=true`, database MariaDB, backup, permission file, dan secret yang berbeda dari development. Sebelum akun hosting dibuka untuk pengguna umum, implementasikan dan tinjau isolasi file, proses, database, terminal, serta pembatasan resource per user di dalam batas total LXC.
