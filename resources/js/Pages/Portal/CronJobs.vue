<script setup>
import { ref } from 'vue';
import { Head, router, useForm } from '@inertiajs/vue3';
import { Check, Clock, Folder, LoaderCircle, Pause, Pencil, Play, Plus, ShieldCheck, Terminal, Trash2, TriangleAlert, X, Zap } from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

const props = defineProps({
    user: Object,
    cronJobs: { type: Array, default: () => [] },
    folders: { type: Array, default: () => [] },
    maxJobs: { type: Number, default: 20 },
    publicHtmlRoot: { type: String, default: '' },
});

const schedulePresets = [
    { label: 'Setiap menit', value: '* * * * *' },
    { label: 'Setiap 5 menit', value: '*/5 * * * *' },
    { label: 'Setiap 15 menit', value: '*/15 * * * *' },
    { label: 'Setiap jam', value: '0 * * * *' },
    { label: 'Harian (00:00)', value: '0 0 * * *' },
    { label: 'Mingguan (Minggu 02:00)', value: '0 2 * * 0' },
];

const commandTemplates = [
    { label: 'Laravel Scheduler', name: 'Laravel Schedule', schedule: '* * * * *', command: 'php artisan schedule:run' },
    { label: 'Laravel Queue (1x)', name: 'Laravel Queue Worker', schedule: '*/5 * * * *', command: 'php artisan queue:work --stop-when-empty' },
    { label: 'Jalankan Skrip PHP', name: 'Skrip PHP Otomatis', schedule: '0 * * * *', command: 'php cron.php' },
    { label: 'Jalankan Skrip Node.js', name: 'Skrip Node.js', schedule: '0 0 * * *', command: 'node task.js' },
];

const form = useForm({
    name: '',
    schedule: '*/5 * * * *',
    working_dir: '',
    command: '',
    is_active: true,
});

const editForm = useForm({
    name: '',
    schedule: '',
    working_dir: '',
    command: '',
    is_active: true,
});

const editId = ref(null);
const deleteId = ref(null);
const runningId = ref(null);
const expandedOutputId = ref(null);

function applyTemplate(tpl) {
    form.name = tpl.name;
    form.schedule = tpl.schedule;
    form.command = tpl.command;
}

function submitCreate() {
    form.post('/akun/cronjobs', {
        preserveScroll: true,
        onSuccess: () => form.reset('name', 'command'),
    });
}

function openEdit(job) {
    editId.value = job.id;
    editForm.clearErrors();
    editForm.name = job.name;
    editForm.schedule = job.schedule;
    editForm.working_dir = job.working_dir || '';
    editForm.command = job.command;
    editForm.is_active = Boolean(job.is_active);
}

function submitEdit() {
    if (!editId.value) return;
    editForm.put(`/akun/cronjobs/${editId.value}`, {
        preserveScroll: true,
        onSuccess: () => (editId.value = null),
    });
}

function toggleActive(job) {
    router.put(`/akun/cronjobs/${job.id}`, {
        name: job.name,
        schedule: job.schedule,
        working_dir: job.working_dir || '',
        command: job.command,
        is_active: !job.is_active,
    }, { preserveScroll: true });
}

function runNow(job) {
    if (runningId.value) return;
    runningId.value = job.id;
    router.post(`/akun/cronjobs/${job.id}/run`, {}, {
        preserveScroll: true,
        onSuccess: () => (expandedOutputId.value = job.id),
        onFinish: () => (runningId.value = null),
    });
}

function removeJob() {
    if (!deleteId.value) return;
    router.delete(`/akun/cronjobs/${deleteId.value}`, {
        preserveScroll: true,
        onFinish: () => (deleteId.value = null),
    });
}

function dateLabel(value) {
    if (!value) return 'Belum pernah';
    return new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
}
</script>

