<script setup>
import { onBeforeUnmount, ref, watch } from 'vue';
import { useForm } from '@inertiajs/vue3';
import { Check, Eye, EyeOff, Info, LoaderCircle, ShieldCheck, UserPlus, X } from '@lucide/vue';

const props = defineProps({ user: { type: Object, default: null } });
const emit = defineEmits(['close']);
const isEditing = Boolean(props.user);
const form = useForm({
    nama: props.user?.nama ?? '',
    username: props.user?.username ?? '',
    email: props.user?.email ?? '',
    password: '',
    password_confirmation: '',
    status: props.user?.status ?? 'aktif',
    disk_quota: props.user?.hosting_settings?.disk_quota ?? 1024,
    domain_quota: props.user?.hosting_settings?.domain_quota ?? 5,
    database_quota: props.user?.hosting_settings?.database_quota ?? 5,
});
const revealPassword = ref(false);
const revealConfirmation = ref(false);
const resetDialog = ref(false);
const checkState = ref({ username: 'idle', email: 'idle' });
let usernameTimer;
let emailTimer;
const checkVersions = { username: 0, email: 0 };

function checkAvailable(kind, value) {
    const version = ++checkVersions[kind];
    window.clearTimeout(kind === 'username' ? usernameTimer : emailTimer);
    checkState.value[kind] = 'idle';
    if (isEditing && (kind === 'username' || (kind === 'email' && value === props.user.email))) return;
    if (!value) return;
    const valid = kind === 'username' ? /^[a-z_][a-z0-9_-]{2,31}$/.test(value) : /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
    if (!valid) return;
    checkState.value[kind] = 'checking';
    const timer = window.setTimeout(async () => {
        try {
            const params = new URLSearchParams({ [kind]: value, ...(isEditing ? { except_username: props.user.username } : {}) });
            const response = await fetch(`/admin/users/check-availability?${params}`, { headers: { Accept: 'application/json' } });
            const result = await response.json();
            if (version !== checkVersions[kind]) return;
            checkState.value[kind] = response.ok && result.available?.[kind] ? 'available' : 'taken';
        } catch { if (version === checkVersions[kind]) checkState.value[kind] = 'error'; }
    }, 350);
    if (kind === 'username') usernameTimer = timer; else emailTimer = timer;
}

watch(() => form.username, (value) => checkAvailable('username', value.trim()));
watch(() => form.email, (value) => checkAvailable('email', value.trim()));

const usernameReady = () => isEditing || checkState.value.username === 'available';

function submit() {
    if (!usernameReady()) return;
    const options = { preserveScroll: true, onSuccess: () => { form.reset(); emit('close'); } };
    if (isEditing) {
        form.put(`/admin/users/${encodeURIComponent(props.user.username)}`, options);
    } else {
        form.post('/admin/users', options);
    }
}
function close() { if (!form.processing) emit('close'); }
function resetForm() {
    form.reset();
    form.clearErrors();
    checkState.value = { username: 'idle', email: 'idle' };
    resetDialog.value = false;
}
function availabilityLabel(kind) {
    return ({ idle: '', checking: 'Memeriksa ketersediaan…', available: 'Tersedia', taken: 'Format tidak valid atau sudah digunakan.', error: 'Pengecekan gagal. Ubah atau ketik ulang username untuk mencoba lagi.' })[checkState.value[kind]];
}
onBeforeUnmount(() => { window.clearTimeout(usernameTimer); window.clearTimeout(emailTimer); });
</script>

