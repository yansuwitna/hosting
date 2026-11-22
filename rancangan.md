# Rancangan Aplikasi Hosting Multi-Pengguna Linux

## 1. Tujuan

Membangun panel hosting pada satu server Linux agar administrator dapat membuat akun hosting dan setiap pengguna dapat mengelola situsnya sendiri. Setiap akun memiliki direktori `public_html`, database, konfigurasi runtime PHP atau Node.js, pengelola berkas, dan terminal web terbatas. Situs dipublikasikan melalui satu domain utama dan Cloudflare Zero Trust Tunnel.

Dokumen ini adalah rancangan awal sebelum implementasi. Distribusi Linux, kapasitas server, penyedia DNS, serta pilihan database dan teknologi panel perlu ditetapkan saat tahap implementasi.

## 2. Asumsi dan keputusan rancangan

- Domain contoh: `tkj-smkn1abang.my.id`; DNS dikelola Cloudflare dan menggunakan Cloudflare Tunnel.
- Setiap pengguna memperoleh subdomain, misalnya `akun1.tkj-smkn1abang.my.id`. Wildcard DNS `*.tkj-smkn1abang.my.id` diarahkan ke tunnel agar akun baru tidak memerlukan perubahan DNS individual.
- Pengunjung tidak mengakses port aplikasi secara langsung. Reverse proxy memilih layanan berdasarkan hostname lalu meneruskan trafik ke port internal yang hanya mendengarkan pada localhost atau jaringan privat.
- Tiap website Node.js mendapat port internal unik yang dikelola sistem. Port bukan alamat publik dan tidak boleh dapat diakses dari internet.
- Situs PHP berjalan di belakang web server dengan PHP-FPM. Pool PHP-FPM dijalankan sebagai user Linux pemilik situs atau identitas terisolasi yang setara.
- Akun panel dan akun Linux adalah identitas terpisah. Pengguna panel tidak menerima akses SSH umum; terminal web menjalankan shell terbatas sebagai user Linux terkait.
- Penyediaan akun, direktori, database, proses aplikasi, dan konfigurasi proxy dilakukan oleh layanan provisioning khusus dengan hak minimum, bukan dengan hak root dari proses web panel.
- **Pilihan deployment untuk Proxmox**: satu LXC Ubuntu khusus menjalankan panel, reverse proxy, tunnel, database, dan semua akun hosting sebagai user Linux terpisah. Batas CPU dan memori LXC berlaku untuk seluruh layanan dan akun di dalamnya secara bersama.
- Contoh kapasitas awal: LXC diberi batas total setara 4 CPU dan 5 GB RAM. Jika ada 20 akun, gabungan pemakaian mereka tidak dapat melewati batas LXC tersebut; kapasitas fisik host yang tidak dialokasikan ke LXC tetap tersedia untuk Proxmox dan workload lain.
- Docker bukan syarat dan tidak digunakan dalam rancangan MVP. Runtime website berjalan langsung di LXC menggunakan user Linux terpisah, pool PHP-FPM, service systemd, dan pembatasan sumber daya.
- Seluruh akun di satu LXC berbagi kernel LXC dan host Proxmox. LXC memberi batas total resource, bukan batas keamanan kuat antar pengguna. Batasi terminal dan privilege, gunakan LXC unprivileged, dan uji isolasi akun sebelum menerima pengguna umum.

## 3. Peran dan halaman

### Admin

- Login admin dan ringkasan jumlah akun, situs aktif, penggunaan disk, serta status layanan.
- Membuat, menangguhkan, mengaktifkan, dan menghapus akun hosting.
- Menetapkan username, subdomain, kuota, runtime yang diizinkan, dan kredensial awal.
- Melihat status website, proses, port internal, database, dan aktivitas administrasi.
- Mengelola batas sumber daya dan kebijakan keamanan.

### Pengguna hosting

