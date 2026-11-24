<script setup>
import { nextTick, onMounted, ref } from 'vue';
import { Head } from '@inertiajs/vue3';
import { Check, Copy, Eraser, Folder, LoaderCircle, Play, ShieldCheck, Square, TerminalSquare, Zap } from '@lucide/vue';
import PortalLayout from '../../Layouts/PortalLayout.vue';

const props = defineProps({
    user: Object,
    terminalReady: Boolean,
    publicHtmlRoot: { type: String, default: '' },
    folders: { type: Array, default: () => [] },
    quickCommands: { type: Array, default: () => [] },
});

const cwd = ref('');
const commandInput = ref('');
const running = ref(false);
const copiedIndex = ref(null);
const inputEl = ref(null);
const scrollEl = ref(null);
const commandHistory = ref([]);
const historyPos = ref(-1);
let activeAbortController = null;

function stopRunning() {
    if (activeAbortController) {
        activeAbortController.abort();
    }
}

const entries = ref([
    {
        type: 'system',
        text: `Hostpanel Web Terminal (Real-Time Stream) aktif untuk @${props.user.username}. Direktori kerja dibatasi di dalam public_html.\nTips: pilih folder atau ketik "cd <folder>", lalu jalankan composer update, npm run build, php artisan migrate, dll.`,
    },
]);

function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)XSRF-TOKEN=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
}

function promptPath() {
    return cwd.value ? `~/public_html/${cwd.value}` : '~/public_html';
}

async function scrollToBottom() {
    await nextTick();
    if (scrollEl.value) {
        scrollEl.value.scrollTop = scrollEl.value.scrollHeight;
    }
}

async function execute(cmdOverride = null) {
    const raw = (cmdOverride ?? commandInput.value).trim();
    if (!raw || running.value) return;

    if (cmdOverride === null) {
        commandInput.value = '';
    }

    if (raw === 'clear' || raw === 'cls') {
        entries.value = [];
        return;
    }

    commandHistory.value.unshift(raw);
    if (commandHistory.value.length > 50) commandHistory.value.pop();
    historyPos.value = -1;

    const currentPrompt = `${props.user.username}@hosting:${promptPath()}$`;
    const entryIndex = entries.value.length;
    entries.value.push({
        type: 'command',
        prompt: currentPrompt,
        command: raw,
        output: '',
        exitCode: null,
        durationMs: null,
        pending: true,
    });
    const entry = entries.value[entryIndex];

    running.value = true;
    activeAbortController = new AbortController();
    await scrollToBottom();

    try {
        const response = await fetch('/akun/terminal/stream', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                Accept: 'application/x-ndjson, application/json',
                'X-XSRF-TOKEN': csrfToken(),
            },
            body: JSON.stringify({ command: raw, cwd: cwd.value }),
            signal: activeAbortController.signal,
        });

        if (!response.ok || !response.body) {
            const errData = await response.json().catch(() => ({}));
            entry.output = errData.message || `Perintah gagal dijalankan (HTTP ${response.status}).`;
            entry.exitCode = 1;
            return;
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let finished = false;

        const handleLine = (line) => {
            const trimmed = line.trim();
            if (!trimmed) return;
            let event;
            try {
                event = JSON.parse(trimmed);
            } catch {
                return;
            }
            if (event.type === 'chunk' && typeof event.data === 'string') {
                entry.output += event.data;
                scrollToBottom();
            } else if (event.type === 'done') {
                finished = true;
                entry.exitCode = typeof event.exit_code === 'number' ? event.exit_code : 0;
                entry.durationMs = typeof event.duration_ms === 'number' ? event.duration_ms : null;
                if (typeof event.cwd === 'string') {
                    cwd.value = event.cwd;
                }
            } else if (event.type === 'error') {
                finished = true;
                entry.output += (entry.output ? '\n' : '') + (event.message || 'Terjadi kesalahan saat menjalankan perintah.');
                entry.exitCode = 1;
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

        if (buffer.trim()) {
            handleLine(buffer);
        }
        if (!finished && entry.exitCode === null) {
            entry.exitCode = 0;
        }
    } catch (error) {
        if (error?.name === 'AbortError') {
            entry.output += (entry.output ? '\n' : '') + '[Proses dihentikan oleh pengguna]';
            entry.exitCode = 130;
        } else {
            entry.output += (entry.output ? '\n' : '') + `Koneksi gagal atau terputus: ${error.message}`;
            entry.exitCode = 1;
        }
    } finally {
        activeAbortController = null;
        entry.pending = false;
        running.value = false;
        await scrollToBottom();
        inputEl.value?.focus();
    }
}

function onKeydown(event) {
    if (event.key === 'ArrowUp') {
        event.preventDefault();
        if (commandHistory.value.length && historyPos.value < commandHistory.value.length - 1) {
            historyPos.value += 1;
            commandInput.value = commandHistory.value[historyPos.value];
        }
    } else if (event.key === 'ArrowDown') {
        event.preventDefault();
        if (historyPos.value > 0) {
            historyPos.value -= 1;
            commandInput.value = commandHistory.value[historyPos.value];
        } else {
            historyPos.value = -1;
            commandInput.value = '';
        }
    } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'l') {
        event.preventDefault();
        entries.value = [];
    }
}

