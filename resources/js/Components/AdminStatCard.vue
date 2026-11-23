<script setup>
defineProps({ label: String, value: [Number, String], note: String, icon: Object, tone: String });
</script>

<template>
    <article class="group relative overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-lg hover:shadow-indigo-950/5 dark:border-slate-800 dark:bg-slate-900 sm:p-6">
        <div class="absolute -right-8 -top-8 h-28 w-28 rounded-full opacity-[.08] blur-2xl transition group-hover:opacity-20" :class="tone" />
        <div class="relative flex items-start justify-between gap-4">
            <div><p class="text-xs font-medium text-slate-500 dark:text-slate-400">{{ label }}</p><p class="mt-4 text-3xl font-semibold tracking-tight text-slate-900 dark:text-white">{{ value }}</p><p class="mt-2 text-[11px] text-slate-400">{{ note }}</p></div>
            <div class="grid h-11 w-11 place-items-center rounded-2xl" :class="tone"><component :is="icon" :size="20" :stroke-width="1.9" /></div>
        </div>
    </article>
</template>