- Ringkasan akun, alamat situs, status, penggunaan disk, dan petunjuk koneksi.
- Manajemen situs: memilih runtime PHP atau Node.js, versi yang tersedia, mengatur startup, serta melihat log dan status.
- Manajemen file di `public_html`: unggah, unduh, buat folder, ubah nama, hapus, dan edit teks.
- Manajemen database: melihat database dan user yang dialokasikan, mengganti kata sandi, dan membuka phpMyAdmin.
- Terminal web untuk bekerja di direktori akun dengan batasan yang telah ditetapkan.
- Pengaturan akun, kata sandi, dan sesi.

## 4. Arsitektur layanan

```text
Internet
   │
   ▼
Cloudflare DNS / Zero Trust Tunnel
   │
   ▼
Proxmox
   └── Satu LXC Ubuntu hosting (batas total CPU/RAM/disk)
       ├── cloudflared + reverse proxy
       ├── panel Laravel + Vue + Inertia
       ├── akun1 Linux: public_html + PHP-FPM / Node.js
       ├── akun2 Linux: public_html + PHP-FPM / Node.js
       ├── ... hingga akunN Linux
       └── MariaDB + database/user terpisah per akun

Reverse proxy ──► situs lokal berdasarkan hostname
Panel/provisioner ──► buat user Linux, direktori, database, konfigurasi runtime
phpMyAdmin ──► MariaDB (akses dibatasi dan diautentikasi)
```

Batas CPU dan RAM ditetapkan untuk keseluruhan LXC dari Proxmox. Akun Linux di dalamnya berbagi batas tersebut. Gunakan cgroups/systemd slices, kuota disk, batas proses, dan konfigurasi PHP-FPM untuk mencegah satu akun menghabiskan seluruh resource; batas LXC saja tidak memberi kuota per akun.

Komponen utama:

1. **Panel web**: autentikasi, antarmuka admin/pengguna, pengelola file, konfigurasi situs, dan audit.
2. **Provisioning akun**: worker terpisah atau layanan provisioning terbatas membuat user Linux, direktori, database, konfigurasi runtime, serta aturan routing di LXC yang sama. Operasi berupa daftar tindakan yang diizinkan dan tidak menerima perintah shell arbitrer dari pengguna.
3. **Reverse proxy**: menerima hostname dan meneruskan permintaan ke handler situs yang sesuai. Konfigurasi dihasilkan dari data akun dan divalidasi sebelum diterapkan.
4. **Cloudflare Tunnel**: membuat koneksi keluar dari server ke Cloudflare; hostname publik diarahkan ke reverse proxy lokal. Aturan tunnel dan DNS wildcard harus diuji bersama konfigurasi domain.
5. **Runtime website**: PHP-FPM dan proses Node.js berjalan sebagai user akun dalam LXC bersama; systemd mengelola proses Node.js. Proxmox membatasi CPU/RAM total LXC, sementara cgroups/systemd dan konfigurasi runtime membagi resource antar akun.
6. **Database**: server database lokal dengan database dan kredensial terpisah per akun, hak akses minimum, dan pencadangan.
7. **Terminal web**: gateway terminal melalui WebSocket yang menjalankan shell sebagai user Linux akun di LXC bersama, tanpa sudo/root, dengan direktori kerja, jaringan, waktu sesi, serta batas proses.

## 5. Identitas, direktori, dan provisioning akun

Contoh tata letak:

```text
/srv/hosting/akun1/
├── public_html/       # document root situs
├── app/               # kode dan konfigurasi aplikasi privat
├── logs/              # log situs
└── tmp/               # file sementara yang dibatasi
```

Proses pembuatan akun:

1. Admin mengisi username, subdomain, kuota disk, runtime, dan kebutuhan database.
2. Panel memvalidasi format username dan memastikan username/subdomain belum dipakai.
3. Panel menetapkan paket akun, kuota disk, runtime, dan batas resource per akun yang didukung.
4. Provisioner membuat user Linux, grup, home, serta `public_html` dengan owner dan permission yang tepat di dalam LXC hosting.
5. Provisioner membuat database dan user database unik dengan hak hanya pada database akun tersebut. Kata sandi dibuat acak dan tidak disimpan sebagai teks biasa.
6. Provisioner menyiapkan pool PHP-FPM atau service Node.js dan pembatasan proses/resource akun, lalu menambahkan routing subdomain ke reverse proxy lokal.
7. Konfigurasi proxy dan kesehatan situs diuji; baru kemudian akun ditandai aktif.
8. Semua langkah dicatat dalam audit log. Jika langkah gagal, worker membatalkan perubahan parsial atau menandai akun untuk pemulihan.

