<template>
    <div class="border-t border-gray-200 dark:border-gray-700 mt-3 pt-3">
        <Toggle v-model="options.enabled" :label="t('epubExport')" />
        <div v-if="options.enabled" class="mt-2 space-y-2 text-sm">
            <p class="text-gray-500 dark:text-gray-400">{{ t('epubHint') }}</p>
            <label v-for="key in ['title', 'author']" :key="key" class="block">
                {{ t(key === 'title' ? 'epubTitle' : 'epubAuthor') }}
                <input v-model.trim="options[key]" type="text" maxlength="512"
                       class="mt-1 w-full px-3 py-1.5 border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100" />
            </label>
            <label class="block">
                {{ t('epubCover') }}
                <input ref="picker" type="file" accept="image/png,image/jpeg" class="mt-1 w-full" @change="chooseCover" />
            </label>
            <p v-if="coverError" role="alert" class="text-red-500">{{ t('epubCoverError') }}</p>
            <div v-if="options.cover_image" class="flex items-center gap-3">
                <img :src="options.cover_image" :alt="t('epubCover')" class="w-12 h-16 object-contain" />
                <button type="button" class="text-primary underline" @click="clearCover">{{ t('epubRemoveCover') }}</button>
            </div>
        </div>
    </div>
</template>

<script setup>
import { inject, ref } from 'vue';
import Toggle from '../ui/Toggle.vue';

defineProps({ t: Function });
const options = inject('epubOptions');
const picker = ref(null);
const coverError = ref(false);

function clearCover() {
    options.cover_image = null;
    if (picker.value) picker.value.value = '';
}

function chooseCover(event) {
    const file = event.target.files[0];
    coverError.value = false;
    options.cover_image = null;
    if (!file) return;
    options.pending = readCover(file).then(data => {
        if (picker.value?.files[0] === file) options.cover_image = data;
    }).catch(() => {
        if (picker.value?.files[0] !== file) return;
        clearCover();
        coverError.value = true;
    });
}

async function readCover(file) {
    if (!['image/png', 'image/jpeg'].includes(file.type)) throw new Error('Unsupported image');
    const image = new Image();
    const url = URL.createObjectURL(file);
    try {
        await new Promise((resolve, reject) => {
            image.onload = resolve;
            image.onerror = reject;
            image.src = url;
        });
        const maxBytes = 512 * 1024;
        if (file.size <= maxBytes) {
            return new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result);
                reader.onerror = reject;
                reader.readAsDataURL(file);
            });
        }
        // Keep the JSON form part below the server's multipart limit.
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        const longest = Math.max(image.naturalWidth, image.naturalHeight);
        for (let size = Math.min(longest, 1600); size >= 1; size *= 0.75) {
            canvas.width = Math.max(1, Math.round(image.naturalWidth * size / longest));
            canvas.height = Math.max(1, Math.round(image.naturalHeight * size / longest));
            ctx.fillStyle = '#fff';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
            const data = canvas.toDataURL('image/jpeg', 0.88);
            if (data.length <= 4 * Math.floor(maxBytes / 3)) return data;
        }
        throw new Error('Image too large');
    } finally {
        URL.revokeObjectURL(url);
    }
}
</script>
