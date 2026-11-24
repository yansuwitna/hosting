<script setup>
import { ref } from 'vue';
import { Head, Link, router } from '@inertiajs/vue3';
import { ArrowLeft, Ban, CheckCircle2, Database, FileText, Globe, HardDrive, LoaderCircle, ShieldCheck, UserRound } from '@lucide/vue';
import AdminLayout from '../../../Layouts/AdminLayout.vue';

const props = defineProps({
    admin: Object,
    user: Object,
    settings: Object,
    diskUsage: Object,
    fileCount: Number,
    databaseAccount: String,
    domains: Array,
    databases: Array,
    activities: Object,
});

const togglingStatus = ref(false);

function dateLabel(value) {
    return value ? new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' }) : '—';
}

function sizeLabel(value) {
    const bytes = Number(value || 0);
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
    if (bytes < 1073741824) return `${(bytes / 1048576).toFixed(1)} MB`;
    return `${(bytes / 1073741824).toFixed(2)} GB`;
}

function toggleAccountStatus() {
    const suspending = props.user.status === 'aktif';
    const message = suspending
        ? `Tangguhkan akun @${props.user.username}? Semua situs akan menampilkan 503, layanan Node.js & cron job dihentikan, dan login portal diblokir.`
        : `Aktifkan kembali akun @${props.user.username}? Semua situs, layanan Node.js, dan cron job aktif akan dipulihkan.`;
    if (!window.confirm(message)) return;

    router.post(`/admin/users/${encodeURIComponent(props.user.username)}/toggle-status`, {}, {
        preserveScroll: true,
        onStart: () => { togglingStatus.value = true; },
        onFinish: () => { togglingStatus.value = false; },
    });
}
</script>