Penghapusan akun harus menjadi proses bertahap: nonaktifkan routing, hentikan proses akun, ambil/konfirmasi backup sesuai kebijakan, kemudian hapus user Linux, database, dan data setelah masa retensi. Jangan langsung menghapus data tanpa kebijakan pemulihan.

## 6. Routing domain dan port

- Alamat pengguna dibentuk konsisten, misalnya `akun1.tkj-smkn1abang.my.id`.
- Wildcard DNS diarahkan ke tunnel; tunnel meneruskan permintaan ke reverse proxy lokal.
- Reverse proxy memilih situs dari header hostname dan hanya meneruskan ke target yang terdaftar di database panel.
- Untuk PHP, proxy meneruskan file PHP ke socket/pool PHP-FPM milik akun; file statis dibatasi pada `public_html`.
- Untuk Node.js, tiap situs mendengarkan pada port internal unik. Panel mengalokasikan port dari rentang yang ditentukan dan menyimpannya bersama konfigurasi situs.
- Firewall memblokir port runtime dan database dari akses publik. Hanya tunnel/reverse proxy dan layanan administrasi yang memang diperlukan yang dapat menjangkaunya.
- Subdomain tambahan khusus pengguna (misalnya `blog.akun1.tkj-smkn1abang.my.id`) dapat ditambahkan kemudian dengan validasi kepemilikan dan aturan wildcard yang jelas.

## 7. Pengelola file dan terminal

Pengelola file hanya mengizinkan operasi di dalam `public_html` milik user Linux terkait. Semua path harus dinormalisasi dan pemeriksaan symlink dilakukan agar pengguna tidak dapat membaca atau menulis file akun lain atau sistem.

Terminal web memiliki dampak keamanan paling tinggi. Sesi harus:

- dijalankan sebagai user Linux pemilik akun, tanpa sudo dan tanpa hak root;
- dibatasi pada direktori kerja, waktu idle, kebijakan jaringan keluar, dan batas proses akun;
- resource CPU/RAM akun dibagi di dalam batas total LXC menggunakan cgroups/systemd dan konfigurasi runtime; batas Proxmox berlaku untuk seluruh LXC;
- memakai autentikasi panel, WebSocket terenkripsi, proteksi CSRF/origin, masa sesi pendek, serta pencatatan metadata koneksi;
- tidak menyimpan rekaman input terminal atau rahasia pengguna secara default.

Terminal tetap menjadi fitur berisiko tinggi karena semua akun berbagi satu LXC dan kernel host. Aktifkan hanya setelah pembatasan jaringan, privilege, proses, dan pengujian isolasi siap.

## 8. Database dan phpMyAdmin

- Setiap akun memperoleh database dan user database tersendiri; kredensial antar akun tidak digunakan bersama.
- phpMyAdmin ditempatkan pada hostname khusus, misalnya `db.tkj-smkn1abang.my.id`, di balik autentikasi panel atau akses terbatas. Jangan memublikasikannya tanpa pembatasan dan pembaruan rutin.
- Koneksi database dari aplikasi hosting dibatasi ke server lokal/jaringan privat. Port database tidak diekspos ke internet.
- Panel tidak menampilkan kata sandi database lama; hanya menyediakan rotasi kredensial.
- Backup database dijadwalkan, dienkripsi, dan diuji pemulihannya.

## 9. Keamanan dan operasional

