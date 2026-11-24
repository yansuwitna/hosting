<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import { Head, router, useForm } from '@inertiajs/vue3';
import { Activity, Check, Copy, Cpu, ExternalLink, Globe, LoaderCircle, Pencil, Plus, RotateCw, Save, Server, ShieldCheck, TerminalSquare, Trash2, TriangleAlert, X } from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

const props = defineProps({
    user: Object,
    domains: Array,
    rootDomains: Array,
    domainQuota: Number,
    publicHtmlRoot: String,
    availableRuntimes: {
        type: Object,
        default: () => ({ php: [{ version: '8.3', label: 'PHP 8.3' }], node: [], defaultPhp: '8.3', defaultNode: null }),
    },
});

const form = useForm({
    subdomain: '',
    root_domain: props.rootDomains?.[0] || '',
    document_root: '',
    runtime: 'php',
    runtime_version: props.availableRuntimes?.defaultPhp || '8.3',
});

const editForm = useForm({
    document_root: '',
    runtime: 'php',
    runtime_version: props.availableRuntimes?.defaultPhp || '8.3',
});

const available = ref('idle');
const deleteId = ref(null);
const editId = ref(null);
const restartingId = ref(null);
const restartModal = ref(null);
const restartLogEl = ref(null);
const restartCopied = ref(false);
const portStatusOverrides = ref({});
let restartAbortController = null;
const checking = ref(false);
let checkTimer;

const phpVersions = computed(() => props.availableRuntimes?.php || []);
const nodeVersions = computed(() => props.availableRuntimes?.node || []);

watch(() => form.runtime, (rt) => {
    if (rt === 'php') form.runtime_version = props.availableRuntimes?.defaultPhp || phpVersions.value[0]?.version || '';
    else if (rt === 'node') form.runtime_version = props.availableRuntimes?.defaultNode || nodeVersions.value[0]?.version || '';
    else form.runtime_version = '';
});

watch(() => editForm.runtime, (rt) => {
    if (rt === 'php') {
        if (!phpVersions.value.some((v) => v.version === editForm.runtime_version)) {
            editForm.runtime_version = props.availableRuntimes?.defaultPhp || phpVersions.value[0]?.version || '';
        }
    } else if (rt === 'node') {
        if (!nodeVersions.value.some((v) => v.version === editForm.runtime_version)) {
            editForm.runtime_version = props.availableRuntimes?.defaultNode || nodeVersions.value[0]?.version || '';
        }
    } else {
        editForm.runtime_version = '';
    }
});

watch(() => [form.subdomain, form.root_domain], ([subdomain, root]) => {
    clearTimeout(checkTimer);
    available.value = 'idle';
    if (!/^(?!-)[a-z0-9-]{3,63}(?<!-)$/.test(subdomain) || !root) return;
    available.value = 'checking';
    checkTimer = setTimeout(async () => {
        checking.value = true;
        try {
            const q = new URLSearchParams({ subdomain, root_domain: root });
            const r = await fetch(`/akun/domains/check-availability?${q}`, { headers: { Accept: 'application/json' } });
            const j = await r.json();
            available.value = r.ok && j.available ? 'available' : 'taken';
        } catch {
            available.value = 'idle';
        } finally {
            checking.value = false;
        }
    }, 350);
});

function submit() {
    form.post('/akun/domains', { onSuccess: () => form.reset('subdomain', 'document_root') });
}

function openEdit(domain) {
    const prefix = `${props.publicHtmlRoot}/`;
    editId.value = domain.id;
    editForm.document_root = domain.document_root.startsWith(prefix) ? domain.document_root.slice(prefix.length) : '';
    editForm.runtime = domain.runtime || 'php';
    editForm.runtime_version = domain.runtime_version || (editForm.runtime === 'node' ? props.availableRuntimes?.defaultNode : props.availableRuntimes?.defaultPhp) || '';
}

function saveEdit() {
    if (!editId.value) return;
    editForm.put(`/akun/domains/${editId.value}`, { preserveScroll: true, onSuccess: () => (editId.value = null) });
}

function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)XSRF-TOKEN=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
}

