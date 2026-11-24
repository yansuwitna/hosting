<script setup>
import { onMounted, ref } from 'vue';
import { Link, router, usePage } from '@inertiajs/vue3';
import { Activity, BookOpen, ChevronRight, Clock, Cloud, Database, FileText, GitBranch, Globe, LayoutDashboard, LogOut, Menu, Moon, Network, PanelLeftClose, PanelLeftOpen, ScrollText, Server, ShieldCheck, Sun, Terminal, UserRound, Users, X } from '@lucide/vue';

defineProps({ title: { type: String, required: true }, user: { type: Object, required: true } });
const page = usePage();
const collapsed = ref(false);
const mobileOpen = ref(false);
const dark = ref(false);
const serverState = ref('checking');
const links = [
    { label: 'Dashboard', href: '/akun', icon: LayoutDashboard },
    { label: 'GitHub', href: '/akun/github', icon: GitBranch },
    { label: 'File Manager', href: '/akun/files', icon: FileText, external: true },
    { label: 'Database', href: '/akun/databases', icon: Database },
    { label: 'phpMyAdmin', href: '/akun/phpmyadmin/open', icon: Network, external: true },
    { label: 'Domain & Subdomain', href: '/akun/domains', icon: Globe },
    { label: 'Web Terminal', href: '/akun/terminal', icon: Terminal },
    { label: 'Cron Job', href: '/akun/cronjobs', icon: Clock },
    { label: 'Log Viewer', href: '/akun/logs', icon: ScrollText },
    { label: 'Profil Saya', href: '/akun/profile', icon: UserRound },
    { label: 'Panduan Deploy', href: '/akun/panduan', icon: BookOpen },
];
function active(href) { return href === '/akun' ? page.url === href : page.url.startsWith(href); }
function logout() { router.post('/logout'); }
function setTheme(value) { dark.value = value; document.documentElement.classList.toggle('dark', value); localStorage.setItem('hosting-theme', value ? 'dark' : 'light'); }
onMounted(async () => {
    setTheme(localStorage.getItem('hosting-theme') === 'dark');
    try {
        const response = await fetch('/api/public/server-status', { headers: { Accept: 'application/json' } });
        const result = await response.json();
        const database = result.data?.find((status) => status.key === 'database')?.status;
        serverState.value = database === 'operational' ? 'operational' : database === 'outage' ? 'outage' : 'unknown';
    } catch { serverState.value = 'unknown'; }
});
</script>