- Password disimpan dengan hash kuat; sesi memakai cookie `HttpOnly`, `Secure`, dan `SameSite` yang sesuai.
- Terapkan rate limiting, MFA untuk admin, proteksi CSRF, validasi input, dan audit log untuk tindakan sensitif.
- Provisioner memakai daftar operasi yang diizinkan dan privilege minimum. Hindari membentuk perintah shell dari masukan pengguna.
- Terapkan kuota disk, batas proses, memori, CPU, jumlah situs, dan ukuran unggahan.
- Pisahkan rahasia tunnel, database, dan aplikasi; jangan masukkan ke repository atau log.
- Siapkan pembaruan OS/runtime, pemantauan kapasitas, rotasi log, backup konfigurasi dan konten, serta prosedur pemulihan.
- Penggunaan konten pengguna harus tunduk pada kebijakan penyalahgunaan dan mekanisme penangguhan akun.

## 10. Tahapan implementasi

1. **Fondasi**: siapkan satu LXC Ubuntu hosting unprivileged di Proxmox; tetapkan batas total CPU/RAM/disk LXC, kuota per akun, domain/Cloudflare, reverse proxy, database, dan kebijakan backup.
2. **MVP admin**: autentikasi admin, provisioning user Linux dan direktori `public_html` di LXC bersama, subdomain, database per akun, batas resource per akun, serta audit.
3. **Publikasi situs**: routing reverse proxy melalui tunnel; dukungan situs statis dan PHP-FPM.
4. **Panel pengguna**: dashboard, manajemen file, status situs, log, serta reset kredensial database.
5. **Node.js**: pengelolaan proses, alokasi port internal, konfigurasi startup, batas sumber daya, dan log.
6. **phpMyAdmin dan terminal**: tambahkan setelah autentikasi, pembatasan akses, isolasi, dan kebijakan operasional siap.
7. **Hardening**: backup/pemulihan, monitoring, rate limit, kuota, uji isolasi antar akun, dan uji kegagalan provisioning.

## 11. Hal yang perlu diputuskan sebelum implementasi

- Distribusi dan versi Linux serta apakah server memakai systemd.
- Framework panel web dan bahasa implementasi.
- Nginx atau Caddy sebagai reverse proxy.
- Jenis database (misalnya MariaDB atau PostgreSQL) dan phpMyAdmin jika memilih MySQL/MariaDB.
- Nilai batas total LXC (CPU, RAM, disk) serta profil kuota resource yang tersedia untuk akun di dalam LXC.
- Pola subdomain: `akun.tkj-smkn1abang.my.id` atau skema lain, dan hostname panel/phpMyAdmin.
- Kuota awal, versi PHP/Node.js yang tersedia, kebijakan backup, dan masa retensi data.
- Apakah pengguna boleh menjalankan dependency install dan koneksi jaringan keluar dari terminal/runtime.

## 12. Kriteria rancangan dianggap siap dibangun

- Satu akun dapat dibuat dan memperoleh user Linux, `public_html`, database privat, serta subdomain.
- Situs statis/PHP dapat diakses melalui domain melewati tunnel; situs Node.js dapat diarahkan melalui port internal tanpa port tersebut terbuka ke internet.
- Pengguna tidak dapat membaca file, database, proses, atau terminal pengguna lain.
- Admin dapat menangguhkan akun sehingga situs dan prosesnya berhenti sesuai kebijakan.
- Pengelola file dan terminal tidak dapat keluar dari batas akun yang ditetapkan.
- Backup dapat dipulihkan, dan tindakan provisioning dapat diaudit.

## 13. Perbaikan yang disarankan sebelum dan selama implementasi

### Isolasi pengguna

Semua akun hosting berada sebagai user Linux di satu LXC dan berbagi batas total CPU/RAM/disk LXC serta kernel host Proxmox. Batas CPU/RAM LXC bukan batas per akun: gunakan cgroups/systemd slices, quota disk, batas proses, PHP-FPM `pm.max_children`, dan batas runtime Node.js agar akun lebih adil berbagi resource. Gunakan LXC unprivileged, nonaktifkan nesting dan fitur privileged yang tidak dibutuhkan, batasi jaringan keluar, jangan beri pengguna akses ke Proxmox, dan uji isolasi antar user. LXC tidak menjadi batas kernel tersendiri dari host.

