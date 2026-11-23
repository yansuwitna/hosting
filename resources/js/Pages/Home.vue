<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { Head, Link } from '@inertiajs/vue3';
import { Activity, ArrowRight, ArrowUpRight, Check, ChevronRight, Cloud, Code2, Database, Globe, HardDrive, Menu, Moon, Network, Server, ShieldCheck, Sun, Users, X, Zap } from '@lucide/vue';
import AnimatedCounter from '../Components/AnimatedCounter.vue';
import AdminStatCard from '../Components/AdminStatCard.vue';

const menuOpen = ref(false);
const dark = ref(false);
const loading = ref(true);
const dataError = ref(false);
const statistics = ref({ totalUsers: null, totalSubdomains: null, activeWebsites: null, uptimePercent: null, uptimeLabel: 'Monitoring belum terhubung' });
const statuses = ref([]);
const announcements = ref([]);
const activities = ref([]);
let refreshTimer;
let observer;

const statCards = computed(() => [
    { label: 'Total Pengguna', value: statistics.value.totalUsers, note: 'Akun terdaftar di platform', icon: Users, tone: 'bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-300' },
    { label: 'Total Subdomain', value: statistics.value.totalSubdomains, note: statistics.value.totalSubdomains === null ? 'Belum terhubung ke data domain' : 'Subdomain yang dikelola', icon: Globe, tone: 'bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300' },
    { label: 'Website Aktif', value: statistics.value.activeWebsites, note: 'Website berstatus aktif', icon: Server, tone: 'bg-violet-50 text-violet-600 dark:bg-violet-500/15 dark:text-violet-300' },
    { label: 'Uptime Server', value: statistics.value.uptimePercent, note: statistics.value.uptimeLabel, icon: Activity, tone: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-300', suffix: '%' },
]);

function formatStat(value, suffix = '') {
    return value === null || value === undefined ? '—' : `${Number(value).toLocaleString('id-ID')}${suffix}`;
}

async function loadPublicData() {
    const endpoints = ['statistics', 'server-status', 'announcements', 'recent-activities'];
    const results = await Promise.allSettled(endpoints.map((endpoint) => fetch(`/api/public/${endpoint}`, { headers: { Accept: 'application/json' } }).then((response) => {
        if (!response.ok) throw new Error(`Request ${endpoint} failed`);
        return response.json();
    })));
    let failed = false;
    results.forEach((result, index) => {
        if (result.status !== 'fulfilled') { failed = true; return; }
        const payload = result.value?.data;
        if (index === 0 && payload) statistics.value = { ...statistics.value, ...payload };
        if (index === 1 && Array.isArray(payload)) statuses.value = payload;
        if (index === 2 && Array.isArray(payload)) announcements.value = payload;
        if (index === 3 && Array.isArray(payload)) activities.value = payload;
    });
    dataError.value = failed;
    loading.value = false;
}

function setTheme(value) {
    dark.value = value;
    document.documentElement.classList.toggle('dark', value);
    localStorage.setItem('hosting-theme', value ? 'dark' : 'light');
}

onMounted(() => {
    setTheme(localStorage.getItem('hosting-theme') === 'dark');
    loadPublicData();
    refreshTimer = window.setInterval(loadPublicData, 60_000);
    observer = new IntersectionObserver((entries) => entries.forEach((entry) => {
        if (entry.isIntersecting) { entry.target.classList.add('is-visible'); observer.unobserve(entry.target); }
    }), { threshold: 0.12 });
    document.querySelectorAll('.reveal').forEach((element) => observer.observe(element));
});

onBeforeUnmount(() => { window.clearInterval(refreshTimer); observer?.disconnect(); });

function statusText(status) {
    return ({ operational: 'Operational', partial: 'Gangguan sebagian', outage: 'Gangguan', unknown: 'Belum dipantau' })[status] ?? 'Belum dipantau';
}
function statusClass(status) {
    return status === 'operational' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : status === 'outage' ? 'bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300' : status === 'partial' ? 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300' : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400';
}
</script>

<template>
    <Head title="Hosting Platform — Website Anda, Satu Workspace"><meta name="description" content="Kelola akun hosting dan layanan website melalui platform hosting yang praktis dan aman." /></Head>
    <div class="public-site min-h-screen overflow-hidden bg-white text-slate-900 transition-colors dark:bg-slate-950 dark:text-white">
        <header class="sticky top-0 z-40 border-b border-slate-200/70 bg-white/85 backdrop-blur-xl dark:border-slate-800/70 dark:bg-slate-950/80">
            <nav class="mx-auto flex h-[76px] max-w-7xl items-center justify-between px-5 sm:px-8" aria-label="Navigasi utama">
                <a href="#home" class="!text-slate-900 dark:!text-white flex items-center gap-3">
                    <span class="grid h-10 w-10 place-items-center rounded-[14px] bg-gradient-to-br from-indigo-500 to-blue-600 text-white shadow-lg shadow-indigo-500/20"><Cloud :size="22" /></span>
                    <span><span class="block text-[15px] font-bold tracking-tight">Hostpanel</span><span class="mt-0.5 block text-[9px] font-semibold uppercase tracking-[.19em] text-slate-400">Cloud hosting</span></span>
                </a>
                <div class="hidden items-center gap-8 md:flex">
                    <a href="#home" class="!text-slate-600 transition hover:!text-indigo-600 dark:!text-slate-300">Home</a>
                    <a href="#features" class="!text-slate-600 transition hover:!text-indigo-600 dark:!text-slate-300">Fitur</a>
                    <a href="#statistics" class="!text-slate-600 transition hover:!text-indigo-600 dark:!text-slate-300">Statistik</a>
                    <a href="#about" class="!text-slate-600 transition hover:!text-indigo-600 dark:!text-slate-300">Tentang</a>
                </div>
                <div class="hidden items-center gap-3 md:flex">
                    <button class="grid h-10 w-10 place-items-center rounded-xl text-slate-500 transition hover:bg-slate-100 dark:hover:bg-slate-800" :aria-label="dark ? 'Aktifkan light mode' : 'Aktifkan dark mode'" @click="setTheme(!dark)"><Sun v-if="dark" :size="18" /><Moon v-else :size="18" /></button>
                    <Link href="/login" class="rounded-xl px-4 py-2.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">Login Pengguna</Link>
                    <Link href="/admin/login" class="rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 px-4 py-2.5 text-xs font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:-translate-y-0.5 hover:shadow-lg">Admin</Link>
                </div>
                <button class="grid h-10 w-10 place-items-center rounded-xl border border-slate-200 text-slate-600 md:hidden dark:border-slate-700 dark:text-slate-200" :aria-label="menuOpen ? 'Tutup menu' : 'Buka menu'" @click="menuOpen = !menuOpen"><X v-if="menuOpen" :size="19" /><Menu v-else :size="19" /></button>
            </nav>
            <div v-if="menuOpen" class="border-t border-slate-100 bg-white px-5 py-4 md:hidden dark:border-slate-800 dark:bg-slate-950">
                <div class="mx-auto grid max-w-7xl gap-1"><a v-for="item in [['Home','#home'],['Fitur','#features'],['Statistik','#statistics'],['Tentang','#about']]" :key="item[0]" :href="item[1]" class="rounded-lg px-3 py-2.5 text-sm text-slate-600 hover:bg-slate-50 dark:text-slate-300 dark:hover:bg-slate-900" @click="menuOpen = false">{{ item[0] }}</a><Link href="/login" class="mt-2 rounded-xl bg-indigo-600 px-4 py-3 text-center text-sm font-semibold text-white">Login Pengguna</Link></div>
            </div>
        </header>

        <main>
            <section id="home" class="hero-grid relative isolate overflow-hidden bg-gradient-to-b from-indigo-50/80 via-white to-white dark:from-indigo-950/40 dark:via-slate-950 dark:to-slate-950">
                <div class="soft-orb absolute -left-24 top-28 -z-10 h-72 w-72 rounded-full bg-indigo-300/50 dark:bg-indigo-700/30"/><div class="soft-orb absolute right-0 top-20 -z-10 h-80 w-80 rounded-full bg-blue-300/40 dark:bg-blue-800/30"/>
                <div class="mx-auto grid max-w-7xl items-center gap-12 px-5 pb-20 pt-16 sm:px-8 sm:pb-24 sm:pt-20 lg:grid-cols-[1.03fr_.97fr] lg:gap-8 lg:py-24">
                    <div class="fade-up relative z-10">
                        <div class="mb-7 inline-flex items-center gap-2 rounded-full border border-indigo-100 bg-white/80 px-3.5 py-2 text-[10px] font-semibold text-indigo-700 shadow-sm dark:border-indigo-900 dark:bg-slate-900/80 dark:text-indigo-300"><span class="h-2 w-2 rounded-full bg-emerald-500"/> Platform hosting yang siap berkembang <ArrowUpRight :size="13" /></div>
                        <h1 class="max-w-[650px] text-[42px] font-semibold leading-[1.11] tracking-[-.055em] text-slate-950 sm:text-6xl xl:text-[68px] dark:text-white">Your Digital World <span class="bg-gradient-to-r from-indigo-600 via-violet-600 to-blue-600 bg-clip-text text-transparent">Starts Here</span></h1>
                        <p class="mt-6 max-w-xl text-sm leading-7 text-slate-600 sm:text-base sm:leading-8 dark:text-slate-300">Platform hosting modern untuk mengelola website, subdomain, dan layanan digital dengan mudah, cepat, dan aman.</p>
                        <div class="mt-9 flex flex-col gap-3 min-[420px]:flex-row"><Link href="/login" class="group inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 transition duration-200 hover:-translate-y-0.5 hover:shadow-xl">Login ke Dashboard <ArrowRight :size="16" class="transition group-hover:translate-x-1" /></Link><a href="#features" class="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white/80 px-6 py-3.5 text-sm font-semibold text-slate-700 transition hover:border-indigo-200 hover:bg-indigo-50/70 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-200 dark:hover:bg-slate-800">Jelajahi Layanan <ChevronRight :size="16" /></a></div>
                        <div class="mt-10 flex items-center gap-4 text-[11px] text-slate-500 dark:text-slate-400"><div class="flex -space-x-2"><span v-for="n in 3" :key="n" class="grid h-8 w-8 place-items-center rounded-full border-2 border-white bg-gradient-to-br from-indigo-100 to-blue-100 text-[10px] font-bold text-indigo-700 dark:border-slate-950 dark:from-indigo-900 dark:to-blue-900 dark:text-indigo-200">{{ ['H','W','D'][n-1] }}</span></div><span>Kelola layanan digital dalam satu workspace</span></div>
                    </div>
                    <div class="fade-up-delay relative mx-auto w-full max-w-[590px]">
                        <div class="relative rounded-[30px] border border-white/80 bg-gradient-to-br from-indigo-100/80 via-white/80 to-blue-100/80 p-4 shadow-2xl shadow-indigo-900/10 backdrop-blur sm:p-6 dark:border-slate-700/70 dark:from-slate-900 dark:via-indigo-950/50 dark:to-blue-950/50">
                            <div class="absolute -right-5 -top-8 h-32 w-32 rounded-full bg-violet-300/40 blur-3xl dark:bg-violet-600/20"/><div class="absolute -bottom-8 -left-5 h-32 w-32 rounded-full bg-blue-300/40 blur-3xl dark:bg-blue-600/20"/>
                            <div class="relative overflow-hidden rounded-[22px] border border-white/70 bg-white/70 px-4 pb-5 pt-4 shadow-xl backdrop-blur-xl sm:px-6 sm:pt-5 dark:border-white/10 dark:bg-slate-950/50">
                                <div class="flex items-center justify-between"><div class="flex items-center gap-2"><span class="h-2 w-2 rounded-full bg-rose-400"/><span class="h-2 w-2 rounded-full bg-amber-400"/><span class="h-2 w-2 rounded-full bg-emerald-400"/></div><span class="rounded-full bg-emerald-50 px-2.5 py-1 text-[9px] font-semibold text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">LIVE PLATFORM</span></div>
                                <svg viewBox="0 0 520 340" class="mt-4 h-auto w-full" fill="none" role="img" aria-label="Ilustrasi infrastruktur cloud hosting">
                                    <defs><linearGradient id="cloudFill" x1="141" y1="68" x2="365" y2="236" gradientUnits="userSpaceOnUse"><stop stop-color="#818CF8"/><stop offset="1" stop-color="#4F46E5"/></linearGradient><linearGradient id="rackFill" x1="208" y1="150" x2="323" y2="302" gradientUnits="userSpaceOnUse"><stop stop-color="#3347B6"/><stop offset="1" stop-color="#1E2C77"/></linearGradient><linearGradient id="baseFill" x1="96" y1="274" x2="412" y2="316" gradientUnits="userSpaceOnUse"><stop stop-color="#C7D2FE"/><stop offset="1" stop-color="#BFDBFE"/></linearGradient></defs>
                                    <ellipse cx="260" cy="294" rx="163" ry="22" fill="url(#baseFill)" opacity=".65"/><path d="M163 112a54 54 0 0 1 103-24 45 45 0 0 1 72 39c25 0 45 18 45 41s-20 41-45 41H164c-25 0-45-18-45-41 0-22 20-41 44-41Z" fill="url(#cloudFill)" opacity=".96"/><path d="M184 148h145M199 168h115" stroke="white" stroke-opacity=".42" stroke-width="2" stroke-linecap="round"/><path d="M215 197v-33a12 12 0 0 1 12-12h73a12 12 0 0 1 12 12v33" stroke="#818CF8" stroke-width="2" stroke-dasharray="5 7"/>
                                    <path d="M207 176h108a14 14 0 0 1 14 14v91a14 14 0 0 1-14 14H207a14 14 0 0 1-14-14v-91a14 14 0 0 1 14-14Z" fill="url(#rackFill)"/><path d="M219 194h84a7 7 0 0 1 7 7v15a7 7 0 0 1-7 7h-84a7 7 0 0 1-7-7v-15a7 7 0 0 1 7-7Zm0 34h84a7 7 0 0 1 7 7v15a7 7 0 0 1-7 7h-84a7 7 0 0 1-7-7v-15a7 7 0 0 1 7-7Zm0 34h84a7 7 0 0 1 7 7v5a7 7 0 0 1-7 7h-84a7 7 0 0 1-7-7v-5a7 7 0 0 1 7-7Z" fill="#5268D9"/><path d="M230 205h45m-45 34h45m-45 34h45" stroke="#A5B4FC" stroke-width="2" stroke-linecap="round"/><circle cx="294" cy="208" r="3" fill="#6EE7B7"/><circle cx="294" cy="242" r="3" fill="#6EE7B7"/><circle cx="294" cy="273" r="3" fill="#6EE7B7"/>
                                    <path d="M123 122 154 94m247 52 26 20M149 238l32 21m203-10 28-22" stroke="#818CF8" stroke-opacity=".7" stroke-width="2" stroke-dasharray="4 6"/><circle cx="121" cy="123" r="13" fill="#EEF2FF"/><circle cx="121" cy="123" r="5" fill="#6366F1"/><circle cx="428" cy="168" r="13" fill="#EFF6FF"/><circle cx="428" cy="168" r="5" fill="#3B82F6"/><circle cx="148" cy="261" r="11" fill="#F5F3FF"/><path d="m145 261 2 2 4-5" stroke="#8B5CF6" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>
                                </svg>
                                <div class="relative grid grid-cols-3 gap-2 sm:gap-3"><div class="rounded-xl border border-slate-100 bg-white/90 p-3 dark:border-slate-700 dark:bg-slate-900/80"><div class="text-[9px] text-slate-400">Websites</div><div class="mt-1 text-sm font-semibold text-slate-800 dark:text-white">{{ formatStat(statistics.activeWebsites) }}</div></div><div class="rounded-xl border border-slate-100 bg-white/90 p-3 dark:border-slate-700 dark:bg-slate-900/80"><div class="text-[9px] text-slate-400">Subdomain</div><div class="mt-1 text-sm font-semibold text-slate-800 dark:text-white">{{ formatStat(statistics.totalSubdomains) }}</div></div><div class="rounded-xl border border-slate-100 bg-white/90 p-3 dark:border-slate-700 dark:bg-slate-900/80"><div class="text-[9px] text-slate-400">Server</div><div class="mt-1 flex items-center gap-1.5 text-[11px] font-semibold text-emerald-600"><span class="h-1.5 w-1.5 rounded-full bg-emerald-500"/>{{ statusText(statuses.find((service) => service.key === 'web')?.status || 'unknown') }}</div></div></div>
                            </div>
                        </div>
                        <div class="float-slow absolute -left-5 top-1/3 hidden items-center gap-3 rounded-2xl border border-white bg-white/95 px-4 py-3 shadow-xl shadow-indigo-950/10 sm:flex dark:border-slate-700 dark:bg-slate-900/95"><span class="grid h-9 w-9 place-items-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300"><ShieldCheck :size="18"/></span><span><span class="block text-[10px] text-slate-400">Secure access</span><span class="block text-xs font-semibold text-slate-800 dark:text-white">Protected by design</span></span></div>
                        <div class="float-delay absolute -right-3 bottom-8 hidden items-center gap-3 rounded-2xl border border-white bg-white/95 px-4 py-3 shadow-xl shadow-indigo-950/10 sm:flex dark:border-slate-700 dark:bg-slate-900/95"><span class="grid h-9 w-9 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><Zap :size="17"/></span><span><span class="block text-[10px] text-slate-400">One workspace</span><span class="block text-xs font-semibold text-slate-800 dark:text-white">Hosting, simplified</span></span></div>
                    </div>
                </div>
            </section>

            <section id="statistics" class="relative z-10 mx-auto -mt-3 max-w-7xl px-5 sm:px-8">
                <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                    <article v-for="(stat, index) in statCards" :key="stat.label" class="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-lg shadow-slate-900/[.035] transition duration-300 hover:-translate-y-1 hover:shadow-xl dark:border-slate-800 dark:bg-slate-900" :style="{ animationDelay: `${index * 70}ms` }">
                        <div class="flex items-start justify-between"><div><p class="text-xs font-medium text-slate-500 dark:text-slate-400">{{ stat.label }}</p><p class="mt-4 text-3xl font-semibold tracking-tight text-slate-900 dark:text-white"><span v-if="loading" class="inline-block h-8 w-20 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800"/><span v-else>{{ formatStat(stat.value, stat.suffix) }}</span></p></div><div class="grid h-11 w-11 place-items-center rounded-2xl" :class="stat.tone"><component :is="stat.icon" :size="20"/></div></div>
                        <p class="mt-3 text-[10px] text-slate-400">{{ stat.note }}</p>
                    </article>
                </div>
                <p v-if="dataError" class="mt-3 text-right text-[10px] text-amber-600 dark:text-amber-400">Sebagian informasi publik belum dapat dimuat. Data akan dicoba lagi otomatis.</p>
            </section>

            <section id="features" class="mx-auto max-w-7xl px-5 py-24 sm:px-8 sm:py-28">
                <div class="reveal mx-auto max-w-2xl text-center"><p class="text-[10px] font-bold uppercase tracking-[.2em] text-indigo-600 dark:text-indigo-400">One platform, multiple possibilities</p><h2 class="mt-4 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl dark:text-white">One Platform, Multiple Possibilities</h2><p class="mt-4 text-sm leading-7 text-slate-500 dark:text-slate-400">Kelola kebutuhan hosting dan website Anda dalam satu platform yang terintegrasi.</p></div>
                <div class="mt-14 grid gap-5 md:grid-cols-3"><article v-for="item in [{icon:Globe,title:'Easy Subdomain Management',body:'Buat dan kelola subdomain dengan alur yang sederhana.'},{icon:Activity,title:'Reliable Hosting Infrastructure',body:'Infrastruktur dirancang untuk menjaga layanan tetap stabil.'},{icon:ShieldCheck,title:'Secure & Centralized Access',body:'Akses layanan melalui sistem terpusat dengan kontrol akun.'}]" :key="item.title" class="reveal group rounded-2xl border border-slate-200/80 bg-white p-7 shadow-sm transition duration-300 hover:-translate-y-1 hover:border-indigo-200 hover:shadow-xl hover:shadow-indigo-950/5 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-indigo-900"><div class="grid h-12 w-12 place-items-center rounded-2xl bg-indigo-50 text-indigo-600 transition group-hover:bg-indigo-600 group-hover:text-white dark:bg-indigo-500/10 dark:text-indigo-300"><component :is="item.icon" :size="21"/></div><h3 class="mt-6 text-base font-semibold text-slate-900 dark:text-white">{{ item.title }}</h3><p class="mt-3 text-xs leading-6 text-slate-500 dark:text-slate-400">{{ item.body }}</p><div class="mt-6 flex items-center gap-1 text-[11px] font-semibold text-indigo-600 dark:text-indigo-400">Explore feature <ArrowRight :size="13"/></div></article></div>
            </section>

            <section id="about" class="bg-slate-50 py-20 dark:bg-slate-900/40">
                <div class="mx-auto grid max-w-7xl gap-12 px-5 sm:px-8 lg:grid-cols-[.9fr_1.1fr] lg:items-center">
                    <div class="reveal"><p class="text-[10px] font-bold uppercase tracking-[.2em] text-indigo-600 dark:text-indigo-400">Infrastructure overview</p><h2 class="mt-4 max-w-lg text-3xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-4xl dark:text-white">Semua layanan penting dalam satu alur.</h2><p class="mt-4 max-w-lg text-sm leading-7 text-slate-500 dark:text-slate-400">Mulai dari website hingga pengelolaan akses, Hostpanel membantu Anda mengatur fondasi digital secara praktis.</p><Link href="/login" class="mt-7 inline-flex items-center gap-2 text-xs font-semibold text-indigo-600 dark:text-indigo-400">Masuk ke workspace <ArrowRight :size="15"/></Link></div>
                    <div class="reveal rounded-[26px] border border-slate-200 bg-white p-5 shadow-sm sm:p-8 dark:border-slate-800 dark:bg-slate-900">
                        <div class="grid grid-cols-2 gap-3 sm:grid-cols-3"><div v-for="item in [{icon:Cloud,label:'Cloud server'},{icon:Server,label:'Web hosting'},{icon:Network,label:'DNS management'},{icon:Globe,label:'Subdomain'},{icon:Database,label:'Database'},{icon:ShieldCheck,label:'Security'}]" :key="item.label" class="flex min-h-[104px] flex-col justify-between rounded-2xl border border-slate-100 bg-slate-50/70 p-4 transition hover:border-indigo-100 hover:bg-indigo-50/60 dark:border-slate-800 dark:bg-slate-950/50 dark:hover:border-indigo-900"><component :is="item.icon" :size="20" class="text-indigo-600 dark:text-indigo-400"/><span class="text-[11px] font-medium text-slate-700 dark:text-slate-200">{{ item.label }}</span></div></div>
                    </div>
                </div>
            </section>

            <section class="mx-auto max-w-7xl px-5 py-24 sm:px-8">
                <div class="grid gap-10 lg:grid-cols-2">
                    <div class="reveal"><div class="flex items-end justify-between gap-3"><div><p class="text-[10px] font-bold uppercase tracking-[.2em] text-indigo-600 dark:text-indigo-400">Public information</p><h2 class="mt-3 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Aktivitas & pengumuman</h2></div><span class="rounded-full bg-slate-100 px-3 py-1 text-[9px] font-semibold text-slate-500 dark:bg-slate-800 dark:text-slate-400">Publik</span></div>
                        <div class="mt-6 space-y-3"><div v-if="activities.length" v-for="(item,index) in activities" :key="index" class="flex items-start gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"><span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><Activity :size="17"/></span><div class="min-w-0"><p class="text-xs font-semibold text-slate-800 dark:text-white">{{ item.title }}</p><p class="mt-1 text-[10px] text-slate-400">{{ item.publishedAt ? new Date(item.publishedAt).toLocaleDateString('id-ID', { dateStyle: 'medium' }) : 'Baru saja' }}</p></div></div><div v-else-if="!loading" class="rounded-2xl border border-dashed border-slate-200 p-7 text-center dark:border-slate-700"><p class="text-xs font-medium text-slate-600 dark:text-slate-300">Belum ada aktivitas publik</p><p class="mt-1 text-[10px] text-slate-400">Aktivitas pribadi pengguna tidak ditampilkan di sini.</p></div><div v-if="announcements.length" v-for="notice in announcements" :key="notice.id" class="rounded-2xl border border-indigo-100 bg-indigo-50/50 p-4 dark:border-indigo-900 dark:bg-indigo-950/30"><p class="text-xs font-semibold text-indigo-900 dark:text-indigo-200">{{ notice.title }}</p><p class="mt-1 text-[11px] leading-5 text-indigo-800/80 dark:text-indigo-200/70">{{ notice.body }}</p></div><div v-else-if="!loading" class="rounded-2xl border border-slate-200/80 bg-white p-4 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">Tidak ada pengumuman layanan saat ini.</div></div>
                    </div>
                    <div class="reveal"><div class="flex items-end justify-between gap-3"><div><p class="text-[10px] font-bold uppercase tracking-[.2em] text-indigo-600 dark:text-indigo-400">Live service status</p><h2 class="mt-3 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Status layanan</h2></div><span class="inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1 text-[9px] font-semibold text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"><span class="h-1.5 w-1.5 rounded-full bg-emerald-500"/>Status publik</span></div>
                        <div class="mt-6 divide-y divide-slate-100 rounded-2xl border border-slate-200/80 bg-white px-5 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900"><div v-for="service in statuses" :key="service.key" class="flex items-center justify-between gap-3 py-4"><div class="flex items-center gap-3"><span class="grid h-9 w-9 place-items-center rounded-xl bg-slate-50 text-slate-500 dark:bg-slate-800 dark:text-slate-300"><component :is="({web:Server,dns:Globe,database:Database,hosting:HardDrive})[service.key] || Server" :size="17"/></span><span class="text-xs font-medium text-slate-700 dark:text-slate-200">{{ service.label }}</span></div><span class="rounded-full px-2.5 py-1 text-[9px] font-semibold" :class="statusClass(service.status)">{{ statusText(service.status) }}</span></div><div v-if="!statuses.length" v-for="item in ['Web Server','DNS Service','Database','Hosting Service']" :key="item" class="flex items-center justify-between py-4"><span class="h-3 w-24 animate-pulse rounded bg-slate-100 dark:bg-slate-800"/><span class="h-5 w-20 animate-pulse rounded-full bg-slate-100 dark:bg-slate-800"/></div></div>
                    </div>
                </div>
            </section>

            <section class="px-5 pb-20 sm:px-8"><div class="relative mx-auto max-w-7xl overflow-hidden rounded-[28px] bg-gradient-to-r from-indigo-700 via-indigo-600 to-blue-600 px-7 py-12 text-center shadow-xl shadow-indigo-900/15 sm:px-14 sm:py-16"><div class="absolute -left-16 -top-24 h-64 w-64 rounded-full bg-white/10 blur-3xl"/><div class="absolute -bottom-32 -right-10 h-72 w-72 rounded-full bg-blue-300/20 blur-3xl"/><div class="relative"><p class="text-[10px] font-semibold uppercase tracking-[.2em] text-indigo-100">Start building today</p><h2 class="mx-auto mt-4 max-w-2xl text-3xl font-semibold tracking-tight text-white sm:text-4xl">Ready to Build Your Digital Presence?</h2><p class="mx-auto mt-4 max-w-xl text-sm leading-7 text-indigo-100">Mulai kelola website dan subdomain Anda melalui platform hosting kami.</p><Link href="/login" class="mt-8 inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3.5 text-xs font-semibold text-indigo-700 shadow-lg transition hover:-translate-y-0.5 hover:shadow-xl">Login to Dashboard <ArrowRight :size="15"/></Link></div></div></section>
        </main>

        <footer class="border-t border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950"><div class="mx-auto grid max-w-7xl gap-10 px-5 py-12 sm:px-8 md:grid-cols-[1.4fr_.7fr_.9fr]"><div><a href="#home" class="!text-slate-900 dark:!text-white inline-flex items-center gap-3"><span class="grid h-9 w-9 place-items-center rounded-xl bg-indigo-600 text-white"><Cloud :size="19"/></span><span class="text-sm font-bold">Hostpanel</span></a><p class="mt-4 max-w-sm text-xs leading-6 text-slate-500 dark:text-slate-400">Platform hosting modern untuk mengelola website dan layanan digital dengan lebih mudah.</p></div><div><h3 class="text-xs font-semibold text-slate-900 dark:text-white">Quick links</h3><div class="mt-4 grid gap-3 text-xs text-slate-500 dark:text-slate-400"><a href="#features" class="hover:!text-indigo-600">Fitur</a><a href="#statistics" class="hover:!text-indigo-600">Statistik</a><Link href="/login" class="hover:!text-indigo-600">Login pengguna</Link><Link href="/admin/login" class="hover:!text-indigo-600">Admin</Link></div></div><div><h3 class="text-xs font-semibold text-slate-900 dark:text-white">Informasi layanan</h3><p class="mt-4 text-xs leading-6 text-slate-500 dark:text-slate-400">Untuk bantuan akun dan layanan hosting, hubungi administrator platform Anda.</p></div></div><div class="border-t border-slate-200 py-5 text-center text-[10px] text-slate-400 dark:border-slate-800">© {{ new Date().getFullYear() }} Hostpanel. All rights reserved.</div></footer>
    </div>
</template>
