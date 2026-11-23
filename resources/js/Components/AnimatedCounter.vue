<script setup>
import { onMounted, ref, watch } from 'vue';

const props = defineProps({ value: { type: [Number, String], default: 0 }, duration: { type: Number, default: 850 } });
const displayed = ref(0);

function animate(targetValue) {
    const target = Number(targetValue);
    if (!Number.isFinite(target)) return;
    const from = displayed.value;
    const started = performance.now();
    const frame = (now) => {
        const progress = Math.min((now - started) / props.duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        displayed.value = Math.round(from + (target - from) * eased);
        if (progress < 1) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
}

onMounted(() => animate(props.value));
watch(() => props.value, animate);
</script>

<template>{{ displayed.toLocaleString('id-ID') }}</template>