### Pemisahan layanan dan hak akses

Jalankan panel, worker provisioning, reverse proxy, runtime situs, dan database dengan hak akses terpisah. Panel mengirim permintaan terstruktur ke API provisioning; API hanya menjalankan operasi yang telah diizinkan. Jangan membentuk perintah shell dari masukan pengguna atau memberikan hak root kepada proses panel.

### Siklus hidup akun

Definisikan perilaku untuk setiap status akun:

- **Aktif**: routing dan runtime diizinkan sesuai konfigurasi.
- **Ditangguhkan**: routing dihentikan, proses aplikasi dan terminal dihentikan, serta akses panel dibatasi sesuai kebijakan.
- **Diaktifkan kembali**: konfigurasi divalidasi sebelum routing dan proses dipulihkan.
- **Dihapus**: data masuk masa retensi atau backup terlebih dahulu, kemudian dihapus sesuai kebijakan yang telah ditentukan.
- **Dipulihkan**: file, database, dan konfigurasi dapat dikembalikan dari backup ke akun yang sama tanpa mengubah kepemilikan data.

Setiap transisi status harus tercatat dalam audit log dan menangani kegagalan parsial secara aman.

### Alokasi subdomain dan port

Tetapkan format subdomain dan aturan validasi nama, termasuk pencegahan benturan nama dan nama yang dicadangkan untuk panel atau layanan sistem. Kelola rentang port internal secara terpusat, cegah penggunaan ulang port yang masih aktif, dan tentukan tindakan saat proses Node.js berhenti atau port tidak tersedia. Port runtime hanya dapat dijangkau reverse proxy melalui jaringan privat atau localhost, tidak langsung dari internet.

### Kuota dan batas sumber daya

Tetapkan nilai awal dan mekanisme penegakannya untuk kuota disk, ukuran unggahan, jumlah proses, CPU, memori, ukuran dan retensi log, jumlah situs, serta lama sesi terminal. Panel perlu menampilkan penggunaan dan memberi peringatan sebelum akun mencapai batas. Batas jaringan keluar juga perlu diputuskan, terutama untuk terminal dan proses instalasi dependency.

### Keamanan file manager dan terminal

File manager harus menormalisasi path, menolak path traversal, dan memeriksa symlink agar operasi tetap berada dalam direktori akun. Terminal harus berjalan sebagai user akun tanpa `sudo`, dengan batas waktu idle dan kebijakan akses jaringan. Terapkan batas total CPU/memori pada LXC di Proxmox, lalu batas proses dan pembagian resource per akun di dalamnya. Catat metadata sesi untuk audit, tetapi jangan merekam input terminal atau rahasia pengguna secara default.

### Database dan phpMyAdmin

Batasi phpMyAdmin melalui autentikasi panel atau akses jaringan yang ditentukan. Jangan tampilkan kembali kata sandi yang sudah dibuat; sediakan rotasi kredensial. Database tiap akun memiliki user dan hak minimum sendiri, port database tidak dibuka ke internet, dan backup memiliki jadwal, enkripsi, masa retensi, serta prosedur pemulihan yang diuji.

### Operasional dan pemantauan

Sediakan pemantauan kapasitas disk, CPU, memori, status runtime, proxy, tunnel, dan database. Catat serta tampilkan kegagalan provisioning agar admin dapat melakukan pemulihan. Tentukan jadwal pembaruan OS dan runtime, rotasi log, prosedur backup, dan uji pemulihan berkala.

## 14. Urutan MVP yang disarankan

