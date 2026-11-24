# Panduan Instalasi: 1 Master + Banyak VPS (Setiap VPS 1 Domain) dengan Ansible

Panduan ini khusus untuk arsitektur **Multi-VPS Cluster** yang diotomatisasi terpusat dari **VPS 1 (Master)** menggunakan **Ansible** + **WireGuard** (atau **Tailscale**):

- **VPS 1 (`master`):** Panel Kontrol Hosting (`panel.utama.my.id`) + Ansible Control Node.
- **VPS 2 (`worker_node`):** Server hosting khusus **`domain1.my.id`** (file web, Nginx, PHP-FPM, Node.js, MariaDB, phpMyAdmin `db.domain1.my.id`, dan `hosting-node-agent`).
- **VPS 3 (`worker_node`):** Server hosting khusus **`domain2.my.id`** (file web, Nginx, PHP-FPM, Node.js, MariaDB, phpMyAdmin `db.domain2.my.id`, dan `hosting-node-agent`).
- **VPS 4, 5, …:** Dapat ditambahkan kapan saja hanya dengan menambah 1 blok host di `inventory.yml` lalu menjalankan ulang 1 perintah Ansible.

```mermaid
flowchart TD
    User["Pengguna / Admin"] --> CF["Cloudflare DNS & Tunnels"]
    CF -->|"panel.utama.my.id"| VPS1["VPS 1: Master Panel + Ansible (10.88.0.1)"]
    CF -->|"*.domain1.my.id & db.domain1.my.id"| VPS2["VPS 2: Worker Node 1 (10.88.0.2)"]
    CF -->|"*.domain2.my.id & db.domain2.my.id"| VPS3["VPS 3: Worker Node 2 (10.88.0.3)"]

    VPS1 -->|"Private WireGuard / Tailscale :8443 (Bearer Token)"| VPS2
    VPS1 -->|"Private WireGuard / Tailscale :8443 (Bearer Token)"| VPS3
```

---

## 1. Prasyarat
- **Minimal 3 VPS / LXC Linux** berbasis `systemd` (boleh beda distro antar VPS — misalnya VPS 1 Ubuntu 24.04, VPS 2 Debian 12, VPS 3 Rocky Linux 9):
  - **VPS 1 (Master):** minimal 1–2 vCPU, 2 GB RAM, 20 GB Disk.
  - **VPS 2 & VPS 3 (Worker Nodes):** minimal 2–4 vCPU, 4+ GB RAM, 40+ GB Disk.
- **Domain di Cloudflare:**
  - Domain panel: `panel.utama.my.id`
  - Domain Node 1 (VPS 2): `domain1.my.id`
  - Domain Node 2 (VPS 3): `domain2.my.id`
- **Konektivitas jaringan privat antar VPS (pilih salah satu):**
  - **Opsi 1 — WireGuard Otomatis (bawaan playbook):** buka port **UDP `51820`** di firewall VPS 1, VPS 2, dan VPS 3.
  - **Opsi 2 — Tailscale (jika VPS di belakang NAT / Proxmox tanpa IP publik):** pasang Tailscale di ketiga VPS, lalu catat IP `100.x.y.z` masing-masing dan set `enable_wireguard: false` di inventory.
- **Keamanan Port Agent:** JANGAN pernah membuka port `8443` ke internet publik (`0.0.0.0`); playbook otomatis mem-bind agent hanya ke `private_ip` (`10.88.0.x` atau `100.x.y.z`).

---

## 2. Siapkan Repository & SSH Key di VPS 1 (Master)
Semua perintah berikut dijalankan di **VPS 1 (Master)** sebagai `root`:

```sh
git clone URL_REPO_ANDA /var/www/html
cd /var/www/html

# Buat SSH key di VPS Master (lewati jika sudah punya)
ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519

# Salin public key ke VPS 2 dan VPS 3
ssh-copy-id root@IP_PUBLIK_VPS2
ssh-copy-id root@IP_PUBLIK_VPS3

# Verifikasi koneksi SSH tanpa password ke semua worker
ssh root@IP_PUBLIK_VPS2 'hostname && uname -m'
ssh root@IP_PUBLIK_VPS3 'hostname && uname -m'
```

