<script setup>
import { reactive, watch } from 'vue';
import { Head, Link, router } from '@inertiajs/vue3';
import { ArrowDownWideNarrow, ArrowLeft, ArrowRight, Plus, Search, SlidersHorizontal, Users } from '@lucide/vue';
import AdminLayout from '../../../Layouts/AdminLayout.vue';

const props = defineProps({ admin: Object, users: Object, filters: Object });
const query = reactive({ search: props.filters.search || '', status: props.filters.status || '', sort: props.filters.sort || 'newest' });
let debounceTimer;

function applyFilters() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(() => router.get('/admin/users', query, { preserveState: true, preserveScroll: true, replace: true }), 220);
}

watch(() => query.status, applyFilters);
watch(() => query.sort, applyFilters);
function pageLabel(label) { return label.replace('&laquo;', '‹').replace('&raquo;', '›'); }
function dateLabel(value) { return new Date(value).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' }); }
</script>

<template>
    <Head title="Data Pengguna — Hostpanel" />
    <AdminLayout title="Data Pengguna" subtitle="Cari, filter, dan tinjau akun pengguna hosting yang terdaftar." :admin="admin">
        <div class="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><div class="flex items-center gap-2 text-[10px] font-semibold text-slate-400"><Users :size="13"/> {{ users.total.toLocaleString('id-ID') }} akun terdaftar</div><h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Semua pengguna</h2></div><Link href="/admin/users/create" class="inline-flex w-fit items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 px-4 py-3 text-xs font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:-translate-y-0.5"><Plus :size="16"/>Tambah Pengguna</Link></div>
        <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div class="flex flex-col gap-3 border-b border-slate-100 p-4 dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between sm:px-5">
                <div class="relative w-full sm:max-w-[350px]"><Search :size="16" class="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"/><input v-model="query.search" type="search" placeholder="Cari username, nama, atau email" class="h-10 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-xs outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white" @input="applyFilters" @keydown.enter="router.get('/admin/users', query, { preserveState: true })" /></div>
                <div class="flex flex-wrap items-center gap-2"><div class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 dark:border-slate-700"><SlidersHorizontal :size="14" class="text-slate-400"/><select v-model="query.status" class="h-10 min-w-[118px] border-0 bg-transparent pr-5 text-[11px] text-slate-600 outline-none dark:text-slate-300"><option value="">Semua status</option><option value="aktif">Aktif</option><option value="nonaktif">Nonaktif</option></select></div><div class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 dark:border-slate-700"><ArrowDownWideNarrow :size="14" class="text-slate-400"/><select v-model="query.sort" class="h-10 min-w-[150px] border-0 bg-transparent pr-5 text-[11px] text-slate-600 outline-none dark:text-slate-300"><option value="newest">Terbaru dahulu</option><option value="oldest">Terlama dahulu</option></select></div></div>
            </div>
            <div class="overflow-x-auto"><table class="w-full min-w-[740px] text-left"><thead><tr class="bg-slate-50/80 text-[9px] font-bold uppercase tracking-[.13em] text-slate-400 dark:bg-slate-950/60"><th class="w-16 px-5 py-3.5">No</th><th class="px-4 py-3.5">Username</th><th class="px-4 py-3.5">Nama</th><th class="px-4 py-3.5">Email</th><th class="px-4 py-3.5">Status</th><th class="px-4 py-3.5">Tanggal daftar</th></tr></thead><tbody><tr v-for="(user,index) in users.data" :key="user.username" class="border-t border-slate-100 text-xs transition hover:bg-slate-50/60 dark:border-slate-800 dark:hover:bg-slate-800/40"><td class="px-5 py-4 text-[10px] text-slate-400">{{ (users.current_page - 1) * users.per_page + index + 1 }}</td><td class="px-4 py-4"><span class="rounded-md bg-slate-100 px-2 py-1 font-mono text-[10px] font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-200">{{ user.username }}</span></td><td class="px-4 py-4 font-medium text-slate-800 dark:text-slate-100">{{ user.nama }}</td><td class="px-4 py-4 text-slate-500 dark:text-slate-400">{{ user.email }}</td><td class="px-4 py-4"><span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[9px] font-semibold" :class="user.status === 'aktif' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'"><span class="h-1.5 w-1.5 rounded-full" :class="user.status === 'aktif' ? 'bg-emerald-500' : 'bg-slate-400'"/>{{ user.status }}</span></td><td class="px-4 py-4 text-[10px] text-slate-400">{{ dateLabel(user.created_at) }}</td></tr><tr v-if="users.data.length === 0"><td colspan="6" class="px-6 py-16 text-center"><span class="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-slate-100 text-slate-400 dark:bg-slate-800"><Search :size="20"/></span><p class="mt-4 text-xs font-semibold text-slate-700 dark:text-slate-200">Pengguna tidak ditemukan</p><p class="mt-1 text-[10px] text-slate-400">Ubah kata pencarian atau filter yang digunakan.</p></td></tr></tbody></table></div>
            <div class="flex flex-col gap-3 border-t border-slate-100 px-4 py-4 dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between sm:px-5"><p class="text-[10px] text-slate-400">Menampilkan {{ users.from ?? 0 }}–{{ users.to ?? 0 }} dari {{ users.total }} pengguna</p><nav v-if="users.last_page > 1" class="flex items-center gap-1" aria-label="Pagination"><Link v-for="link in users.links" :key="link.label" :href="link.url || '#'
                    " :preserve-scroll="true" :class="['grid h-8 min-w-8 place-items-center rounded-lg px-2 text-[10px] transition', link.active ? 'bg-indigo-600 font-semibold text-white' : link.url ? 'text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800' : 'pointer-events-none text-slate-300 dark:text-slate-700']">{{ pageLabel(link.label) }}</Link></nav></div>
        </section>
    </AdminLayout>
</template>
