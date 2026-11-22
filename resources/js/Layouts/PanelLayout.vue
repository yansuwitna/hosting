<script setup>
import { Link, router, usePage } from '@inertiajs/vue3';

const page = usePage();
const logout = () => router.post('/logout');
</script>

<template>
    <div class="shell">
        <aside class="sidebar">
            <div class="brand"><span class="brand-mark">H</span><span>Hostpanel</span></div>
            <div class="nav-label">MENU UTAMA</div>
            <Link href="/" class="nav-link" :class="{ active: page.url === '/' }">Ringkasan</Link>
            <Link v-if="page.props.auth.user?.role !== 'admin'" href="/site" class="nav-link" :class="{ active: page.url.startsWith('/site') }">Website saya</Link>
            <Link v-if="page.props.auth.user?.role === 'admin'" href="/admin/accounts" class="nav-link" :class="{ active: page.url.startsWith('/admin/accounts') }">Pengguna hosting</Link>
            <div class="sidebar-bottom">
                <div class="profile"><div class="avatar">{{ page.props.auth.user?.name?.slice(0, 1)?.toUpperCase() }}</div><div class="profile-info"><strong>{{ page.props.auth.user?.name }}</strong><small>{{ page.props.auth.user?.role === 'admin' ? 'Administrator' : 'Pengguna' }}</small></div></div>
                <button class="nav-link logout" @click="logout">Keluar</button>
            </div>
        </aside>
        <main class="main-area">
            <header class="topbar"><span>Panel Hosting</span><span class="topbar-domain">{{ page.props.hostingDomain }}</span></header>
            <section class="content"><slot /></section>
        </main>
    </div>
</template>
