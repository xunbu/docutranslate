import { ref } from 'vue';

const prefix = 'docutranslate.glossary.v1.';

function validGlossary(value) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
    const entries = Object.entries(value);
    return entries.length > 0 && entries.every(([src, dst]) =>
        src.trim() && typeof dst === 'string' && dst.trim());
}

export function useSavedGlossaries(glossaryData, t, host = window) {
    const names = ref([]);
    const name = ref('');
    const selected = ref('');
    const message = ref('');
    const error = ref('');

    // Each name owns a key. Updating a glossary in one tab must not write
    // back a stale copy of another tab's glossary (or any model settings).
    const refresh = () => {
        try {
            const storage = host.localStorage;
            const found = [];
            for (let i = 0; i < storage.length; ++i) {
                const key = storage.key(i);
                if (key?.startsWith(prefix) && key.length > prefix.length) found.push(key.slice(prefix.length));
            }
            names.value = found.sort((a, b) => a.localeCompare(b));
            if (!found.includes(selected.value)) selected.value = '';
        } catch {
            error.value = 'glossaryStorageError';
        }
    };

    const save = () => {
        error.value = message.value = '';
        const label = name.value.trim();
        if (!label) return;
        if (!validGlossary(glossaryData.value)) {
            error.value = 'glossaryInvalid';
            return;
        }
        try {
            const storage = host.localStorage;
            const key = prefix + label;
            if (storage.getItem(key) !== null && !host.confirm(t('glossaryOverwrite') + '\n' + label)) return;
            storage.setItem(key, JSON.stringify(glossaryData.value));
            selected.value = name.value = label;
            message.value = 'glossarySaved';
            refresh();
        } catch {
            error.value = 'glossaryStorageError';
        }
    };

    const load = () => {
        error.value = message.value = '';
        if (!selected.value) return;
        try {
            const saved = JSON.parse(host.localStorage.getItem(prefix + selected.value));
            if (!validGlossary(saved)) {
                error.value = 'glossaryInvalid';
                refresh();
                return;
            }
            if (Object.keys(glossaryData.value).length &&
                !host.confirm(t('glossaryReplace') + '\n' + selected.value)) return;
            glossaryData.value = saved;
            name.value = selected.value;
            message.value = 'glossaryLoaded';
            return true;
        } catch (e) {
            error.value = e instanceof SyntaxError ? 'glossaryInvalid' : 'glossaryStorageError';
        }
    };

    const remove = () => {
        error.value = message.value = '';
        if (!selected.value || !host.confirm(t('glossaryConfirmDelete') + '\n' + selected.value)) return;
        try {
            host.localStorage.removeItem(prefix + selected.value);
            if (name.value === selected.value) name.value = '';
            refresh();
            message.value = 'glossaryDeleted';
        } catch {
            error.value = 'glossaryStorageError';
        }
    };

    const onStorage = (event) => {
        if (event.key === null || event.key.startsWith(prefix)) refresh();
    };

    return { names, name, selected, message, error, refresh, onStorage, save, load, remove };
}