1. **Fondasi aman**: buat satu LXC Ubuntu unprivileged untuk hosting. Atur batas total CPU/RAM/disk di Proxmox; tetapkan pembagian/kuota per akun, jaringan, domain/Cloudflare, database, dan backup. MVP berjalan tanpa Docker dan tanpa nesting yang tidak diperlukan.
2. **Admin dan provisioning**: autentikasi admin, audit log, worker terbatas yang membuat user Linux dan `public_html` per akun di LXC bersama, database privat, routing, serta siklus suspend/aktifkan akun.
3. **Publikasi dasar**: routing subdomain melalui tunnel dan reverse proxy; mulai dengan situs statis, lalu PHP-FPM.
4. **Panel pengguna**: dashboard, file manager terbatas, penggunaan kuota, status situs, log, dan rotasi kredensial database.
5. **Runtime Node.js**: tambah alokasi port internal, supervisor proses, batas sumber daya, log, dan pemulihan setelah restart.
6. **phpMyAdmin**: aktifkan setelah autentikasi, pembatasan akses, dan kebijakan update siap.
7. **Terminal web**: implementasikan setelah sandbox dan pembatasan jaringan/sumber daya tersedia serta diuji.
8. **Hardening dan operasi**: uji isolasi antar akun, kegagalan provisioning, backup/pemulihan, monitoring, rate limit, kuota, dan prosedur respons penyalahgunaan.

## 15. Kriteria penerimaan yang dapat diuji

- Admin dapat membuat akun di LXC bersama dan sistem membuat user Linux, direktori, database privat, serta subdomain tanpa benturan nama.
- LXC memiliki batas total CPU/RAM/disk yang ditentukan di Proxmox; batas/profil akun di dalamnya diterapkan dan ditampilkan terpisah.
- Situs statis dan PHP dapat diakses melalui domain lewat tunnel; situs Node.js dapat diakses melalui reverse proxy tanpa membuka port runtime ke internet.
- Akun A tidak dapat membaca atau mengubah file, proses, maupun database akun B.
- File manager menolak path traversal dan symlink yang mengarah ke luar batas akun.
- Terminal berjalan tanpa hak sudo/root dan tunduk pada sandbox, batas sumber daya, serta kebijakan jaringan.
- Penangguhan akun menghentikan routing dan proses aplikasi; aktivasi kembali memvalidasi konfigurasi sebelum layanan dipulihkan.
- Kegagalan provisioning dapat diketahui admin, tercatat, dan dapat dipulihkan tanpa meninggalkan akun setengah jadi yang aktif.
- Backup file dan database dapat dipulihkan sesuai masa retensi yang ditetapkan.

## 16. Kesiapan operasional profesional

### Kapasitas dan pertumbuhan

Sebelum produksi, tentukan batas total LXC di Proxmox dan target jumlah akun/situs aktif. Sebagai contoh, jika LXC dibatasi setara 4 CPU dan 5 GB RAM, 20 akun berbagi total tersebut; mereka tidak masing-masing memperoleh 4 CPU dan 5 GB. Tetapkan profil penggunaan per akun menggunakan pembatasan di dalam LXC (misalnya systemd/cgroups, batas proses, PHP-FPM, dan kuota disk), sambil membedakan batas keras dari bobot prioritas/fair share. Sisakan kapasitas host untuk Proxmox dan layanan lain. Tetapkan ambang peringatan dan tindakan saat LXC mendekati batas, termasuk menghentikan provisioning akun baru.

### Ketersediaan dan pemulihan

Tetapkan target ketersediaan layanan dan tujuan pemulihan:

- **RPO (Recovery Point Objective)**: jumlah maksimum data terbaru yang boleh hilang jika terjadi kegagalan.
- **RTO (Recovery Time Objective)**: waktu maksimum yang ditargetkan untuk memulihkan layanan.

Dokumentasikan jadwal backup, lokasi salinan di luar server, enkripsi, retensi, dan siapa yang boleh melakukan pemulihan. Uji pemulihan file, database, konfigurasi proxy, serta data panel secara berkala; backup dianggap belum memadai sebelum pemulihannya berhasil diuji.

### Keamanan operasional dan respons insiden

