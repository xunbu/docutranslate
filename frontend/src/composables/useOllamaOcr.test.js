import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ref } from 'vue';
import { useSettings } from './useSettings.js';
import { useTasks } from './useTasks.js';

function setup(form) {
    return useTasks({ form, workflowParams: {}, default_workflows: {}, queue_concurrent: ref(1),
        webSkipValidation: ref(false) }, { glossaryData: ref({}) }, { t: key => key });
}

const ocr = {
    ollama_ocr_base_url: 'http://127.0.0.1:11435',
    ollama_ocr_model: 'local-vision',
    ollama_ocr_prompt: 'Read the table.\nKeep headings.',
};

test('Ollama parser accepts a separate model and prompt even when translation is disabled', () => {
    const form = { workflow_type: 'markdown_based', convert_engine: 'ollama_ocr', skip_translate: true,
        ...ocr, mineru_deploy_api_key: 'unrelated', mineru_token: 'unused' };
    const tasks = setup(form);
    assert.ok(tasks.validateForm({}));
    const payload = tasks.buildPayload();
    for (const [key, value] of Object.entries(ocr)) assert.equal(payload[key], value);
    assert.equal(payload.mineru_token, undefined);
    assert.equal(payload.mineru_deploy_api_key, undefined);
    assert.ok(payload.skip_translate);
});

for (const engine of ['identity', 'mineru', 'mineru_deploy']) {
    test('Ollama OCR settings stay out of ' + engine + ' payloads', () => {
        const payload = setup({ workflow_type: 'markdown_based', convert_engine: engine, ...ocr }).buildPayload();
        for (const key of Object.keys(ocr)) assert.equal(payload[key], undefined);
    });
}

test('an incomplete OCR configuration is flagged before the file is sent', async () => {
    const previous = globalThis.document;
    globalThis.document = { querySelector: () => null };
    try {
        for (const key of Object.keys(ocr)) {
            const errors = {};
            const tasks = setup({ ...ocr, workflow_type: 'markdown_based', convert_engine: 'ollama_ocr',
                skip_translate: true, [key]: '  ' });
            assert.equal(tasks.validateForm(errors), false);
            assert.deepEqual(errors, { [key]: true });
            assert.equal(tasks.buildPayload()[key], undefined);
        }
        await Promise.resolve();
    } finally {
        globalThis.document = previous;
    }
});

test('browser settings remember the chosen OCR engine without changing the default', () => {
    const before = globalThis.localStorage;
    const data = new Map();
    globalThis.localStorage = {
        getItem: key => data.get(key) ?? null,
        setItem: (key, value) => data.set(key, String(value)),
    };
    try {
        const settings = useSettings();
        settings.loadConfig({});
        assert.equal(settings.form.convert_engine, 'mineru');
        Object.assign(settings.form, { convert_engine: 'ollama_ocr', ...ocr });
        settings.saveAllSettings();
        const restored = useSettings();
        restored.loadConfig({});
        assert.equal(restored.form.convert_engine, 'ollama_ocr');
        for (const [key, value] of Object.entries(ocr)) assert.equal(restored.form[key], value);
    } finally {
        globalThis.localStorage = before;
    }
});
