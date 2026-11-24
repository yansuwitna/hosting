<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { Head, Link } from '@inertiajs/vue3';
import {
    AlertCircle, Check, Clock, Copy, FileWarning, LoaderCircle, RefreshCw,
    ScrollText, Search, Server, Trash2,
} from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

const props = defineProps({
    user: { type: Object, required: true },
    nodeDomains: { type: Array, default: () => [] },
    initialSource: { type: String, default: 'php' },
    initialDomainId: { type: Number, default: null },
});

const source = ref(props.initialSource || 'php');
const selectedDomainId = ref(props.initialDomainId || props.nodeDomains[0]?.id || null);
const lines = ref(100);
const filterText = ref('');
const loading = ref(false);
const clearing = ref(false);
const autoRefresh = ref(false);
const copied = ref(false);
const errorMessage = ref('');
const statusMessage = ref('');
const logContent = ref('');
const fileSize = ref(0);
const serviceName = ref('');
const fetchedAt = ref('');
let pollTimer = null;

const tabs = [
    { key: 'php', label: 'PHP Error Log', icon: FileWarning, note: '~/logs/php-error.log' },
    { key: 'cron', label: 'Cron Job Log', icon: Clock, note: '~/logs/cron.log' },
    { key: 'node', label: 'Node.js App Log', icon: Server, note: 'systemd journalctl' },
];

const filteredLines = computed(() => {
    if (!logContent.value) return [];
    const all = logContent.value.split('\n');
    const q = filterText.value.trim().toLowerCase();
    if (!q) return all;
    return all.filter((line) => line.toLowerCase().includes(q));
});

