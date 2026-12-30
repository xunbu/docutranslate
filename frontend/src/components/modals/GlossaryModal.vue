<template>
    <Modal :model-value="visible" :title="t('glossaryModalTitle')" size="xl"
           @update:model-value="hide">
        <p v-if="loading" role="status">{{ t('glossaryLoading') }}</p>
        <p v-else-if="loadFailed" role="alert" class="text-danger">{{ t('glossaryLoadFailed') }}</p>
        <template v-else>
            <p v-if="fromTask" class="text-sm mb-3">{{ t('glossaryReviewHint') }}</p>
            <div ref="table" class="max-h-[50vh] overflow-y-auto">
                <table class="w-full table-fixed text-sm">
                    <thead class="sticky top-0 bg-white dark:bg-gray-800">
                        <tr class="border-b dark:border-gray-700">
                            <th class="w-10">#</th>
                            <th class="py-2 text-left">{{ t('glossaryTableSource') }}</th>
                            <th class="py-2 text-left">{{ t('glossaryTableDestination') }}</th>
                            <th class="w-10"></th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="(entry, i) in pageRows" :key="entry.id">
                            <th scope="row" class="text-xs font-normal">{{ offset + i + 1 }}</th>
                            <td v-for="column in ['src', 'dst']" :key="column" class="pt-2 pr-2">
                                <textarea v-model="entry[column]" rows="1"
                                          :aria-label="t(column === 'src' ? 'glossaryTableSource' : 'glossaryTableDestination')"
                                          class="block w-full rounded border dark:border-gray-600 dark:bg-gray-700 p-2"></textarea>
                            </td>
                            <td class="pt-2 text-center">
                                <button type="button" :aria-label="t('glossaryRemove')" :title="t('glossaryRemove')"
                                        class="text-danger p-2" @click="remove(entry)">
                                    <Heroicon name="TrashIcon" class="w-4 h-4" />
                                </button>
                            </td>
                        </tr>
                        <tr v-if="!pageRows.length">
                            <td colspan="4" class="p-4 text-center text-gray-500">{{ t('glossaryEmpty') }}</td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <div class="flex flex-wrap items-center justify-between gap-2 mt-3 text-sm">
                <button type="button" class="border rounded px-3 py-1.5" @click="addTerm">
                    {{ t('glossaryAdd') }}
                </button>
                <div v-if="pages > 1" class="flex items-center gap-2">
                    <button type="button" class="disabled:opacity-50" :disabled="page === 1"
                            @click="page--">{{ t('glossaryPrevious') }}</button>
                    {{ page }} / {{ pages }}
                    <button type="button" class="disabled:opacity-50" :disabled="page === pages"
                            @click="page++">{{ t('glossaryNext') }}</button>
                </div>
            </div>
            <p v-if="error" role="alert" class="mt-2 text-sm text-danger">{{ t(error.key, { n: error.row }) }}</p>
        </template>
        <template #footer>
            <div class="flex justify-end gap-2">
                <button type="button" class="px-4 py-2 border rounded" @click="hide">{{ t('cancelBtn') }}</button>
                <button type="button" class="px-4 py-2 bg-primary text-white rounded disabled:opacity-50"
                        :disabled="loading || loadFailed || !!error" @click="save">{{ t('saveBtn') }}</button>
            </div>
        </template>
    </Modal>
</template>

<script setup>
import { inject, nextTick, ref, watch } from 'vue';
import Heroicon from '../ui/Heroicon.vue';
import Modal from '../ui/Modal.vue';
import { useGlossaryEditor } from '../../composables/useGlossaryEditor.js';

defineProps(['t']);

const { visible, show, hide, fromTask, loading, loadFailed, page, pages, offset, pageRows, add, remove, error, save } =
    useGlossaryEditor(inject('glossaryData'));

const table = ref(null);
watch(page, () => { if (table.value) table.value.scrollTop = 0; });
const addTerm = async () => {
    add();
    await nextTick();
    table.value?.querySelector('tbody tr:last-child textarea')?.focus();
};

defineExpose({ show, hide });
</script>
