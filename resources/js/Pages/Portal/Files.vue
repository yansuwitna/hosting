<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { Head, router, useForm } from '@inertiajs/vue3';
import {
    Archive, ArrowDownToLine, ArrowLeft, ArrowUp, Check, ChevronRight, Cloud, Code2, Copy,
    Eye, EyeOff, FileArchive, FileImage, FilePlus, FileText, Folder, FolderOpen, FolderPlus,
    HardDrive, Home, Info, LayoutGrid, List, LoaderCircle, Moon, Move, PackageOpen, Pencil,
    RefreshCw, Save, Search, Sun, Trash2, Upload, X,
} from '@lucide/vue';
import FileTreeNode from '../../Components/FileTreeNode.vue';

const props = defineProps({
    user: Object,
    currentPath: { type: String, default: '' },
    search: { type: String, default: '' },
    sort: { type: String, default: 'name' },
    items: { type: Array, default: () => [] },
    folderTree: { type: Array, default: () => [] },
    stats: { type: Object, default: () => ({ folders: 0, files: 0, totalSize: 0 }) },
    diskUsage: { type: Object, default: null },
    publicHtmlRoot: { type: String, default: '' },
    error: { type: String, default: null },
});

const searchText = ref(props.search || '');
const sortBy = ref(props.sort || 'name');
const viewMode = ref('list');
const showHidden = ref(true);
const showTree = ref(true);
const showInspector = ref(true);
const dark = ref(false);
const dragging = ref(false);
const dragDepth = ref(0);
const selectedPaths = ref([]);
const activeItem = ref(null);
const contextMenu = ref(null);
const dialog = ref(null);
const dialogTarget = ref(null);
const busy = ref(false);
const editPath = ref('');
const editContent = ref('');
const editOriginal = ref('');
const editError = ref('');
const previewItem = ref(null);
const uploadInput = ref(null);
const copiedPath = ref(false);

const form = useForm({ path: props.currentPath || '', name: '', destination: '', operation: 'copy', paths: [] });
const uploadForm = useForm({ path: props.currentPath || '', files: [] });
const editForm = useForm({ path: '', contents: '' });

const visibleItems = computed(() => (showHidden.value ? props.items : props.items.filter((i) => !i.isHidden)));
const crumbs = computed(() => (props.currentPath ? props.currentPath.split('/').filter(Boolean) : []));
const parentPath = computed(() => (crumbs.value.length ? crumbs.value.slice(0, -1).join('/') : null));
const allSelected = computed(() => visibleItems.value.length > 0 && visibleItems.value.every((i) => selectedPaths.value.includes(i.path)));
const selectedItems = computed(() => visibleItems.value.filter((i) => selectedPaths.value.includes(i.path)));
const editDirty = computed(() => editContent.value !== editOriginal.value);
const editLineCount = computed(() => (editContent.value ? editContent.value.split('\n').length : 1));

watch(() => props.currentPath, () => {
    selectedPaths.value = [];
    activeItem.value = null;
});
watch(() => props.items, () => {
    const valid = new Set(props.items.map((i) => i.path));
    selectedPaths.value = selectedPaths.value.filter((p) => valid.has(p));
    if (activeItem.value && !valid.has(activeItem.value.path)) {
        activeItem.value = null;
    }
});

function setTheme(value) {
    dark.value = value;
    document.documentElement.classList.toggle('dark', value);
    localStorage.setItem('hosting-theme', value ? 'dark' : 'light');
}

function dismissContextMenu() {
    contextMenu.value = null;
}

function onKeydown(event) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's' && dialog.value === 'edit') {
        event.preventDefault();
        saveFile();
    } else if (event.key === 'Escape') {
        contextMenu.value = null;
        if (dialog.value === 'preview') dialog.value = null;
    }
}

onMounted(() => {
    setTheme(localStorage.getItem('hosting-theme') === 'dark');
    viewMode.value = localStorage.getItem('hosting-fm-view') || 'list';
    document.addEventListener('click', dismissContextMenu);
    window.addEventListener('keydown', onKeydown);
});

onBeforeUnmount(() => {
    document.removeEventListener('click', dismissContextMenu);
    window.removeEventListener('keydown', onKeydown);
});

function switchView(mode) {
    viewMode.value = mode;
    localStorage.setItem('hosting-fm-view', mode);
}

function navigate(path) {
    router.get('/akun/files', { path: path || undefined, search: searchText.value || undefined, sort: sortBy.value }, { preserveState: true, preserveScroll: true });
}

function reloadCurrent() {
    router.reload({ only: ['items', 'folderTree', 'stats', 'error'] });
}

let searchTimer;
function filterDebounced() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
        router.get('/akun/files', { path: props.currentPath || undefined, search: searchText.value || undefined, sort: sortBy.value }, { preserveState: true, preserveScroll: true, replace: true });
    }, 250);
}

function changeSort() {
    router.get('/akun/files', { path: props.currentPath || undefined, search: searchText.value || undefined, sort: sortBy.value }, { preserveState: true, preserveScroll: true, replace: true });
}

function iconFor(item) {
    if (item.type === 'folder') return Folder;
    if (item.isArchive || /\.(zip|tar|gz|rar|7z)$/i.test(item.name)) return FileArchive;
    if (item.isImage) return FileImage;
    if (/\.(php|js|mjs|ts|tsx|jsx|css|scss|html|htm|json|py|vue|sql|sh|yml|yaml|xml)$/i.test(item.name)) return Code2;
    return FileText;
}