const formattedSize = computed(() => {
    const bytes = Number(fileSize.value || 0);
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1048576).toFixed(2)} MB`;
});

const canClear = computed(() => source.value === 'php' || source.value === 'cron');

async function fetchLogs() {
    if (source.value === 'node' && !selectedDomainId.value) {
        logContent.value = '';
        fileSize.value = 0;
        serviceName.value = '';
        errorMessage.value = '';
        return;
    }

    loading.value = true;
    errorMessage.value = '';
    try {
        const params = new URLSearchParams({
            source: source.value,
            lines: String(lines.value),
        });
        if (source.value === 'node' && selectedDomainId.value) {
            params.set('domain_id', String(selectedDomainId.value));
        }
        const response = await fetch(`/akun/logs/fetch?${params}`, {
            headers: { Accept: 'application/json' },
        });
        const data = await response.json();
        if (!response.ok || !data.ok) {
            throw new Error(data.error || 'Gagal memuat log dari server.');
        }
        logContent.value = data.content || '';
        fileSize.value = data.file_size || 0;
        serviceName.value = data.service || '';
        fetchedAt.value = data.fetched_at ? new Date(data.fetched_at).toLocaleTimeString('id-ID') : '';
    } catch (error) {
        errorMessage.value = error.message || 'Gagal memuat log.';
    } finally {
        loading.value = false;
    }
}

async function clearCurrentLog() {
    if (!canClear.value || clearing.value) return;
    if (!window.confirm(`Kosongkan isi log ${source.value.toUpperCase()} sekarang?`)) return;

    clearing.value = true;
    errorMessage.value = '';
    statusMessage.value = '';
    try {
        const xsrfMatch = document.cookie.match(/(?:^|;\s*)XSRF-TOKEN=([^;]+)/);
        const xsrfToken = xsrfMatch ? decodeURIComponent(xsrfMatch[1]) : '';
        const metaToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';
        const headers = {
            'Content-Type': 'application/json',
            Accept: 'application/json',
        };
        if (xsrfToken) headers['X-XSRF-TOKEN'] = xsrfToken;
        else if (metaToken) headers['X-CSRF-TOKEN'] = metaToken;
        const response = await fetch('/akun/logs/clear', {
            method: 'POST',
            headers,
            body: JSON.stringify({ source: source.value }),
        });
        const data = await response.json();
        if (!response.ok || !data.ok) {
            throw new Error(data.error || 'Gagal membersihkan log.');
        }
        statusMessage.value = data.message || 'Log berhasil dibersihkan.';
        await fetchLogs();
    } catch (error) {
        errorMessage.value = error.message || 'Gagal membersihkan log.';
    } finally {
        clearing.value = false;
    }
}

function copyLogs() {
    const text = filteredLines.value.join('\n');
    if (!text) return;
    navigator.clipboard?.writeText(text).then(() => {
        copied.value = true;
        window.setTimeout(() => { copied.value = false; }, 1600);
    });
}

function lineTone(line) {
    const lower = line.toLowerCase();
    if (lower.includes('fatal') || lower.includes('error') || lower.includes('exception') || lower.includes('failed')) {
        return 'text-rose-300';
    }
    if (lower.includes('warn') || lower.includes('deprecated')) {
        return 'text-amber-300';
    }
    return 'text-slate-200';
}

watch([source, selectedDomainId, lines], () => {
    statusMessage.value = '';
    fetchLogs();
});

watch(autoRefresh, (enabled) => {
    window.clearInterval(pollTimer);
    pollTimer = null;
    if (enabled) {
        pollTimer = window.setInterval(fetchLogs, 10000);
    }
});

onMounted(fetchLogs);
onBeforeUnmount(() => window.clearInterval(pollTimer));
</script>

<template>
    <Head title="Log Viewer — Hostpanel" />
    <PortalLayout title="Log Viewer" :user="user">
        <div class="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
                <p class="text-[10px] font-bold uppercase tracking-[.18em] text-indigo-600 dark:text-indigo-400">Diagnostics</p>
                <h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Log Aplikasi &amp; Runtime</h2>
                <p class="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
                    Pantau error PHP, hasil eksekusi Cron Job, dan log real-time aplikasi Node.js secara langsung.
                </p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
                <label class="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-[11px] font-semibold text-slate-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                    <input v-model="autoRefresh" type="checkbox" class="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500" />
                    Auto-refresh (10 dtk)
                </label>
                <button
                    type="button"
                    :disabled="loading"
                    class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-60"
                    @click="fetchLogs"
                >
                    <LoaderCircle v-if="loading" :size="14" class="animate-spin" />
                    <RefreshCw v-else :size="14" />
                    Muat Ulang
                </button>
            </div>
        </div>

        <div class="grid gap-3 sm:grid-cols-3">
            <button
                v-for="tab in tabs"
                :key="tab.key"
                type="button"
                class="flex items-center gap-3 rounded-2xl border p-4 text-left transition"
                :class="source === tab.key
                    ? 'border-indigo-500 bg-indigo-50/70 shadow-sm dark:border-indigo-500/70 dark:bg-indigo-500/10'
                    : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700'"
                @click="source = tab.key"
            >
                <span
                    class="grid h-10 w-10 shrink-0 place-items-center rounded-xl"
                    :class="source === tab.key ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-300'"
                >
                    <component :is="tab.icon" :size="18" />
                </span>
                <span class="min-w-0">
                    <span class="block text-xs font-semibold text-slate-900 dark:text-white">{{ tab.label }}</span>
                    <span class="mt-0.5 block truncate font-mono text-[10px] text-slate-400">{{ tab.note }}</span>
                </span>
            </button>
        </div>

        <section class="mt-5 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3.5 dark:border-slate-800 sm:px-5">
                <div class="flex flex-wrap items-center gap-2">
                    <select
                        v-if="source === 'node'"
                        v-model="selectedDomainId"
                        class="h-9 rounded-xl border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
                    >
                        <option v-if="nodeDomains.length === 0" :value="null">Belum ada domain Node.js</option>
                        <option v-for="domain in nodeDomains" :key="domain.id" :value="domain.id">
                            {{ domain.subdomain }}.{{ domain.root_domain }} (port {{ domain.node_port || '—' }})
                        </option>
                    </select>

                    <select
                        v-model.number="lines"
                        class="h-9 rounded-xl border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
                    >
                        <option :value="50">50 baris terakhir</option>
                        <option :value="100">100 baris terakhir</option>
                        <option :value="200">200 baris terakhir</option>
                        <option :value="300">300 baris terakhir</option>
                    </select>

                    <div class="relative">
                        <Search :size="14" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                        <input
                            v-model="filterText"
                            type="search"
                            placeholder="Filter isi log…"
                            class="h-9 w-48 rounded-xl border border-slate-200 bg-white pl-8 pr-3 text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white sm:w-60"
                        />
                    </div>
                </div>

                <div class="flex items-center gap-2">
                    <span class="text-[10px] text-slate-400">
                        {{ formattedSize }}<template v-if="fetchedAt"> · {{ fetchedAt }}</template>
                    </span>
                    <button
                        type="button"
                        :disabled="filteredLines.length === 0"
                        class="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-200 px-3 text-[11px] font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                        @click="copyLogs"
                    >
                        <Check v-if="copied" :size="13" class="text-emerald-500" />
                        <Copy v-else :size="13" />
                        {{ copied ? 'Tersalin' : 'Salin' }}
                    </button>
                    <button
                        v-if="canClear"
                        type="button"
                        :disabled="clearing || !logContent"
                        class="inline-flex h-9 items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3 text-[11px] font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-50 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
                        @click="clearCurrentLog"
                    >
                        <Trash2 :size="13" />
                        {{ clearing ? 'Membersihkan…' : 'Bersihkan' }}
                    </button>
                </div>
            </div>

            <div v-if="statusMessage" class="border-b border-emerald-200 bg-emerald-50 px-5 py-2.5 text-xs text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300">
                {{ statusMessage }}
            </div>
            <div v-if="errorMessage" class="flex items-center gap-2 border-b border-rose-200 bg-rose-50 px-5 py-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                <AlertCircle :size="15" />
                <span>{{ errorMessage }}</span>
            </div>

            <div class="bg-slate-950 p-4 font-mono text-[11px] leading-relaxed text-slate-200 sm:p-5">
                <div v-if="source === 'node' && nodeDomains.length === 0" class="py-12 text-center text-slate-400">
                    <ScrollText :size="24" class="mx-auto mb-3 opacity-60" />
                    <p>Anda belum memiliki domain dengan runtime Node.js.</p>
                    <Link href="/akun/domains" class="mt-3 inline-block text-indigo-400 hover:underline">Kelola Domain &amp; Subdomain</Link>
                </div>
                <div v-else-if="loading && !logContent" class="flex items-center justify-center gap-2 py-12 text-slate-400">
                    <LoaderCircle :size="16" class="animate-spin" />
                    <span>Memuat log…</span>
                </div>
                <div v-else-if="filteredLines.length === 0" class="py-12 text-center text-slate-500">
                    <ScrollText :size="24" class="mx-auto mb-3 opacity-60" />
                    <p>{{ filterText ? 'Tidak ada baris log yang cocok dengan filter.' : 'Belum ada catatan log untuk sumber ini.' }}</p>
                </div>
                <div v-else class="max-h-[540px] overflow-auto">
                    <div
                        v-for="(line, idx) in filteredLines"
                        :key="idx"
                        class="flex gap-3 whitespace-pre-wrap break-all py-0.5 hover:bg-white/5"
                    >
                        <span class="w-9 shrink-0 select-none text-right text-slate-600">{{ idx + 1 }}</span>
                        <span :class="lineTone(line)">{{ line }}</span>
                    </div>
                </div>
            </div>
        </section>
    </PortalLayout>
</template>
