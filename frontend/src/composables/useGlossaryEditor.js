import { computed, ref } from 'vue';
import Papa from 'papaparse';

const pageSize = 50;

export function useGlossaryEditor(glossaryData) {
    const visible = ref(false);
    const rows = ref([]);
    const fromTask = ref(false);
    const loading = ref(false);
    const loadFailed = ref(false);
    const page = ref(1);
    const pages = computed(() => Math.max(1, Math.ceil(rows.value.length / pageSize)));
    const offset = computed(() => (page.value - 1) * pageSize);
    const pageRows = computed(() => rows.value.slice(offset.value, page.value * pageSize));
    let revision = 0;
    let nextId = 0;
    const row = (src, dst) => ({ id: ++nextId, src, dst });

    const show = async (attachmentUrl) => {
        const current = ++revision;
        page.value = 1;
        visible.value = true;
        loadFailed.value = false;
        fromTask.value = Boolean(attachmentUrl);
        loading.value = fromTask.value;
        if (!attachmentUrl) {
            rows.value = Object.entries(glossaryData.value).map(([src, dst]) => row(src, dst));
            return;
        }

        rows.value = [];
        try {
            const response = await fetch(attachmentUrl);
            if (!response.ok) throw new Error('Glossary unavailable');
            // The server generates a UTF-8 CSV with a BOM and a src,dst header.
            const csv = Papa.parse(await response.text(), { header: true, delimiter: ',', skipEmptyLines: true });
            if (current !== revision) return;
            if (csv.errors.length || !csv.data.length ||
                !csv.meta.fields.includes('src') || !csv.meta.fields.includes('dst')) {
                throw new Error('Invalid glossary');
            }
            rows.value = csv.data.map(({ src, dst }) => row(src, dst));
        } catch {
            if (current === revision) loadFailed.value = true;
        } finally {
            if (current === revision) loading.value = false;
        }
    };

    const hide = () => {
        ++revision; // A late attachment must not overwrite a newly opened draft.
        visible.value = false;
        rows.value = [];
    };

    const add = () => {
        rows.value.push(row('', ''));
        page.value = pages.value;
    };
    const remove = (entry) => {
        const index = rows.value.indexOf(entry);
        if (index !== -1) rows.value.splice(index, 1);
        page.value = Math.min(page.value, pages.value);
    };

    const error = computed(() => {
        const seen = new Set();
        for (const [i, entry] of rows.value.entries()) {
            const term = entry.src.trim().toLowerCase();
            if (!term || !entry.dst.trim()) return { key: 'glossaryMissing', row: i + 1 };
            if (seen.has(term)) return { key: 'glossaryDuplicate', row: i + 1 };
            seen.add(term);
        }
        return null;
    });
    const save = () => {
        if (!visible.value || loading.value || loadFailed.value || error.value) return;
        glossaryData.value = Object.fromEntries(rows.value.map(({ src, dst }) => [src.trim(), dst.trim()]));
        hide();
    };

    return { visible, show, hide, fromTask, loading, loadFailed, page, pages, offset, pageRows, add, remove, error, save };
}
