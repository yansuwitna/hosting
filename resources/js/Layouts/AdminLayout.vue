<script setup>
import { computed, ref } from 'vue';
import { Link, router, usePage } from '@inertiajs/vue3';
import { Bell, ChevronRight, LayoutDashboard, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Palette, UserPlus, Users, X } from '@lucide/vue';

defineProps({ title: { type: String, required: true }, subtitle: { type: String, default: '' }, admin: { type: Object, default: () => ({}) } });

const page = usePage();
const collapsed = ref(false);
const mobileOpen = ref(false);
const noticeVisible = ref(true);
const isUsersPage = computed(() => page.url.startsWith('/admin/users'));
const logout = () => router.post('/admin/logout');
</script>

<template>
    <div class="min-h-screen bg-slate-50 font-sans text-slate-800 dark:bg-slate-950 dark:text-slate-100">
        <div v-if="mobileOpen" class="fixed inset-0 z-40 bg-slate-950/45 backdrop-blur-sm lg:hidden" @click="mobileOpen = false" />

        <aside :class="[
            'fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-200 bg-white transition-all duration-300 dark:border-slate-800 dark:bg-slate-900',
            collapsed ? 'w-[84px]' : 'w-[272px]',
            mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0',
        ]">
            <div class="flex h-[82px] items-center justify-between border-b border-slate-100 px-5 dark:border-slate-800" :class="collapsed ? 'lg:justify-center lg:px-3' : ''">
                <Link href="/admin" class="flex min-w-0 items-center gap-3">
                    <span class="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-indigo-500 via-indigo-600 to-blue-600 text-white shadow-lg shadow-indigo-500/25">
                        <svg viewBox="0 0 32 32" class="h-6 w-6" fill="none" aria-hidden="true"><path d="M8 22.5h15a4.5 4.5 0 0 0 .3-9A7.5 7.5 0 0 0 9 12a5.3 5.3 0 0 0-1 10.5Z" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/><path d="m13 19 3-3 3 3m-3-3v7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
                    </span>
                    <span v-if="!collapsed" class="min-w-0 leading-tight"><span class="block truncate text-[15px] font-bold tracking-tight text-slate-900 dark:text-white">Hostpanel</span><span class="mt-1 block text-[10px] font-semibold uppercase tracking-[.16em] text-slate-400">Admin workspace</span></span>
                </Link>
                <button class="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700 lg:hidden" aria-label="Tutup navigasi" @click="mobileOpen = false"><X :size="19" /></button>
            </div>

            <div class="px-4 pt-7" :class="collapsed ? 'lg:px-3' : ''">
                <p v-if="!collapsed" class="mb-3 px-3 text-[10px] font-bold uppercase tracking-[.17em] text-slate-400">Menu utama</p>
                <nav class="space-y-1.5" aria-label="Navigasi admin">
                    <Link href="/admin" class="group flex h-11 items-center gap-3 rounded-xl px-3 text-[13px] font-semibold transition" :class="page.url === '/admin' ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white'" :title="collapsed ? 'Dashboard' : undefined" @click="mobileOpen = false">
                        <LayoutDashboard :size="18" :stroke-width="1.8" class="shrink-0" /><span v-if="!collapsed">Dashboard</span><span v-if="page.url === '/admin'" class="ml-auto h-1.5 w-1.5 rounded-full bg-indigo-600" />
                    </Link>
                    <Link href="/admin/users" class="group flex h-11 items-center gap-3 rounded-xl px-3 text-[13px] font-semibold transition" :class="isUsersPage && page.url === '/admin/users' ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white'" :title="collapsed ? 'Data pengguna' : undefined" @click="mobileOpen = false">
                        <Users :size="18" :stroke-width="1.8" class="shrink-0" /><span v-if="!collapsed">Data Pengguna</span>
                    </Link>
                    <Link href="/admin/users/create" class="group flex h-11 items-center gap-3 rounded-xl px-3 text-[13px] font-semibold transition" :class="page.url === '/admin/users/create' ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white'" :title="collapsed ? 'Tambah pengguna' : undefined" @click="mobileOpen = false">
                        <UserPlus :size="18" :stroke-width="1.8" class="shrink-0" /><span v-if="!collapsed">Tambah Pengguna</span>
                    </Link>
                    <Link href="/admin/appearance" class="group flex h-11 items-center gap-3 rounded-xl px-3 text-[13px] font-semibold transition" :class="page.url.startsWith('/admin/appearance') ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white'" :title="collapsed ? 'Tampilan halaman utama' : undefined" @click="mobileOpen = false">
                        <Palette :size="18" :stroke-width="1.8" class="shrink-0" /><span v-if="!collapsed">Tampilan Home</span>
                    </Link>
                </nav>
            </div>

            <div class="mt-auto p-4" :class="collapsed ? 'lg:px-3' : ''">
                <div v-if="!collapsed" class="mb-4 rounded-2xl border border-indigo-100 bg-gradient-to-br from-indigo-50 to-blue-50 p-4 dark:border-indigo-900/60 dark:from-indigo-950/60 dark:to-slate-900">
                    <div class="flex items-center gap-2 text-indigo-700 dark:text-indigo-300"><span class="h-2 w-2 rounded-full bg-emerald-500 ring-4 ring-emerald-500/10"/><span class="text-[11px] font-semibold">Hosting service ready</span></div>
                    <p class="mt-2 text-[10px] leading-relaxed text-slate-500 dark:text-slate-400">Kelola akses pengguna dari satu workspace.</p>
                </div>
                <div class="flex items-center gap-3 rounded-2xl border border-slate-100 p-3 dark:border-slate-800" :class="collapsed ? 'lg:justify-center lg:border-0 lg:p-0' : ''">
                    <span class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-violet-500 to-indigo-600 text-sm font-bold text-white">{{ admin?.nama?.slice(0, 1)?.toUpperCase() || 'A' }}</span>
                    <span v-if="!collapsed" class="min-w-0 flex-1"><span class="block truncate text-xs font-semibold text-slate-800 dark:text-slate-100">{{ admin?.nama || 'Administrator' }}</span><span class="mt-1 block truncate text-[10px] text-slate-400">{{ admin?.username }}</span></span>
                    <button v-if="!collapsed" class="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10" title="Keluar" @click="logout"><LogOut :size="16" /></button>
                </div>
                <button v-if="collapsed" class="mt-3 flex h-10 w-full items-center justify-center rounded-xl text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10" title="Keluar" @click="logout"><LogOut :size="17" /></button>
            </div>
        </aside>

        <div :class="['min-h-screen transition-[padding] duration-300', collapsed ? 'lg:pl-[84px]' : 'lg:pl-[272px]']">
            <header class="sticky top-0 z-30 flex h-[76px] items-center justify-between border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-xl dark:border-slate-800 dark:bg-slate-900/90 sm:px-7 xl:px-10">
                <div class="flex min-w-0 items-center gap-3">
                    <button class="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 lg:hidden dark:border-slate-700 dark:hover:bg-slate-800" aria-label="Buka navigasi" @click="mobileOpen = true"><Menu :size="18" /></button>
                    <button class="hidden rounded-xl p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 lg:block dark:hover:bg-slate-800 dark:hover:text-white" :aria-label="collapsed ? 'Lebarkan sidebar' : 'Ciutkan sidebar'" @click="collapsed = !collapsed"><PanelLeftOpen v-if="collapsed" :size="18" /><PanelLeftClose v-else :size="18" /></button>
                    <div class="min-w-0"><div class="mb-1 flex items-center gap-1.5 text-[10px] font-medium text-slate-400"><span>Workspace</span><ChevronRight :size="12" /><span class="truncate text-slate-500 dark:text-slate-300">{{ title }}</span></div><h1 class="truncate text-base font-semibold tracking-tight text-slate-900 dark:text-white sm:text-lg">{{ title }}</h1></div>
                </div>
                <div class="flex items-center gap-2 sm:gap-4">
                    <button class="relative grid h-10 w-10 place-items-center rounded-xl text-slate-500 transition hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Notifikasi"><Bell :size="18" :stroke-width="1.8"/><span class="absolute right-2.5 top-2.5 h-1.5 w-1.5 rounded-full bg-indigo-500 ring-2 ring-white dark:ring-slate-900"/></button>
                    <span class="hidden h-8 w-px bg-slate-200 sm:block dark:bg-slate-700"/>
                    <div class="hidden items-center gap-3 sm:flex"><span class="text-right"><span class="block text-xs font-semibold text-slate-800 dark:text-slate-100">{{ admin?.nama || 'Administrator' }}</span><span class="block text-[10px] text-slate-400">Administrator</span></span><span class="grid h-9 w-9 place-items-center rounded-xl bg-indigo-100 text-xs font-bold text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">{{ admin?.nama?.slice(0, 1)?.toUpperCase() || 'A' }}</span></div>
                </div>
            </header>

            <main class="mx-auto w-full max-w-[1500px] px-4 py-7 sm:px-7 sm:py-9 xl:px-10">
                <p v-if="subtitle" class="-mt-3 mb-6 text-xs leading-relaxed text-slate-500 dark:text-slate-400">{{ subtitle }}</p>
                <div v-if="$page.props.flash?.status && noticeVisible" class="mb-6 flex items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200" role="status"><span>{{ $page.props.flash.status }}</span><button class="text-emerald-700 hover:text-emerald-950 dark:text-emerald-300" aria-label="Tutup pemberitahuan" @click="noticeVisible = false"><X :size="16" /></button></div>
                <slot />
            </main>
        </div>
    </div>
</template>
