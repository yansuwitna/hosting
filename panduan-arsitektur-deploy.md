# Panduan Pilihan Arsitektur & Otomatisasi Deployment (Single VPS vs Multi-VPS + Ansible)

Panduan ini menyediakan **3 versi deployment yang dapat dipilih** sesuai skala kebutuhan Anda, lengkap dengan **otomatisasi lintas VPS dari VPS Master menggunakan Ansible + WireGuard/Tailscale**.

> **Panduan terpisah per skenario (langsung siap pakai):**
> - **[Panduan 1 VPS, 1 Domain](panduan-1-vps-1-domain.md)**
> - **[Panduan 1 VPS, Banyak Domain](panduan-1-vps-banyak-domain.md)**
> - **[Panduan 1 Master + Banyak VPS (Setiap VPS 1 Domain) dengan Ansible](panduan-multi-vps-ansible.md)**

---

## 1. Perbandingan 3 Versi Deployment

| Versi | Topologi | Cocok Untuk | Kelebihan | Perintah Otomatis |
| :--- | :--- | :--- | :--- | :--- |
| **Versi 1** | **1 VPS, 1 Domain** | Lab/kelas kecil, 10–40 akun, 1 root domain (`domain1.my.id`) | Paling murah, paling simpel, 100% langsung siap pakai | `./scripts/setup-server.sh --domain domain1.my.id` |
| **Versi 2** | **1 VPS, Banyak Domain** | 1 VPS spesifikasi sedang/besar (4–8 vCPU, 8–16 GB RAM) untuk banyak jurusan/proyek (`domain1.my.id`, `domain2.my.id`, `domain3.my.id`) | Hemat biaya VPS; Nginx + PHP-FPM `ondemand` sangat hemat RAM; semua domain langsung muncul di dropdown panel | `./scripts/setup-server.sh --domain domain1.my.id --root-domains domain1.my.id,domain2.my.id,domain3.my.id` |
| **Versi 3** | **Banyak VPS (Master + 1 VPS per Domain)** | Skala besar & isolasi tinggi: **VPS 1** Panel Master, **VPS 2** `domain1.my.id`, **VPS 3** `domain2.my.id` (bisa terus tambah VPS 4, 5, …) | Panel aman jika 1 node hosting overload; mudah *scale-out*; dikelola terpusat via **Ansible** | `./scripts/ansible-deploy.sh cluster` |

### Mengapa Ansible (+ WireGuard/Tailscale) Dipilih untuk Otomatisasi Multi-VPS?
Dibanding menulis skrip SSH manual atau memakai orkestrator berat seperti Kubernetes untuk hosting shared Linux:
1. **Agentless (cukup SSH + Python 3):** VPS 2, VPS 3, dst. tidak perlu dipasang agen khusus sebelum dikelola dari VPS Master.
2. **Idempoten & Deklaratif:** Menambah VPS 4 (`domain3.my.id`) cukup menambah 5 baris di `inventory.yml` lalu jalankan ulang playbook — VPS 1, 2, dan 3 yang sudah terpasang tidak akan rusak.
3. **Lintas Distro Linux:** Dipadukan dengan `scripts/setup-server.sh` & `scripts/setup-node.sh`, VPS 1 bisa Ubuntu, VPS 2 Debian, VPS 3 Rocky Linux/AlmaLinux/Arch/openSUSE dan tetap terkonfigurasi seragam.
4. **Komunikasi Privat Terenkripsi:** Port agent (`8443`) **hanya di-bind ke IP privat WireGuard/Tailscale** (`10.88.0.x`), bukan ke IP publik, dan dilindungi `Authorization: Bearer <token>` (minimal 32 karakter).

---

## 2. Versi 1 — 1 VPS, 1 Domain

Semua komponen (Panel Laravel, Worker Provisioning lokal via Unix socket, Nginx, PHP-FPM multi-versi, Node.js multi-versi, MariaDB, dan phpMyAdmin 5.2+ Dual-Login) berjalan pada **1 VPS** untuk **1 root domain** (contoh: `domain1.my.id`).

```mermaid
flowchart LR
    User["Pengguna / Admin"] --> CF["Cloudflare Tunnel"]
    CF -->|"domain1.my.id, *.domain1.my.id, db.domain1.my.id"| VPS1["VPS 1: Panel + Hosting + MariaDB + phpMyAdmin"]
```

### Cara A — Langsung di VPS (1 Perintah)
```sh
cd /var/www/html
./scripts/setup-server.sh --domain domain1.my.id
```