function stripAnsi(text) {
    return String(text || '')
        .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '')
        .replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '')
        .replace(/\r(?!\n)/g, '\n');
}

async function scrollRestartLog() {
    await nextTick();
    if (restartLogEl.value) {
        restartLogEl.value.scrollTop = restartLogEl.value.scrollHeight;
    }
}

function closeRestartModal() {
    if (restartAbortController) {
        restartAbortController.abort();
        restartAbortController = null;
    }
    restartModal.value = null;
    restartingId.value = null;
}

function copyRestartLog() {
    if (!restartModal.value?.logs) return;
    navigator.clipboard?.writeText(restartModal.value.logs).then(() => {
        restartCopied.value = true;
        setTimeout(() => (restartCopied.value = false), 1500);
    });
}

async function restartNode(domain) {
    if (restartAbortController) {
        restartAbortController.abort();
    }
    restartingId.value = domain.id;
    restartModal.value = {
        domain,
        state: 'restarting',
        message: 'Menghubungkan ke server & merestart service Node.js…',
        logs: '',
        activeState: 'activating',
        subState: 'start',
        port: domain.node_port || null,
        portOpen: false,
        durationMs: null,
        done: false,
    };

    restartAbortController = new AbortController();

    try {
        const response = await fetch(`/akun/domains/${domain.id}/restart-stream`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                Accept: 'application/x-ndjson, application/json',
                'X-XSRF-TOKEN': csrfToken(),
            },
            body: JSON.stringify({}),
            signal: restartAbortController.signal,
        });

        if (!response.ok || !response.body) {
            const err = await response.json().catch(() => ({}));
            if (restartModal.value) {
                restartModal.value.state = 'failed';
                restartModal.value.message = err.message || `Gagal merestart (HTTP ${response.status}).`;
                restartModal.value.done = true;
            }
            return;
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        const handleLine = (line) => {
            const trimmed = line.trim();
            if (!trimmed || !restartModal.value) return;
            let event;
            try {
                event = JSON.parse(trimmed);
            } catch {
                return;
            }
            if (event.type === 'chunk' && typeof event.data === 'string') {
                restartModal.value.logs += stripAnsi(event.data);
                scrollRestartLog();
            } else if (event.type === 'status') {
                if (event.state) restartModal.value.state = event.state;
                if (event.message) restartModal.value.message = event.message;
            } else if (event.type === 'done') {
                restartModal.value.done = true;
                restartModal.value.state = event.ok ? 'running' : 'failed';
                restartModal.value.activeState = event.active_state || 'unknown';
                restartModal.value.subState = event.sub_state || '';
                restartModal.value.port = event.port ?? restartModal.value.port;
                restartModal.value.portOpen = Boolean(event.port_open);
                restartModal.value.durationMs = typeof event.duration_ms === 'number' ? event.duration_ms : null;
                portStatusOverrides.value = {
                    ...portStatusOverrides.value,
                    [domain.id]: Boolean(event.port_open),
                };
                if (event.message) restartModal.value.message = event.message;
                scrollRestartLog();
            } else if (event.type === 'error') {
                restartModal.value.done = true;
                restartModal.value.state = 'failed';
                restartModal.value.message = event.message || 'Terjadi kesalahan saat merestart.';
                restartModal.value.logs += `\n[ERROR] ${restartModal.value.message}\n`;
                scrollRestartLog();
            }
        };

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop() ?? '';
            for (const line of lines) {
                handleLine(line);
            }
        }
        if (buffer.trim()) handleLine(buffer);
        if (restartModal.value && !restartModal.value.done) {
            restartModal.value.done = true;
        }
    } catch (error) {
        if (error?.name !== 'AbortError' && restartModal.value) {
            restartModal.value.state = 'failed';
            restartModal.value.done = true;
            restartModal.value.message = `Koneksi stream terputus: ${error.message}`;
        }
    } finally {
        restartAbortController = null;
        restartingId.value = null;
    }
}

function removeDomain() {
    if (!deleteId.value) return;
    router.delete(`/akun/domains/${deleteId.value}`, { onFinish: () => (deleteId.value = null) });
}

