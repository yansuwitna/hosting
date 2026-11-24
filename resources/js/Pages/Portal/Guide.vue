<script setup>
import { computed, ref } from 'vue';
import { Head, Link } from '@inertiajs/vue3';
import {
    ArrowRight, BookOpen, Check, Clock, Code2, Copy, Cpu, Database,
    FolderGit2, Globe, Layers, ShieldCheck, Sparkles, Terminal, TriangleAlert,
} from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

const props = defineProps({
    user: Object,
    domain: { type: String, default: 'tkj-smkn1abang.my.id' },
    phpMyAdminUrl: { type: String, default: '' },
    publicHtmlRoot: { type: String, default: '' },
    availableRuntimes: {
        type: Object,
        default: () => ({ php: [], node: [], defaultPhp: '8.3', defaultNode: '24' }),
    },
});

const activeTab = ref('composer');
const copiedId = ref('');

const phpList = computed(() => (props.availableRuntimes?.php || []).map((v) => v.label).join(', ') || 'PHP 8.3');
const nodeList = computed(() => (props.availableRuntimes?.node || []).map((v) => v.label).join(', ') || 'Node.js 24');

function copySnippet(id, text) {
    navigator.clipboard?.writeText(text).then(() => {
        copiedId.value = id;
        setTimeout(() => {
            if (copiedId.value === id) copiedId.value = '';
        }, 1600);
    });
}

const composerEnvExample = computed(() => `APP_NAME="Aplikasi Saya"
APP_ENV=production
APP_DEBUG=false
APP_URL=https://project.${props.domain}

DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=${props.user.username}_app
DB_USERNAME=${props.user.username}_app
DB_PASSWORD=PASSWORD_DATABASE_ANDA`);

const composerInstallCmd = `composer install --no-interaction --optimize-autoloader
php artisan key:generate
php artisan migrate --force
php artisan storage:link
php artisan optimize`;

const composerUpdateCmd = `git pull
composer update --no-interaction --optimize-autoloader
npm install && npm run build
php artisan migrate --force
php artisan optimize:clear`;

const nodeExpressExample = `const express = require('express');
const app = express();

// WAJIB membaca process.env.PORT yang diberikan panel!
const port = Number(process.env.PORT || 3000);
const host = process.env.HOST || '127.0.0.1';

app.get('/', (req, res) => {
  res.send('Halo dari Express di Hostpanel!');
});

app.listen(port, host, () => {
  console.log(\`Server berjalan di http://\${host}:\${port}\`);
});`;

const nodePackageJsonExample = `{
  "name": "aplikasi-nodejs",
  "scripts": {
    "build": "next build",
    "start": "next start -H 127.0.0.1 -p \${PORT:-3000}"
  }
}`;

const nodeTerminalCmd = `npm install
npm run build`;

const nodeSpaCmd = `npm install
npm run build
# Hasil build berada di folder dist/
# Arahkan Document Root subdomain ke: namaproject/dist (Runtime: Statis)`;

const nodeMysqlExample = `import mysql from 'mysql2/promise';

export const pool = mysql.createPool({
  host: '127.0.0.1',
  port: 3306,
  user: '${props.user.username}_app',
  password: 'PASSWORD_DATABASE_ANDA',
  database: '${props.user.username}_app',
});`;
</script>

