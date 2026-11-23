<script setup>
import { Head, Link } from '@inertiajs/vue3';
import { CircleAlert, LockKeyhole, TerminalSquare } from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

defineProps({user:Object,terminalReady:Boolean});
</script>

<template>
    <Head title="Web Terminal — Hostpanel"/><PortalLayout title="Web Terminal" :user="user">
        <div class="mx-auto max-w-4xl"><div class="mb-7"><p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Developer tools</p><h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Web Terminal</h2><p class="mt-2 text-xs text-slate-500 dark:text-slate-400">Terminal terisolasi untuk mengelola lingkungan hosting Anda.</p></div><section class="overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 shadow-xl"><div class="flex items-center justify-between border-b border-white/10 bg-slate-900 px-4 py-3"><div class="flex items-center gap-2"><span class="h-2 w-2 rounded-full bg-rose-400"/><span class="h-2 w-2 rounded-full bg-amber-400"/><span class="h-2 w-2 rounded-full bg-emerald-400"/><span class="ml-2 font-mono text-[10px] text-slate-400">{{user.username}}@hosting:~</span></div><span class="rounded-full bg-amber-400/10 px-2.5 py-1 text-[9px] font-semibold text-amber-300">Sandbox unavailable</span></div><div class="grid min-h-[330px] place-items-center p-6 text-center"><div class="max-w-md"><div class="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-amber-400/20 bg-amber-400/10 text-amber-300"><LockKeyhole :size="23"/></div><h3 class="mt-5 text-sm font-semibold text-slate-100">Terminal belum diaktifkan</h3><p class="mt-2 text-xs leading-6 text-slate-400">Sesi terminal memerlukan sandbox terpisah per pengguna, batas resource, dan WebSocket gateway. Tidak ada shell host yang diekspos dari halaman ini.</p><div class="mt-5 flex items-start gap-2 rounded-xl border border-white/10 bg-white/[.03] p-3 text-left text-[10px] leading-5 text-slate-400"><CircleAlert :size="14" class="mt-0.5 shrink-0 text-amber-300"/>Terminal akan tersedia setelah sandbox container dan pengendali WebSocket terpasang.</div><Link href="/akun/profile" class="mt-5 inline-flex items-center gap-2 text-[10px] font-semibold text-indigo-300">Kembali ke profil</Link></div></div><div class="flex items-center justify-between border-t border-white/10 px-4 py-2.5 font-mono text-[9px] text-slate-500"><span>Secure session · isolated user environment</span><span>Disconnected</span></div></section></div>
    </PortalLayout>
</template>
