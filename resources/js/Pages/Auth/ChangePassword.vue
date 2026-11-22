<script setup>
import { useForm } from '@inertiajs/vue3';

const form = useForm({ password: '', password_confirmation: '' });
const submit = () => form.put('/password/change');
</script>

<template>
    <main class="login-page"><form class="login-card" @submit.prevent="submit"><div class="brand login-brand"><span class="brand-mark">H</span><span>Hostpanel</span></div><p class="eyebrow">KEAMANAN AKUN</p><h1>Ganti kata sandi</h1><p class="muted">Untuk keamanan, kata sandi sementara harus diganti sebelum melanjutkan.</p><label>Kata sandi baru<input v-model="form.password" type="password" autocomplete="new-password" minlength="12" required><small class="muted">Minimal 12 karakter.</small><small v-if="form.errors.password" class="error">{{ form.errors.password }}</small></label><label>Ulangi kata sandi<input v-model="form.password_confirmation" type="password" autocomplete="new-password" minlength="12" required></label><button class="button primary full" :disabled="form.processing">Simpan kata sandi</button></form></main>
</template>