<template>
    <Head title="Cron Job — Hostpanel" />
    <PortalLayout title="Cron Job" :user="user">
        <div class="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
                <p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Automation</p>
                <h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Cron Job Scheduler</h2>
                <p class="mt-2 text-xs text-slate-500 dark:text-slate-400">Jalankan tugas otomatis (Laravel Scheduler, skrip PHP, Node.js, sinkronisasi) sesuai jadwal.</p>
            </div>
            <div class="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-[10px] text-slate-500 dark:border-slate-700 dark:bg-slate-900">
                Kuota cron job <strong class="ml-1 text-slate-800 dark:text-white">{{ cronJobs.length }} / {{ maxJobs }}</strong>
            </div>
        </div>

        <div class="grid gap-5 xl:grid-cols-[.88fr_1.12fr]">
            <!-- Create Form -->
            <form class="h-fit rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-6" @submit.prevent="submitCreate">
                <div class="mb-5 flex items-start gap-3">
                    <span class="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><Clock :size="18" /></span>
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Buat Cron Job Baru</h3>
                        <p class="mt-1 text-[10px] text-slate-400">Dijalankan sebagai akun Linux Anda (`@{{ user.username }}`).</p>
                    </div>
                </div>

                <!-- Quick Templates -->
                <div class="mb-4">
                    <p class="mb-2 text-[10px] font-semibold text-slate-500 dark:text-slate-400">Template cepat:</p>
                    <div class="flex flex-wrap gap-1.5">
                        <button v-for="tpl in commandTemplates" :key="tpl.label" type="button" class="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-[10px] font-medium text-slate-600 hover:border-indigo-300 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300" @click="applyTemplate(tpl)">
                            <Zap :size="11" />{{ tpl.label }}
                        </button>
                    </div>
                </div>

                <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Nama Tugas</label>
                <input v-model.trim="form.name" required maxlength="100" placeholder="Contoh: Laravel Scheduler" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <p v-if="form.errors.name" class="mt-1 text-[10px] text-rose-600">{{ form.errors.name }}</p>

                <label class="mb-2 mt-4 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Jadwal Cron (menit jam tgl bulan hari)</label>
                <input v-model.trim="form.schedule" required maxlength="64" placeholder="*/5 * * * *" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 font-mono text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <div class="mt-2 flex flex-wrap gap-1.5">
                    <button v-for="preset in schedulePresets" :key="preset.value" type="button" class="rounded-md bg-slate-100 px-2 py-1 text-[9px] font-medium text-slate-600 hover:bg-indigo-50 hover:text-indigo-700 dark:bg-slate-800 dark:text-slate-300" @click="form.schedule = preset.value">
                        {{ preset.label }}
                    </button>
                </div>
                <p v-if="form.errors.schedule" class="mt-1 text-[10px] text-rose-600">{{ form.errors.schedule }}</p>

                <label class="mb-2 mt-4 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Folder Kerja (relatif dari public_html)</label>
                <div class="flex overflow-hidden rounded-xl border border-slate-200 focus-within:border-indigo-400 dark:border-slate-700">
                    <span class="flex items-center bg-slate-50 px-3 text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-300">public_html/</span>
                    <input v-model.trim="form.working_dir" list="cron-folders" maxlength="180" placeholder="(kosong = root public_html)" class="h-10 min-w-0 flex-1 bg-transparent px-3 text-xs outline-none dark:text-white" />
                </div>
                <datalist id="cron-folders">
                    <option v-for="folder in folders" :key="folder" :value="folder" />
                </datalist>
                <p v-if="form.errors.working_dir" class="mt-1 text-[10px] text-rose-600">{{ form.errors.working_dir }}</p>

                <label class="mb-2 mt-4 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Perintah (Command)</label>
                <input v-model.trim="form.command" required maxlength="500" placeholder="php artisan schedule:run" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 font-mono text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <p v-if="form.errors.command" class="mt-1 text-[10px] text-rose-600">{{ form.errors.command }}</p>

                <div class="mt-5 rounded-xl bg-indigo-50/70 p-3.5 text-[10px] leading-5 text-indigo-800 dark:bg-indigo-500/10 dark:text-indigo-200">
                    <div class="flex items-center gap-2 font-semibold"><ShieldCheck :size="14" />Eksekusi terisolasi</div>
                    <p class="mt-1 opacity-80">Cron berjalan sebagai user Linux <code>{{ user.username }}</code> dengan timeout 300 detik. Log terjadwal tercatat di <code>~/logs/cron.log</code>.</p>
                </div>

                <button type="submit" :disabled="form.processing || cronJobs.length >= maxJobs" class="mt-5 inline-flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 text-xs font-semibold text-white shadow-md shadow-indigo-500/15 disabled:opacity-50">
                    <LoaderCircle v-if="form.processing" :size="15" class="animate-spin" /><Plus v-else :size="15" />
                    {{ form.processing ? 'Menyimpan…' : 'Tambah Cron Job' }}
                </button>
            </form>

            <!-- List -->
            <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div class="flex items-center justify-between border-b border-slate-100 px-5 py-5 dark:border-slate-800 sm:px-6">
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Daftar Cron Job Aktif & Nonaktif</h3>
                        <p class="mt-1 text-[10px] text-slate-400">{{ cronJobs.filter(j => j.is_active).length }} aktif dari {{ cronJobs.length }} tugas</p>
                    </div>
                    <span class="grid h-9 w-9 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300"><Clock :size="17" /></span>
                </div>

                <div v-if="cronJobs.length" class="divide-y divide-slate-100 dark:divide-slate-800">
                    <article v-for="job in cronJobs" :key="job.id" class="p-5 sm:px-6">
                        <div class="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                            <div class="min-w-0">
                                <div class="flex flex-wrap items-center gap-2">
                                    <h4 class="text-xs font-semibold text-slate-900 dark:text-white">{{ job.name }}</h4>
                                    <code class="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-indigo-700 dark:bg-slate-800 dark:text-indigo-300">{{ job.schedule }}</code>
                                    <span class="rounded-full px-2 py-0.5 text-[9px] font-semibold" :class="job.is_active ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'">
                                        {{ job.is_active ? 'Aktif' : 'Nonaktif' }}
                                    </span>
                                </div>
                                <p class="mt-2 break-all rounded-lg bg-slate-950 px-3 py-2 font-mono text-[11px] text-emerald-300">$ {{ job.command }}</p>
                                <div class="mt-2 flex flex-wrap items-center gap-3 text-[10px] text-slate-400">
                                    <span class="inline-flex items-center gap-1"><Folder :size="11" />public_html{{ job.working_dir ? '/' + job.working_dir : '' }}</span>
                                    <span>Uji terakhir: {{ dateLabel(job.last_run_at) }}</span>
                                    <span v-if="job.last_status" class="font-semibold" :class="job.last_status === 'ok' ? 'text-emerald-600' : 'text-rose-600'">
                                        ({{ job.last_status === 'ok' ? 'Sukses' : 'Gagal' }})
                                    </span>
                                </div>
                            </div>
                            <div class="flex shrink-0 items-center gap-1.5">
                                <button type="button" :disabled="runningId !== null" class="inline-flex h-8 items-center gap-1 rounded-lg bg-indigo-50 px-2.5 text-[10px] font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50 dark:bg-indigo-500/15 dark:text-indigo-300" title="Jalankan sekarang" @click="runNow(job)">
                                    <LoaderCircle v-if="runningId === job.id" :size="12" class="animate-spin" /><Play v-else :size="12" />Uji
                                </button>
                                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" :title="job.is_active ? 'Nonaktifkan' : 'Aktifkan'" @click="toggleActive(job)">
                                    <Pause v-if="job.is_active" :size="14" /><Check v-else :size="14" class="text-emerald-600" />
                                </button>
                                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 hover:bg-indigo-50 hover:text-indigo-600 dark:hover:bg-indigo-500/10" title="Edit" @click="openEdit(job)"><Pencil :size="14" /></button>
                                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10" title="Hapus" @click="deleteId = job.id"><Trash2 :size="14" /></button>
                            </div>
                        </div>
                        <div v-if="job.last_output" class="mt-3">
                            <button type="button" class="text-[10px] font-semibold text-indigo-600 hover:underline dark:text-indigo-400" @click="expandedOutputId = expandedOutputId === job.id ? null : job.id">
                                {{ expandedOutputId === job.id ? 'Sembunyikan output terakhir' : 'Lihat output terakhir' }}
                            </button>
                            <pre v-if="expandedOutputId === job.id" class="mt-2 max-h-48 overflow-auto rounded-xl bg-slate-950 p-3 font-mono text-[10px] leading-5 text-slate-200">{{ job.last_output }}</pre>
                        </div>
                    </article>
                </div>

                <div v-else class="flex flex-col items-center px-6 py-16 text-center">
                    <span class="grid h-12 w-12 place-items-center rounded-2xl bg-slate-50 text-slate-400 dark:bg-slate-800"><Clock :size="22" /></span>
                    <p class="mt-4 text-xs font-semibold text-slate-700 dark:text-slate-200">Belum ada cron job</p>
                    <p class="mt-1 max-w-xs text-[10px] leading-5 text-slate-400">Tambahkan cron job di sebelah kiri untuk mengotomatisasi Laravel scheduler, queue, atau skrip berkala Anda.</p>
                </div>
            </section>
        </div>

        <!-- Edit Modal -->
        <div v-if="editId" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-sm">
            <form class="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900" @submit.prevent="submitEdit">
                <div class="flex items-center justify-between">
                    <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Edit Cron Job</h3>
                    <button type="button" class="text-slate-400 hover:text-slate-600" @click="editId = null"><X :size="17" /></button>
                </div>
                <label class="mb-1.5 mt-4 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Nama</label>
                <input v-model.trim="editForm.name" required maxlength="100" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-xs dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <label class="mb-1.5 mt-3 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Jadwal Cron</label>
                <input v-model.trim="editForm.schedule" required maxlength="64" class="h-10 w-full rounded-xl border border-slate-200 px-3 font-mono text-xs dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <label class="mb-1.5 mt-3 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Folder Kerja (di public_html)</label>
                <input v-model.trim="editForm.working_dir" list="cron-folders" maxlength="180" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-xs dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <label class="mb-1.5 mt-3 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Perintah</label>
                <input v-model.trim="editForm.command" required maxlength="500" class="h-10 w-full rounded-xl border border-slate-200 px-3 font-mono text-xs dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <label class="mt-4 flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                    <input v-model="editForm.is_active" type="checkbox" class="rounded border-slate-300" />
                    <span>Aktifkan cron job ini</span>
                </label>
                <p v-if="editForm.errors.schedule || editForm.errors.command" class="mt-2 text-[10px] text-rose-600">{{ editForm.errors.schedule || editForm.errors.command }}</p>
                <div class="mt-6 flex justify-end gap-2">
                    <button type="button" class="rounded-xl px-4 py-2 text-xs text-slate-500" @click="editId = null">Batal</button>
                    <button type="submit" :disabled="editForm.processing" class="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50">Simpan</button>
                </div>
            </form>
        </div>

        <!-- Delete Confirm -->
        <div v-if="deleteId" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-sm">
            <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900">
                <span class="grid h-10 w-10 place-items-center rounded-xl bg-rose-50 text-rose-600 dark:bg-rose-500/10"><TriangleAlert :size="18" /></span>
                <h3 class="mt-4 text-sm font-semibold text-slate-900 dark:text-white">Hapus cron job?</h3>
                <p class="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">Tugas terjadwal akan dihapus dari panel dan crontab sistem.</p>
                <div class="mt-6 flex justify-end gap-2">
                    <button type="button" class="rounded-xl px-4 py-2 text-xs text-slate-500" @click="deleteId = null">Batal</button>
                    <button type="button" class="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white" @click="removeJob">Hapus</button>
                </div>
            </div>
        </div>
    </PortalLayout>
</template>
