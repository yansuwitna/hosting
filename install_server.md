# Panduan Instalasi & Konfigurasi Web IDE dan Web SSH

Dokumentasi ini berisi langkah-langkah instalasi **code-server** (VS Code di browser) dan **Shell In A Box** (SSH Terminal di browser) pada server Ubuntu/Debian, lengkap dengan konfigurasi domain dan SSL menggunakan Nginx.

---

## 📋 Prasyarat

Sebelum memulai, pastikan hal-hal berikut sudah terpenuhi:
1. Server berbasis **Ubuntu / Debian** dengan akses `sudo` / `root`.
2. **DNS A Record** sudah diarahkan ke IP Public server:
   - `hosting-dev.tkj-smkn1abang.my.id` $\rightarrow$ `IP_SERVER_KAMU`
   - `hosting-ssh.tkj-smkn1abang.my.id` $\rightarrow$ `IP_SERVER_KAMU`
3. Port **80** (HTTP) dan **443** (HTTPS) terbuka pada firewall (UFW / Cloud Firewall).

---

## 1. Instalasi & Konfigurasi `code-server`

**Target Domain:** `https://hosting-dev.tkj-smkn1abang.my.id`

### A. Instalasi
Jalankan perintah berikut untuk menginstal `code-server`:

```bash
sudo apt update && sudo apt install -y curl
curl -fsSL https://code-server.dev/install.sh | sh
```

### B. Menjalankan sebagai Service
Aktifkan `code-server` agar berjalan otomatis di latar belakang (default pada `127.0.0.1:8080`):

```bash
sudo systemctl enable --now code-server@$USER
```

### C. Cek Password Login
`code-server` membuat password acak secara otomatis saat pertama kali dijalankan. Lihat password kamu dengan perintah:

```bash
cat ~/.config/code-server/config.yaml
```

*(Opsional)* Jika ingin mengubah password, edit file `~/.config/code-server/config.yaml` pada bagian `password:`, lalu restart service:
```bash
sudo systemctl restart code-server@$USER
```

---

## 2. Instalasi & Konfigurasi `shellinabox`

**Target Domain:** `https://hosting-ssh.tkj-smkn1abang.my.id`

### A. Instalasi & Aktivasi Service
Instal paket `shellinabox` dan aktifkan service-nya (default berjalan pada port `4200`):

```bash
sudo apt update
sudo apt install -y shellinabox
sudo systemctl enable --now shellinabox
```

### B. Penyesuaian Konfigurasi (Direkomendasikan)
Agar `shellinabox` hanya mendengarkan koneksi lokal (aman di balik Nginx) dan tidak bentrok SSL internalnya dengan Nginx:

1. Buka file konfigurasi:
   ```bash
   sudo nano /etc/default/shellinabox
   ```
2. Pastikan parameter `SHELLINABOX_ARGS` diatur seperti berikut:
   ```text
   SHELLINABOX_ARGS="--no-beep --disable-ssl --localhost-only"
   ```
3. Simpan perubahan (`Ctrl + O`, `Enter`, `Ctrl + X`) lalu restart service:
   ```bash
   sudo systemctl restart shellinabox
   ```

---

## 3. Konfigurasi Reverse Proxy (Nginx)

Instal Nginx agar kedua layanan dapat diakses menggunakan nama domain tanpa perlu mengetik nomor port.

```bash
sudo apt install -y nginx
```

### A. Virtual Host untuk `hosting-dev.tkj-smkn1abang.my.id`
Buat file konfigurasi baru:

```bash
sudo nano /etc/nginx/sites-available/hosting-dev.tkj-smkn1abang.my.id
```

Isi dengan konfigurasi berikut (mendukung WebSocket untuk terminal & ekstensi VS Code):

```nginx
server {
    listen 80;
    server_name hosting-dev.tkj-smkn1abang.my.id;

    location / {
        proxy_pass http://127.0.0.1:8080/;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection upgrade;
        proxy_set_header Accept-Encoding gzip;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### B. Virtual Host untuk `hosting-ssh.tkj-smkn1abang.my.id`
Buat file konfigurasi baru:

```bash
sudo nano /etc/nginx/sites-available/hosting-ssh.tkj-smkn1abang.my.id
```

Isi dengan konfigurasi berikut:

```nginx
server {
    listen 80;
    server_name hosting-ssh.tkj-smkn1abang.my.id;

    location / {
        proxy_pass http://127.0.0.1:4200/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### C. Aktifkan Konfigurasi Nginx
Buat symlink ke folder `sites-enabled`, uji konfigurasi, dan reload Nginx:

```bash
sudo ln -s /etc/nginx/sites-available/hosting-dev.tkj-smkn1abang.my.id /etc/nginx/sites-enabled/
sudo ln -s /etc/nginx/sites-available/hosting-ssh.tkj-smkn1abang.my.id /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

---

## 4. Aktivasi SSL / HTTPS (Let's Encrypt)

Instal Certbot untuk mengamankan kedua domain dengan sertifikat SSL gratis:

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d hosting-dev.tkj-smkn1abang.my.id -d hosting-ssh.tkj-smkn1abang.my.id
```

Ikuti instruksi di layar (masukkan email aktif dan pilih opsi **Redirect** HTTP ke HTTPS).

---

## 5. Verifikasi & Troubleshooting

| Layanan | URL Akses | Perintah Cek Status |
| :--- | :--- | :--- |
| **Web IDE (Coder)** | `https://hosting-dev.tkj-smkn1abang.my.id` | `sudo systemctl status code-server@$USER` |
| **Web SSH** | `https://hosting-ssh.tkj-smkn1abang.my.id` | `sudo systemctl status shellinabox` |
| **Web Server** | - | `sudo systemctl status nginx` |

### Catatan Keamanan
- **Login Web SSH:** Gunakan username dan password user Linux/Ubuntu yang ada di server (login `root` secara langsung biasanya diblokir secara default demi keamanan).
- **Firewall (UFW):** Jika UFW aktif, pastikan izin Nginx sudah diberikan:
  ```bash
  sudo ufw allow 'Nginx Full'
  ```
