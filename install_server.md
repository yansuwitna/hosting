# Panduan Instalasi & Konfigurasi Web IDE dan Web SSH

Dokumentasi ini berisi langkah-langkah instalasi **code-server** (VS Code di browser) dan **Shell In A Box** (SSH Terminal di browser) pada server Ubuntu/Debian, lengkap dengan konfigurasi domain dan SSL menggunakan Nginx.

---

## 📋 Prasyarat

Sebelum memulai, pastikan hal-hal berikut sudah terpenuhi:
1. Server berbasis **Ubuntu / Debian** dengan akses `sudo` / `root`.
2. **DNS A Record** sudah diarahkan ke IP Public server:
   - `hosting-dev.domain.com` $\rightarrow$ `IP_SERVER_KAMU`
   - `hosting-ssh.domain.com` $\rightarrow$ `IP_SERVER_KAMU`
3. Port **80** (HTTP) dan **443** (HTTPS) terbuka pada firewall (UFW / Cloud Firewall).

---

## 1. Instalasi & Konfigurasi `code-server`

**Target Domain:** `https://hosting-dev.domain.com`

### A. Instalasi
Jalankan perintah berikut untuk menginstal `code-server`:

```bash
sudo apt update && sudo apt install -y curl
curl -fsSL [https://code-server.dev/install.sh](https://code-server.dev/install.sh) | sh