### Cara B — Otomatis via Ansible (dari laptop atau VPS control)
1. Siapkan inventory:
   ```sh
   ./scripts/ansible-deploy.sh init
   nano deploy/ansible/inventory.yml
   ```
2. Pada blok `single_vps`, isi 1 domain:
   ```yaml
   single_vps:
     hosts:
       vps_utama:
         ansible_host: 203.0.113.10   # atau 127.0.0.1 + ansible_connection: local
         ansible_user: root
         panel_domain: domain1.my.id
         root_domains: "domain1.my.id"
   ```
3. Jalankan deployment otomatis:
   ```sh
   ./scripts/ansible-deploy.sh single
   ```

### Konfigurasi Cloudflare Tunnel (Versi 1)
```yaml
# /etc/cloudflared/config.yml di VPS 1
tunnel: UUID_TUNNEL_VPS1
credentials-file: /etc/cloudflared/UUID_TUNNEL_VPS1.json

ingress:
  - hostname: domain1.my.id
    service: http://127.0.0.1:8000
  - hostname: "*.domain1.my.id"
    service: http://127.0.0.1:8000
  - service: http_status:404
```
Route DNS:
```sh
cloudflared tunnel route dns hosting-vps1 domain1.my.id
cloudflared tunnel route dns hosting-vps1 '*.domain1.my.id'
```

---

## 3. Versi 2 — 1 VPS, Banyak Domain

Cocok jika Anda punya 1 VPS yang cukup lega dan ingin menyediakan beberapa pilihan domain root sekaligus (misalnya `domain1.my.id`, `domain2.my.id`, `domain3.my.id`) dalam satu panel. Pengguna tinggal memilih domain tujuan dari dropdown saat membuat subdomain.

```mermaid
flowchart LR
    User["Pengguna / Admin"] --> CF["Cloudflare Tunnel (1 Tunnel, Multi-Domain)"]
    CF -->|"*.domain1.my.id"| VPS1["VPS 1: Panel + Multi-Domain Hosting + MariaDB"]
    CF -->|"*.domain2.my.id"| VPS1
    CF -->|"*.domain3.my.id"| VPS1
```

> **Catatan Resource:** Banyak domain di 1 VPS **tidak** membebani RAM selama PHP-FPM memakai `pm = ondemand` (default proyek ini). Yang perlu diperhatikan adalah jumlah **aplikasi Node.js aktif** (~50–150 MB RAM/app) dan total **kuota disk** per user.

### Cara A — Instalasi Baru (1 Perintah)
```sh
cd /var/www/html
./scripts/setup-server.sh \
  --domain domain1.my.id \
  --root-domains "domain1.my.id,domain2.my.id,domain3.my.id"
```

### Cara B — Otomatis via Ansible
Pada `deploy/ansible/inventory.yml`, isi beberapa domain dipisah koma di `root_domains`:
```yaml
single_vps:
  hosts:
    vps_utama:
      ansible_host: 203.0.113.10
      ansible_user: root
      panel_domain: domain1.my.id
      root_domains: "domain1.my.id,domain2.my.id,domain3.my.id"
```
Lalu jalankan:
```sh
./scripts/ansible-deploy.sh single
```

### Menambah Domain Baru di VPS yang Sudah Berjalan (Tanpa Reinstall)
1. Tambahkan domain baru ke `HOSTING_ROOT_DOMAINS` di `/var/www/html/.env`:
   ```dotenv
   HOSTING_ROOT_DOMAINS=domain1.my.id,domain2.my.id,domain3.my.id
   ```
2. Bersihkan cache config Laravel (tidak perlu ubah `worker.py` karena worker otomatis membaca `HOSTING_ROOT_DOMAINS` dari `.env`):
   ```sh
   sudo -u hosting-panel php /var/www/html/artisan config:clear
   ```