---

## 3. Buat Token Cluster & Isi `deploy/ansible/inventory.yml`
1. Inisialisasi file inventory dan buat token keamanan acak 64 karakter:
   ```sh
   cd /var/www/html
   ./scripts/ansible-deploy.sh init
   python3 -c 'import secrets; print(secrets.token_hex(32))'
   ```
   *(Simpan token yang muncul; file `deploy/ansible/inventory.yml` sudah masuk `.gitignore` sehingga tidak ikut ter-commit ke Git.)*

2. Edit `deploy/ansible/inventory.yml`:
   ```sh
   nano deploy/ansible/inventory.yml
   ```
   Isi konfigurasi seperti contoh berikut (ganti IP, domain, dan token dengan milik Anda):
   ```yaml
   all:
     vars:
       local_repo_path: /var/www/html
       remote_repo_path: /var/www/html
       app_dir: /var/www/html
       php_default_version: "8.3"
       enable_wireguard: true          # ganti ke false jika memakai Tailscale / LAN privat
       wireguard_port: 51820
       cluster_agent_token: "TEMPEL_TOKEN_64_HEX_DARI_LANGKAH_SEBELUMNYA"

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

---

## 4. Jalankan Otomatisasi Cluster dari VPS 1 Master
Cukup jalankan 1 perintah ini di **VPS 1 (Master)**:
```sh
cd /var/www/html
./scripts/ansible-deploy.sh cluster
```

Apa yang dikerjakan Ansible secara otomatis:
1. Memasang `ansible` di VPS 1 jika belum terpasang.
2. **Tahap 1 — WireGuard Mesh:** Memasang `wireguard-tools`, generate key unik tiap VPS, membuat `/etc/wireguard/wg0.conf`, dan menjalankan `wg-quick@wg0` sehingga VPS 1 (`10.88.0.1`), VPS 2 (`10.88.0.2`), dan VPS 3 (`10.88.0.3`) saling terhubung lewat jaringan privat terenkripsi.
3. **Tahap 2 — Setup VPS 1 Master:** Menjalankan `scripts/setup-server.sh` untuk memasang Panel Laravel dan menyimpan peta cluster ke `/etc/hosting-panel/nodes.json` (`0640`, `root:hosting-panel`).
4. **Tahap 3 — Setup VPS 2 & VPS 3 Worker Nodes:** Mengirim repo lalu menjalankan `scripts/setup-node.sh` pada tiap VPS Worker untuk memasang Nginx, PHP-FPM multi-versi, Node.js multi-versi, MariaDB lokal, phpMyAdmin 5.2+ (SSO diarahkan ke `https://panel.utama.my.id`), dan service `hosting-node-agent.service` pada `http://<private_ip>:8443`.
5. **Tahap 4 — Verifikasi Otomatis:** Dari VPS 1, memanggil `GET http://10.88.0.2:8443/health` dan `GET http://10.88.0.3:8443/health` dengan Bearer token untuk memastikan semua node aktif dan melaporkan OS, versi PHP, serta versi Node.js masing-masing.

---

## 5. Buat Akun Admin di VPS 1 Master
```sh
sudo -u hosting-panel bash -c \
  'cd /var/www/html && php artisan hosting:create-admin admin "Administrator" admin@utama.my.id'
```

---

## 6. Konfigurasi Cloudflare Tunnel di Masing-Masing VPS
Setiap VPS memiliki 1 tunnel Cloudflare sendiri yang meneruskan request ke `http://127.0.0.1:8000` lokal masing-masing:

### A. Di VPS 1 (Master Panel)
```yaml
# /etc/cloudflared/config.yml di VPS 1
tunnel: UUID_TUNNEL_VPS1
credentials-file: /etc/cloudflared/UUID_TUNNEL_VPS1.json

ingress:
  - hostname: panel.utama.my.id
    service: http://127.0.0.1:8000
  - service: http_status:404
```
```sh
cloudflared tunnel route dns tunnel-vps1 panel.utama.my.id
cloudflared tunnel ingress validate && cloudflared service install && systemctl enable --now cloudflared
```