Wajibkan MFA untuk admin, batasi akses administrasi, simpan rahasia di penyimpanan yang sesuai dan batasi siapa yang dapat membacanya. Tentukan proses pembaruan keamanan OS dan runtime, peninjauan dependency, serta respons jika kredensial bocor, server disusupi, atau akun digunakan untuk penyalahgunaan. Prosedur insiden perlu mencakup pembatasan dampak, pencatatan bukti yang relevan, pemberitahuan kepada pihak terdampak sesuai kebijakan, dan pemulihan layanan.

### Observabilitas

Kumpulkan metrik dan log untuk kesehatan host, tunnel, reverse proxy, database, panel, dan runtime situs. Dashboard admin menampilkan status layanan, kapasitas, error rate, dan penggunaan per akun sesuai batas privasi. Buat peringatan untuk disk hampir penuh, lonjakan CPU/memori, tunnel terputus, kegagalan backup, crash berulang, serta kegagalan provisioning. Log harus memiliki akses terbatas, retensi yang ditentukan, dan tidak menyimpan kata sandi atau rahasia.

### Alur deployment dan pengelolaan rahasia situs

Tentukan metode deployment yang didukung pada MVP, misalnya unggah melalui file manager, lalu tambahkan deployment Git jika diperlukan. Setiap deployment sebaiknya memiliki validasi, status, log, dan mekanisme kembali ke versi sebelumnya. Simpan konfigurasi rahasia aplikasi di lokasi privat di luar `public_html`, atur permission hanya untuk proses akun terkait, dan sediakan cara rotasi tanpa menampilkan nilai rahasia lama di panel.

### Cakupan DNS dan email

Nyatakan dengan jelas apakah produk hanya menyediakan hosting website atau juga email. Jika email tidak termasuk, dokumentasikan bahwa layanan email, kotak surat, pengiriman SMTP, dan reputasi IP tidak disediakan. Tetapkan aturan DNS untuk domain utama, wildcard subdomain, hostname panel, phpMyAdmin, serta proses penambahan domain khusus jika kelak didukung.

### Kebijakan penggunaan dan penghapusan data

Publikasikan kebijakan penggunaan yang melarang aktivitas berbahaya atau melanggar hukum, menjelaskan batas sumber daya dan jaringan, serta menyediakan mekanisme pelaporan penyalahgunaan. Definisikan proses investigasi dan penangguhan akun, masa pemberitahuan bila memungkinkan, masa retensi file dan database setelah penutupan akun, serta cara penghapusan permanen. Catat tindakan moderasi dalam audit log dengan akses terbatas.

### Dokumentasi dan runbook

Siapkan runbook untuk instalasi awal, provisioning, upgrade dan rollback, pemulihan backup, rotasi rahasia tunnel/database, penanganan disk penuh, tunnel atau proxy tidak tersedia, database gagal, serta penangguhan akun. Setiap prosedur harus mencantumkan prasyarat, langkah, verifikasi hasil, dan cara membatalkan perubahan.

### Lingkungan dan tata kelola rilis

Pisahkan lingkungan pengembangan, staging, dan produksi sejauh kapasitas memungkinkan. Uji perubahan konfigurasi dan upgrade runtime di staging sebelum produksi. Rilis dilakukan bertahap, memiliki catatan perubahan, pemeriksaan kesehatan sesudah rilis, dan langkah rollback yang telah disiapkan. Rahasia serta data produksi tidak digunakan di lingkungan pengembangan tanpa penyamaran dan kontrol yang tepat.

## 17. Keputusan bisnis dan operasional yang masih terbuka

- Target akun dan situs aktif per server serta rencana saat kapasitas habis.
- Target ketersediaan, RPO, RTO, jadwal backup, lokasi backup, dan masa retensi.
- Metode deployment awal dan apakah deployment Git masuk cakupan MVP.
- Apakah layanan mencakup email atau hanya website.
- Kebijakan penggunaan, prosedur pelaporan penyalahgunaan, penangguhan, dan penghapusan data.
- Siapa yang menerima peringatan operasional dan siapa yang berwenang menjalankan pemulihan.
- Lingkungan staging yang tersedia dan proses persetujuan/rilis ke produksi.
