<script setup>
import { ref } from 'vue';
import { Head, router, useForm } from '@inertiajs/vue3';
import {
    Check, Copy, Download, ExternalLink, Eye, EyeOff, Folder, FolderGit2, KeyRound,
    LoaderCircle, Plus, RefreshCw, ShieldCheck, Sparkles, Trash2, TriangleAlert, Webhook,
} from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

const props = defineProps({
    user: Object,
    sshKey: { type: Object, default: () => ({ has_key: false, public_key: '', fingerprint: '' }) },
    repositories: { type: Array, default: () => [] },
    publicHtmlRoot: { type: String, default: '' },
});

const form = useForm({ repository_url: '', branch: 'main', document_root: '' });
const sshForm = useForm({ public_key: props.sshKey?.public_key || '', private_key: '' });

const showSshForm = ref(false);
const generatingKey = ref(false);
const deletingKey = ref(false);
const pullingId = ref(null);
const deletingId = ref(null);
const regeneratingId = ref(null);
const copiedKey = ref('');
const revealedSecrets = ref({});

function addRepository() {
    form.post('/akun/github', { onSuccess: () => form.reset() });
}

function pullRepository(id) {
    if (pullingId.value) return;
    pullingId.value = id;
    router.post(`/akun/github/${id}/pull`, {}, {
        preserveScroll: true,
        onFinish: () => (pullingId.value = null),
    });
}

function regenerateWebhook(id) {
    if (!confirm('Buat ulang Webhook URL & Secret? Pengaturan webhook di GitHub perlu diperbarui setelahnya.')) return;
    regeneratingId.value = id;
    router.post(`/akun/github/${id}/webhook/regenerate`, {}, {
        preserveScroll: true,
        onFinish: () => (regeneratingId.value = null),
    });
}

function removeRepository(repository) {
    if (!confirm(`Hapus koneksi ${repository.repository_url}? File di folder website tetap disimpan.`)) return;
    deletingId.value = repository.id;
    router.delete(`/akun/github/${repository.id}`, {
        preserveScroll: true,
        onFinish: () => (deletingId.value = null),
    });
}

function saveSshKey() {
    sshForm.post('/akun/github/ssh-key', {
        preserveScroll: true,
        onSuccess: () => {
            sshForm.reset('private_key');
            showSshForm.value = false;
        },
    });
}

function generateSshKey() {
    if (props.sshKey?.has_key && !confirm('Timpa SSH key yang sudah ada dengan pasangan Ed25519 baru?')) return;
    generatingKey.value = true;
    router.post('/akun/github/ssh-key/generate', {}, {
        preserveScroll: true,
        onFinish: () => (generatingKey.value = false),
    });
}

function deleteSshKey() {
    if (!confirm('Hapus SSH key dari akun Anda? Repository SSH tidak akan bisa pull sampai key dipasang kembali.')) return;
    deletingKey.value = true;
    router.delete('/akun/github/ssh-key', {
        preserveScroll: true,
        onFinish: () => (deletingKey.value = false),
    });
}

function copyText(id, value) {
    if (!value) return;
    navigator.clipboard?.writeText(value).then(() => {
        copiedKey.value = id;
        setTimeout(() => {
            if (copiedKey.value === id) copiedKey.value = '';
        }, 1600);
    });
}

function repoBrowserUrl(url) {
    if (url.startsWith('git@github.com:')) {
        return 'https://github.com/' + url.slice('git@github.com:'.length).replace(/\.git$/, '');
    }
    return url.replace(/\.git$/, '');
}

function dateLabel(value) {
    return value ? new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' }) : 'Belum pernah';
}
</script>