<template>
    <div class="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 p-3 backdrop-blur-sm sm:p-6" role="dialog" aria-modal="true" aria-labelledby="create-user-title" @click.self="close" @keydown.esc.window="close">
        <section class="max-h-[calc(100vh-1.5rem)] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-slate-900 sm:max-h-[calc(100vh-3rem)]">
            <header class="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-slate-100 bg-white/95 px-5 py-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95 sm:px-8">
                <div class="flex items-center gap-3"><span class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><UserPlus :size="19"/></span><div><h2 id="create-user-title" class="text-base font-semibold text-slate-900 dark:text-white">{{ isEditing ? 'Ubah Data Pengguna' : 'Tambah Pengguna Baru' }}</h2><p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">{{ isEditing ? 'Perbarui profil, status, atau password akun.' : 'Daftarkan akun untuk layanan hosting.' }}</p></div></div>
                <button type="button" class="grid h-9 w-9 shrink-0 place-items-center rounded-xl text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-white" aria-label="Tutup modal" @click="close"><X :size="18"/></button>
            </header>
            <form class="overflow-hidden" @submit.prevent="submit">
                <div class="grid gap-x-7 gap-y-5 p-5 sm:grid-cols-2 sm:p-8">
                    <div class="sm:col-span-2"><h3 class="text-xs font-semibold text-slate-800 dark:text-slate-100">Informasi profil</h3><p class="mt-1 text-[10px] text-slate-400">Username dicek terlebih dahulu di data pengguna dan sistem hosting.</p></div>
                    <div class="sm:col-span-2"><label for="new-username" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Username</label><div class="relative"><input id="new-username" v-model.trim="form.username" type="text" placeholder="Contoh: budi_01" maxlength="32" autocomplete="off" required :disabled="isEditing" class="h-11 w-full rounded-xl border bg-white px-3.5 pr-9 font-sans text-xs outline-none transition placeholder:text-slate-400 focus:ring-4 focus:ring-indigo-500/10 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-500 dark:bg-slate-950 dark:text-white dark:disabled:bg-slate-900" :class="form.errors.username || checkState.username === 'taken' ? 'border-rose-300 focus:border-rose-400' : 'border-slate-200 focus:border-indigo-400 dark:border-slate-700'"/><span class="absolute right-3 top-1/2 -translate-y-1/2"><LoaderCircle v-if="checkState.username === 'checking'" :size="15" class="animate-spin text-slate-400"/><Check v-else-if="checkState.username === 'available'" :size="16" class="text-emerald-500"/></span></div><p class="mt-1.5 text-[9px] text-slate-400">{{ isEditing ? 'Username merupakan identitas akun dan tidak dapat diubah.' : '3–32 karakter; huruf kecil, angka, underscore, atau strip. Harus tersedia sebelum melanjutkan.' }}</p><p v-if="form.errors.username" class="mt-1 text-[10px] text-rose-600">{{ form.errors.username }}</p><p v-else-if="checkState.username !== 'idle'" class="mt-1 text-[10px]" :class="checkState.username === 'available' ? 'text-emerald-600' : checkState.username === 'taken' ? 'text-rose-600' : 'text-slate-400'">{{ availabilityLabel('username') }}</p></div>
                    <template v-if="usernameReady()">
                    <div><label for="new-name" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Nama Lengkap</label><input id="new-name" v-model.trim="form.nama" type="text" placeholder="Masukkan nama lengkap" maxlength="100" autocomplete="name" required class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><p v-if="form.errors.nama" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.nama }}</p></div>
                    <div><label for="new-email" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Email</label><div class="relative"><input id="new-email" v-model.trim="form.email" type="email" placeholder="nama@domain.com" maxlength="100" autocomplete="email" required class="h-11 w-full rounded-xl border bg-white px-3.5 pr-9 text-xs outline-none transition placeholder:text-slate-400 focus:ring-4 focus:ring-indigo-500/10 dark:bg-slate-950 dark:text-white" :class="form.errors.email || checkState.email === 'taken' ? 'border-rose-300 focus:border-rose-400' : 'border-slate-200 focus:border-indigo-400 dark:border-slate-700'"/><span class="absolute right-3 top-1/2 -translate-y-1/2"><LoaderCircle v-if="checkState.email === 'checking'" :size="15" class="animate-spin text-slate-400"/><Check v-else-if="checkState.email === 'available'" :size="16" class="text-emerald-500"/></span></div><p v-if="form.errors.email" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.email }}</p><p v-else-if="checkState.email !== 'idle'" class="mt-1.5 text-[10px]" :class="checkState.email === 'available' ? 'text-emerald-600' : checkState.email === 'taken' ? 'text-rose-600' : 'text-slate-400'">{{ availabilityLabel('email') }}</p></div>
                    <div class="sm:col-span-2 mt-2 border-t border-slate-100 pt-5 dark:border-slate-800"><h3 class="text-xs font-semibold text-slate-800 dark:text-slate-100">Keamanan & status</h3><p class="mt-1 text-[10px] text-slate-400">Password disimpan dalam bentuk hash dan tidak dapat dilihat kembali.</p></div>
                    <div><label for="new-password" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">{{ isEditing ? 'Password baru (opsional)' : 'Password' }}</label><div class="relative"><input id="new-password" v-model="form.password" :type="revealPassword ? 'text' : 'password'" :placeholder="isEditing ? 'Kosongkan jika tidak ingin mengubah' : 'Minimal 8 karakter'" autocomplete="new-password" :minlength="isEditing && !form.password ? undefined : 8" :required="!isEditing" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 pr-10 text-xs outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><button type="button" class="absolute right-2.5 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800" :aria-label="revealPassword ? 'Sembunyikan password' : 'Tampilkan password'" @click="revealPassword = !revealPassword"><EyeOff v-if="revealPassword" :size="16"/><Eye v-else :size="16"/></button></div><p v-if="form.errors.password" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.password }}</p></div>
                    <div><label for="confirm-password" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Konfirmasi Password</label><div class="relative"><input id="confirm-password" v-model="form.password_confirmation" :type="revealConfirmation ? 'text' : 'password'" placeholder="Ulangi password" autocomplete="new-password" :minlength="isEditing && !form.password ? undefined : 8" :required="!isEditing || Boolean(form.password)" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 pr-10 text-xs outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><button type="button" class="absolute right-2.5 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800" :aria-label="revealConfirmation ? 'Sembunyikan konfirmasi' : 'Tampilkan konfirmasi'" @click="revealConfirmation = !revealConfirmation"><EyeOff v-if="revealConfirmation" :size="16"/><Eye v-else :size="16"/></button></div><p v-if="form.errors.password_confirmation" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.password_confirmation }}</p></div>
                    <div><label for="new-status" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Status Akun</label><select id="new-status" v-model="form.status" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"><option value="aktif">Aktif</option><option value="nonaktif">Nonaktif (Suspend Website, Node.js &amp; Cron)</option></select><p v-if="form.errors.status" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.status }}</p></div>
                    <div class="flex items-start gap-2 rounded-xl bg-indigo-50/70 p-3.5 text-[10px] leading-5 text-indigo-800 sm:mt-5 dark:bg-indigo-500/10 dark:text-indigo-200"><ShieldCheck :size="15" class="mt-0.5 shrink-0"/><span>Mengubah status ke Nonaktif otomatis menangguhkan situs (503), menghentikan Node.js &amp; cron job, serta memblokir login portal.</span></div>
                    <div class="sm:col-span-2 mt-2 border-t border-slate-100 pt-5 dark:border-slate-800"><h3 class="text-xs font-semibold text-slate-800 dark:text-slate-100">Kuota Resource</h3><p class="mt-1 text-[10px] text-slate-400">Batas penyimpanan disk, jumlah subdomain, dan database per akun.</p></div>
                    <div class="sm:col-span-2 grid gap-4 sm:grid-cols-3">
                        <div><label for="quota-disk" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Kuota Disk (MB)</label><input id="quota-disk" v-model.number="form.disk_quota" type="number" min="64" max="102400" required class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><p v-if="form.errors.disk_quota" class="mt-1 text-[10px] text-rose-600">{{ form.errors.disk_quota }}</p></div>
                        <div><label for="quota-domain" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Kuota Subdomain</label><input id="quota-domain" v-model.number="form.domain_quota" type="number" min="1" max="50" required class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><p v-if="form.errors.domain_quota" class="mt-1 text-[10px] text-rose-600">{{ form.errors.domain_quota }}</p></div>
                        <div><label for="quota-db" class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Kuota Database</label><input id="quota-db" v-model.number="form.database_quota" type="number" min="1" max="50" required class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white"/><p v-if="form.errors.database_quota" class="mt-1 text-[10px] text-rose-600">{{ form.errors.database_quota }}</p></div>
                    </div>
                    </template>
                    <div v-else-if="!isEditing" class="sm:col-span-2 rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-5 text-center text-xs text-slate-500 dark:border-slate-700 dark:bg-slate-950/50 dark:text-slate-400">Isi username yang valid. Form pendaftaran akan terbuka setelah username dinyatakan tersedia.</div>
                </div>
                <div class="flex flex-col-reverse gap-3 border-t border-slate-100 bg-slate-50/60 px-5 py-4 dark:border-slate-800 dark:bg-slate-950/40 sm:flex-row sm:items-center sm:justify-between sm:px-8"><button v-if="!isEditing" type="button" class="inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 dark:hover:bg-slate-800" @click="resetDialog = true"><X :size="14"/>Reset Form</button><span v-else class="text-[10px] text-slate-400">Password lama tidak ditampilkan.</span><div class="flex gap-2"><button type="button" class="inline-flex items-center justify-center rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300" @click="close">Batal</button><button type="submit" :disabled="form.processing || checkState.username !== 'available' && !isEditing || checkState.email === 'checking' || checkState.email === 'taken' && !isEditing" class="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 px-5 py-2.5 text-xs font-semibold text-white shadow-md shadow-indigo-500/20 transition hover:-translate-y-0.5 disabled:cursor-wait disabled:opacity-60"><LoaderCircle v-if="form.processing" :size="15" class="animate-spin"/><Check v-else :size="15"/>{{ form.processing ? 'Menyimpan…' : isEditing ? 'Simpan Perubahan' : 'Simpan Pengguna' }}</button></div></div>
            </form>
        </section>
        <div v-if="resetDialog" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/40 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="reset-title"><div class="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-700 dark:bg-slate-900"><div class="grid h-10 w-10 place-items-center rounded-xl bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-300"><Info :size="19"/></div><h3 id="reset-title" class="mt-4 text-sm font-semibold text-slate-900 dark:text-white">Reset formulir?</h3><p class="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">Semua data yang sudah dimasukkan akan dihapus.</p><div class="mt-6 flex justify-end gap-2"><button class="rounded-xl px-4 py-2 text-xs font-semibold text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" @click="resetDialog = false">Batal</button><button class="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700" @click="resetForm">Reset Form</button></div></div></div>
    </div>
</template>
