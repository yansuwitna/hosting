<script setup>
import { useForm, usePage } from '@inertiajs/vue3';

const page = usePage();
const form = useForm({ email: '', password: '', remember: false });
const submit = () => form.post('/login');
</script>

<template>
    <main class="login-page">
        <form class="login-card" @submit.prevent="submit">
            <div class="brand login-brand"><span class="brand-mark">H</span><span>Hostpanel</span></div>
            <p class="eyebrow">SELAMAT DATANG</p>
            <h1>Masuk ke panel</h1>
            <p class="muted">Kelola akun dan website hosting Anda.</p>
            <div v-if="page.props.flash?.status" class="notice">{{ page.props.flash.status }}</div>
            <label>Email<input v-model="form.email" type="email" autocomplete="username" required autofocus><small v-if="form.errors.email" class="error">{{ form.errors.email }}</small></label>
            <label>Kata sandi<input v-model="form.password" type="password" autocomplete="current-password" required><small v-if="form.errors.password" class="error">{{ form.errors.password }}</small></label>
            <label class="remember"><input v-model="form.remember" type="checkbox"> Tetap masuk</label>
            <button class="button primary full" :disabled="form.processing">{{ form.processing ? 'Memeriksa…' : 'Masuk' }}</button>
        </form>
    </main>
</template>