function iconColor(item) {
    if (item.type === 'folder') return 'text-amber-500';
    if (item.isArchive) return 'text-orange-500';
    if (item.isImage) return 'text-emerald-500';
    if (/\.(php|js|ts|vue|py|html|css|json)$/i.test(item.name)) return 'text-indigo-500';
    return 'text-slate-400';
}

function sizeLabel(value) {
    if (value == null) return '—';
    if (value < 1024) return `${value} B`;
    if (value < 1048576) return `${(value / 1024).toFixed(1)} KB`;
    if (value < 1073741824) return `${(value / 1048576).toFixed(1)} MB`;
    return `${(value / 1073741824).toFixed(2)} GB`;
}

function dateLabel(value) {
    return new Date(value).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' });
}

function toggleSelectAll() {
    selectedPaths.value = allSelected.value ? [] : visibleItems.value.map((i) => i.path);
}

function toggleSelect(item) {
    const idx = selectedPaths.value.indexOf(item.path);
    if (idx >= 0) selectedPaths.value.splice(idx, 1);
    else selectedPaths.value.push(item.path);
    activeItem.value = item;
}

function selectSingle(item) {
    activeItem.value = item;
}

function openItem(item) {
    if (item.type === 'folder') {
        navigate(item.path);
    } else if (item.isImage) {
        previewItem.value = item;
        dialog.value = 'preview';
    } else if (item.isEditable) {
        openEditor(item.path);
    } else {
        download(item);
    }
}

async function openEditor(path) {
    busy.value = true;
    editError.value = '';
    try {
        const q = new URLSearchParams({ path });
        const response = await fetch(`/akun/files/read?${q}`, { headers: { Accept: 'application/json' } });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'File tidak dapat dibuka.');
        editPath.value = path;
        editContent.value = data.data;
        editOriginal.value = data.data;
        dialog.value = 'edit';
    } catch (error) {
        editError.value = error.message;
        dialog.value = 'error';
    } finally {
        busy.value = false;
    }
}

function saveFile() {
    editForm.path = editPath.value;
    editForm.contents = editContent.value;
    editForm.put('/akun/files/write', {
        preserveScroll: true,
        onSuccess: () => {
            editOriginal.value = editContent.value;
        },
    });
}

function closeEditor() {
    if (editDirty.value && !confirm('Ada perubahan yang belum disimpan. Tutup editor?')) return;
    dialog.value = null;
}

function startCreate(type) {
    form.reset();
    form.clearErrors();
    form.path = props.currentPath || '';
    dialog.value = type;
}

function submitCreate() {
    const endpoint = dialog.value === 'folder' ? '/akun/files/create-folder' : '/akun/files/create-file';
    form.post(endpoint, { preserveScroll: true, onSuccess: () => (dialog.value = null) });
}

function startRename(item) {
    dialogTarget.value = item;
    form.clearErrors();
    form.path = item.path;
    form.name = item.name;
    dialog.value = 'rename';
}

function submitRename() {
    form.post('/akun/files/rename', { preserveScroll: true, onSuccess: () => (dialog.value = null) });
}

function startTransfer(item, operation) {
    dialogTarget.value = item;
    form.clearErrors();
    form.path = item.path;
    form.operation = operation;
    form.destination = `${props.currentPath ? props.currentPath + '/' : ''}${operation === 'copy' ? 'copy-' : ''}${item.name}`;
    dialog.value = 'transfer';
}

function submitTransfer() {
    form.post('/akun/files/transfer', { preserveScroll: true, onSuccess: () => (dialog.value = null) });
}

function startCompress(paths) {
    const targets = paths?.length ? paths : selectedPaths.value;
    if (!targets.length) return;
    form.clearErrors();
    form.paths = [...targets];
    form.path = props.currentPath || '';
    form.name = targets.length === 1 ? `${targets[0].split('/').pop()}.zip` : `arsip-${Date.now()}.zip`;
    dialog.value = 'compress';
}

function submitCompress() {
    form.post('/akun/files/compress', {
        preserveScroll: true,
        onSuccess: () => {
            dialog.value = null;
            selectedPaths.value = [];
        },
    });
}

function startExtract(item) {
    dialogTarget.value = item;
    form.clearErrors();
    form.path = item.path;
    form.destination = props.currentPath || '';
    dialog.value = 'extract';
}

function submitExtract() {
    form.post('/akun/files/extract', { preserveScroll: true, onSuccess: () => (dialog.value = null) });
}

function removeItem(item) {
    if (!confirm(`Hapus permanen "${item.name}"?`)) return;
    router.delete('/akun/files', { data: { path: item.path }, preserveScroll: true });
}

function removeSelected() {
    if (!selectedPaths.value.length) return;
    if (!confirm(`Hapus permanen ${selectedPaths.value.length} item terpilih?`)) return;
    router.delete('/akun/files/bulk', {
        data: { paths: selectedPaths.value },
        preserveScroll: true,
        onSuccess: () => {
            selectedPaths.value = [];
            activeItem.value = null;
        },
    });
}

function uploadFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    uploadForm.path = props.currentPath || '';
    uploadForm.files = files;
    uploadForm.post('/akun/files/upload', {
        forceFormData: true,
        preserveScroll: true,
        onFinish: () => {
            uploadForm.reset('files');
            if (uploadInput.value) uploadInput.value.value = '';
        },
    });
}

function onDragEnter() {
    dragDepth.value += 1;
    dragging.value = true;
}

function onDragLeave() {
    dragDepth.value = Math.max(0, dragDepth.value - 1);
    if (dragDepth.value === 0) dragging.value = false;
}

function onDrop(event) {
    dragDepth.value = 0;
    dragging.value = false;
    if (event.dataTransfer?.files?.length) {
        uploadFiles(event.dataTransfer.files);
    }
}

function download(item) {
    window.location.href = `/akun/files/download?${new URLSearchParams({ path: item.path })}`;
}

function previewUrl(item) {
    return `/akun/files/preview?${new URLSearchParams({ path: item.path })}`;
}

function copyCurrentPath() {
    const full = props.currentPath ? `${props.publicHtmlRoot}/${props.currentPath}` : props.publicHtmlRoot;
    navigator.clipboard?.writeText(full).then(() => {
        copiedPath.value = true;
        setTimeout(() => (copiedPath.value = false), 1600);
    });
}

function showContextMenu(event, item) {
    activeItem.value = item;
    const width = 205;
    const height = 310;
    contextMenu.value = {
        item,
        left: Math.min(event.clientX, window.innerWidth - width - 10),
        top: Math.min(event.clientY, window.innerHeight - height - 10),
    };
}

function runContextAction(action) {
    const item = contextMenu.value?.item;
    if (!item) return;
    contextMenu.value = null;
    if (action === 'open') openItem(item);
    else if (action === 'edit') openEditor(item.path);
    else if (action === 'preview') { previewItem.value = item; dialog.value = 'preview'; }
    else if (action === 'download') download(item);
    else if (action === 'compress') startCompress([item.path]);
    else if (action === 'extract') startExtract(item);
    else if (action === 'copy' || action === 'move') startTransfer(item, action);
    else if (action === 'rename') startRename(item);
    else if (action === 'delete') removeItem(item);
}
</script>

