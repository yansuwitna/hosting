<script setup>
import { Link, usePage } from '@inertiajs/vue3';
import PanelLayout from '../Layouts/PanelLayout.vue';

defineProps({ accountCount: Number });
const page = usePage();
</script>

<template>
    <PanelLayout>
        <div class="page-heading"><div><p class="eyebrow">OVERVIEW</p><h1>Selamat datang, {{ page.props.auth.user.name }}</h1><p class="muted">Ringkasan layanan hosting Anda.</p></div><Link v-if="page.props.auth.user.role === 'admin'" href="/admin/accounts/create" class="button primary">+ Buat pengguna</Link></div>
        <div v-if="page.props.flash?.status" class="notice">{{ page.props.flash.status }}</div>
        <div class="stat-grid">
            <article class="stat-card"><div class="stat-icon purple">◎</div><div><span class="stat-label">{{ page.props.auth.user.role === 'admin' ? 'Total akun hosting' : 'Akun saya' }}</span><strong>{{ accountCount }}</strong><small>{{ page.props.auth.user.role === 'admin' ? 'Akun terdaftar di panel' : 'Website pada akun Anda' }}</small></div></article>
            <article class="stat-card"><div class="stat-icon green">↗</div><div><span class="stat-label">Status server</span><strong class="status-text">Siap dikonfigurasi</strong><small>Integrasi runtime belum diaktifkan</small></div></article>
            <article class="stat-card"><div class="stat-icon amber">◷</div><div><span class="stat-label">Domain utama</span><strong class="domain-value">{{ page.props.hostingDomain }}</strong><small>Subdomain akun akan mengikuti domain ini</small></div></article>
        </div>
        <section class="panel-card"><div class="card-heading"><div><h2>Status implementasi</h2><p class="muted">Fitur disiapkan bertahap untuk menjaga batas akses server.</p></div></div><div class="steps"><div class="step done"><span>1</span><div><strong>Panel dan provisioning identitas</strong><small>Login, user Linux, direktori, database, dan konfigurasi lokal situs.</small></div><b>Dasar tersedia</b></div><div class="step"><span>2</span><div><strong>Publikasi website</strong><small>DNS wildcard/Tunnel dan unggah file website.</small></div><b>Berikutnya</b></div><div class="step"><span>3</span><div><strong>Alat pengguna dan Node.js</strong><small>File manager, proses Node.js, phpMyAdmin, dan terminal.</small></div><b>Direncanakan</b></div></div></section>
    </PanelLayout>
</template>