function runtimeLabel(domain) {
    if (domain.runtime === 'node') return `Node.js${domain.runtime_version ? ' ' + domain.runtime_version : ''}`;
    if (domain.runtime === 'static') return 'Statis';
    return `PHP${domain.runtime_version ? ' ' + domain.runtime_version : ''}`;
}

function isPortRunning(domain) {
    if (Object.prototype.hasOwnProperty.call(portStatusOverrides.value, domain.id)) {
        return portStatusOverrides.value[domain.id];
    }
    return Boolean(domain.port_running);
}
</script>

<template>
    <Head title="Domain & Subdomain — Hostpanel" />
    <PortalLayout title="Domain & Subdomain" :user="user">
        <div class="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
                <p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Websites</p>
                <h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Domain management</h2>
                <p class="mt-2 text-xs text-slate-500 dark:text-slate-400">Buat subdomain dan pilih runtime PHP, Node.js, atau Statis yang akan digunakan.</p>
            </div>
            <div class="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-[10px] text-slate-500 dark:border-slate-700 dark:bg-slate-900">
                Kuota domain <strong class="ml-1 text-slate-800 dark:text-white">{{ domains.filter(d => ['active', 'pending'].includes(d.status)).length }} / {{ domainQuota }}</strong>
            </div>
        </div>

        <div class="grid gap-5 xl:grid-cols-[.88fr_1.12fr]">
            <form class="h-fit rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-6" @submit.prevent="submit">
                <div class="mb-5 flex items-start gap-3">
                    <span class="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><Plus :size="18" /></span>
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Create New Subdomain</h3>
                        <p class="mt-1 text-[10px] text-slate-400">Arahkan website ke domain baru dengan runtime pilihan Anda.</p>
                    </div>
                </div>

                <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Subdomain Name</label>
                <div class="flex overflow-hidden rounded-xl border border-slate-200 focus-within:border-indigo-400 focus-within:ring-4 focus-within:ring-indigo-500/10 dark:border-slate-700">
                    <input v-model.trim="form.subdomain" required minlength="3" maxlength="63" pattern="[a-z0-9-]+" placeholder="project" class="h-11 min-w-0 flex-1 bg-transparent px-3 text-xs outline-none dark:text-white" />
                    <span class="flex items-center bg-slate-50 px-3 text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-300">.{{ form.root_domain }}</span>
                </div>
                <p v-if="form.errors.subdomain" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.subdomain }}</p>
                <p v-else-if="available !== 'idle'" class="mt-1.5 flex items-center gap-1.5 text-[10px]" :class="available === 'available' ? 'text-emerald-600' : available === 'taken' ? 'text-rose-600' : 'text-slate-400'">
                    <LoaderCircle v-if="available === 'checking'" :size="12" class="animate-spin" />
                    <Check v-else-if="available === 'available'" :size="12" />
                    {{ available === 'checking' ? 'Memeriksa ketersediaan…' : available === 'available' ? 'Subdomain tersedia' : 'Nama subdomain tidak tersedia' }}
                </p>

                <label class="mb-2 mt-5 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Posisi folder website</label>
                <div class="flex overflow-hidden rounded-xl border border-slate-200 focus-within:border-indigo-400 focus-within:ring-4 focus-within:ring-indigo-500/10 dark:border-slate-700">
                    <span class="flex items-center bg-slate-50 px-3 text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-300">public_html/</span>
                    <input v-model.trim="form.document_root" maxlength="180" :placeholder="form.subdomain || 'project'" class="h-11 min-w-0 flex-1 bg-transparent px-3 text-xs outline-none dark:text-white" />
                </div>
                <p v-if="form.errors.document_root" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.document_root }}</p>
                <p class="mt-1.5 text-[9px] text-slate-400">Bisa menggunakan subfolder, misalnya project/public. Kosong berarti memakai nama subdomain.</p>

                <label class="mb-2 mt-5 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Pilih Runtime</label>
                <div class="grid grid-cols-3 gap-2">
                    <button
                        v-for="opt in [
                            { id: 'php', label: 'PHP', sub: phpVersions[0]?.label || 'PHP-FPM', disabled: phpVersions.length === 0 },
                            { id: 'node', label: 'Node.js', sub: nodeVersions[0] ? 'Node ' + nodeVersions[0].version : 'Tidak tersedia', disabled: nodeVersions.length === 0 },
                            { id: 'static', label: 'Statis', sub: 'HTML/CSS/JS', disabled: false },
                        ]"
                        :key="opt.id"
                        type="button"
                        :disabled="opt.disabled"
                        class="rounded-xl border px-3 py-2.5 text-left transition disabled:cursor-not-allowed disabled:opacity-40"
                        :class="form.runtime === opt.id
                            ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:border-indigo-400 dark:bg-indigo-500/15 dark:text-indigo-200'
                            : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300'"
                        @click="form.runtime = opt.id"
                    >
                        <span class="block text-xs font-semibold">{{ opt.label }}</span>
                        <span class="mt-0.5 block truncate text-[9px] opacity-75">{{ opt.sub }}</span>
                    </button>
                </div>

                <div v-if="form.runtime === 'php' || form.runtime === 'node'" class="mt-4">
                    <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">
                        {{ form.runtime === 'php' ? 'Versi PHP yang digunakan' : 'Versi Node.js yang digunakan' }}
                    </label>
                    <select v-model="form.runtime_version" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white">
                        <option v-for="item in (form.runtime === 'php' ? phpVersions : nodeVersions)" :key="item.version" :value="item.version">
                            {{ item.label }}
                        </option>
                    </select>
                    <p v-if="form.errors.runtime_version" class="mt-1.5 text-[10px] text-rose-600">{{ form.errors.runtime_version }}</p>
                </div>

                <div class="mt-5 rounded-xl bg-indigo-50/70 p-3.5 text-[10px] leading-5 text-indigo-800 dark:bg-indigo-500/10 dark:text-indigo-200">
                    <div class="flex items-center gap-2 font-semibold"><ShieldCheck :size="14" />Provisioning aman</div>
                    <p class="mt-1 opacity-80">
                        {{ form.runtime === 'php'
                            ? 'PHP dijalankan melalui pool PHP-FPM terisolasi sesuai versi yang dipilih.'
                            : form.runtime === 'node'
                                ? 'Node.js dijalankan sebagai systemd service terisolasi dengan reverse proxy Nginx & dukungan WebSocket. Gunakan process.env.PORT (atau file starter server.js otomatis).'
                                : 'Website statis disajikan langsung oleh Nginx tanpa eksekusi PHP.' }}
                    </p>
                </div>

                <button type="submit" :disabled="form.processing || available === 'checking' || domains.filter(d => ['active', 'pending'].includes(d.status)).length >= domainQuota" class="mt-5 inline-flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 text-xs font-semibold text-white shadow-md shadow-indigo-500/15 transition hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-50">
                    <LoaderCircle v-if="form.processing" :size="15" class="animate-spin" /><Plus v-else :size="15" />
                    {{ form.processing ? 'Membuat subdomain…' : 'Create Subdomain' }}
                </button>
            </form>

            <section class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div class="flex items-center justify-between border-b border-slate-100 px-5 py-5 dark:border-slate-800 sm:px-6">
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">My Websites</h3>
                        <p class="mt-1 text-[10px] text-slate-400">{{ domains.length }} domain tercatat</p>
                    </div>
                    <span class="grid h-9 w-9 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300"><Globe :size="17" /></span>
                </div>

                <div v-if="domains.length" class="divide-y divide-slate-100 dark:divide-slate-800">
                    <article v-for="domain in domains" :key="domain.id" class="p-5 sm:px-6">
                        <div class="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                            <div class="flex min-w-0 items-start gap-3">
                                <span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-slate-50 text-slate-500 dark:bg-slate-800 dark:text-slate-300"><Server :size="17" /></span>
                                <div class="min-w-0">
                                    <h4 class="truncate text-xs font-semibold text-slate-800 dark:text-white">{{ domain.subdomain }}.{{ domain.root_domain }}</h4>
                                    <p class="mt-1 break-all text-[9px] text-slate-400">{{ domain.document_root }}</p>
                                </div>
                            </div>
                            <div class="flex flex-wrap items-center gap-2">
                                <span
                                    class="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[9px] font-semibold"
                                    :class="domain.runtime === 'node'
                                        ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                                        : domain.runtime === 'static'
                                            ? 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                                            : 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300'"
                                >
                                    <Cpu :size="11" />{{ runtimeLabel(domain) }}
                                </span>
                                <span
                                    v-if="domain.runtime === 'node' && domain.node_port"
                                    :title="isPortRunning(domain) ? `Port ${domain.node_port} sedang berjalan (LISTEN)` : `Port ${domain.node_port} belum berjalan`"
                                    class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[9px] font-semibold"
                                    :class="isPortRunning(domain)
                                        ? 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-500/30'
                                        : 'bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:ring-rose-500/30'"
                                >
                                    <span class="h-1.5 w-1.5 rounded-full" :class="isPortRunning(domain) ? 'bg-emerald-500' : 'bg-rose-500'" />
                                    :{{ domain.node_port }}
                                </span>
                                <span class="rounded-full px-2.5 py-1 text-[9px] font-semibold" :class="domain.status === 'active' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : domain.status === 'failed' ? 'bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300' : 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300'">{{ domain.status }}</span>
                                <button class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 hover:bg-indigo-50 hover:text-indigo-600 dark:hover:bg-indigo-500/10" :title="`Ubah folder & runtime ${domain.subdomain}`" @click="openEdit(domain)"><Pencil :size="15" /></button>
                                <button class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10" :title="`Hapus ${domain.subdomain}`" @click="deleteId = domain.id"><Trash2 :size="15" /></button>
                            </div>
                        </div>

                        <div class="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                            <a v-if="domain.status === 'active'" :href="`https://${domain.subdomain}.${domain.root_domain}`" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-[9px] font-semibold text-slate-600 hover:border-indigo-200 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300">
                                <ExternalLink :size="12" />Open Website
                            </a>
                            <button v-if="domain.runtime === 'node' && domain.status === 'active'" type="button" :disabled="restartingId === domain.id" class="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-[9px] font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50 dark:border-emerald-900 dark:bg-emerald-500/10 dark:text-emerald-300" @click="restartNode(domain)">
                                <LoaderCircle v-if="restartingId === domain.id" :size="12" class="animate-spin" /><RotateCw v-else :size="12" />
                                {{ restartingId === domain.id ? 'Merestart…' : 'Restart App' }}
                            </button>
                            <span class="inline-flex items-center gap-1.5 rounded-lg bg-slate-50 px-3 py-2 text-[9px] text-slate-500 dark:bg-slate-800"><Activity :size="12" />{{ domain.status === 'active' ? 'Aktif' : 'Belum aktif' }}</span>
                            <span class="inline-flex items-center gap-1.5 rounded-lg bg-slate-50 px-3 py-2 text-[9px] text-slate-500 dark:bg-slate-800"><ShieldCheck :size="12" />SSL {{ domain.ssl_status }}</span>
                        </div>
                    </article>
                </div>
                <div v-else class="flex flex-col items-center px-6 py-14 text-center">
                    <span class="grid h-12 w-12 place-items-center rounded-2xl bg-slate-50 text-slate-400 dark:bg-slate-800"><Globe :size="22" /></span>
                    <p class="mt-4 text-xs font-semibold text-slate-700 dark:text-slate-200">Belum ada domain</p>
                    <p class="mt-1 max-w-xs text-[10px] leading-5 text-slate-400">Buat subdomain untuk mulai menerbitkan website PHP, Node.js, atau Statis Anda.</p>
                </div>
            </section>
        </div>

        <!-- Edit Folder & Runtime Modal -->
        <div v-if="editId" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/40 p-4 backdrop-blur-sm">
            <form class="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900" @submit.prevent="saveEdit">
                <div class="flex items-start justify-between">
                    <div>
                        <h3 class="text-sm font-semibold text-slate-900 dark:text-white">Ubah Folder & Runtime</h3>
                        <p class="mt-1 text-xs text-slate-500 dark:text-slate-400">{{ domains.find(d => d.id === editId)?.subdomain }}.{{ domains.find(d => d.id === editId)?.root_domain }}</p>
                    </div>
                    <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800" @click="editId = null"><X :size="16" /></button>
                </div>

                <label class="mb-2 mt-5 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Document root</label>
                <div class="flex overflow-hidden rounded-xl border border-slate-200 focus-within:border-indigo-400 dark:border-slate-700">
                    <span class="flex shrink-0 items-center bg-slate-50 px-3 text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-300">public_html/</span>
                    <input v-model.trim="editForm.document_root" required maxlength="180" pattern="[A-Za-z0-9_-][A-Za-z0-9_./-]*" class="h-11 min-w-0 flex-1 bg-transparent px-3 text-xs outline-none dark:text-white" placeholder="project/public" />
                </div>

                <label class="mb-2 mt-4 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">Runtime</label>
                <select v-model="editForm.runtime" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white">
                    <option value="php" :disabled="phpVersions.length === 0">PHP (PHP-FPM)</option>
                    <option value="node" :disabled="nodeVersions.length === 0">Node.js (Systemd + Reverse Proxy)</option>
                    <option value="static">Statis (HTML / CSS / JS)</option>
                </select>

                <div v-if="editForm.runtime === 'php' || editForm.runtime === 'node'" class="mt-4">
                    <label class="mb-2 block text-[10px] font-semibold text-slate-700 dark:text-slate-300">
                        {{ editForm.runtime === 'php' ? 'Versi PHP' : 'Versi Node.js' }}
                    </label>
                    <select v-model="editForm.runtime_version" class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white">
                        <option v-for="item in (editForm.runtime === 'php' ? phpVersions : nodeVersions)" :key="item.version" :value="item.version">{{ item.label }}</option>
                    </select>
                </div>

                <p v-if="editForm.errors.document_root || editForm.errors.runtime_version" class="mt-2 text-[10px] text-rose-600">{{ editForm.errors.document_root || editForm.errors.runtime_version }}</p>
                <div class="mt-6 flex justify-end gap-2">
                    <button type="button" class="rounded-xl px-4 py-2 text-xs text-slate-500" @click="editId = null">Batal</button>
                    <button type="submit" :disabled="editForm.processing" class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50">
                        <LoaderCircle v-if="editForm.processing" :size="14" class="animate-spin" /><Save v-else :size="14" />Simpan Perubahan
                    </button>
                </div>
            </form>
        </div>

        <!-- Real-Time Restart App Modal -->
        <div v-if="restartModal" class="fixed inset-0 z-[75] grid place-items-center bg-slate-950/65 p-3 backdrop-blur-sm sm:p-5">
            <section class="flex h-[min(86vh,680px)] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-950 shadow-2xl">
                <header class="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-slate-900 px-5 py-3.5">
                    <div class="flex min-w-0 items-center gap-3">
                        <span
                            class="grid h-9 w-9 shrink-0 place-items-center rounded-xl"
                            :class="restartModal.state === 'running'
                                ? 'bg-emerald-500/15 text-emerald-300'
                                : restartModal.state === 'failed'
                                    ? 'bg-rose-500/15 text-rose-300'
                                    : 'bg-amber-500/15 text-amber-300'"
                        >
                            <LoaderCircle v-if="!restartModal.done" :size="18" class="animate-spin" />
                            <Check v-else-if="restartModal.state === 'running'" :size="18" />
                            <TriangleAlert v-else :size="18" />
                        </span>
                        <div class="min-w-0">
                            <div class="flex flex-wrap items-center gap-2">
                                <h3 class="truncate text-sm font-semibold text-white">Restart Node.js — {{ restartModal.domain.subdomain }}.{{ restartModal.domain.root_domain }}</h3>
                                <span v-if="restartModal.port" class="rounded bg-white/10 px-2 py-0.5 font-mono text-[10px] text-sky-300">Port {{ restartModal.port }}</span>
                            </div>
                            <p class="mt-0.5 text-[11px]" :class="restartModal.state === 'running' ? 'text-emerald-300' : restartModal.state === 'failed' ? 'text-rose-300' : 'text-amber-200'">
                                {{ restartModal.message }}
                            </p>
                        </div>
                    </div>
                    <button type="button" class="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white" @click="closeRestartModal">
                        <X :size="17" />
                    </button>
                </header>

                <!-- Status Strip -->
                <div class="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-slate-900/60 px-5 py-2 text-[11px]">
                    <div class="flex flex-wrap items-center gap-3">
                        <span class="inline-flex items-center gap-1.5 text-slate-300">
                            <TerminalSquare :size="13" class="text-indigo-400" />
                            Service: <strong class="font-mono" :class="restartModal.activeState === 'active' ? 'text-emerald-300' : restartModal.state === 'failed' ? 'text-rose-300' : 'text-amber-300'">{{ restartModal.activeState }}{{ restartModal.subState ? ` (${restartModal.subState})` : '' }}</strong>
                        </span>
                        <span v-if="restartModal.port" class="inline-flex items-center gap-1.5 text-slate-300">
                            Port {{ restartModal.port }}:
                            <strong class="font-mono" :class="restartModal.portOpen ? 'text-emerald-300' : 'text-rose-300'">{{ restartModal.portOpen ? 'LISTEN' : (restartModal.done ? 'TIDAK TERBUKA' : 'Menunggu…') }}</strong>
                        </span>
                    </div>
                    <span v-if="restartModal.durationMs !== null" class="font-mono text-[10px] text-slate-400">{{ (restartModal.durationMs / 1000).toFixed(2) }}s</span>
                </div>

                <!-- Live Streaming Log Output -->
                <pre ref="restartLogEl" class="min-h-0 flex-1 overflow-auto whitespace-pre-wrap break-words bg-slate-950 p-4 font-mono text-[11px] leading-5 text-slate-200">{{ restartModal.logs || 'Menunggu output log dari service Node.js…' }}</pre>

                <footer class="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 bg-slate-900 px-5 py-3">
                    <button type="button" :disabled="!restartModal.logs" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-white/15 px-3 text-[11px] font-semibold text-slate-200 hover:bg-white/10 disabled:opacity-40" @click="copyRestartLog">
                        <Check v-if="restartCopied" :size="13" class="text-emerald-400" /><Copy v-else :size="13" />
                        {{ restartCopied ? 'Log Disalin!' : 'Salin Log' }}
                    </button>
                    <div class="flex flex-wrap items-center gap-2">
                        <a v-if="restartModal.state === 'running'" :href="`https://${restartModal.domain.subdomain}.${restartModal.domain.root_domain}`" target="_blank" rel="noopener noreferrer" class="inline-flex h-8 items-center gap-1.5 rounded-lg bg-emerald-600 px-3 text-[11px] font-semibold text-white hover:bg-emerald-500">
                            <ExternalLink :size="13" />Buka Website
                        </a>
                        <button type="button" :disabled="!restartModal.done" class="inline-flex h-8 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-[11px] font-semibold text-white hover:bg-indigo-500 disabled:opacity-40" @click="restartNode(restartModal.domain)">
                            <RotateCw :size="13" />Restart Ulang
                        </button>
                        <button type="button" class="inline-flex h-8 items-center rounded-lg border border-white/15 px-3 text-[11px] font-semibold text-slate-300 hover:bg-white/10" @click="closeRestartModal">
                            Tutup
                        </button>
                    </div>
                </footer>
            </section>
        </div>

        <!-- Delete Confirmation Modal -->
        <div v-if="deleteId" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/40 p-4 backdrop-blur-sm">
            <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900">
                <span class="grid h-10 w-10 place-items-center rounded-xl bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-300"><TriangleAlert :size="19" /></span>
                <h3 class="mt-4 text-sm font-semibold text-slate-900 dark:text-white">Hapus subdomain?</h3>
                <p class="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">Konfigurasi Nginx (dan service Node.js jika aktif) akan dihapus. File website serta database tetap tersimpan.</p>
                <div class="mt-6 flex justify-end gap-2">
                    <button class="rounded-xl px-4 py-2 text-xs text-slate-500" @click="deleteId = null">Batal</button>
                    <button class="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white" @click="removeDomain">Hapus Subdomain</button>
                </div>
            </div>
        </div>
    </PortalLayout>
</template>
