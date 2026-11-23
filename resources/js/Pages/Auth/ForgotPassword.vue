<script setup>
import { Head, Link } from '@inertiajs/vue3';
import { ArrowLeft, Mail } from '@lucide/vue';
</script>

<template>
    <Head title="Bantuan Login — Hostpanel" />
    <main class="public-site grid min-h-screen place-items-center bg-slate-50 px-5 py-12 font-sans dark:bg-slate-950">
        <section class="w-full max-w-md rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-xl shadow-slate-900/5 dark:border-slate-800 dark:bg-slate-900 sm:p-10">
            <div class="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><Mail :size="24" /></div>
            <h1 class="mt-6 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Reset akses akun</h1>
            <p class="mt-3 text-sm leading-7 text-slate-500 dark:text-slate-400">Fitur reset melalui email belum dikonfigurasi. Hubungi administrator hosting untuk meminta reset kata sandi.</p>
            <Link href="/login" class="mt-7 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-xs font-semibold text-white"><ArrowLeft :size="15" />Kembali ke login</Link>
        </section>
    </main>
</template>