### B. Di VPS 2 (Worker Node `domain1.my.id`)
```yaml
# /etc/cloudflared/config.yml di VPS 2
tunnel: UUID_TUNNEL_VPS2
credentials-file: /etc/cloudflared/UUID_TUNNEL_VPS2.json

ingress:
  - hostname: domain1.my.id
    service: http://127.0.0.1:8000
  - hostname: "*.domain1.my.id"
    service: http://127.0.0.1:8000
  - service: http_status:404
```
```sh
cloudflared tunnel route dns tunnel-vps2 domain1.my.id
cloudflared tunnel route dns tunnel-vps2 '*.domain1.my.id'
cloudflared tunnel ingress validate && cloudflared service install && systemctl enable --now cloudflared
```

### C. Di VPS 3 (Worker Node `domain2.my.id`)
```yaml
# /etc/cloudflared/config.yml di VPS 3
tunnel: UUID_TUNNEL_VPS3
credentials-file: /etc/cloudflared/UUID_TUNNEL_VPS3.json

ingress:
  - hostname: domain2.my.id
    service: http://127.0.0.1:8000
  - hostname: "*.domain2.my.id"
    service: http://127.0.0.1:8000
  - service: http_status:404
```
```sh
cloudflared tunnel route dns tunnel-vps3 domain2.my.id
cloudflared tunnel route dns tunnel-vps3 '*.domain2.my.id'
cloudflared tunnel ingress validate && cloudflared service install && systemctl enable --now cloudflared
```

---

## 7. Menambah VPS 4 (`domain3.my.id`) di Masa Depan
1. Salin SSH key dari VPS 1 ke VPS 4:
   ```sh
   ssh-copy-id root@IP_PUBLIK_VPS4
   ```
2. Tambahkan `domain3.my.id` ke `root_domains` milik `vps1_panel` dan tambahkan blok host baru di bawah `worker_nodes` pada `deploy/ansible/inventory.yml`:
   ```yaml
   vps4_domain3:
     ansible_host: 203.0.113.40
     ansible_user: root
     public_ip: 203.0.113.40
     private_ip: 10.88.0.4
     agent_port: 8443
     node_domain: domain3.my.id
     node_root_domains: "domain3.my.id"
   ```
3. Jalankan ulang dari VPS 1 Master:
   ```sh
   ./scripts/ansible-deploy.sh cluster
   ```
4. Pasang Cloudflare Tunnel di VPS 4 untuk `domain3.my.id` & `*.domain3.my.id`.

---

## 8. Perawatan & Monitoring Terpusat dari VPS 1 Master
- **Cek kesehatan seluruh VPS (Master + semua Worker Nodes):**
  ```sh
  ./scripts/ansible-deploy.sh healthcheck
  ```
- **Update kode aplikasi & `worker.py` di semua VPS sekaligus:**
  ```sh
  cd /var/www/html && git pull --ff-only
  ./scripts/ansible-deploy.sh update
  ```
- **Cek manual Remote Agent VPS 2 atau VPS 3 dari VPS 1:**
  ```sh
  curl -s -H "Authorization: Bearer TOKEN_CLUSTER" http://10.88.0.2:8443/health | python3 -m json.tool
  curl -s -H "Authorization: Bearer TOKEN_CLUSTER" http://10.88.0.3:8443/health | python3 -m json.tool
  ```

---

## 9. Catatan Penting Status Multi-Node UI
- Infrastruktur Multi-VPS (Ansible cluster playbook, WireGuard mesh, `scripts/setup-node.sh`, `hosting-node-agent.service`, mode Remote HTTP Agent `/health`/`/rpc`/`/stream` di `worker.py`, dan registry `/etc/hosting-panel/nodes.json`) **sudah selesai dan siap dipakai**.
- Agar tombol di UI Laravel VPS 1 (buat domain `domain1` $\rightarrow$ VPS 2, `domain2` $\rightarrow$ VPS 3, plus File Manager & Database jarak jauh) otomatis menembak HTTP Agent di `nodes.json` alih-alih Unix socket lokal, diperlukan integrasi tahap lanjut pada `HostingProvisioner.php`, `TenantFileService.php`, dan tabel `tbl_nodes` di Laravel.