3. Tambahkan ingress & DNS wildcard domain baru ke Cloudflare Tunnel VPS 1:
   ```yaml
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
   ```sh
   cloudflared tunnel route dns hosting-vps1 '*.domain2.my.id'
   cloudflared tunnel route dns hosting-vps1 '*.domain3.my.id'
   cloudflared tunnel ingress validate && systemctl restart cloudflared
   ```

---

## 4. Versi 3 — Banyak VPS (VPS 1 Master + VPS 2 `domain1.my.id` + VPS 3 `domain2.my.id`)

Pada arsitektur ini:
- **VPS 1 (`master`)**: Menjalankan Panel Hosting (cukup 1–2 vCPU, 2 GB RAM) + menjadi **Ansible Control Node** untuk mengonfigurasi VPS lain.
- **VPS 2 (`worker_node`)**: Server hosting khusus `domain1.my.id` (Nginx, PHP-FPM, Node.js, MariaDB lokal, phpMyAdmin `db.domain1.my.id`, dan `hosting-node-agent.service`).
- **VPS 3 (`worker_node`)**: Server hosting khusus `domain2.my.id` (Nginx, PHP-FPM, Node.js, MariaDB lokal, phpMyAdmin `db.domain2.my.id`, dan `hosting-node-agent.service`).
- *(Fleksibel: jika suatu saat VPS 2 ingin melayani 2 domain sekaligus, cukup isi `node_root_domains: "domain1.my.id,domain1b.my.id"` di inventory.)*

```mermaid
flowchart TD
    User["Pengguna / Admin"] --> CF["Cloudflare DNS & Tunnels"]
    CF -->|"panel.utama.my.id"| VPS1["VPS 1: Master Panel + Ansible"]
    CF -->|"*.domain1.my.id & db.domain1.my.id"| VPS2["VPS 2: Worker Node 1 (domain1.my.id)"]
    CF -->|"*.domain2.my.id & db.domain2.my.id"| VPS3["VPS 3: Worker Node 2 (domain2.my.id)"]

    VPS1 -->|"WireGuard 10.88.0.1 -> 10.88.0.2:8443 (Bearer Token)"| VPS2
    VPS1 -->|"WireGuard 10.88.0.1 -> 10.88.0.3:8443 (Bearer Token)"| VPS3
```

### Langkah 4.1 — Siapkan Akses SSH dari VPS 1 Master ke VPS 2 & VPS 3
Jalankan di **VPS 1 (Master)** sebagai `root`:
```sh
ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519
ssh-copy-id root@IP_VPS2
ssh-copy-id root@IP_VPS3

# Pastikan login tanpa password berhasil:
ssh root@IP_VPS2 'hostname && cat /etc/os-release | head -n 2'
ssh root@IP_VPS3 'hostname && cat /etc/os-release | head -n 2'
```

> **Firewall / Jaringan Privat:**
> - Jika memakai **WireGuard otomatis** (`enable_wireguard: true`): pastikan port **UDP 51820** terbuka antar VPS 1, VPS 2, dan VPS 3.
> - Jika VPS berada di balik NAT / Proxmox tanpa IP publik langsung: pasang **Tailscale** di VPS 1, 2, 3, set `enable_wireguard: false` di `inventory.yml`, lalu isi `private_ip` dengan IP Tailscale (`100.x.y.z`) masing-masing VPS!

### Langkah 4.2 — Konfigurasi `deploy/ansible/inventory.yml` di VPS 1 Master
```sh
cd /var/www/html
./scripts/ansible-deploy.sh init
python3 -c 'import secrets; print(secrets.token_hex(32))'
nano deploy/ansible/inventory.yml
```
Sesuaikan bagian `vars`, `master`, dan `worker_nodes`:
```yaml
all:
  vars:
    local_repo_path: /var/www/html
    remote_repo_path: /var/www/html
    app_dir: /var/www/html
    php_default_version: "8.3"
    enable_wireguard: true          # false jika memakai Tailscale / private LAN
    cluster_agent_token: "TEMPEL_TOKEN_64_HEX_HASIL_PYTHON_DI_ATAS"

  children:
    master:
      hosts:
        vps1_panel:
          ansible_host: 127.0.0.1
          ansible_connection: local
          ansible_user: root
          public_ip: 203.0.113.10
          private_ip: 10.88.0.1
          panel_domain: panel.utama.my.id
          root_domains: "domain1.my.id,domain2.my.id"

    worker_nodes:
      hosts:
        vps2_domain1:
          ansible_host: 203.0.113.20
          ansible_user: root
          public_ip: 203.0.113.20
          private_ip: 10.88.0.2
          agent_port: 8443
          node_domain: domain1.my.id
          node_root_domains: "domain1.my.id"

        vps3_domain2:
          ansible_host: 203.0.113.30
          ansible_user: root
          public_ip: 203.0.113.30
          private_ip: 10.88.0.3
          agent_port: 8443
          node_domain: domain2.my.id
          node_root_domains: "domain2.my.id"