<template>
    <Head title="Panduan Deploy — Hostpanel" />
    <PortalLayout title="Panduan Deploy" :user="user">
        <div class="mx-auto max-w-6xl">
            <!-- Header -->
            <div class="mb-6 flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
                <div>
                    <p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Documentation</p>
                    <h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Panduan Deploy Composer (PHP) &amp; Node.js</h2>
                    <p class="mt-1.5 max-w-2xl text-xs leading-6 text-slate-500 dark:text-slate-400">
                        Langkah praktis memasang aplikasi Laravel/PHP Composer, aplikasi backend Node.js, frontend React/Vue Vite, hingga otomatisasi GitHub Webhook dan Cron Job.
                    </p>
                </div>
                <div class="flex flex-wrap gap-2 text-[10px]">
                    <span class="inline-flex items-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 font-semibold text-blue-700 dark:border-blue-900 dark:bg-blue-500/15 dark:text-blue-300">
                        <Code2 :size="13" />{{ phpList }}
                    </span>
                    <span class="inline-flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 font-semibold text-emerald-700 dark:border-emerald-900 dark:bg-emerald-500/15 dark:text-emerald-300">
                        <Cpu :size="13" />{{ nodeList }}
                    </span>
                </div>
            </div>

            <!-- Tabs -->
            <div class="mb-6 flex flex-wrap gap-2 rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <button
                    v-for="tab in [
                        { id: 'composer', label: 'PHP & Composer (Laravel / CI)', icon: Code2 },
                        { id: 'nodejs', label: 'Node.js (Express / Next.js / SPA)', icon: Cpu },
                        { id: 'workflow', label: 'GitHub SSH, Webhook & Cron Job', icon: FolderGit2 },
                    ]"
                    :key="tab.id"
                    type="button"
                    class="inline-flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition sm:flex-none"
                    :class="activeTab === tab.id
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'"
                    @click="activeTab = tab.id"
                >
                    <component :is="tab.icon" :size="15" />{{ tab.label }}
                </button>
            </div>

            <!-- TAB 1: PHP & COMPOSER -->
            <div v-if="activeTab === 'composer'" class="space-y-5">
                <div class="grid gap-5 lg:grid-cols-2">
                    <!-- Step 1 -->
                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <span class="inline-flex h-7 items-center rounded-lg bg-indigo-50 px-2.5 text-[10px] font-bold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">Langkah 1</span>
                        <h3 class="mt-3 text-sm font-semibold text-slate-900 dark:text-white">Unggah atau Clone Project ke <code class="font-mono">public_html</code></h3>
                        <p class="mt-2 text-xs leading-6 text-slate-500 dark:text-slate-400">
                            Letakkan source code project Anda di dalam folder <code class="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] dark:bg-slate-800">{{ publicHtmlRoot }}/project</code> melalui salah satu cara:
                        </p>
                        <ul class="mt-3 list-disc space-y-1.5 pl-5 text-xs text-slate-600 dark:text-slate-300">
                            <li><strong>Via GitHub (disarankan):</strong> buka menu <Link href="/akun/github" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">GitHub</Link>, lalu clone URL HTTPS publik atau SSH privat ke folder <code class="font-mono">project</code>.</li>
                            <li><strong>Via File Explorer:</strong> buka menu <a href="/akun/files" target="_blank" rel="noopener noreferrer" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">File Manager</a> (tab baru), upload file <code class="font-mono">.zip</code> (maks 20 MB), lalu klik kanan → <strong>Extract ZIP</strong>.</li>
                        </ul>
                    </article>

                    <!-- Step 2 -->
                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <span class="inline-flex h-7 items-center rounded-lg bg-indigo-50 px-2.5 text-[10px] font-bold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">Langkah 2</span>
                        <h3 class="mt-3 text-sm font-semibold text-slate-900 dark:text-white">Atur Subdomain &amp; Document Root</h3>
                        <p class="mt-2 text-xs leading-6 text-slate-500 dark:text-slate-400">
                            Buka menu <Link href="/akun/domains" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Domain &amp; Subdomain</Link>, lalu buat subdomain baru:
                        </p>
                        <ul class="mt-3 list-disc space-y-1.5 pl-5 text-xs text-slate-600 dark:text-slate-300">
                            <li>Pilih Runtime: <strong>PHP</strong> dan pilih versi yang sesuai (tersedia: <strong>{{ phpList }}</strong>).</li>
                            <li><strong>Untuk Laravel / CodeIgniter 4 / Symfony:</strong> isi posisi folder menjadi <code class="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] dark:bg-slate-800">project/public</code> (WAJIB mengarah ke folder <code class="font-mono">public</code> agar file <code class="font-mono">.env</code> aman).</li>
                            <li><strong>Untuk PHP Native / WordPress:</strong> arahkan langsung ke <code class="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] dark:bg-slate-800">project</code>.</li>
                        </ul>
                    </article>
                </div>

                <!-- Step 3: Database & .env -->
                <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <div>
                            <span class="inline-flex h-7 items-center rounded-lg bg-indigo-50 px-2.5 text-[10px] font-bold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">Langkah 3</span>
                            <h3 class="mt-2 text-sm font-semibold text-slate-900 dark:text-white">Buat Database &amp; Sesuaikan File <code class="font-mono">.env</code></h3>
                        </div>
                        <button type="button" class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-[11px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('env', composerEnvExample)">
                            <Check v-if="copiedId === 'env'" :size="13" class="text-emerald-500" /><Copy v-else :size="13" />{{ copiedId === 'env' ? 'Disalin!' : 'Salin Contoh .env' }}
                        </button>
                    </div>
                    <p class="mt-2 text-xs leading-6 text-slate-500 dark:text-slate-400">
                        Buat database di menu <Link href="/akun/databases" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Database</Link> (nama database otomatis sama dengan username MariaDB). Lalu salin <code class="font-mono">.env.example</code> menjadi <code class="font-mono">.env</code> di File Manager dan sesuaikan:
                    </p>
                    <pre class="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs leading-6 text-emerald-300">{{ composerEnvExample }}</pre>
                </article>

                <!-- Step 4: Composer & Migration in Web Terminal -->
                <div class="grid gap-5 lg:grid-cols-2">
                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center justify-between gap-2">
                            <div>
                                <span class="inline-flex h-7 items-center rounded-lg bg-indigo-50 px-2.5 text-[10px] font-bold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">Langkah 4</span>
                                <h3 class="mt-2 text-sm font-semibold text-slate-900 dark:text-white">Install Composer &amp; Migrasi Pertama Kali</h3>
                            </div>
                            <button type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-[10px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('comp-inst', composerInstallCmd)">
                                <Check v-if="copiedId === 'comp-inst'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                            </button>
                        </div>
                        <p class="mt-2 text-xs leading-6 text-slate-500 dark:text-slate-400">
                            Buka menu <Link href="/akun/terminal" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Web Terminal</Link>, pilih folder <code class="font-mono">public_html/project</code> pada dropdown folder, lalu jalankan:
                        </p>
                        <pre class="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs leading-6 text-slate-100">{{ composerInstallCmd }}</pre>
                    </article>

                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center justify-between gap-2">
                            <div>
                                <span class="inline-flex h-7 items-center rounded-lg bg-emerald-50 px-2.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">Update Rutin</span>
                                <h3 class="mt-2 text-sm font-semibold text-slate-900 dark:text-white">Update Dependensi &amp; Build Aset</h3>
                            </div>
                            <button type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-[10px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('comp-upd', composerUpdateCmd)">
                                <Check v-if="copiedId === 'comp-upd'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                            </button>
                        </div>
                        <p class="mt-2 text-xs leading-6 text-slate-500 dark:text-slate-400">
                            Setiap kali ada update kode, dependensi Composer, atau aset Vite (Tailwind/Vue/React) pada project Laravel:
                        </p>
                        <pre class="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs leading-6 text-slate-100">{{ composerUpdateCmd }}</pre>
                    </article>
                </div>

                <!-- Troubleshooting Composer -->
                <div class="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 dark:border-amber-900/60 dark:bg-amber-950/20">
                    <div class="flex items-start gap-3">
                        <TriangleAlert :size="18" class="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
                        <div class="text-xs leading-6 text-amber-900 dark:text-amber-200">
                            <h4 class="font-semibold">Troubleshooting Umum PHP / Laravel</h4>
                            <ul class="mt-1.5 list-disc space-y-1 pl-4 text-[11px] opacity-90">
                                <li><strong>Halaman menampilkan 403 / daftar kosong:</strong> pastikan Document Root Laravel diarahkan ke <code class="font-mono">project/public</code>, bukan <code class="font-mono">project</code>.</li>
                                <li><strong>Error 500 Server Error:</strong> cek file <code class="font-mono">storage/logs/laravel.log</code> lewat File Manager, pastikan <code class="font-mono">APP_KEY</code> sudah dibuat (<code class="font-mono">php artisan key:generate</code>) dan kredensial <code class="font-mono">DB_*</code> di <code class="font-mono">.env</code> sesuai.</li>
                                <li><strong>Tampilan CSS/JS tidak berubah:</strong> jalankan <code class="font-mono">npm install &amp;&amp; npm run build</code> lalu <code class="font-mono">php artisan optimize:clear</code> di Web Terminal.</li>
                            </ul>
                        </div>
                    </div>
                </div>
            </div>

            <!-- TAB 2: NODE.JS -->
            <div v-else-if="activeTab === 'nodejs'" class="space-y-5">
                <!-- How it works -->
                <div class="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 dark:border-emerald-900/60 dark:bg-emerald-950/20">
                    <div class="flex items-start gap-3">
                        <ShieldCheck :size="18" class="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                        <div class="text-xs leading-6 text-emerald-950 dark:text-emerald-200">
                            <h3 class="font-semibold">Cara Kerja Runtime Node.js di Server Ini</h3>
                            <p class="mt-1 text-[11px] opacity-90">
                                Setiap subdomain Node.js berjalan sebagai <strong>systemd service terisolasi</strong> (<code class="font-mono">MemoryMax=256M</code>, <code class="font-mono">CPUQuota=50%</code>, auto-restart) di belakang <strong>Nginx Reverse Proxy + WebSocket</strong>. Server otomatis mengisi environment variable <code class="font-mono">PORT</code>, <code class="font-mono">HOST=127.0.0.1</code>, dan <code class="font-mono">NODE_ENV=production</code>. Urutan file yang dijalankan otomatis: <strong>1) <code class="font-mono">npm start</code></strong> (jika ada di <code class="font-mono">package.json</code>), <strong>2) <code class="font-mono">server.js</code></strong>, <strong>3) <code class="font-mono">index.js</code></strong>, <strong>4) <code class="font-mono">app.js</code></strong>, <strong>5) <code class="font-mono">main.js</code></strong>.
                            </p>
                        </div>
                    </div>
                </div>

                <!-- Step 1 & 2 -->
                <div class="grid gap-5 lg:grid-cols-2">
                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <span class="inline-flex h-7 items-center rounded-lg bg-emerald-50 px-2.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">Langkah 1 &amp; 2</span>
                        <h3 class="mt-3 text-sm font-semibold text-slate-900 dark:text-white">Unggah Kode &amp; Buat Subdomain Node.js</h3>
                        <ol class="mt-2 list-decimal space-y-2 pl-5 text-xs leading-6 text-slate-600 dark:text-slate-300">
                            <li>Clone repo dari menu <Link href="/akun/github" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">GitHub</Link> atau unggah via <a href="/akun/files" target="_blank" rel="noopener noreferrer" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">File Manager</a> ke folder misal <code class="font-mono">public_html/appku</code>.</li>
                            <li>Buka menu <Link href="/akun/domains" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Domain &amp; Subdomain</Link>.</li>
                            <li>Isi subdomain, arahkan folder ke <code class="font-mono">appku</code>, pilih Runtime <strong>Node.js</strong> dan versi <strong>{{ nodeList }}</strong>, lalu klik <strong>Create Subdomain</strong>.</li>
                            <li>Jika folder masih kosong, sistem otomatis membuatkan starter <code class="font-mono">server.js</code> agar langsung aktif.</li>
                        </ol>
                    </article>

                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center justify-between gap-2">
                            <div>
                                <span class="inline-flex h-7 items-center rounded-lg bg-emerald-50 px-2.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">Langkah 3 &amp; 4</span>
                                <h3 class="mt-2 text-sm font-semibold text-slate-900 dark:text-white">Install, Build &amp; Restart App</h3>
                            </div>
                            <button type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-[10px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('node-term', nodeTerminalCmd)">
                                <Check v-if="copiedId === 'node-term'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                            </button>
                        </div>
                        <p class="mt-2 text-xs leading-6 text-slate-500 dark:text-slate-400">
                            Buka <Link href="/akun/terminal" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Web Terminal</Link>, pilih folder <code class="font-mono">public_html/appku</code>, jalankan:
                        </p>
                        <pre class="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs leading-6 text-slate-100">{{ nodeTerminalCmd }}</pre>
                        <p class="mt-3 text-xs leading-5 text-slate-500 dark:text-slate-400">
                            Setelah selesai, kembali ke <Link href="/akun/domains" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Domain &amp; Subdomain</Link> lalu klik tombol <strong>Restart App</strong>.
                        </p>
                    </article>
                </div>

                <!-- Code Examples -->
                <div class="grid gap-5 lg:grid-cols-2">
                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center justify-between gap-2">
                            <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Contoh Express / Node HTTP (<code class="font-mono">server.js</code>)</h3>
                            <button type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[10px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('node-exp', nodeExpressExample)">
                                <Check v-if="copiedId === 'node-exp'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                            </button>
                        </div>
                        <pre class="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-[11px] leading-5 text-sky-300">{{ nodeExpressExample }}</pre>
                    </article>

                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center justify-between gap-2">
                            <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Contoh <code class="font-mono">package.json</code> (Next.js / NestJS)</h3>
                            <button type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[10px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('node-pkg', nodePackageJsonExample)">
                                <Check v-if="copiedId === 'node-pkg'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                            </button>
                        </div>
                        <pre class="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-[11px] leading-5 text-emerald-300">{{ nodePackageJsonExample }}</pre>

                        <div class="mt-4 flex items-center justify-between gap-2">
                            <h4 class="text-xs font-semibold text-slate-800 dark:text-slate-200">Contoh Koneksi MariaDB (<code class="font-mono">mysql2</code>)</h4>
                            <button type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[10px] font-semibold text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300" @click="copySnippet('node-db', nodeMysqlExample)">
                                <Check v-if="copiedId === 'node-db'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                            </button>
                        </div>
                        <pre class="mt-2 overflow-x-auto rounded-xl bg-slate-950 p-3.5 font-mono text-[11px] leading-5 text-slate-200">{{ nodeMysqlExample }}</pre>
                    </article>
                </div>

                <!-- Frontend SPA Note -->
                <article class="rounded-2xl border border-indigo-200 bg-indigo-50/60 p-5 dark:border-indigo-900/60 dark:bg-indigo-950/20">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <div class="flex items-center gap-2 text-xs font-semibold text-indigo-900 dark:text-indigo-200">
                            <Sparkles :size="16" />Khusus Frontend SPA (React Vite / Vue Vite tanpa Backend Node.js)
                        </div>
                        <button type="button" class="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 text-[10px] font-semibold text-indigo-700 shadow-sm dark:bg-slate-800 dark:text-indigo-300" @click="copySnippet('node-spa', nodeSpaCmd)">
                            <Check v-if="copiedId === 'node-spa'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />Salin
                        </button>
                    </div>
                    <p class="mt-2 text-xs leading-6 text-indigo-900/80 dark:text-indigo-200/80">
                        Jika aplikasi Anda murni frontend (React/Vue/Svelte hasil build statis), cukup build di Web Terminal lalu arahkan subdomain ke folder <code class="font-mono">dist</code> dengan runtime <strong>Statis</strong> (jauh lebih cepat dan hemat RAM):
                    </p>
                    <pre class="mt-2.5 overflow-x-auto rounded-xl bg-slate-950 p-3.5 font-mono text-[11px] leading-5 text-slate-200">{{ nodeSpaCmd }}</pre>
                </article>

                <!-- Troubleshooting Node -->
                <div class="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 dark:border-amber-900/60 dark:bg-amber-950/20">
                    <div class="flex items-start gap-3">
                        <TriangleAlert :size="18" class="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
                        <div class="text-xs leading-6 text-amber-900 dark:text-amber-200">
                            <h4 class="font-semibold">Troubleshooting Node.js (<code class="font-mono">502 Bad Gateway</code>)</h4>
                            <ul class="mt-1.5 list-disc space-y-1 pl-4 text-[11px] opacity-90">
                                <li>Pastikan aplikasi mendengarkan <strong><code class="font-mono">process.env.PORT</code></strong>, bukan port statis seperti <code class="font-mono">3000</code> atau <code class="font-mono">8080</code>.</li>
                                <li>Pastikan sudah menjalankan <code class="font-mono">npm install</code> (dan <code class="font-mono">npm run build</code> untuk Next.js/TypeScript) di Web Terminal sebelum menekan <strong>Restart App</strong>.</li>
                                <li>Jika tetap 502, uji jalankan di Web Terminal: <code class="font-mono">PORT=39999 node server.js</code> atau <code class="font-mono">npm run build</code> untuk melihat pesan error aslinya.</li>
                            </ul>
                        </div>
                    </div>
                </div>
            </div>

            <!-- TAB 3: GITHUB SSH, WEBHOOK & CRON JOB -->
            <div v-else class="space-y-5">
                <div class="grid gap-5 lg:grid-cols-2">
                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center gap-2.5">
                            <span class="grid h-9 w-9 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-300"><FolderGit2 :size="17" /></span>
                            <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Deploy Repo Privat via SSH &amp; Auto-Pull Webhook</h3>
                        </div>
                        <ol class="mt-3 list-decimal space-y-2 pl-5 text-xs leading-6 text-slate-600 dark:text-slate-300">
                            <li>Buka menu <Link href="/akun/github" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">GitHub</Link>, klik <strong>Generate Key Otomatis</strong> (atau masukkan Public &amp; Private Key manual).</li>
                            <li>Klik <strong>Salin Public Key</strong>, lalu tempel di repository GitHub Anda pada <strong>Settings → Deploy keys → Add deploy key</strong>.</li>
                            <li>Clone repo memakai URL SSH: <code class="font-mono">git@github.com:owner/repo.git</code>.</li>
                            <li>Setelah clone berhasil, salin <strong>Payload URL</strong> dan <strong>Secret</strong> yang muncul di kartu repository, lalu tempel di GitHub → <strong>Settings → Webhooks → Add webhook</strong> (Content type: <code class="font-mono">application/json</code>, event: <em>Just the push event</em>).</li>
                            <li>Setiap kali Anda melakukan <code class="font-mono">git push</code> ke branch target, server otomatis menarik pembaruan (<code class="font-mono">git pull</code>).</li>
                        </ol>
                    </article>

                    <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                        <div class="flex items-center gap-2.5">
                            <span class="grid h-9 w-9 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300"><Clock :size="17" /></span>
                            <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Otomatisasi Tugas dengan Cron Job</h3>
                        </div>
                        <p class="mt-3 text-xs leading-6 text-slate-500 dark:text-slate-400">
                            Gunakan menu <Link href="/akun/cronjobs" class="font-semibold text-indigo-600 hover:underline dark:text-indigo-400">Cron Job</Link> untuk menjalankan tugas berkala tanpa perlu membuka terminal:
                        </p>
                        <ul class="mt-3 list-disc space-y-2 pl-5 text-xs text-slate-600 dark:text-slate-300">
                            <li><strong>Laravel Scheduler:</strong> jadwal <code class="font-mono">* * * * *</code>, folder <code class="font-mono">project</code>, perintah <code class="font-mono">php artisan schedule:run</code>.</li>
                            <li><strong>Laravel Queue:</strong> jadwal <code class="font-mono">*/5 * * * *</code>, perintah <code class="font-mono">php artisan queue:work --stop-when-empty</code>.</li>
                            <li><strong>Skrip Node.js berkala:</strong> jadwal <code class="font-mono">0 0 * * *</code>, perintah <code class="font-mono">node scripts/sync.js</code>.</li>
                            <li>Gunakan tombol <strong>Uji</strong> pada daftar Cron Job untuk memastikan perintah berjalan sukses (<em>exit 0</em>).</li>
                        </ul>
                    </article>
                </div>

                <!-- Runtime Comparison Table -->
                <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
                    <div class="border-b border-slate-100 px-5 py-4 dark:border-slate-800">
                        <h3 class="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white"><Layers :size="16" class="text-indigo-500" />Ringkasan Pemilihan Runtime</h3>
                    </div>
                    <div class="overflow-x-auto">
                        <table class="w-full min-w-[600px] text-left text-xs">
                            <thead class="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-400 dark:bg-slate-950/60">
                                <tr>
                                    <th class="px-5 py-3">Jenis Project</th>
                                    <th class="px-4 py-3">Runtime</th>
                                    <th class="px-4 py-3">Document Root</th>
                                    <th class="px-4 py-3">Perintah Utama (Web Terminal)</th>
                                </tr>
                            </thead>
                            <tbody class="divide-y divide-slate-100 text-[11px] dark:divide-slate-800">
                                <tr>
                                    <td class="px-5 py-3.5 font-semibold text-slate-800 dark:text-white">Laravel / CodeIgniter 4</td>
                                    <td class="px-4 py-3.5"><span class="rounded-full bg-blue-50 px-2.5 py-0.5 text-[10px] font-semibold text-blue-700 dark:bg-blue-500/15 dark:text-blue-300">PHP</span></td>
                                    <td class="px-4 py-3.5 font-mono text-slate-500">project/public</td>
                                    <td class="px-4 py-3.5 font-mono text-slate-600 dark:text-slate-300">composer install &amp;&amp; php artisan migrate --force</td>
                                </tr>
                                <tr>
                                    <td class="px-5 py-3.5 font-semibold text-slate-800 dark:text-white">Express / Next.js / NestJS</td>
                                    <td class="px-4 py-3.5"><span class="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">Node.js</span></td>
                                    <td class="px-4 py-3.5 font-mono text-slate-500">appku</td>
                                    <td class="px-4 py-3.5 font-mono text-slate-600 dark:text-slate-300">npm install &amp;&amp; npm run build → Restart App</td>
                                </tr>
                                <tr>
                                    <td class="px-5 py-3.5 font-semibold text-slate-800 dark:text-white">React / Vue Vite (SPA Statis)</td>
                                    <td class="px-4 py-3.5"><span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-300">Statis</span></td>
                                    <td class="px-4 py-3.5 font-mono text-slate-500">appku/dist</td>
                                    <td class="px-4 py-3.5 font-mono text-slate-600 dark:text-slate-300">npm install &amp;&amp; npm run build</td>
                                </tr>
                                <tr>
                                    <td class="px-5 py-3.5 font-semibold text-slate-800 dark:text-white">HTML / CSS / PHP Native</td>
                                    <td class="px-4 py-3.5"><span class="rounded-full bg-blue-50 px-2.5 py-0.5 text-[10px] font-semibold text-blue-700 dark:bg-blue-500/15 dark:text-blue-300">PHP / Statis</span></td>
                                    <td class="px-4 py-3.5 font-mono text-slate-500">project</td>
                                    <td class="px-4 py-3.5 text-slate-500">Upload langsung via File Explorer / GitHub</td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </section>
            </div>

            <!-- Quick Navigation Footer -->
            <div class="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Link v-for="nav in [
                    { href: '/akun/domains', label: 'Domain & Runtime', icon: Globe },
                    { href: '/akun/databases', label: 'Kelola Database', icon: Database },
                    { href: '/akun/terminal', label: 'Buka Web Terminal', icon: Terminal },
                    { href: '/akun/github', label: 'GitHub & Webhook', icon: FolderGit2 },
                ]" :key="nav.href" :href="nav.href" class="group flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs font-semibold text-slate-700 transition hover:border-indigo-300 hover:text-indigo-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200">
                    <span class="inline-flex items-center gap-2"><component :is="nav.icon" :size="15" class="text-indigo-500" />{{ nav.label }}</span>
                    <ArrowRight :size="14" class="text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-indigo-600" />
                </Link>
            </div>
        </div>
    </PortalLayout>
</template>