<template>
    <Head :title="`Detail ${user.username} — Hostpanel`" />
    <AdminLayout title="Detail Pengguna" subtitle="Ringkasan akun, kuota disk, dan kontrol penangguhan layanan." :admin="admin">
        <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
            <div>
                <p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Pengguna / Detail</p>
                <div class="mt-2 flex items-center gap-2.5">
                    <h2 class="text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">{{ user.nama }}</h2>
                    <span
                        class="rounded-full px-2.5 py-1 text-[10px] font-semibold"
                        :class="user.status === 'aktif' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'"
                    >
                        {{ user.status === 'aktif' ? 'Aktif' : 'Ditangguhkan' }}
                    </span>
                </div>
                <p class="mt-1 text-xs text-slate-500">@{{ user.username }} · {{ user.email }}</p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
                <button
                    type="button"
                    :disabled="togglingStatus"
                    class="inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition disabled:opacity-60"
                    :class="user.status === 'aktif' ? 'bg-rose-600 hover:bg-rose-700' : 'bg-emerald-600 hover:bg-emerald-700'"
                    @click="toggleAccountStatus"
                >
                    <LoaderCircle v-if="togglingStatus" :size="15" class="animate-spin" />
                    <Ban v-else-if="user.status === 'aktif'" :size="15" />
                    <CheckCircle2 v-else :size="15" />
                    {{ user.status === 'aktif' ? 'Tangguhkan Akun' : 'Aktifkan Kembali' }}
                </button>
                <Link href="/admin/users" class="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                    <ArrowLeft :size="15" />Kembali ke Data Pengguna
                </Link>
            </div>
        </div>

        <p v-if="$page.props.errors?.status" class="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
            {{ $page.props.errors.status }}
        </p>

        <section class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <article class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"><div class="flex items-center gap-3"><span class="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><Globe :size="18"/></span><div><p class="text-[10px] text-slate-400">Domain</p><p class="mt-1 text-lg font-semibold text-slate-900 dark:text-white">{{ domains.length }} <span class="text-xs font-normal text-slate-400">/ {{ settings?.domain_quota ?? 5 }}</span></p></div></div></article>
            <article class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"><div class="flex items-center gap-3"><span class="grid h-10 w-10 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300"><Database :size="18"/></span><div><p class="text-[10px] text-slate-400">Database</p><p class="mt-1 text-lg font-semibold text-slate-900 dark:text-white">{{ databases.length }} <span class="text-xs font-normal text-slate-400">/ {{ settings?.database_quota ?? 5 }}</span></p></div></div></article>
            <article class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"><div class="flex items-center gap-3"><span class="grid h-10 w-10 place-items-center rounded-xl bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-300"><FileText :size="18"/></span><div><p class="text-[10px] text-slate-400">File di public_html</p><p class="mt-1 text-lg font-semibold text-slate-900 dark:text-white">{{ fileCount ?? '—' }}</p></div></div></article>
            <article class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div class="flex items-center gap-3">
                    <span class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300"><HardDrive :size="18"/></span>
                    <div class="min-w-0 flex-1">
                        <p class="text-[10px] text-slate-400">Kuota Disk</p>
                        <p class="mt-1 truncate text-sm font-semibold text-slate-900 dark:text-white">{{ sizeLabel(diskUsage?.totalBytes) }} <span class="text-[11px] font-normal text-slate-400">/ {{ sizeLabel(diskUsage?.quotaBytes) }}</span></p>
                        <div class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                            <div class="h-full rounded-full" :class="(diskUsage?.percent ?? 0) >= 95 ? 'bg-rose-500' : (diskUsage?.percent ?? 0) >= 80 ? 'bg-amber-500' : 'bg-emerald-500'" :style="{ width: `${diskUsage?.percent ?? 0}%` }" />
                        </div>
                        <p class="mt-1 text-[9px] text-slate-400">File {{ sizeLabel(diskUsage?.filesBytes) }} · DB {{ sizeLabel(diskUsage?.databaseBytes) }}</p>
                    </div>
                </div>
            </article>
        </section>

        <div class="mt-5 grid gap-5 xl:grid-cols-2">
            <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"><header class="flex items-center gap-2 border-b border-slate-100 px-5 py-4 dark:border-slate-800"><Globe :size="16" class="text-indigo-600"/><h3 class="text-xs font-semibold text-slate-900 dark:text-white">Domain &amp; Subdomain</h3></header><div v-if="domains.length" class="divide-y divide-slate-100 dark:divide-slate-800"><article v-for="domain in domains" :key="domain.id" class="px-5 py-4"><div class="flex items-center justify-between gap-3"><p class="font-mono text-xs font-semibold text-slate-800 dark:text-slate-100">{{ domain.subdomain }}.{{ domain.root_domain }}</p><div class="flex items-center gap-1.5"><span class="rounded-full bg-indigo-50 px-2 py-0.5 text-[9px] font-semibold uppercase text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">{{ domain.runtime || 'php' }}{{ domain.runtime_version ? ` ${domain.runtime_version}` : '' }}</span><span class="rounded-full px-2.5 py-0.5 text-[9px] font-semibold" :class="domain.status === 'active' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'">{{ domain.status }}</span></div></div><p class="mt-2 break-all text-[10px] text-slate-400">{{ domain.document_root }}</p><p class="mt-1 text-[9px] text-slate-400">SSL: {{ domain.ssl_status }} · dibuat {{ dateLabel(domain.created_at) }}</p></article></div><p v-else class="px-5 py-8 text-center text-xs text-slate-400">Belum ada domain.</p></section>

            <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"><header class="flex items-center gap-2 border-b border-slate-100 px-5 py-4 dark:border-slate-800"><Database :size="16" class="text-blue-600"/><h3 class="text-xs font-semibold text-slate-900 dark:text-white">Database</h3></header><div v-if="databases.length" class="divide-y divide-slate-100 dark:divide-slate-800"><article v-for="database in databases" :key="database.id" class="flex items-center justify-between gap-3 px-5 py-4"><div><p class="font-mono text-xs font-semibold text-slate-800 dark:text-slate-100">{{ database.database_name }}</p></div><span class="text-[9px] text-slate-400">{{ dateLabel(database.created_at) }}</span></article></div><p v-else class="px-5 py-8 text-center text-xs text-slate-400">Belum ada database.</p></section>
        </div>

        <div class="mt-5 grid gap-5 xl:grid-cols-[.85fr_1.15fr]">
            <section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"><header class="flex items-center gap-2"><UserRound :size="16" class="text-violet-600"/><h3 class="text-xs font-semibold text-slate-900 dark:text-white">Informasi akun</h3></header><dl class="mt-5 space-y-4 text-[10px]"><div class="flex justify-between gap-3"><dt class="text-slate-400">Status</dt><dd class="font-semibold text-slate-700 dark:text-slate-200">{{ user.status }}</dd></div><div class="flex justify-between gap-3"><dt class="text-slate-400">Terdaftar</dt><dd class="text-right text-slate-700 dark:text-slate-200">{{ dateLabel(user.created_at) }}</dd></div><div class="flex justify-between gap-3"><dt class="text-slate-400">Home</dt><dd class="break-all text-right font-mono text-slate-700 dark:text-slate-200">/home/{{ user.username }}</dd></div><div class="flex justify-between gap-3"><dt class="text-slate-400">Kuota disk</dt><dd class="text-slate-700 dark:text-slate-200">{{ sizeLabel(diskUsage?.totalBytes) }} / {{ settings?.disk_quota ?? 1024 }} MB ({{ diskUsage?.percent ?? 0 }}%)</dd></div><div class="flex justify-between gap-3"><dt class="text-slate-400">Kuota domain</dt><dd class="text-slate-700 dark:text-slate-200">{{ domains.filter(domain => domain.status === 'active' || domain.status === 'pending').length }} / {{ settings?.domain_quota ?? 0 }}</dd></div><div class="flex justify-between gap-3"><dt class="text-slate-400">Akun login phpMyAdmin</dt><dd class="font-mono text-slate-700 dark:text-slate-200">{{ databaseAccount || 'Belum dibuat' }}</dd></div><div class="flex justify-between gap-3"><dt class="text-slate-400">Kuota database</dt><dd class="text-slate-700 dark:text-slate-200">{{ databases.length }} / {{ settings?.database_quota ?? 0 }}</dd></div><div class="flex items-center gap-2 border-t border-slate-100 pt-4 text-slate-400 dark:border-slate-800"><ShieldCheck :size="14"/>Password tidak ditampilkan.</div></dl></section>
            <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"><header class="border-b border-slate-100 px-5 py-4 dark:border-slate-800"><h3 class="text-xs font-semibold text-slate-900 dark:text-white">Aktivitas pengguna</h3><p class="mt-1 text-[10px] text-slate-400">Menampilkan {{ activities.data.length }} dari {{ activities.total }} catatan aktivitas.</p></header><div v-if="activities.data.length" class="divide-y divide-slate-100 dark:divide-slate-800"><article v-for="(activity, index) in activities.data" :key="`${activity.created_at}-${index}`" class="flex gap-3 px-5 py-3.5"><span class="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-indigo-500"/><div class="min-w-0"><p class="text-[10px] font-semibold text-slate-700 dark:text-slate-200">{{ activity.aktivitas }}</p><p class="mt-1 text-[10px] leading-5 text-slate-500 dark:text-slate-400">{{ activity.deskripsi }}</p><p class="mt-1 text-[9px] text-slate-400">{{ dateLabel(activity.created_at) }}</p></div></article></div><p v-else class="px-5 py-8 text-center text-xs text-slate-400">Belum ada aktivitas.</p><div v-if="activities.last_page > 1" class="flex justify-between border-t border-slate-100 px-5 py-3 text-[10px] dark:border-slate-800"><Link v-if="activities.prev_page_url" :href="activities.prev_page_url" class="text-indigo-600">Sebelumnya</Link><span v-else/><span class="text-slate-400">{{ activities.current_page }} / {{ activities.last_page }}</span><Link v-if="activities.next_page_url" :href="activities.next_page_url" class="text-indigo-600">Berikutnya</Link></div></section>
        </div>
    </AdminLayout>
</template>
