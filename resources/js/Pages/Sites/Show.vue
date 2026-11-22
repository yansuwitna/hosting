<script setup>
import PanelLayout from '../../Layouts/PanelLayout.vue';

defineProps({ account: Object });

const statusMessage = (status) => ({
    pending: 'Akun tercatat di panel dan menunggu provisioning.',
    failed: 'Provisioning belum berhasil. Hubungi administrator untuk pemeriksaan.',
    provisioned: 'User Linux, database, dan routing lokal tersedia. Situs menunggu konfigurasi Tunnel dan file website.',
    active: 'Website aktif.',
    suspended: 'Akun ditangguhkan. Hubungi administrator jika Anda memerlukan akses kembali.',
}[status] ?? 'Status akun tidak diketahui.');

const runtimeName = (runtime) => ({ static: 'Website statis', php: 'PHP', node: 'Node.js' }[runtime] ?? runtime);
</script>

<template>
    <PanelLayout>
        <div class="page-heading"><div><p class="eyebrow">AKUN HOSTING</p><h1>Website saya</h1><p class="muted">Ringkasan website dan database yang terhubung ke akun Anda.</p></div><span class="badge" :class="`badge-${account.status}`">{{ account.status }}</span></div>
        <div class="notice" :class="{ warning: account.status !== 'active' }">{{ statusMessage(account.status) }}</div>
        <div class="stat-grid">
            <article class="stat-card"><div class="stat-icon purple">↗</div><div><span class="stat-label">Alamat website</span><strong class="domain-value">{{ account.subdomain }}.{{ $page.props.hostingDomain }}</strong><small v-if="account.status !== 'active'">Belum tersedia untuk publik</small><a v-else :href="`https://${account.subdomain}.${$page.props.hostingDomain}`" target="_blank" rel="noopener noreferrer"><small>Buka website ↗</small></a></div></article>
            <article class="stat-card"><div class="stat-icon green">⌘</div><div><span class="stat-label">Runtime</span><strong class="status-text">{{ runtimeName(account.runtime) }}</strong><small>Runtime dikelola oleh sistem hosting</small></div></article>
            <article class="stat-card"><div class="stat-icon amber">▤</div><div><span class="stat-label">Target kuota disk</span><strong class="status-text">{{ account.diskQuotaMb }} MB</strong><small>Batas disk belum diterapkan</small></div></article>
        </div>
        <div class="detail-grid">
            <section class="panel-card"><div class="card-heading"><div><h2>File website</h2><p class="muted">Direktori publik untuk file website.</p></div></div><div class="detail-row"><span>Document root</span><code>/srv/hosting/{{ account.username }}/public_html</code></div><div class="notice warning compact-notice">File manager belum aktif. Unggah dan perubahan file belum tersedia dari panel.</div></section>
            <section class="panel-card"><div class="card-heading"><div><h2>Database</h2><p class="muted">Database privat untuk website ini.</p></div></div><div v-if="account.databaseName"><div class="detail-row"><span>Database</span><code>{{ account.databaseName }}</code></div><div class="detail-row"><span>Username</span><code>{{ account.databaseUsername }}</code></div><div class="detail-row"><span>Host</span><code>localhost</code></div><div class="notice warning compact-notice">Kata sandi database ditampilkan sekali kepada admin saat provisioning. Minta admin melakukan rotasi jika kredensial hilang.</div></div><p v-else class="muted">Database belum disiapkan.</p></section>
        </div>
    </PanelLayout>
</template>