function stripAnsi(text) {
    return String(text || '')
        .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '')
        .replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '')
        .replace(/\r(?!\n)/g, '\n');
}

function normalizeTerminalText(text) {
    // Strip OSC & non-SGR CSI control sequences, collapse carriage-return progress updates
    const cleaned = String(text || '')
        .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '')
        .replace(/\x1b\[[0-9;?]*[ -/]*[@-ln-~]/g, '');
    return cleaned
        .split('\n')
        .map((line) => {
            const parts = line.split('\r');
            return parts[parts.length - 1];
        })
        .join('\n');
}

const ANSI_FG = {
    30: 'text-slate-500',
    31: 'text-rose-400',
    32: 'text-emerald-400',
    33: 'text-amber-300',
    34: 'text-sky-400',
    35: 'text-fuchsia-400',
    36: 'text-cyan-300',
    37: 'text-slate-200',
    90: 'text-slate-500',
    91: 'text-rose-300',
    92: 'text-emerald-300',
    93: 'text-amber-200',
    94: 'text-sky-300',
    95: 'text-fuchsia-300',
    96: 'text-cyan-200',
    97: 'text-white',
};

const ANSI_BG = {
    40: 'bg-slate-900',
    41: 'bg-rose-600/80 px-1 rounded',
    42: 'bg-emerald-600/80 px-1 rounded',
    43: 'bg-amber-600/80 px-1 rounded',
    44: 'bg-sky-600/80 px-1 rounded',
    45: 'bg-fuchsia-600/80 px-1 rounded',
    46: 'bg-cyan-600/80 px-1 rounded',
    47: 'bg-slate-200 text-slate-950 px-1 rounded',
    100: 'bg-slate-700 px-1 rounded',
    101: 'bg-rose-500/80 px-1 rounded',
    102: 'bg-emerald-500/80 px-1 rounded',
    103: 'bg-amber-500/80 px-1 rounded',
    104: 'bg-sky-500/80 px-1 rounded',
    105: 'bg-fuchsia-500/80 px-1 rounded',
    106: 'bg-cyan-500/80 px-1 rounded',
    107: 'bg-white text-slate-950 px-1 rounded',
};

