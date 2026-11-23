<script setup>
import { reactive, ref, watch } from 'vue';
import { Head, Link, router } from '@inertiajs/vue3';
import { ArrowDownWideNarrow, ArrowLeft, ArrowRight, Eye, Pencil, Plus, Search, SlidersHorizontal, Trash2, Users } from '@lucide/vue';
import AdminLayout from '../../../Layouts/AdminLayout.vue';
import UserFormModal from '../../../Components/Admin/UserFormModal.vue';

const props = defineProps({ admin: Object, users: Object, filters: Object, showCreateModal: Boolean });
const query = reactive({ search: props.filters.search || '', status: props.filters.status || '', sort: props.filters.sort || 'newest' });
const userModalOpen = ref(props.showCreateModal);
const editingUser = ref(null);
const deletingUser = ref(null);
const deleteConfirmInput = ref('');
const deleteError = ref('');
const deleteProcessing = ref(false);
let debounceTimer;

function applyFilters() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(() => router.get('/admin/users', query, { preserveState: true, preserveScroll: true, replace: true }), 220);
}

watch(() => query.status, applyFilters);
watch(() => query.sort, applyFilters);
function pageLabel(label) { return label.replace('&laquo;', '‹').replace('&raquo;', '›'); }
function dateLabel(value) { return new Date(value).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' }); }
function openCreateModal() { editingUser.value = null; userModalOpen.value = true; }
function openEditModal(user) { editingUser.value = user; userModalOpen.value = true; }
function closeUserModal() { userModalOpen.value = false; editingUser.value = null; }
function openDeleteModal(user) { deletingUser.value = user; deleteConfirmInput.value = ''; deleteError.value = ''; }
function closeDeleteModal() {
    if (deleteProcessing.value) return;
    deletingUser.value = null;
    deleteConfirmInput.value = '';
    deleteError.value = '';
}
function confirmDelete() {
    if (!deletingUser.value || deleteConfirmInput.value !== deletingUser.value.username) return;
    router.delete(`/admin/users/${encodeURIComponent(deletingUser.value.username)}`, {
        preserveScroll: true,
        onSuccess: () => { deletingUser.value = null; deleteConfirmInput.value = ''; deleteError.value = ''; },
        onError: (errors) => { deleteError.value = errors.delete || 'Penghapusan resource gagal.'; },
        onStart: () => { deleteProcessing.value = true; },
        onFinish: () => { deleteProcessing.value = false; },
    });
}
</script>

<template>
    <Head title="Data Pengguna — Hostpanel" />
    <AdminLayout title="Data Pengguna" subtitle="Cari, filter, dan tinjau akun pengguna hosting yang terdaftar." :admin="admin">
        <div class="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><div class="flex items-center gap-2 text-[10px] font-semibold text-slate-400"><Users :size="13"/> {{ users.total.toLocaleString('id-ID') }} akun terdaftar</div><h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Semua pengguna</h2></div><button type="button" class="inline-flex w-fit items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 px-4 py-3 text-xs font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:-translate-y-0.5" @click="openCreateModal"><Plus :size="16"/>Tambah Pengguna</button></div>
        <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div class="flex flex-col gap-3 border-b border-slate-100 p-4 dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between sm:px-5">
                <div class="relative w-full sm:max-w-[350px]"><Search :size="16" class="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"/><input v-model="query.search" type="search" placeholder="Cari username, nama, atau email" class="h-10 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-xs outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white" @input="applyFilters" @keydown.enter="router.get('/admin/users', query, { preserveState: true })" /></div>
                <div class="flex flex-wrap items-center gap-2"><div class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 dark:border-slate-700"><SlidersHorizontal :size="14" class="text-slate-400"/><select v-model="query.status" class="h-10 min-w-[118px] border-0 bg-transparent pr-5 text-[11px] text-slate-600 outline-none dark:text-slate-300"><option value="">Semua status</option><option value="aktif">Aktif</option><option value="nonaktif">Nonaktif</option></select></div><div class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 dark:border-slate-700"><ArrowDownWideNarrow :size="14" class="text-slate-400"/><select v-model="query.sort" class="h-10 min-w-[150px] border-0 bg-transparent pr-5 text-[11px] text-slate-600 outline-none dark:text-slate-300"><option value="newest">Terbaru dahulu</option><option value="oldest">Terlama dahulu</option></select></div></div>
            </div>
            <div class="overflow-x-auto"><table class="w-full min-w-[950px] text-left"><thead><tr class="bg-slate-50/80 text-[9px] font-bold uppercase tracking-[.13em] text-slate-400 dark:bg-slate-950/60"><th class="w-16 px-5 py-3.5">No</th><th class="px-4 py-3.5">Username</th><th class="px-4 py-3.5">Nama</th><th class="px-4 py-3.5">Email</th><th class="px-4 py-3.5">Status</th><th class="px-4 py-3.5">Tanggal daftar</th><th class="px-4 py-3.5 text-right">Aksi</th></tr></thead><tbody><tr v-for="(user,index) in users.data" :key="user.username" class="border-t border-slate-100 text-xs transition hover:bg-slate-50/60 dark:border-slate-800 dark:hover:bg-slate-800/40"><td class="px-5 py-4 text-[10px] text-slate-400">{{ (users.current_page - 1) * users.per_page + index + 1 }}</td><td class="px-4 py-4"><span class="rounded-md bg-slate-100 px-2 py-1 font-mono text-[10px] font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-200">{{ user.username }}</span></td><td class="px-4 py-4 font-medium text-slate-800 dark:text-slate-100">{{ user.nama }}</td><td class="px-4 py-4 text-slate-500 dark:text-slate-400">{{ user.email }}</td><td class="px-4 py-4"><span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[9px] font-semibold" :class="user.status === 'aktif' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'"><span class="h-1.5 w-1.5 rounded-full" :class="user.status === 'aktif' ? 'bg-emerald-500' : 'bg-slate-400'"/>{{ user.status }}</span></td><td class="px-4 py-4 text-[10px] text-slate-400">{{ dateLabel(user.created_at) }}</td><td class="px-4 py-3"><div class="flex justify-end gap-1"><Link :href="`/admin/users/${encodeURIComponent(user.username)}`" class="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[10px] font-semibold text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"><Eye :size="14"/>Detail</Link><button type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[10px] font-semibold text-indigo-600 transition hover:bg-indigo-50 dark:text-indigo-300 dark:hover:bg-indigo-500/10" :aria-label="`Ubah pengguna ${user.username}`" @click="openEditModal(user)"><Pencil :size="14"/>Ubah</button><button type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[10px] font-semibold text-rose-600 transition hover:bg-rose-50 dark:text-rose-300 dark:hover:bg-rose-500/10" :aria-label="`Hapus pengguna ${user.username}`" @click="openDeleteModal(user)"><Trash2 :size="14"/>Hapus</button></div></td></tr><tr v-if="users.data.length === 0"><td colspan="7" class="px-6 py-16 text-center"><span class="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-slate-100 text-slate-400 dark:bg-slate-800"><Search :size="20"/></span><p class="mt-4 text-xs font-semibold text-slate-700 dark:text-slate-200">Pengguna tidak ditemukan</p><p class="mt-1 text-[10px] text-slate-400">Ubah kata pencarian atau filter yang digunakan.</p></td></tr></tbody></table></div>
            <div class="flex flex-col gap-3 border-t border-slate-100 px-4 py-4 dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between sm:px-5"><p class="text-[10px] text-slate-400">Menampilkan {{ users.from ?? 0 }}–{{ users.to ?? 0 }} dari {{ users.total }} pengguna</p><nav v-if="users.last_page > 1" class="flex items-center gap-1" aria-label="Pagination"><Link v-for="link in users.links" :key="link.label" :href="link.url || '#'
                    " :preserve-scroll="true" :class="['grid h-8 min-w-8 place-items-center rounded-lg px-2 text-[10px] transition', link.active ? 'bg-indigo-600 font-semibold text-white' : link.url ? 'text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800' : 'pointer-events-none text-slate-300 dark:text-slate-700']">{{ pageLabel(link.label) }}</Link></nav></div>
        </section>
        <UserFormModal v-if="userModalOpen" :user="editingUser" @close="closeUserModal" />
        <div v-if="deletingUser" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/50 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="delete-user-title" @click.self="closeDeleteModal" @keydown.esc.window="closeDeleteModal"><div class="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-700 dark:bg-slate-900"><span class="grid h-11 w-11 place-items-center rounded-xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300"><Trash2 :size="19"/></span><h2 id="delete-user-title" class="mt-4 text-base font-semibold text-slate-900 dark:text-white">Hapus akun {{ deletingUser.username }}?</h2><p class="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">Akun Linux, file di home, database MySQL, domain, konfigurasi web, dan metadata panel akan dihapus permanen.</p><label for="delete-username-confirm" class="mt-4 block text-[11px] font-semibold text-slate-700 dark:text-slate-300">Ketik <span class="font-mono">{{ deletingUser.username }}</span> untuk konfirmasi</label><input id="delete-username-confirm" v-model="deleteConfirmInput" type="text" autocomplete="off" class="mt-2 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 font-mono text-xs outline-none focus:border-rose-400 focus:ring-4 focus:ring-rose-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><p v-if="deleteError" class="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-[11px] text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{{ deleteError }}</p><div class="mt-6 flex justify-end gap-2"><button type="button" :disabled="deleteProcessing" class="rounded-xl border border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800" @click="closeDeleteModal">Batal</button><button type="button" :disabled="deleteProcessing || deleteConfirmInput !== deletingUser.username" class="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-60" @click="confirmDelete"><Trash2 :size="14"/>{{ deleteProcessing ? 'Menghapus…' : 'Hapus semua resource' }}</button></div></div></div>
    </AdminLayout>
</template>
