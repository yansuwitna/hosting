# Panduan Instalasi Otomatis Hosting Panel

Panduan ini adalah cara tercepat untuk memasang Hosting Panel lengkap beserta Cloudflare Tunnel menggunakan script otomatis (`setup-server.sh` dan `setup-cloudflared.sh`) pada VPS/LXC Linux berbasis `systemd`.

> Jika Anda ingin memahami atau menjalankan setiap langkah secara manual, lihat [panduan-instalasi.md](panduan-instalasi.md).

---

## 1. Prasyarat

- **Server/VPS/LXC Linux berbasis `systemd`** (`x86_64`/`amd64` atau `aarch64`/`arm64`): Ubuntu 20.04–26.04+, Debian 11–13+, RHEL/Rocky/Alma/Fedora, Arch/Manjaro, atau openSUSE/SLES.
- Akses `root`.
- Domain yang dikelola di Cloudflare.

---

## 2. Clone Repository

Masuk sebagai `root`, pasang `git` jika belum ada, lalu clone repository ke `/var/www/html`:

```sh
apt update && apt install -y git   # Debian/Ubuntu (sesuaikan untuk distro lain)
rm -rf /var/www/html
git clone https://github.com/yansuwitna/hosting.git /var/www/html
cd /var/www/html
```

---

## 3. Jalankan Setup Server Otomatis

Jalankan script utama dengan mengganti `DOMAIN_ANDA` (contoh: `tkj-smkn1abang.my.id`):

```sh
chmod +x scripts/*.sh
./scripts/setup-server.sh --domain DOMAIN_ANDA
```

Script ini otomatis memasang dan mengonfigurasi:
- Dependensi sistem, Nginx, MariaDB, PHP multi-versi, Composer, Node.js multi-versi, `cloudflared`.
- User `hosting-panel`, database panel, file `.env`, migrasi Laravel, build frontend.
- VirtualHost Nginx, phpMyAdmin Dual-Login (`db.DOMAIN_ANDA`), dan service `hosting-provisioner`.
- Pembuatan akun admin pertama secara interaktif (password minimal **12 karakter**).

> **Catatan:** Jika pembuatan akun admin dilewati atau gagal (misalnya password kurang dari 12 karakter), buat langsung tanpa mengulang setup:
> ```sh
> sudo -u hosting-panel -H bash -c "cd /var/www/html && php artisan hosting:create-admin 'admin' 'Administrator' 'admin@DOMAIN_ANDA'"
> ```

---

## 4. Hubungkan Cloudflare Tunnel Otomatis

### 4.1 Login dan buat tunnel

```sh
cloudflared tunnel login
cloudflared tunnel create hosting-lxc
```

Jika muncul error `tunnel with name already exists` (tunnel lama masih terdaftar di akun Cloudflare dan tidak dipakai), hapus dulu lalu buat ulang:

```sh
cloudflared tunnel delete hosting-lxc
cloudflared tunnel create hosting-lxc
```

### 4.2 Jalankan script konfigurasi tunnel otomatis

```sh
chmod +x scripts/setup-cloudflared.sh
./scripts/setup-cloudflared.sh DOMAIN_ANDA
```

Script ini otomatis:
- Mendeteksi UUID tunnel `hosting-lxc` dan menyalin file `.json` ke `/etc/cloudflared/`.
- Menambahkan DNS route untuk `DOMAIN_ANDA` dan `*.DOMAIN_ANDA`.
- Membuat `/etc/cloudflared/config.yml` dengan permission `0600`.
- Memvalidasi ingress (`https://DOMAIN_ANDA` dan `https://db.DOMAIN_ANDA`).
- Memasang dan mengaktifkan service systemd `cloudflared`.

*(Jika nama tunnel bukan `hosting-lxc`, tambahkan `--tunnel NAMA_TUNNEL`.)*

---

## 5. Verifikasi

Periksa status semua service:

```sh
systemctl status mariadb nginx hosting-provisioner cloudflared --no-pager
```

Buka di browser:
- Panel Hosting: `https://DOMAIN_ANDA`
- phpMyAdmin: `https://db.DOMAIN_ANDA`