function parseAnsiSegments(rawText) {
    const text = normalizeTerminalText(rawText);
    const regex = /\x1b\[([0-9;]*)m/g;
    const segments = [];
    let lastIndex = 0;
    let fg = '';
    let bg = '';
    let bold = false;
    let dim = false;
    let italic = false;
    let underline = false;

    const currentClass = () => [fg, bg, bold ? 'font-bold' : '', dim ? 'opacity-65' : '', italic ? 'italic' : '', underline ? 'underline' : ''].filter(Boolean).join(' ');

    let match;
    while ((match = regex.exec(text)) !== null) {
        if (match.index > lastIndex) {
            segments.push({ text: text.slice(lastIndex, match.index), cls: currentClass() });
        }
        const codes = (match[1] || '0').split(';').map((c) => Number(c || 0));
        for (const code of codes) {
            if (code === 0) {
                fg = ''; bg = ''; bold = false; dim = false; italic = false; underline = false;
            } else if (code === 1) {
                bold = true;
            } else if (code === 2) {
                dim = true;
            } else if (code === 3) {
                italic = true;
            } else if (code === 4) {
                underline = true;
            } else if (code === 22) {
                bold = false; dim = false;
            } else if (code === 23) {
                italic = false;
            } else if (code === 24) {
                underline = false;
            } else if (code === 39) {
                fg = '';
            } else if (code === 49) {
                bg = '';
            } else if (ANSI_FG[code]) {
                fg = ANSI_FG[code];
            } else if (ANSI_BG[code]) {
                bg = ANSI_BG[code];
            }
        }
        lastIndex = regex.lastIndex;
    }

    if (lastIndex < text.length) {
        segments.push({ text: text.slice(lastIndex), cls: currentClass() });
    }

    return segments;
}

function copyOutput(index, text) {
    navigator.clipboard?.writeText(stripAnsi(text)).then(() => {
        copiedIndex.value = index;
        setTimeout(() => (copiedIndex.value = null), 1500);
    });
}

onMounted(() => inputEl.value?.focus());
</script>

<template>
    <Head title="Web Terminal — Hostpanel" />
    <PortalLayout title="Web Terminal" :user="user">
        <div class="mx-auto max-w-6xl">
            <div class="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
                <div>
                    <p class="text-[10px] font-bold uppercase tracking-[.16em] text-indigo-600 dark:text-indigo-400">Developer tools</p>
                    <h2 class="mt-2 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Web Terminal</h2>
                    <p class="mt-1.5 text-xs text-slate-500 dark:text-slate-400">Jalankan <code class="font-mono">composer update</code>, <code class="font-mono">npm run build</code>, <code class="font-mono">php artisan migrate</code>, dan perintah CLI lain sebagai user Linux akun Anda.</p>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                    <label class="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-[11px] dark:border-slate-700 dark:bg-slate-900">
                        <Folder :size="14" class="text-amber-500" />
                        <span class="text-slate-400">Folder:</span>
                        <select v-model="cwd" :disabled="running" class="bg-transparent font-mono text-xs font-semibold text-slate-800 outline-none dark:text-slate-100">
                            <option value="">public_html (root)</option>
                            <option v-for="folder in folders" :key="folder" :value="folder">public_html/{{ folder }}</option>
                        </select>
                    </label>
                    <button type="button" class="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300" @click="entries = []">
                        <Eraser :size="13" />Clear
                    </button>
                </div>
            </div>

            <!-- Quick Developer Command Shortcuts -->
            <div class="mb-4 flex flex-wrap items-center gap-1.5">
                <span class="mr-1 inline-flex items-center gap-1 text-[10px] font-semibold text-slate-400"><Zap :size="12" />Perintah cepat:</span>
                <button
                    v-for="item in quickCommands"
                    :key="item.label"
                    type="button"
                    :disabled="running"
                    class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-[10px] font-medium text-slate-700 transition hover:border-indigo-400 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-indigo-500 dark:hover:bg-indigo-500/15"
                    @click="execute(item.command)"
                >
                    {{ item.label }}
                </button>
            </div>

            <!-- Terminal Console -->
            <section class="overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 shadow-2xl">
                <header class="flex items-center justify-between border-b border-white/10 bg-slate-900 px-4 py-3">
                    <div class="flex items-center gap-2">
                        <span class="h-2.5 w-2.5 rounded-full bg-rose-400" />
                        <span class="h-2.5 w-2.5 rounded-full bg-amber-400" />
                        <span class="h-2.5 w-2.5 rounded-full bg-emerald-400" />
                        <span class="ml-2 inline-flex items-center gap-1.5 font-mono text-[11px] text-slate-300">
                            <TerminalSquare :size="13" class="text-emerald-400" />{{ user.username }}@hosting:{{ promptPath() }}
                        </span>
                    </div>
                    <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-semibold" :class="running ? 'bg-amber-400/15 text-amber-300' : 'bg-emerald-400/15 text-emerald-300'">
                        <LoaderCircle v-if="running" :size="11" class="animate-spin" />
                        <span v-else class="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                        {{ running ? 'Menjalankan perintah…' : 'Terhubung · User Terisolasi' }}
                    </span>
                </header>

                <!-- Scrollable Output -->
                <div ref="scrollEl" class="h-[470px] overflow-y-auto p-4 font-mono text-xs leading-6 text-slate-200" @click="inputEl?.focus()">
                    <div v-for="(entry, idx) in entries" :key="idx" class="mb-4">
                        <p v-if="entry.type === 'system'" class="whitespace-pre-wrap rounded-xl border border-white/10 bg-white/[.03] px-3.5 py-2.5 text-[11px] leading-5 text-slate-400">{{ entry.text }}</p>
                        <template v-else>
                            <div class="flex flex-wrap items-center justify-between gap-2">
                                <div class="break-all">
                                    <span class="font-semibold text-emerald-400">{{ entry.prompt }}</span>
                                    <span class="ml-2 text-white">{{ entry.command }}</span>
                                </div>
                                <div class="flex items-center gap-2 text-[10px]">
                                    <span v-if="entry.pending" class="inline-flex items-center gap-1 text-amber-300"><LoaderCircle :size="11" class="animate-spin" />running…</span>
                                    <template v-else>
                                        <span v-if="entry.durationMs !== null" class="text-slate-500">{{ (entry.durationMs / 1000).toFixed(2) }}s</span>
                                        <span class="rounded px-1.5 py-0.5 font-semibold" :class="entry.exitCode === 0 ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/20 text-rose-300'">exit {{ entry.exitCode }}</span>
                                        <button v-if="entry.output" type="button" class="text-slate-500 hover:text-slate-200" title="Salin output" @click.stop="copyOutput(idx, entry.output)">
                                            <Check v-if="copiedIndex === idx" :size="12" class="text-emerald-400" /><Copy v-else :size="12" />
                                        </button>
                                    </template>
                                </div>
                            </div>
                            <pre v-if="entry.output" class="mt-1.5 whitespace-pre-wrap break-words pl-1 text-[11px] leading-5 text-slate-300"><span v-for="(seg, sIdx) in parseAnsiSegments(entry.output)" :key="sIdx" :class="seg.cls">{{ seg.text }}</span></pre>
                        </template>
                    </div>
                </div>

                <!-- Command Input Line -->
                <form class="flex items-center gap-2 border-t border-white/10 bg-slate-900/90 px-4 py-3" @submit.prevent="execute()">
                    <span class="shrink-0 font-mono text-xs font-semibold text-emerald-400">{{ promptPath() }}$</span>
                    <input
                        ref="inputEl"
                        v-model="commandInput"
                        :disabled="running"
                        type="text"
                        autocomplete="off"
                        spellcheck="false"
                        placeholder="Ketik perintah, misal: composer update, npm run build, php artisan migrate --force"
                        class="min-w-0 flex-1 bg-transparent font-mono text-xs text-white placeholder-slate-500 outline-none disabled:opacity-50"
                        @keydown="onKeydown"
                    />
                    <button v-if="running" type="button" class="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg bg-rose-600 px-3 text-[11px] font-semibold text-white hover:bg-rose-500" @click="stopRunning">
                        <Square :size="12" />Hentikan
                    </button>
                    <button v-else type="submit" :disabled="!commandInput.trim()" class="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-[11px] font-semibold text-white hover:bg-indigo-500 disabled:opacity-40">
                        <Play :size="13" />Jalankan
                    </button>
                </form>

                <footer class="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 bg-slate-950 px-4 py-2 text-[10px] text-slate-500">
                    <span class="inline-flex items-center gap-1.5"><ShieldCheck :size="12" class="text-emerald-400" />Dieksekusi sebagai user Linux <code>{{ user.username }}</code> · Timeout 180 dtk · Batas proses aktif</span>
                    <span>↑/↓ Riwayat · Ctrl+L Bersihkan</span>
                </footer>
            </section>
        </div>
    </PortalLayout>
</template>
