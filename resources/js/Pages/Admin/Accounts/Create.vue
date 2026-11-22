<script setup>
import { Link, useForm, usePage } from '@inertiajs/vue3';
import PanelLayout from '../../../Layouts/PanelLayout.vue';

const page = usePage();
const form = useForm({ name: '', email: '', username: '', subdomain: '', runtime: 'static', disk_quota_mb: 1024 });
const submit = () => form.post('/admin/accounts');
</script>

<template>
    <PanelLayout>
        <div class="page-heading"><div><p class="eyebrow">ADMINISTRASI / PENGGUNA</p><h1>Buat akun hosting</h1><p class="muted">Saat disimpan, panel meminta worker membuat user Linux dan database.</p></div></div>
        <form class="panel-card form-card" @submit.prevent="submit">
            <div class="form-section"><h2>Informasi pengguna</h2><div class="form-grid"><label>Nama lengkap<input v-model="form.name" required maxlength="120"><small v-if="form.errors.name" class="error">{{ form.errors.name }}</small></label><label>Email pengguna<input v-model="form.email" type="email" required><small v-if="form.errors.email" class="error">{{ form.errors.email }}</small></label></div></div>
            <div class="form-section"><h2>Website dan akun Linux</h2><div class="form-grid"><label>Username Linux<input v-model="form.username" required minlength="3" maxlength="32" pattern="[A-Za-z_][A-Za-z0-9_-]+"><small>Diawali huruf kecil atau garis bawah; gunakan huruf, angka, garis bawah, atau strip.</small><small v-if="form.errors.username" class="error">{{ form.errors.username }}</small></label><label>Subdomain<input v-model="form.subdomain" required minlength="3" maxlength="50" pattern="[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])"><small>Huruf, angka, dan strip; alamat: {{ form.subdomain || 'nama' }}.{{ page.props.hostingDomain }}</small><small v-if="form.errors.subdomain" class="error">{{ form.errors.subdomain }}</small></label><label>Runtime awal<select v-model="form.runtime"><option value="static">Website statis</option><option value="php">PHP</option></select><small>Node.js akan ditambahkan setelah pengelolaan prosesnya siap.</small><small v-if="form.errors.runtime" class="error">{{ form.errors.runtime }}</small></label><label>Target kuota disk (MB)<input v-model.number="form.disk_quota_mb" type="number" min="100" max="102400" required><small>Nilai dicatat; batas disk belum ditegakkan. CPU/RAM dibatasi bersama pada tingkat LXC.</small><small v-if="form.errors.disk_quota_mb" class="error">{{ form.errors.disk_quota_mb }}</small></label></div></div>
            <div class="notice warning">Semua akun berbagi batas CPU dan RAM total LXC. Worker menyiapkan routing statis/PHP lokal; subdomain baru dapat diakses setelah wildcard Cloudflare Tunnel diarahkan ke Nginx.</div>
            <div class="form-actions"><Link href="/admin/accounts" class="button secondary">Batal</Link><button class="button primary" :disabled="form.processing">{{ form.processing ? 'Menyimpan…' : 'Buat akun' }}</button></div>
        </form>
    </PanelLayout>
</template>