```

### Langkah 4.3 — Jalankan Otomatisasi Cluster dari VPS 1 Master
```sh
./scripts/ansible-deploy.sh cluster
```

Perintah tersebut otomatis menjalankan 4 tahap di seluruh VPS secara paralel & idempoten:
1. **Tahap 1 (WireGuard Mesh):** Memasang `wireguard-tools`, generate key unik tiap VPS, menulis `/etc/wireguard/wg0.conf`, dan mengaktifkan `wg-quick@wg0`.
2. **Tahap 2 (VPS 1 Master):** Menjalankan `setup-server.sh` pada VPS 1 dan menyimpan peta cluster ke `/etc/hosting-panel/nodes.json` (mode `0640`, `root:hosting-panel`).
3. **Tahap 3 (VPS 2 & VPS 3 Worker Nodes):** Menyinkronkan repository lalu menjalankan `scripts/setup-node.sh` pada tiap worker untuk memasang Nginx, PHP-FPM multi-versi, Node.js multi-versi, MariaDB, phpMyAdmin 5.2+ (SSO terhubung ke `https://panel.utama.my.id`), dan `hosting-node-agent.service` pada `http://<private_ip>:8443`.
4. **Tahap 4 (Verifikasi End-to-End):** Dari VPS 1 Master, memanggil `GET http://10.88.0.2:8443/health` dan `GET http://10.88.0.3:8443/health` untuk membuktikan koneksi Master $\rightarrow$ Worker, OS, versi PHP, dan versi Node.js di setiap VPS aktif.

### Langkah 4.4 — Hubungkan Cloudflare Tunnel di Masing-Masing VPS
- **Di VPS 1 (Master):** route `panel.utama.my.id` $\rightarrow$ `http://127.0.0.1:8000`
- **Di VPS 2 (Worker 1):** route `domain1.my.id` dan `*.domain1.my.id` (mencakup `db.domain1.my.id`) $\rightarrow$ `http://127.0.0.1:8000`
- **Di VPS 3 (Worker 2):** route `domain2.my.id` dan `*.domain2.my.id` (mencakup `db.domain2.my.id`) $\rightarrow$ `http://127.0.0.1:8000`

### Menambah VPS 4 (`domain3.my.id`) di Masa Depan
Cukup tambahkan 1 blok host baru di bawah `worker_nodes` pada `deploy/ansible/inventory.yml` (mis. `vps4_domain3`, `private_ip: 10.88.0.4`, `node_domain: domain3.my.id`), tambahkan `domain3.my.id` ke `root_domains` Master, lalu jalankan kembali:
```sh
./scripts/ansible-deploy.sh cluster
```

---

## 5. Perawatan Terpusat dari VPS Master (Berlaku untuk Semua Versi)

- **Update kode aplikasi & worker di semua VPS sekaligus:**
  ```sh
  ./scripts/ansible-deploy.sh update
  ```
- **Healthcheck serentak seluruh VPS (Master + semua Worker Nodes):**
  ```sh
  ./scripts/ansible-deploy.sh healthcheck
  ```
- **Uji manual Remote Node Agent dari VPS Master:**
  ```sh
  curl -s -H "Authorization: Bearer TOKEN_ANDA" http://10.88.0.2:8443/health | python3 -m json.tool
  ```

---

## 6. Catatan Status Integrasi UI Multi-Node di Panel Laravel

- **Versi 1 (1 VPS, 1 Domain)** dan **Versi 2 (1 VPS, Banyak Domain)** sudah **100% berjalan penuh** di UI Panel Laravel, File Manager, Database, phpMyAdmin, Terminal, Cron, dan Log Viewer saat ini.
- **Versi 3 (Banyak VPS — Master + Worker Nodes):**
  - Infrastruktur lintas VPS sudah **siap pakai & terotomatisasi penuh** (`scripts/setup-node.sh`, `provisioner/worker.py` mode Remote HTTP Agent `/health`, `/rpc`, `/stream`, `hosting-node-agent.service`, WireGuard mesh, `/etc/hosting-panel/nodes.json`, dan seluruh playbook Ansible di `deploy/ansible/`).
  - Untuk membuat klik di UI Panel VPS 1 (buat domain/database/File Manager/Terminal) otomatis merutekan request berdasarkan domain ke HTTP Agent VPS 2 atau VPS 3 (membaca `nodes.json` / tabel `tbl_nodes`), tahap berikutnya adalah menambahkan **HTTP Multi-Node Router di `HostingProvisioner.php` + Remote File Manager adapter** di Laravel.
