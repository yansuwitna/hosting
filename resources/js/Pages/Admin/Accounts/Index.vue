<script setup>
import { Link, router, usePage } from '@inertiajs/vue3';
import PanelLayout from '../../../Layouts/PanelLayout.vue';

defineProps({ accounts: Object });
const page = usePage();
const runtimeLabel = (runtime) => ({ static: 'Statis', php: 'PHP', node: 'Node.js' }[runtime] ?? runtime);
const retryProvisioning = (id) => router.post(`/admin/accounts/${id}/provision`);
</script>

<template>
    <PanelLayout>
        <div class="page-heading"><div><p class="eyebrow">ADMINISTRASI</p><h1>Pengguna hosting</h1><p class="muted">Kelola akun pengguna dan website yang terdaftar.</p></div><Link href="/admin/accounts/create" class="button primary">+ Buat pengguna</Link></div>
        <div v-if="$page.props.flash?.status" class="notice">{{ $page.props.flash.status }}</div><div v-if="$page.props.flash?.createdCredentials" class="notice warning"><strong>Kredensial sementara — tampil sekali</strong><br><span v-if="$page.props.flash.createdCredentials.email">Email: <code>{{ $page.props.flash.createdCredentials.email }}</code><br>Kata sandi panel: <code>{{ $page.props.flash.createdCredentials.password }}</code><br>Minta pengguna mengganti kata sandi saat masuk pertama kali.</span><span v-if="$page.props.flash.createdCredentials.database_name"><br>Database: <code>{{ $page.props.flash.createdCredentials.database_name }}</code><br>User database: <code>{{ $page.props.flash.createdCredentials.database_username }}</code><br>Kata sandi database: <code>{{ $page.props.flash.createdCredentials.database_password }}</code></span><br><small>Salin dan sampaikan melalui kanal aman. Nilai ini tidak akan ditampilkan kembali.</small></div>
        <section class="panel-card table-card"><div class="card-heading"><div><h2>Semua akun</h2><p class="muted">{{ accounts.total }} akun terdaftar</p></div></div><div class="table-wrap"><table><thead><tr><th>Pengguna</th><th>Subdomain</th><th>Runtime</th><th>Kuota disk</th><th>Status</th><th></th></tr></thead><tbody><tr v-for="account in accounts.data" :key="account.id"><td><strong>{{ account.user.name }}</strong><small>{{ account.user.email }}</small></td><td><span class="code">{{ account.subdomain }}.{{ page.props.hostingDomain }}</span></td><td>{{ runtimeLabel(account.runtime) }}</td><td>{{ account.disk_quota_mb }} MB</td><td><span class="badge" :class="`badge-${account.status}`">{{ account.status }}</span></td><td><button v-if="['pending', 'failed'].includes(account.status)" class="text-link" @click="retryProvisioning(account.id)">Coba provisioning</button><Link v-else :href="`/admin/accounts/${account.id}`" class="text-link" as="button" method="delete" :onBefore="() => confirm('Tangguhkan akun ini?')">Tangguhkan</Link></td></tr><tr v-if="accounts.data.length === 0"><td colspan="6" class="empty">Belum ada akun hosting.</td></tr></tbody></table></div><div v-if="accounts.links.length > 3" class="pagination"><Link v-for="link in accounts.links" :key="link.label" :href="link.url ?? ''" :class="{ current: link.active, disabled: !link.url }" v-html="link.label" /></div></section>
    </PanelLayout>
</template>