<template>
    <div class="min-h-screen bg-slate-50 font-sans text-slate-800 dark:bg-slate-950 dark:text-slate-100">
        <div v-if="mobileOpen" class="fixed inset-0 z-40 bg-slate-950/45 backdrop-blur-sm lg:hidden" @click="mobileOpen = false" />
        <aside :class="['fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-200 bg-white transition-all duration-300 dark:border-slate-800 dark:bg-slate-900',collapsed?'w-[84px]':'w-[264px]',mobileOpen?'translate-x-0':'-translate-x-full lg:translate-x-0']">
            <div class="flex h-[76px] items-center justify-between border-b border-slate-100 px-5 dark:border-slate-800" :class="collapsed?'lg:justify-center lg:px-3':''"><Link href="/akun" class="flex min-w-0 items-center gap-3"><span class="grid h-10 w-10 shrink-0 place-items-center rounded-[14px] bg-gradient-to-br from-indigo-500 to-blue-600 text-white shadow-md shadow-indigo-500/20"><Cloud :size="21"/></span><span v-if="!collapsed"><span class="block text-sm font-bold tracking-tight text-slate-900 dark:text-white">Hostpanel</span><span class="mt-0.5 block text-[9px] font-semibold uppercase tracking-[.17em] text-slate-400">Personal hosting</span></span></Link><button class="rounded-lg p-2 text-slate-400 lg:hidden" aria-label="Tutup navigasi" @click="mobileOpen=false"><X :size="18"/></button></div>
            <div class="px-4 pt-6" :class="collapsed?'lg:px-3':''"><p v-if="!collapsed" class="mb-3 px-2 text-[9px] font-bold uppercase tracking-[.17em] text-slate-400">Workspace</p><nav class="space-y-1" aria-label="Navigasi pengguna"><template v-for="item in links" :key="item.href"><a v-if="item.external" :href="item.href" target="_blank" rel="noopener noreferrer" :title="collapsed?item.label:undefined" class="relative flex h-10 items-center gap-3 rounded-xl px-3 text-[11px] font-semibold text-slate-500 transition hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white" @click="mobileOpen=false"><component :is="item.icon" :size="17" :stroke-width="1.8" class="shrink-0"/><span v-if="!collapsed">{{ item.label }}</span></a><Link v-else :href="item.href" :title="collapsed?item.label:undefined" :class="['relative flex h-10 items-center gap-3 rounded-xl px-3 text-[11px] font-semibold transition',active(item.href)?'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300':'text-slate-500 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white']" @click="mobileOpen=false"><span v-if="active(item.href)" class="absolute bottom-2 left-0 top-2 w-[3px] rounded-r bg-indigo-600"/><component :is="item.icon" :size="17" :stroke-width="1.8" class="shrink-0"/><span v-if="!collapsed">{{ item.label }}</span></Link></template></nav></div>
            <div class="mt-auto p-4" :class="collapsed?'lg:px-3':''"><div v-if="!collapsed" class="mb-4 flex items-center gap-2 rounded-xl border border-slate-100 px-3 py-2.5 dark:border-slate-800"><span class="h-2 w-2 rounded-full" :class="serverState==='operational'?'bg-emerald-500':serverState==='outage'?'bg-rose-500':'bg-amber-400'"/><span class="text-[10px] text-slate-500 dark:text-slate-400">{{ serverState==='operational'?'Server operational':serverState==='outage'?'Server disruption':'Status belum dipastikan' }}</span></div><div class="flex items-center gap-3 rounded-2xl border border-slate-100 p-2.5 dark:border-slate-800" :class="collapsed?'lg:justify-center lg:border-0 lg:p-0':''"><span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-violet-500 to-indigo-600 text-xs font-bold text-white">{{ user.nama.slice(0,1).toUpperCase() }}</span><span v-if="!collapsed" class="min-w-0 flex-1"><span class="block truncate text-[11px] font-semibold text-slate-800 dark:text-slate-100">{{ user.nama }}</span><span class="block truncate text-[9px] text-slate-400">@{{ user.username }}</span></span><button v-if="!collapsed" class="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10" title="Logout" @click="logout"><LogOut :size="15"/></button></div><button v-if="collapsed" class="mt-3 grid h-9 w-full place-items-center rounded-xl text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10" title="Logout" @click="logout"><LogOut :size="16"/></button></div>
        </aside>
        <div :class="['min-h-screen transition-[padding] duration-300',collapsed?'lg:pl-[84px]':'lg:pl-[264px]']">
            <header class="sticky top-0 z-30 flex h-[70px] items-center justify-between border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-xl dark:border-slate-800 dark:bg-slate-900/90 sm:px-7 xl:px-9"><div class="flex min-w-0 items-center gap-3"><button class="rounded-xl border border-slate-200 p-2 text-slate-500 lg:hidden dark:border-slate-700" aria-label="Buka navigasi" @click="mobileOpen=true"><Menu :size="17"/></button><button class="hidden rounded-xl p-2 text-slate-400 hover:bg-slate-100 lg:block dark:hover:bg-slate-800" :aria-label="collapsed?'Lebarkan sidebar':'Ciutkan sidebar'" @click="collapsed=!collapsed"><PanelLeftOpen v-if="collapsed" :size="17"/><PanelLeftClose v-else :size="17"/></button><h1 class="truncate text-sm font-semibold text-slate-900 dark:text-white">{{ title }}</h1></div><div class="flex items-center gap-1 sm:gap-3"><button class="grid h-9 w-9 place-items-center rounded-xl text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" :aria-label="dark?'Light mode':'Dark mode'" @click="setTheme(!dark)"><Sun v-if="dark" :size="17"/><Moon v-else :size="17"/></button><span class="hidden h-7 w-px bg-slate-200 sm:block dark:bg-slate-700"/><Link href="/akun/profile" class="flex items-center gap-2 rounded-xl px-2 py-1.5 transition hover:bg-slate-50 dark:hover:bg-slate-800"><span class="hidden text-right sm:block"><span class="block text-[10px] font-semibold text-slate-800 dark:text-slate-100">{{ user.nama }}</span><span class="block text-[9px] text-slate-400">{{ user.status }}</span></span><span class="grid h-8 w-8 place-items-center rounded-xl bg-indigo-100 text-[10px] font-bold text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">{{ user.nama.slice(0,1).toUpperCase() }}</span></Link></div></header>
            <main class="mx-auto w-full max-w-[1480px] px-4 py-7 sm:px-7 sm:py-9 xl:px-9"><div v-if="$page.props.flash?.status" class="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200" role="status">{{ $page.props.flash.status }}</div><slot/></main>
        </div>
    </div>
</template>
