<script setup>
import { onBeforeUnmount, ref } from 'vue';
import { Head, useForm } from '@inertiajs/vue3';
import { Image, Save, Upload } from '@lucide/vue';
import AdminLayout from '../../../Layouts/AdminLayout.vue';

const props = defineProps({ admin: Object, settings: Object, assetUrls: Object });
const form = useForm({
    site_name: props.settings.site_name,
    site_tagline: props.settings.site_tagline,
    hero_title: props.settings.hero_title,
    hero_description: props.settings.hero_description,
    about_title: props.settings.about_title,
    about_description: props.settings.about_description,
    cta_title: props.settings.cta_title,
    cta_description: props.settings.cta_description,
    logo: null,
    hero_image: null,
    about_image: null,
    favicon: null,
});

const fields = [
    { key: 'logo', label: 'Logo', accept: 'image/png,image/jpeg,image/webp' },
    { key: 'hero_image', label: 'Foto / ilustrasi utama', accept: 'image/png,image/jpeg,image/webp' },
    { key: 'about_image', label: 'Foto bagian tentang', accept: 'image/png,image/jpeg,image/webp' },
    { key: 'favicon', label: 'Favicon', accept: 'image/png,image/jpeg,image/webp' },
];

const previews = ref({ ...props.assetUrls });
const upload = (event, key) => {
    if (previews.value[key]?.startsWith('blob:')) URL.revokeObjectURL(previews.value[key]);
    form[key] = event.target.files?.[0] ?? null;
    previews.value[key] = form[key] ? URL.createObjectURL(form[key]) : props.assetUrls[key];
};
onBeforeUnmount(() => Object.values(previews.value).filter((url) => url?.startsWith('blob:')).forEach((url) => URL.revokeObjectURL(url)));
const submit = () => form.post('/admin/appearance', { forceFormData: true, preserveScroll: true });
</script>

<template>
    <Head title="Tampilan Home — Admin" />
    <AdminLayout title="Tampilan Home" subtitle="Atur nama, tulisan, logo, dan gambar yang tampil di halaman publik." :admin="admin">
        <form class="space-y-6" @submit.prevent="submit">
            <section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-7">
                <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Identitas situs</h2>
                <div class="mt-5 grid gap-5 sm:grid-cols-2">
                    <label class="text-xs font-medium text-slate-600 dark:text-slate-300">Nama situs<input v-model="form.site_name" maxlength="80" required class="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950"/><span v-if="form.errors.site_name" class="mt-1 block text-rose-600">{{ form.errors.site_name }}</span></label>
                    <label class="text-xs font-medium text-slate-600 dark:text-slate-300">Tagline<input v-model="form.site_tagline" maxlength="120" class="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950"/><span v-if="form.errors.site_tagline" class="mt-1 block text-rose-600">{{ form.errors.site_tagline }}</span></label>
                </div>
            </section>

            <section v-for="section in [
                { title: 'Hero', headline: 'hero_title', description: 'hero_description' },
                { title: 'Tentang layanan', headline: 'about_title', description: 'about_description' },
                { title: 'Ajakan login', headline: 'cta_title', description: 'cta_description' },
            ]" :key="section.title" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-7">
                <h2 class="text-sm font-semibold text-slate-900 dark:text-white">{{ section.title }}</h2>
                <div class="mt-5 grid gap-5">
                    <label class="text-xs font-medium text-slate-600 dark:text-slate-300">Judul<input v-model="form[section.headline]" maxlength="160" required class="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950"/><span v-if="form.errors[section.headline]" class="mt-1 block text-rose-600">{{ form.errors[section.headline] }}</span></label>
                    <label class="text-xs font-medium text-slate-600 dark:text-slate-300">Deskripsi<textarea v-model="form[section.description]" maxlength="500" required rows="3" class="mt-2 w-full rounded-xl border border-slate-200 bg-white p-3 text-sm outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-slate-700 dark:bg-slate-950"/><span v-if="form.errors[section.description]" class="mt-1 block text-rose-600">{{ form.errors[section.description] }}</span></label>
                </div>
            </section>

            <section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-7">
                <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Logo dan foto</h2>
                <p class="mt-1 text-xs text-slate-500">Gambar akan disimpan di penyimpanan publik situs. Format gambar umum; batas ukuran tampil di tiap pilihan.</p>
                <div class="mt-5 grid gap-4 sm:grid-cols-2">
                    <div v-for="field in fields" :key="field.key" class="rounded-xl border border-slate-200 p-4 dark:border-slate-700">
                        <div class="flex min-h-28 items-center justify-center rounded-lg bg-slate-50 dark:bg-slate-950"><img v-if="previews[field.key]" :src="previews[field.key]" :alt="field.label" class="max-h-24 max-w-full object-contain"/><Image v-else class="text-slate-300" :size="28"/></div>
                        <label class="mt-3 block text-xs font-semibold text-slate-700 dark:text-slate-200">{{ field.label }}<input type="file" :accept="field.accept" class="mt-2 block w-full text-xs text-slate-500 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700" @change="upload($event, field.key)"/></label>
                        <p v-if="form.errors[field.key]" class="mt-1 text-xs text-rose-600">{{ form.errors[field.key] }}</p>
                    </div>
                </div>
            </section>

            <div class="flex justify-end"><button type="submit" :disabled="form.processing" class="inline-flex h-11 items-center gap-2 rounded-xl bg-indigo-600 px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-60"><span v-if="form.processing" class="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"/><Save v-else :size="16"/>Simpan tampilan</button></div>
        </form>
    </AdminLayout>
</template>
