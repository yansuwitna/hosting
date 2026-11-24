# Panduan Instalasi: 1 VPS, 1 Domain

Panduan ini khusus untuk memasang **Hosting Panel** pada **1 VPS / LXC** dengan **1 domain utama** (contoh: `domain1.my.id`). Semua layanan (Panel Laravel, Worker Provisioning lokal, Nginx, PHP-FPM multi-versi, Node.js multi-versi, MariaDB, dan phpMyAdmin Dual-Login) berjalan di satu server.

```mermaid
flowchart LR
    User["Pengguna / Admin"] --> CF["Cloudflare Tunnel"]
    CF -->|"domain1.my.id (Panel)"| VPS["VPS 1 (127.0.0.1:8000)"]
    CF -->|"db.domain1.my.id (phpMyAdmin)"| VPS
    CF -->|"*.domain1.my.id (Website User)"| VPS
```

---

## 1. Prasyarat
- **1 VPS / LXC Linux** berbasis `systemd` (`x86_64`/`amd64` atau `aarch64`/`arm64`):
  - Debian 11/12/13+, Ubuntu 20.04/22.04/24.04/26.04+, RHEL/Rocky/Alma/CentOS/Oracle/Fedora, Arch/Manjaro, atau openSUSE/SLES.
  - Spesifikasi minimum disarankan: **2 vCPU, 2–4 GB RAM, 20 GB Disk**.
- **1 Domain aktif di Cloudflare** (contoh: `domain1.my.id`).
- Akses **`root`** ke VPS.

---

## 2. Siapkan Kode di VPS
Masuk ke VPS sebagai `root`, lalu letakkan source kode proyek di `/var/www/html`:
```sh
git clone URL_REPO_ANDA /var/www/html
cd /var/www/html
```

---

## 3. Instalasi Otomatis (Pilih Cara A atau Cara B)

### Cara A — 1 Perintah Langsung di VPS *(Paling Cepat)*
Ganti `domain1.my.id` dengan domain Anda:
```sh
cd /var/www/html
./scripts/setup-server.sh --domain domain1.my.id
```
Skrip ini otomatis:
1. Mendeteksi distro Linux & memasang Nginx, PHP-FPM (8.1–8.4), Node.js (20/22/24 LTS), Composer 2, MariaDB, `cloudflared`, `acl`, `cron`, dan SELinux boolean (jika RHEL/Fedora).
2. Membuat user layanan `hosting-panel`, database MariaDB + password acak kuat, dan `.env` produksi di `/var/www/html`.
3. Memasang **phpMyAdmin 5.2+ resmi** di `/usr/share/phpmyadmin` lengkap dengan Dual-Login (Manual + Panel SSO).
4. Membuat pool PHP-FPM (`hosting-panel` & `hosting-phpmyadmin`), vhost Nginx, memasang worker `hosting-provisioner.service`, menawarkan pembuatan admin pertama, lalu menjalankan healthcheck.

### Cara B — Otomatis dari Komputer/Master via Ansible
1. Salin inventory:
   ```sh
   ./scripts/ansible-deploy.sh init
   nano deploy/ansible/inventory.yml
   ```
2. Atur bagian `single_vps`:
   ```yaml
   single_vps:
     hosts:
       vps_utama:
         ansible_host: IP_VPS_ANDA
         ansible_user: root
         panel_domain: domain1.my.id
         root_domains: "domain1.my.id"
   ```
3. Jalankan:
   ```sh
   ./scripts/ansible-deploy.sh single
   ```

---

## 4. Buat Akun Admin Pertama (Jika Belum Dibuat di Langkah 3)
```sh
sudo -u hosting-panel bash -c \
  'cd /var/www/html && php artisan hosting:create-admin admin "Administrator" admin@domain1.my.id'
```
Masukkan password minimal 12 karakter saat diminta.

---

## 5. Hubungkan Domain ke Internet

### Opsi A — Menggunakan Cloudflare Tunnel *(Direkomendasikan, tidak perlu buka port 80/443)*
1. Login & buat tunnel di VPS:
   ```sh
   cloudflared tunnel login
   cloudflared tunnel create hosting-vps1
   cloudflared tunnel list
   ```
2. Salin file kredensial (`UUID_TUNNEL` dari output `tunnel list`):
   ```sh
   install -d -o root -g root -m 0700 /etc/cloudflared
   install -o root -g root -m 0600 /root/.cloudflared/UUID_TUNNEL.json /etc/cloudflared/UUID_TUNNEL.json
   ```
3. Arahkan DNS domain utama & wildcard ke tunnel:
   ```sh
   cloudflared tunnel route dns hosting-vps1 domain1.my.id
   cloudflared tunnel route dns hosting-vps1 '*.domain1.my.id'
   ```
4. Buat `/etc/cloudflared/config.yml`:
   ```yaml
   tunnel: UUID_TUNNEL
   credentials-file: /etc/cloudflared/UUID_TUNNEL.json

   ingress:
     - hostname: domain1.my.id
       service: http://127.0.0.1:8000
     - hostname: "*.domain1.my.id"
       service: http://127.0.0.1:8000
     - service: http_status:404
   ```
5. Validasi & aktifkan service:
   ```sh
   chmod 0600 /etc/cloudflared/config.yml
   cloudflared tunnel ingress validate
   cloudflared service install
   systemctl enable --now cloudflared
   ```

### Opsi B — VPS Ber-IP Publik Langsung (Tanpa Cloudflare Tunnel)
1. Buat DNS `A` record `@` (`domain1.my.id`) dan `*` (`*.domain1.my.id`) ke IP publik VPS.
2. Pasang reverse proxy HTTPS (Nginx/Certbot wildcard SSL pada port `443`) yang meneruskan seluruh request (`proxy_pass http://127.0.0.1:8000;`) dengan header `Host`, `X-Real-IP`, `X-Forwarded-For`, dan `X-Forwarded-Proto https`.

---

## 6. Verifikasi & Uji Coba
Jalankan healthcheck otomatis:
```sh
/var/www/html/scripts/healthcheck.sh --app-dir /var/www/html
```
Pastikan hasilnya `0 FAIL`. Lalu buka di browser:
- **Panel Admin & Portal:** `https://domain1.my.id/login`
- **phpMyAdmin Login Manual:** `https://db.domain1.my.id`

---

## 7. Perawatan & Update Kode
Setiap kali ada pembaruan kode proyek:
```sh
cd /var/www/html
./scripts/update-app.sh --git-pull
```
Skrip otomatis menyinkronkan kode, menjalankan Composer/Vite/migrasi, memulihkan ACL `public/build`, memperbarui `worker.py`, merestart layanan, dan menjalankan healthcheck.