<template>
    <Head title="GitHub & SSH Deploy — Hostpanel" />
    <PortalLayout title="GitHub" :user="user">
        <div class="mb-6">
            <p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Deployment & Auto-Pull</p>
            <h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">GitHub Repositories, SSH Key & Webhook</h2>
            <p class="mt-1.5 text-xs text-slate-500 dark:text-slate-400">Clone repository publik (HTTPS) maupun privat (SSH), lalu aktifkan Webhook agar setiap <code class="font-mono">git push</code> langsung melakukan auto-pull.</p>
        </div>

        <!-- SSH Key Management Card -->
        <section class="mb-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-6">
            <div class="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                <div class="flex items-start gap-3">
                    <span class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-300"><KeyRound :size="18" /></span>
                    <div>
                        <div class="flex flex-wrap items-center gap-2">
                            <h3 class="text-sm font-semibold text-slate-900 dark:text-white">SSH Key untuk Git (Public & Private Key)</h3>
                            <span class="rounded-full px-2.5 py-0.5 text-[9px] font-semibold" :class="sshKey.has_key ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' : 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'">
                                {{ sshKey.has_key ? 'SSH Key Aktif' : 'Belum diatur' }}
                            </span>
                        </div>
                        <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">Diperlukan untuk clone/pull repository privat memakai URL <code class="font-mono">git@github.com:owner/repo.git</code>. Tempel Public Key di GitHub → <em>Settings → Deploy keys</em> atau <em>SSH Keys</em>.</p>
                    </div>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                    <button type="button" :disabled="generatingKey" class="inline-flex h-9 items-center gap-1.5 rounded-xl bg-indigo-600 px-3 text-[11px] font-semibold text-white hover:bg-indigo-700 disabled:opacity-50" @click="generateSshKey">
                        <LoaderCircle v-if="generatingKey" :size="13" class="animate-spin" /><Sparkles v-else :size="13" />
                        {{ sshKey.has_key ? 'Generate Ulang Key' : 'Generate Key Otomatis' }}
                    </button>
                    <button type="button" class="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-200 px-3 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800" @click="showSshForm = !showSshForm">
                        <KeyRound :size="13" />{{ showSshForm ? 'Tutup Form Manual' : 'Isi Public & Private Key Manual' }}
                    </button>
                    <button v-if="sshKey.has_key" type="button" :disabled="deletingKey" class="inline-flex h-9 items-center gap-1.5 rounded-xl border border-rose-200 px-3 text-[11px] font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-50 dark:border-rose-900 dark:hover:bg-rose-500/10" @click="deleteSshKey">
                        <Trash2 :size="13" />Hapus Key
                    </button>
                </div>
            </div>

            <!-- Active Public Key Display -->
            <div v-if="sshKey.public_key" class="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-950">
                <div class="flex flex-wrap items-center justify-between gap-2">
                    <span class="text-[10px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                        Public Key Anda <span v-if="sshKey.fingerprint" class="ml-1 font-mono normal-case text-indigo-600 dark:text-indigo-400">({{ sshKey.fingerprint }})</span>
                    </span>
                    <button type="button" class="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 text-[10px] font-semibold text-slate-700 shadow-sm hover:text-indigo-600 dark:bg-slate-800 dark:text-slate-200" @click="copyText('pubkey', sshKey.public_key)">
                        <Check v-if="copiedKey === 'pubkey'" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />
                        {{ copiedKey === 'pubkey' ? 'Disalin!' : 'Salin Public Key' }}
                    </button>
                </div>
                <pre class="mt-2 overflow-x-auto whitespace-pre-wrap break-all font-mono text-[10px] leading-5 text-slate-700 dark:text-slate-300">{{ sshKey.public_key }}</pre>
            </div>

            <!-- Manual Public & Private Key Form -->
            <form v-if="showSshForm" class="mt-4 rounded-xl border border-indigo-200/70 bg-indigo-50/40 p-4 dark:border-indigo-900/60 dark:bg-indigo-950/20" @submit.prevent="saveSshKey">
                <div class="grid gap-4 lg:grid-cols-2">
                    <div>
                        <label class="mb-1.5 block text-[11px] font-semibold text-slate-700 dark:text-slate-200">Public Key (opsional — otomatis diekstrak dari Private Key jika dikosongkan)</label>
                        <textarea v-model.trim="sshForm.public_key" rows="4" spellcheck="false" placeholder="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... user@host" class="w-full rounded-xl border border-slate-200 bg-white p-3 font-mono text-[11px] outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                        <p v-if="sshForm.errors.public_key" class="mt-1 text-[10px] text-rose-600">{{ sshForm.errors.public_key }}</p>
                    </div>
                    <div>
                        <label class="mb-1.5 block text-[11px] font-semibold text-slate-700 dark:text-slate-200">Private Key (wajib, tanpa passphrase)</label>
                        <textarea v-model.trim="sshForm.private_key" required rows="4" spellcheck="false" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----&#10;...&#10;-----END OPENSSH PRIVATE KEY-----" class="w-full rounded-xl border border-slate-200 bg-white p-3 font-mono text-[11px] outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                        <p v-if="sshForm.errors.private_key" class="mt-1 text-[10px] text-rose-600">{{ sshForm.errors.private_key }}</p>
                    </div>
                </div>
                <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <span class="inline-flex items-center gap-1.5 text-[10px] text-slate-500 dark:text-slate-400"><ShieldCheck :size="13" class="text-emerald-600" />Private key disimpan di <code>~/.ssh/id_ed25519</code> (mode 0600, khusus user Anda) dan tidak pernah ditampilkan kembali.</span>
                    <button type="submit" :disabled="sshForm.processing" class="inline-flex h-9 items-center gap-1.5 rounded-xl bg-indigo-600 px-4 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">
                        <LoaderCircle v-if="sshForm.processing" :size="13" class="animate-spin" />Simpan SSH Key
                    </button>
                </div>
            </form>
        </section>

        <!-- Main Grid: Clone Repository + Connected Repos & Webhooks -->
        <div class="grid gap-5 xl:grid-cols-[.78fr_1.22fr]">
            <form class="h-fit rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-6" @submit.prevent="addRepository">
                <div class="mb-5 flex items-start gap-3">
                    <span class="grid h-10 w-10 place-items-center rounded-xl bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-white"><FolderGit2 :size="18" /></span>
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Tambah Repository</h3>
                        <p class="mt-1 text-[10px] text-slate-400">Mendukung URL HTTPS (publik) maupun SSH (privat/publik).</p>
                    </div>
                </div>

                <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">URL Repository GitHub (HTTPS atau SSH)</label>
                <input v-model.trim="form.repository_url" required maxlength="255" placeholder="https://github.com/owner/repo atau git@github.com:owner/repo.git" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 font-mono text-xs outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                <p v-if="form.errors.repository_url" class="mt-1.5 break-words text-[10px] text-rose-600">{{ form.errors.repository_url }}</p>

                <div class="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
                    <div>
                        <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Branch</label>
                        <input v-model.trim="form.branch" required maxlength="100" placeholder="main" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                        <p v-if="form.errors.branch" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.branch }}</p>
                    </div>
                    <div>
                        <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Folder di public_html</label>
                        <input v-model.trim="form.document_root" required maxlength="180" placeholder="project" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                        <p v-if="form.errors.document_root" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.document_root }}</p>
                    </div>
                </div>
                <p class="mt-2 break-all text-[9px] text-slate-400">Tujuan: {{ publicHtmlRoot }}/{{ form.document_root || 'folder' }}</p>

                <div class="mt-5 rounded-xl bg-indigo-50/70 p-3.5 text-[10px] leading-5 text-indigo-800 dark:bg-indigo-500/10 dark:text-indigo-200">
                    <div class="flex items-center gap-2 font-semibold"><TriangleAlert :size="14" />Tips Clone</div>
                    <p class="mt-1 opacity-85">Folder tujuan harus <strong>baru atau masih kosong</strong>. Untuk repo privat, simpan/generate SSH Key di atas, tempel Public Key ke GitHub, lalu pakai URL <code class="font-mono">git@github.com:owner/repo.git</code>.</p>
                </div>

                <button type="submit" :disabled="form.processing" class="mt-5 inline-flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 text-xs font-semibold text-white shadow-md shadow-indigo-500/15 disabled:opacity-50">
                    <LoaderCircle v-if="form.processing" :size="15" class="animate-spin" /><Plus v-else :size="15" />
                    {{ form.processing ? 'Meng-clone repository…' : 'Clone Repository' }}
                </button>
            </form>

            <!-- Connected Repositories & Webhook Section -->
            <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <header class="flex items-center justify-between border-b border-slate-100 px-5 py-5 dark:border-slate-800 sm:px-6">
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Repository Terhubung & Auto-Pull Webhook</h3>
                        <p class="mt-1 text-[10px] text-slate-400">{{ repositories.length }} repository</p>
                    </div>
                    <span class="grid h-9 w-9 place-items-center rounded-xl bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"><FolderGit2 :size="17" /></span>
                </header>

                <div v-if="repositories.length" class="divide-y divide-slate-100 dark:divide-slate-800">
                    <article v-for="repository in repositories" :key="repository.id" class="p-5 sm:px-6">
                        <div class="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                            <div class="min-w-0">
                                <div class="flex flex-wrap items-center gap-2">
                                    <a :href="repoBrowserUrl(repository.repository_url)" target="_blank" rel="noopener noreferrer" class="inline-flex max-w-full items-center gap-1.5 truncate text-xs font-semibold text-slate-800 hover:text-indigo-600 dark:text-white dark:hover:text-indigo-300">
                                        {{ repository.repository_url }}<ExternalLink :size="12" class="shrink-0" />
                                    </a>
                                    <span class="rounded-full px-2 py-0.5 text-[9px] font-semibold" :class="repository.repository_url.startsWith('git@') ? 'bg-violet-50 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300' : 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300'">
                                        {{ repository.repository_url.startsWith('git@') ? 'SSH' : 'HTTPS' }}
                                    </span>
                                </div>
                                <div class="mt-2 flex flex-wrap gap-x-4 gap-y-2 text-[10px] text-slate-500 dark:text-slate-400">
                                    <span>Branch <code class="font-semibold">{{ repository.branch }}</code></span>
                                    <span class="inline-flex items-center gap-1"><Folder :size="12" />public_html/{{ repository.document_root }}</span>
                                </div>
                                <p class="mt-1.5 text-[9px] text-slate-400">Pull terakhir: {{ dateLabel(repository.last_pulled_at) }}</p>
                            </div>
                            <div class="flex shrink-0 items-center gap-2">
                                <button type="button" :disabled="pullingId !== null" class="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-[10px] font-semibold text-white hover:bg-indigo-700 disabled:opacity-50" @click="pullRepository(repository.id)">
                                    <LoaderCircle v-if="pullingId === repository.id" :size="13" class="animate-spin" /><RefreshCw v-else :size="13" />Pull Sekarang
                                </button>
                                <button type="button" :disabled="deletingId === repository.id" class="grid h-9 w-9 place-items-center rounded-lg text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50 dark:hover:bg-rose-500/10" title="Hapus koneksi; file tetap ada" @click="removeRepository(repository)">
                                    <LoaderCircle v-if="deletingId === repository.id" :size="14" class="animate-spin" /><Trash2 v-else :size="14" />
                                </button>
                            </div>
                        </div>

                        <!-- GitHub Webhook Box -->
                        <div class="mt-4 rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 dark:border-slate-800 dark:bg-slate-950/70">
                            <div class="flex flex-wrap items-center justify-between gap-2">
                                <span class="inline-flex items-center gap-1.5 text-[10px] font-semibold text-slate-700 dark:text-slate-200">
                                    <Webhook :size="13" class="text-indigo-500" />GitHub Webhook Auto-Pull
                                </span>
                                <div class="flex items-center gap-2">
                                    <span v-if="repository.last_webhook_status" class="rounded-full px-2 py-0.5 text-[9px] font-semibold" :class="repository.last_webhook_status === 'ok' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' : repository.last_webhook_status === 'ignored' ? 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-300' : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'">
                                        Webhook: {{ repository.last_webhook_status }}
                                    </span>
                                    <button type="button" :disabled="regeneratingId === repository.id" class="text-[10px] font-semibold text-indigo-600 hover:underline dark:text-indigo-400" @click="regenerateWebhook(repository.id)">
                                        Regenerate
                                    </button>
                                </div>
                            </div>

                            <div class="mt-2.5 space-y-2">
                                <div class="flex items-center gap-2">
                                    <span class="w-20 shrink-0 text-[10px] text-slate-400">Payload URL</span>
                                    <code class="min-w-0 flex-1 truncate rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-[10px] text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200">{{ repository.webhook_url }}</code>
                                    <button type="button" class="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 text-[10px] font-medium text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300" @click="copyText(`url-${repository.id}`, repository.webhook_url)">
                                        <Check v-if="copiedKey === `url-${repository.id}`" :size="11" class="text-emerald-500" /><Copy v-else :size="11" />Salin
                                    </button>
                                </div>
                                <div class="flex items-center gap-2">
                                    <span class="w-20 shrink-0 text-[10px] text-slate-400">Secret</span>
                                    <code class="min-w-0 flex-1 truncate rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-[10px] text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200">{{ revealedSecrets[repository.id] ? repository.webhook_secret : '••••••••••••••••••••••••••••••••' }}</code>
                                    <button type="button" class="grid h-7 w-7 shrink-0 place-items-center rounded-lg border border-slate-200 bg-white text-slate-500 dark:border-slate-700 dark:bg-slate-900" @click="revealedSecrets[repository.id] = !revealedSecrets[repository.id]">
                                        <EyeOff v-if="revealedSecrets[repository.id]" :size="12" /><Eye v-else :size="12" />
                                    </button>
                                    <button type="button" class="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 text-[10px] font-medium text-slate-600 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300" @click="copyText(`sec-${repository.id}`, repository.webhook_secret)">
                                        <Check v-if="copiedKey === `sec-${repository.id}`" :size="11" class="text-emerald-500" /><Copy v-else :size="11" />Salin
                                    </button>
                                </div>
                            </div>

                            <p class="mt-2 text-[9px] leading-4 text-slate-500 dark:text-slate-400">
                                Pasang di GitHub → <strong>Settings → Webhooks → Add webhook</strong>: isi <em>Payload URL</em> &amp; <em>Secret</em> di atas, pilih <em>Content type:</em> <code class="font-mono">application/json</code>, event <strong>Just the push event</strong>.
                            </p>
                            <p v-if="repository.last_webhook_message" class="mt-1.5 text-[9px] text-slate-500 dark:text-slate-400">
                                Terakhir ({{ dateLabel(repository.last_webhook_at) }}): <strong>{{ repository.last_webhook_message }}</strong>
                            </p>
                        </div>

                        <div class="mt-3 flex items-center gap-1.5 text-[9px] text-emerald-700 dark:text-emerald-300">
                            <Download :size="12" />File repository tersimpan di server hosting Anda
                        </div>
                    </article>
                </div>

                <div v-else class="flex flex-col items-center px-6 py-14 text-center">
                    <span class="grid h-12 w-12 place-items-center rounded-2xl bg-slate-50 text-slate-400 dark:bg-slate-800"><FolderGit2 :size="22" /></span>
                    <p class="mt-4 text-xs font-semibold text-slate-700 dark:text-slate-200">Belum ada repository</p>
                    <p class="mt-1 max-w-xs text-[10px] leading-5 text-slate-400">Tambahkan URL GitHub (HTTPS publik atau SSH privat) untuk menyalin source code ke folder website dan mendapatkan link Webhook auto-pull.</p>
                </div>
            </section>
        </div>
    </PortalLayout>
</template>