<template>
    <Head title="File Explorer — Hostpanel" />
    <div
        class="flex h-screen flex-col overflow-hidden bg-slate-100 font-sans text-slate-800 dark:bg-slate-950 dark:text-slate-100"
        @dragenter.prevent="onDragEnter"
        @dragover.prevent
        @dragleave.prevent="onDragLeave"
        @drop.prevent="onDrop"
    >
        <!-- Top Application Header -->
        <header class="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 dark:border-slate-800 dark:bg-slate-900">
            <div class="flex min-w-0 items-center gap-3">
                <span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-blue-600 text-white shadow-sm">
                    <Cloud :size="18" />
                </span>
                <div class="min-w-0">
                    <div class="flex items-center gap-2">
                        <h1 class="truncate text-sm font-bold tracking-tight text-slate-900 dark:text-white">File Explorer</h1>
                        <span class="hidden rounded-md bg-indigo-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 sm:inline">@{{ user.username }}</span>
                    </div>
                    <p class="hidden truncate font-mono text-[10px] text-slate-400 md:block">{{ publicHtmlRoot }}{{ currentPath ? '/' + currentPath : '' }}</p>
                </div>
            </div>
            <div class="flex items-center gap-2">
                <div
                    v-if="diskUsage"
                    class="hidden items-center gap-2 rounded-lg border px-2.5 py-1 text-[10px] lg:flex"
                    :class="diskUsage.percent >= 95
                        ? 'border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300'
                        : diskUsage.percent >= 80
                            ? 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300'
                            : 'border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300'"
                    :title="`File: ${sizeLabel(diskUsage.filesBytes)} · Database: ${sizeLabel(diskUsage.databaseBytes)}`"
                >
                    <HardDrive :size="13" />
                    <span class="font-semibold">{{ sizeLabel(diskUsage.totalBytes) }} / {{ sizeLabel(diskUsage.quotaBytes) }}</span>
                    <span class="h-1.5 w-14 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                        <span
                            class="block h-full rounded-full"
                            :class="diskUsage.percent >= 95 ? 'bg-rose-500' : diskUsage.percent >= 80 ? 'bg-amber-500' : 'bg-indigo-500'"
                            :style="{ width: `${diskUsage.percent}%` }"
                        />
                    </span>
                </div>
                <a href="/akun" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 px-3 text-[11px] font-semibold text-slate-600 transition hover:bg-slate-50 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800">
                    <ArrowLeft :size="14" /><span class="hidden sm:inline">Kembali ke Panel</span>
                </a>
                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800" title="Refresh" @click="reloadCurrent">
                    <RefreshCw :size="14" />
                </button>
                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800" :title="showInspector ? 'Sembunyikan Info' : 'Tampilkan Info'" @click="showInspector = !showInspector">
                    <Info :size="14" />
                </button>
                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800" :title="dark ? 'Mode Terang' : 'Mode Gelap'" @click="setTheme(!dark)">
                    <Sun v-if="dark" :size="14" /><Moon v-else :size="14" />
                </button>
            </div>
        </header>

        <!-- Action Ribbon Toolbar -->
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/90 px-4 py-2 dark:border-slate-800 dark:bg-slate-900/70">
            <div class="flex flex-wrap items-center gap-1.5">
                <button type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-[11px] font-semibold text-white shadow-sm hover:bg-indigo-700" @click="startCreate('file')">
                    <FilePlus :size="14" />File Baru
                </button>
                <button type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="startCreate('folder')">
                    <FolderPlus :size="14" />Folder Baru
                </button>
                <button type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="uploadInput?.click()">
                    <Upload :size="14" />Upload
                </button>
                <input ref="uploadInput" type="file" multiple class="hidden" @change="(e) => uploadFiles(e.target.files)" />

                <span class="mx-1 hidden h-5 w-px bg-slate-200 dark:bg-slate-700 sm:inline-block" />

                <button v-if="selectedPaths.length" type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="startCompress(selectedPaths)">
                    <Archive :size="14" />Compress ZIP ({{ selectedPaths.length }})
                </button>
                <button v-if="activeItem?.isArchive" type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-50 dark:border-slate-700 dark:bg-slate-800 dark:text-indigo-300" @click="startExtract(activeItem)">
                    <PackageOpen :size="14" />Extract ZIP
                </button>
                <button v-if="activeItem && selectedPaths.length <= 1" type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="startTransfer(activeItem, 'copy')">
                    <Copy :size="13" />Copy
                </button>
                <button v-if="activeItem && selectedPaths.length <= 1" type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="startTransfer(activeItem, 'move')">
                    <Move :size="13" />Move
                </button>
                <button v-if="activeItem && selectedPaths.length <= 1" type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="startRename(activeItem)">
                    <Pencil :size="13" />Rename
                </button>
                <button v-if="selectedPaths.length" type="button" class="inline-flex h-8 items-center gap-1.5 rounded-lg bg-rose-600 px-2.5 text-[11px] font-semibold text-white hover:bg-rose-700" @click="removeSelected">
                    <Trash2 :size="13" />Hapus ({{ selectedPaths.length }})
                </button>
                <span v-if="uploadForm.progress" class="ml-2 inline-flex items-center gap-1.5 text-[11px] font-semibold text-indigo-600">
                    <LoaderCircle :size="13" class="animate-spin" />Mengunggah {{ uploadForm.progress.percentage }}%
                </span>
            </div>

            <div class="flex flex-wrap items-center gap-2">
                <label class="relative flex h-8 w-44 items-center sm:w-56">
                    <Search :size="13" class="absolute left-2.5 text-slate-400" />
                    <input v-model="searchText" placeholder="Cari di folder ini…" class="h-full w-full rounded-lg border border-slate-200 bg-white pl-8 pr-2 text-[11px] outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" @input="filterDebounced" />
                </label>
                <select v-model="sortBy" class="h-8 rounded-lg border border-slate-200 bg-white px-2 text-[11px] text-slate-700 outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200" @change="changeSort">
                    <option value="name">Nama</option>
                    <option value="size">Ukuran</option>
                    <option value="modified">Tanggal</option>
                    <option value="type">Tipe</option>
                </select>
                <button type="button" class="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300" :title="showHidden ? 'Sembunyikan file tersembunyi (dotfile)' : 'Tampilkan dotfile'" @click="showHidden = !showHidden">
                    <Eye v-if="showHidden" :size="14" /><EyeOff v-else :size="14" />
                </button>
                <div class="flex overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-950">
                    <button type="button" class="grid h-8 w-8 place-items-center" :class="viewMode === 'list' ? 'bg-indigo-600 text-white' : 'text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800'" title="Tampilan Daftar" @click="switchView('list')">
                        <List :size="14" />
                    </button>
                    <button type="button" class="grid h-8 w-8 place-items-center" :class="viewMode === 'grid' ? 'bg-indigo-600 text-white' : 'text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800'" title="Tampilan Grid" @click="switchView('grid')">
                        <LayoutGrid :size="14" />
                    </button>
                </div>
            </div>
        </div>

        <!-- Flash Banner -->
        <div v-if="$page.props.flash?.status" class="flex items-center justify-between border-b border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200">
            <span>{{ $page.props.flash.status }}</span>
        </div>

        <!-- Main 3-Pane Explorer Body -->
        <div class="flex min-h-0 flex-1 overflow-hidden">
            <!-- Left Directory Tree Sidebar -->
            <aside v-if="showTree" class="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex">
                <div class="flex items-center justify-between border-b border-slate-100 px-3 py-2.5 dark:border-slate-800">
                    <span class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Direktori</span>
                    <span class="font-mono text-[10px] text-slate-400">public_html</span>
                </div>
                <div class="min-h-0 flex-1 overflow-y-auto p-2">
                    <button
                        type="button"
                        class="mb-1 flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[11px] transition"
                        :class="currentPath === '' ? 'bg-indigo-50 font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'"
                        @click="navigate('')"
                    >
                        <Home :size="14" class="text-indigo-500" />
                        <span>public_html</span>
                    </button>
                    <FileTreeNode
                        v-for="node in folderTree"
                        :key="node.path"
                        :node="node"
                        :current-path="currentPath"
                        @navigate="navigate"
                    />
                </div>
            </aside>

            <!-- Center Workspace -->
            <main class="relative flex min-w-0 flex-1 flex-col bg-white dark:bg-slate-950">
                <!-- Breadcrumb Address Bar -->
                <div class="flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/50 px-3 py-2 dark:border-slate-800 dark:bg-slate-900/40">
                    <div class="flex min-w-0 flex-wrap items-center gap-1 text-[11px]">
                        <button
                            type="button"
                            :disabled="parentPath === null"
                            class="mr-1 grid h-7 w-7 place-items-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                            title="Naik satu tingkat"
                            @click="parentPath !== null && navigate(parentPath)"
                        >
                            <ArrowUp :size="13" />
                        </button>
                        <button type="button" class="rounded-md px-2 py-1 font-semibold text-indigo-600 hover:bg-indigo-50 dark:text-indigo-300 dark:hover:bg-indigo-500/10" @click="navigate('')">public_html</button>
                        <template v-for="(crumb, index) in crumbs" :key="`${crumb}-${index}`">
                            <ChevronRight :size="13" class="text-slate-400" />
                            <button type="button" class="max-w-[160px] truncate rounded-md px-2 py-1 font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800" @click="navigate(crumbs.slice(0, index + 1).join('/'))">{{ crumb }}</button>
                        </template>
                    </div>
                    <button type="button" class="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 text-[10px] font-medium text-slate-500 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300" @click="copyCurrentPath">
                        <Check v-if="copiedPath" :size="12" class="text-emerald-500" /><Copy v-else :size="12" />
                        <span>{{ copiedPath ? 'Disalin' : 'Salin Path' }}</span>
                    </button>
                </div>

                <!-- Error State -->
                <div v-if="error" class="m-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                    <HardDrive :size="16" class="mt-0.5 shrink-0" />
                    <div>
                        <p class="font-semibold">{{ error }}</p>
                        <p class="mt-1 text-[11px] opacity-80">Pastikan document root akun sudah dibuat dan memiliki izin akses File Manager.</p>
                    </div>
                </div>

                <!-- File List / Grid Area -->
                <div class="min-h-0 flex-1 overflow-auto">
                    <!-- LIST VIEW -->
                    <table v-if="viewMode === 'list'" class="w-full min-w-[680px] text-left">
                        <thead class="sticky top-0 z-10 border-b border-slate-200 bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-400 dark:border-slate-800 dark:bg-slate-900">
                            <tr>
                                <th class="w-10 px-3 py-2.5"><input type="checkbox" :checked="allSelected" class="rounded border-slate-300" @change="toggleSelectAll" /></th>
                                <th class="px-3 py-2.5">Nama</th>
                                <th class="w-24 px-3 py-2.5">Tipe</th>
                                <th class="w-28 px-3 py-2.5">Ukuran</th>
                                <th class="w-44 px-3 py-2.5">Diubah</th>
                                <th class="w-24 px-3 py-2.5">Izin</th>
                                <th class="w-32 px-3 py-2.5 text-right">Aksi</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-100 text-xs dark:divide-slate-800/80">
                            <tr
                                v-for="item in visibleItems"
                                :key="item.path"
                                class="cursor-pointer transition"
                                :class="activeItem?.path === item.path || selectedPaths.includes(item.path)
                                    ? 'bg-indigo-50/70 dark:bg-indigo-500/10'
                                    : 'hover:bg-slate-50 dark:hover:bg-slate-900/60'"
                                @click="selectSingle(item)"
                                @dblclick="openItem(item)"
                                @contextmenu.prevent.stop="showContextMenu($event, item)"
                            >
                                <td class="px-3 py-2.5" @click.stop><input type="checkbox" :checked="selectedPaths.includes(item.path)" class="rounded border-slate-300" @change="toggleSelect(item)" /></td>
                                <td class="px-3 py-2.5">
                                    <button type="button" class="flex min-w-0 items-center gap-2.5 text-left font-medium text-slate-800 hover:text-indigo-600 dark:text-slate-100 dark:hover:text-indigo-300" @click.stop="openItem(item)">
                                        <component :is="iconFor(item)" :size="16" :class="['shrink-0', iconColor(item)]" />
                                        <span class="truncate">{{ item.name }}</span>
                                    </button>
                                </td>
                                <td class="px-3 py-2.5 font-mono text-[11px] uppercase text-slate-400">{{ item.type === 'folder' ? 'Folder' : (item.extension || 'file') }}</td>
                                <td class="px-3 py-2.5 font-mono text-[11px] text-slate-500 dark:text-slate-400">{{ sizeLabel(item.size) }}</td>
                                <td class="px-3 py-2.5 text-[11px] text-slate-500 dark:text-slate-400">{{ dateLabel(item.modifiedAt) }}</td>
                                <td class="px-3 py-2.5 font-mono text-[11px] text-slate-400">{{ item.permissions }}</td>
                                <td class="px-3 py-2.5 text-right" @click.stop>
                                    <div class="inline-flex items-center gap-1">
                                        <button v-if="item.isEditable" type="button" class="grid h-7 w-7 place-items-center rounded-md text-slate-400 hover:bg-indigo-50 hover:text-indigo-600 dark:hover:bg-indigo-500/15" title="Edit kode" @click="openEditor(item.path)"><Code2 :size="14" /></button>
                                        <button v-if="item.isArchive" type="button" class="grid h-7 w-7 place-items-center rounded-md text-slate-400 hover:bg-amber-50 hover:text-amber-600 dark:hover:bg-amber-500/15" title="Extract ZIP" @click="startExtract(item)"><PackageOpen :size="14" /></button>
                                        <button v-if="item.type === 'file'" type="button" class="grid h-7 w-7 place-items-center rounded-md text-slate-400 hover:bg-indigo-50 hover:text-indigo-600 dark:hover:bg-indigo-500/15" title="Unduh" @click="download(item)"><ArrowDownToLine :size="14" /></button>
                                        <button type="button" class="grid h-7 w-7 place-items-center rounded-md text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800" title="Ubah nama" @click="startRename(item)"><Pencil :size="13" /></button>
                                        <button type="button" class="grid h-7 w-7 place-items-center rounded-md text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/15" title="Hapus" @click="removeItem(item)"><Trash2 :size="13" /></button>
                                    </div>
                                </td>
                            </tr>
                            <tr v-if="visibleItems.length === 0 && !error">
                                <td colspan="7" class="px-6 py-20 text-center">
                                    <FolderOpen :size="36" class="mx-auto text-slate-300 dark:text-slate-700" />
                                    <p class="mt-3 text-sm font-semibold text-slate-600 dark:text-slate-300">Folder ini kosong</p>
                                    <p class="mt-1 text-xs text-slate-400">Seret & lepas (drag & drop) file ke sini atau gunakan tombol di toolbar atas.</p>
                                </td>
                            </tr>
                        </tbody>
                    </table>

                    <!-- GRID VIEW -->
                    <div v-else class="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6">
                        <div
                            v-for="item in visibleItems"
                            :key="item.path"
                            class="group relative flex cursor-pointer flex-col items-center rounded-xl border p-3 text-center transition"
                            :class="activeItem?.path === item.path || selectedPaths.includes(item.path)
                                ? 'border-indigo-400 bg-indigo-50/70 dark:border-indigo-500 dark:bg-indigo-500/10'
                                : 'border-slate-200 bg-white hover:border-indigo-300 dark:border-slate-800 dark:bg-slate-900'"
                            @click="selectSingle(item)"
                            @dblclick="openItem(item)"
                            @contextmenu.prevent.stop="showContextMenu($event, item)"
                        >
                            <input type="checkbox" :checked="selectedPaths.includes(item.path)" class="absolute left-2.5 top-2.5 rounded border-slate-300" @click.stop @change="toggleSelect(item)" />
                            <div class="mt-2 flex h-14 w-14 items-center justify-center overflow-hidden rounded-xl bg-slate-50 dark:bg-slate-800">
                                <img v-if="item.isImage" :src="previewUrl(item)" :alt="item.name" class="h-full w-full object-cover" loading="lazy" />
                                <component :is="iconFor(item)" v-else :size="28" :class="iconColor(item)" />
                            </div>
                            <p class="mt-2.5 w-full truncate text-[11px] font-semibold text-slate-700 dark:text-slate-200" :title="item.name">{{ item.name }}</p>
                            <p class="mt-0.5 text-[10px] text-slate-400">{{ item.type === 'folder' ? 'Folder' : sizeLabel(item.size) }}</p>
                        </div>
                        <div v-if="visibleItems.length === 0 && !error" class="col-span-full py-20 text-center">
                            <FolderOpen :size="36" class="mx-auto text-slate-300 dark:text-slate-700" />
                            <p class="mt-3 text-sm font-semibold text-slate-600 dark:text-slate-300">Folder ini kosong</p>
                        </div>
                    </div>
                </div>

                <!-- Drag & Drop Upload Overlay -->
                <div v-if="dragging" class="pointer-events-none absolute inset-3 z-40 grid place-items-center rounded-2xl border-2 border-dashed border-indigo-500 bg-indigo-500/10 backdrop-blur-[2px]">
                    <div class="rounded-2xl bg-white px-6 py-5 text-center shadow-xl dark:bg-slate-900">
                        <Upload :size="28" class="mx-auto text-indigo-600" />
                        <p class="mt-2 text-sm font-semibold text-slate-800 dark:text-white">Lepas file untuk mengunggah ke sini</p>
                        <p class="mt-1 font-mono text-[11px] text-slate-400">public_html{{ currentPath ? '/' + currentPath : '' }} · Maks 20 MB/file</p>
                    </div>
                </div>
            </main>

            <!-- Right Inspector Pane -->
            <aside v-if="showInspector" class="hidden w-72 shrink-0 flex-col border-l border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/80 xl:flex">
                <h2 class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Detail Item</h2>
                <div v-if="activeItem" class="mt-4 flex flex-1 flex-col">
                    <div class="flex h-36 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
                        <img v-if="activeItem.isImage" :src="previewUrl(activeItem)" :alt="activeItem.name" class="max-h-full max-w-full object-contain" />
                        <component :is="iconFor(activeItem)" v-else :size="44" :class="iconColor(activeItem)" />
                    </div>
                    <h3 class="mt-4 break-all text-xs font-bold text-slate-900 dark:text-white">{{ activeItem.name }}</h3>
                    <p class="mt-1 break-all font-mono text-[10px] text-slate-400">public_html/{{ activeItem.path }}</p>
                    <dl class="mt-4 space-y-2 border-t border-slate-200 pt-3 text-[11px] dark:border-slate-800">
                        <div class="flex justify-between"><dt class="text-slate-400">Tipe</dt><dd class="font-medium uppercase">{{ activeItem.type === 'folder' ? 'Folder' : (activeItem.extension || 'File') }}</dd></div>
                        <div class="flex justify-between"><dt class="text-slate-400">Ukuran</dt><dd class="font-mono">{{ sizeLabel(activeItem.size) }}</dd></div>
                        <div class="flex justify-between"><dt class="text-slate-400">Izin</dt><dd class="font-mono">{{ activeItem.permissions }}</dd></div>
                        <div class="flex justify-between"><dt class="text-slate-400">Diubah</dt><dd>{{ dateLabel(activeItem.modifiedAt) }}</dd></div>
                    </dl>
                    <div class="mt-5 grid grid-cols-2 gap-2">
                        <button type="button" class="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg bg-indigo-600 text-[11px] font-semibold text-white hover:bg-indigo-700" @click="openItem(activeItem)">
                            {{ activeItem.type === 'folder' ? 'Buka' : activeItem.isImage ? 'Preview' : activeItem.isEditable ? 'Edit' : 'Unduh' }}
                        </button>
                        <button v-if="activeItem.type === 'file'" type="button" class="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white text-[11px] font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="download(activeItem)">
                            <ArrowDownToLine :size="13" />Unduh
                        </button>
                        <button v-if="activeItem.isArchive" type="button" class="col-span-2 inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 text-[11px] font-semibold text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200" @click="startExtract(activeItem)">
                            <PackageOpen :size="13" />Extract ZIP ke folder ini
                        </button>
                    </div>
                </div>
                <div v-else class="mt-10 text-center text-xs text-slate-400">
                    <Info :size="24" class="mx-auto mb-2 opacity-60" />
                    Klik file atau folder untuk melihat detail, pratinjau gambar, dan aksi cepat.
                </div>
            </aside>
        </div>

        <!-- Bottom Status Bar -->
        <footer class="flex h-8 shrink-0 items-center justify-between border-t border-slate-200 bg-white px-4 text-[10px] text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
            <div class="flex items-center gap-3">
                <span>{{ stats.folders }} folder · {{ stats.files }} file</span>
                <span>Total: {{ sizeLabel(stats.totalSize) }}</span>
                <span v-if="selectedPaths.length" class="font-semibold text-indigo-600 dark:text-indigo-400">{{ selectedPaths.length }} terpilih</span>
            </div>
            <span class="hidden sm:inline">Batas edit teks 1 MB · Unggah maks 20 MB/file · Symlink diblokir</span>
        </footer>

        <!-- Right-Click Context Menu -->
        <div v-if="contextMenu" class="fixed z-[80] w-52 rounded-xl border border-slate-200 bg-white p-1.5 shadow-2xl dark:border-slate-700 dark:bg-slate-900" :style="{ left: contextMenu.left + 'px', top: contextMenu.top + 'px' }" role="menu" @click.stop>
            <div class="truncate border-b border-slate-100 px-2.5 py-2 font-mono text-[10px] font-semibold text-slate-500 dark:border-slate-800 dark:text-slate-300">{{ contextMenu.item.name }}</div>
            <button type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('open')">{{ contextMenu.item.type === 'folder' ? 'Buka Folder' : contextMenu.item.isImage ? 'Preview Gambar' : 'Buka / Edit' }}</button>
            <button v-if="contextMenu.item.isEditable" type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('edit')">Edit sebagai Teks</button>
            <button v-if="contextMenu.item.type === 'file'" type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('download')">Unduh</button>
            <button type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('compress')">Compress ke ZIP…</button>
            <button v-if="contextMenu.item.isArchive" type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-indigo-600 hover:bg-indigo-50 dark:text-indigo-300 dark:hover:bg-indigo-500/15" @click="runContextAction('extract')">Extract ZIP…</button>
            <button type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('copy')">Copy…</button>
            <button type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('move')">Move…</button>
            <button type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800" @click="runContextAction('rename')">Rename</button>
            <button type="button" class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-[11px] text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/15" @click="runContextAction('delete')">Hapus</button>
        </div>

        <!-- Dialogs: Create / Rename / Transfer / Compress / Extract -->
        <div v-if="['file','folder','rename','transfer','compress','extract'].includes(dialog)" class="fixed inset-0 z-[70] grid place-items-center bg-slate-950/50 p-4 backdrop-blur-sm">
            <form class="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900" @submit.prevent="dialog==='transfer'?submitTransfer():dialog==='rename'?submitRename():dialog==='compress'?submitCompress():dialog==='extract'?submitExtract():submitCreate()">
                <div class="flex items-center justify-between">
                    <h3 class="text-sm font-semibold text-slate-900 dark:text-white">
                        {{ dialog==='folder'?'Buat Folder Baru':dialog==='file'?'Buat File Baru':dialog==='rename'?'Ubah Nama':dialog==='compress'?'Kompres ke ZIP':dialog==='extract'?'Ekstrak Arsip ZIP':'Salin / Pindahkan Item' }}
                    </h3>
                    <button type="button" class="text-slate-400 hover:text-slate-600" @click="dialog=null"><X :size="17" /></button>
                </div>

                <template v-if="dialog==='file'||dialog==='folder'||dialog==='rename'||dialog==='compress'">
                    <label class="mb-2 mt-5 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                        {{ dialog==='compress'?'Nama file arsip (.zip)':dialog==='rename'?'Nama baru':'Nama' }}
                    </label>
                    <input v-model="form.name" required maxlength="180" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                </template>

                <template v-else-if="dialog==='extract'">
                    <p class="mt-3 font-mono text-[11px] text-slate-500">Arsip: {{ form.path }}</p>
                    <label class="mb-2 mt-4 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">Folder tujuan relatif dari public_html (kosong = root public_html)</label>
                    <input v-model="form.destination" placeholder="misal: project" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-xs outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                </template>

                <template v-else>
                    <select v-model="form.operation" class="mt-5 h-10 w-full rounded-xl border border-slate-200 px-3 text-xs dark:border-slate-700 dark:bg-slate-950 dark:text-white">
                        <option value="copy">Salin (Copy)</option>
                        <option value="move">Pindahkan (Move)</option>
                    </select>
                    <label class="mb-2 mt-4 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">Path tujuan relatif dari public_html</label>
                    <input v-model="form.destination" required class="h-10 w-full rounded-xl border border-slate-200 px-3 text-xs dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
                </template>

                <p v-if="form.errors.name || form.errors.destination || form.errors.path" class="mt-2 text-[11px] text-rose-600">{{ form.errors.name || form.errors.destination || form.errors.path }}</p>
                <div class="mt-6 flex justify-end gap-2">
                    <button type="button" class="rounded-xl px-4 py-2 text-xs text-slate-500" @click="dialog=null">Batal</button>
                    <button type="submit" :disabled="form.processing" class="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white disabled:opacity-50">
                        <LoaderCircle v-if="form.processing" :size="14" class="animate-spin" />Proses
                    </button>
                </div>
            </form>
        </div>

        <!-- Full-Screen Code Editor Modal -->
        <div v-if="dialog === 'edit'" class="fixed inset-0 z-[75] grid place-items-center bg-slate-950/65 p-2 backdrop-blur-sm sm:p-5">
            <section class="flex h-[min(92vh,880px)] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-950 shadow-2xl">
                <header class="flex items-center justify-between border-b border-white/10 bg-slate-900 px-4 py-3">
                    <div class="flex min-w-0 items-center gap-2.5 text-xs text-slate-200">
                        <Code2 :size="16" class="shrink-0 text-indigo-400" />
                        <span class="truncate font-mono">{{ editPath }}</span>
                        <span v-if="editDirty" class="rounded bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-300">Belum disimpan</span>
                    </div>
                    <div class="flex items-center gap-2">
                        <button type="button" :disabled="editForm.processing" class="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50" @click="saveFile">
                            <LoaderCircle v-if="editForm.processing" :size="13" class="animate-spin" /><Save v-else :size="13" />
                            {{ editForm.processing ? 'Menyimpan…' : 'Simpan (Ctrl+S)' }}
                        </button>
                        <button type="button" class="rounded-lg p-1.5 text-slate-400 hover:bg-white/10" @click="closeEditor"><X :size="16" /></button>
                    </div>
                </header>
                <textarea v-model="editContent" spellcheck="false" class="min-h-0 flex-1 resize-none bg-slate-950 p-4 font-mono text-xs leading-6 text-slate-100 outline-none" />
                <footer class="flex items-center justify-between border-t border-white/10 bg-slate-900 px-4 py-2 text-[10px] text-slate-400">
                    <span>{{ editLineCount }} baris · {{ editContent.length.toLocaleString('id-ID') }} karakter</span>
                    <span>UTF-8 · Maks 1 MB</span>
                </footer>
            </section>
        </div>

        <!-- Image Preview Modal -->
        <div v-if="dialog === 'preview' && previewItem" class="fixed inset-0 z-[75] grid place-items-center bg-slate-950/75 p-4 backdrop-blur-sm" @click="dialog = null">
            <div class="max-h-[90vh] max-w-4xl overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl" @click.stop>
                <div class="flex items-center justify-between border-b border-white/10 px-4 py-3 text-xs text-slate-200">
                    <span class="truncate font-mono">{{ previewItem.name }} ({{ sizeLabel(previewItem.size) }})</span>
                    <div class="flex items-center gap-2">
                        <button type="button" class="rounded-lg bg-indigo-600 px-3 py-1 text-[11px] font-semibold text-white" @click="download(previewItem)">Unduh</button>
                        <button type="button" class="rounded-lg p-1 text-slate-400 hover:bg-white/10" @click="dialog = null"><X :size="16" /></button>
                    </div>
                </div>
                <div class="flex max-h-[78vh] items-center justify-center bg-slate-950 p-4">
                    <img :src="previewUrl(previewItem)" :alt="previewItem.name" class="max-h-[72vh] max-w-full rounded object-contain" />
                </div>
            </div>
        </div>

        <!-- Error Modal -->
        <div v-if="dialog === 'error'" class="fixed inset-0 z-[75] grid place-items-center bg-slate-950/40 p-4">
            <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900">
                <p class="text-xs font-semibold text-rose-600">{{ editError }}</p>
                <button type="button" class="mt-4 rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-200" @click="dialog = null">Tutup</button>
            </div>
        </div>
    </div>
</template>
