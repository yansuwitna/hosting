<script setup>
import { ref, watch } from 'vue';
import { ChevronDown, ChevronRight, Folder, FolderOpen } from '@lucide/vue';

defineOptions({ name: 'FileTreeNode' });

const props = defineProps({
    node: { type: Object, required: true },
    currentPath: { type: String, default: '' },
    depth: { type: Number, default: 0 },
});

const emit = defineEmits(['navigate']);

const isCurrent = () => props.currentPath === props.node.path;
const isAncestor = () => props.currentPath.startsWith(`${props.node.path}/`);
const expanded = ref(isCurrent() || isAncestor());

watch(() => props.currentPath, () => {
    if (isCurrent() || isAncestor()) {
        expanded.value = true;
    }
});
</script>

<template>
    <div>
        <div
            class="group flex items-center gap-1 rounded-lg px-1.5 py-1.5 text-[11px] transition"
            :style="{ paddingLeft: `${depth * 14 + 6}px` }"
            :class="isCurrent()
                ? 'bg-indigo-50 font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/80 dark:hover:text-white'"
        >
            <button
                v-if="node.children?.length"
                type="button"
                class="grid h-4 w-4 shrink-0 place-items-center rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                @click.stop="expanded = !expanded"
            >
                <ChevronDown v-if="expanded" :size="12" />
                <ChevronRight v-else :size="12" />
            </button>
            <span v-else class="w-4 shrink-0" />
            <button
                type="button"
                class="flex min-w-0 flex-1 items-center gap-2 text-left"
                @click="emit('navigate', node.path)"
            >
                <FolderOpen v-if="isCurrent() || expanded" :size="14" class="shrink-0 text-amber-500" />
                <Folder v-else :size="14" class="shrink-0 text-amber-500/90" />
                <span class="truncate">{{ node.name }}</span>
            </button>
        </div>
        <div v-if="expanded && node.children?.length">
            <FileTreeNode
                v-for="child in node.children"
                :key="child.path"
                :node="child"
                :current-path="currentPath"
                :depth="depth + 1"
                @navigate="emit('navigate', $event)"
            />
        </div>
    </div>
</template>
