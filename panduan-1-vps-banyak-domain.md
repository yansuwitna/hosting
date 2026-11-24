# Panduan Instalasi: 1 VPS, Banyak Domain

Panduan ini khusus untuk memasang **Hosting Panel** pada **1 VPS / LXC** yang melayani **beberapa root domain sekaligus** (contoh: `domain1.my.id`, `domain2.my.id`, `domain3.my.id`). Pengguna hosting dapat memilih root domain dari dropdown saat membuat subdomain baru.

```mermaid
flowchart LR
    User["Pengguna / Admin"] --> CF["Cloudflare Tunnel (Multi-Domain)"]
    CF -->|"domain1.my.id & *.domain1.my.id"| VPS["VPS 1 (127.0.0.1:8000)"]
    CF -->|"*.domain2.my.id"| VPS
    CF -->|"*.domain3.my.id"| VPS
```

> **Catatan Resource:** Banyak nama domain di Nginx hampir tidak memakan RAM (~20 MB), dan PHP-FPM memakai `pm = ondemand` (situs idle = 0 MB RAM). Yang perlu dijaga di 1 VPS adalah jumlah **aplikasi Node.js aktif** (~50–150 MB/app) dan total **kuota disk** per akun (dapat diatur di menu Admin → Data Pengguna).

---

## 1. Prasyarat
- **1 VPS / LXC Linux** berbasis `systemd` (Debian/Ubuntu, RHEL/Rocky/Alma/Fedora, Arch, atau openSUSE).
  - Spesifikasi disarankan: **4 vCPU, 4–8 GB RAM, 40+ GB Disk**.
- **Beberapa domain aktif di Cloudflare** (contoh: `domain1.my.id`, `domain2.my.id`, `domain3.my.id`).
  - Pilih **1 domain utama** untuk alamat Panel & phpMyAdmin (misal: `domain1.my.id` & `db.domain1.my.id`).
- Akses **`root`** ke VPS.

---

## 2. Siapkan Kode di VPS
```sh
git clone URL_REPO_ANDA /var/www/html
cd /var/www/html
```

---

## 3. Instalasi Otomatis (Pilih Cara A atau Cara B)

### Cara A — 1 Perintah Langsung di VPS
Masukkan domain utama pada `--domain`, dan daftar **semua root domain** (dipisah koma tanpa spasi) pada `--root-domains`:
```sh
cd /var/www/html
./scripts/setup-server.sh \
  --domain domain1.my.id \
  --root-domains "domain1.my.id,domain2.my.id,domain3.my.id"
```

### Cara B — Otomatis via Ansible
1. Salin & edit inventory:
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
         root_domains: "domain1.my.id,domain2.my.id,domain3.my.id"
   ```
3. Jalankan:
   ```sh
   ./scripts/ansible-deploy.sh single
   ```

---

## 4. Buat Akun Admin Pertama (Jika Belum Dibuat)
```sh
sudo -u hosting-panel bash -c \
  'cd /var/www/html && php artisan hosting:create-admin admin "Administrator" admin@domain1.my.id'
```

---

## 5. Hubungkan Semua Domain ke Cloudflare Tunnel (1 Tunnel)
1. Login & buat 1 tunnel di VPS:
   ```sh
   cloudflared tunnel login
   cloudflared tunnel create hosting-multi
   cloudflared tunnel list
   ```
   *(Jika domain2 & domain3 berada di akun Cloudflare yang sama, satu tunnel bisa melayani semua domain. Pastikan saat `cloudflared tunnel login` atau di Dashboard Cloudflare, DNS CNAME `*` tiap domain diarahkan ke `<UUID_TUNNEL>.cfargotunnel.com`.)*
2. Salin kredensial:
   ```sh
   install -d -o root -g root -m 0700 /etc/cloudflared
   install -o root -g root -m 0600 /root/.cloudflared/UUID_TUNNEL.json /etc/cloudflared/UUID_TUNNEL.json
   ```
3. Route DNS untuk **semua** domain:
   ```sh
   cloudflared tunnel route dns hosting-multi domain1.my.id
   cloudflared tunnel route dns hosting-multi '*.domain1.my.id'
   cloudflared tunnel route dns hosting-multi '*.domain2.my.id'
   cloudflared tunnel route dns hosting-multi '*.domain3.my.id'
   ```
   *(Jika domain berbeda zone tidak otomatis dibuat lewat CLI, tambahkan record `CNAME` nama `*` target `<UUID_TUNNEL>.cfargotunnel.com` dengan Proxy aktif di Cloudflare Dashboard masing-masing domain.)*
4. Buat `/etc/cloudflared/config.yml`:
   ```yaml
   tunnel: UUID_TUNNEL
   credentials-file: /etc/cloudflared/UUID_TUNNEL.json

   ingress:
     - hostname: domain1.my.id
       service: http://127.0.0.1:8000
     - hostname: "*.domain1.my.id"
       service: http://127.0.0.1:8000
     - hostname: "*.domain2.my.id"
       service: http://127.0.0.1:8000
     - hostname: "*.domain3.my.id"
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

---

## 6. Menambah Domain ke-4, ke-5, dst. Tanpa Reinstall
Jika suatu saat Anda membeli domain baru (misal `domain4.my.id`), cukup lakukan 3 langkah ini:
1. Edit `/var/www/html/.env` dan tambahkan domain baru ke `HOSTING_ROOT_DOMAINS`:
   ```dotenv
   HOSTING_ROOT_DOMAINS=domain1.my.id,domain2.my.id,domain3.my.id,domain4.my.id
   ```
2. Bersihkan cache konfigurasi Laravel (worker otomatis membaca `.env` yang sama, tidak perlu edit `worker.py`):
   ```sh
   sudo -u hosting-panel php /var/www/html/artisan config:clear
   ```
3. Tambahkan `- hostname: "*.domain4.my.id"` ke `/etc/cloudflared/config.yml`, buat DNS wildcard `*.domain4.my.id` ke tunnel, lalu jalankan:
   ```sh
   cloudflared tunnel ingress validate && systemctl restart cloudflared
   ```

---

## 7. Verifikasi & Perawatan
- Cek kesehatan server:
  ```sh
  /var/www/html/scripts/healthcheck.sh --app-dir /var/www/html
  ```
- Uji domain baru di portal pengguna (`https://domain1.my.id/akun/domains`) — dropdown root domain akan langsung menampilkan seluruh domain di `HOSTING_ROOT_DOMAINS`.
- Update kode aplikasi ke depan:
  ```sh
  cd /var/www/html && ./scripts/update-app.sh --git-pull
  ```
