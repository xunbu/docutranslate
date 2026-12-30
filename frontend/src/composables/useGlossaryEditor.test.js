import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ref } from 'vue';
import { useGlossary } from './useGlossary.js';
import { useGlossaryEditor } from './useGlossaryEditor.js';
import { useTasks } from './useTasks.js';

function setup() {
    const glossary = useGlossary();
    glossary.glossaryData.value = { Mars: '火星', Venus: '金星' };
    const editor = useGlossaryEditor(glossary.glossaryData);
    const tasks = useTasks({
        form: { workflow_type: 'txt' }, workflowParams: {}, default_workflows: {}, queue_concurrent: ref(1)
    }, glossary, { t: key => key });
    return { editor, payload: () => tasks.buildPayload().glossary_dict };
}

test('extracting terms is a single submission and leaves batch settings unchanged', () => {
    const form = { workflow_type: 'txt', glossary_generate_enable: true, skip_translate: false };
    const tasks = useTasks({
        form, workflowParams: {}, default_workflows: {}, queue_concurrent: ref(1)
    }, useGlossary(), { t: key => key });
    const regular = tasks.buildPayload();
    const review = tasks.buildPayload('txt', true);
    assert.deepEqual(review, { ...regular, glossary_only: true });
    assert.equal(regular.glossary_only, undefined);
    assert.equal(regular.skip_translate, false);
    assert.deepEqual(tasks.buildPayload(), regular);
});

test('glossary edits only affect submissions after saving', () => {
    const { editor, payload } = setup();
    editor.show();
    editor.pageRows.value[0].dst = '草稿';
    editor.hide();
    editor.show();
    const previous = payload();
    assert.equal(editor.pageRows.value[0].dst, '火星');
    editor.pageRows.value[0].src = ' Planet Mars ';
    editor.remove(editor.pageRows.value[1]);
    editor.add();
    Object.assign(editor.pageRows.value[1], { src: 'Earth', dst: ' 地球 ' });
    editor.save();
    assert.deepEqual(previous, { Mars: '火星', Venus: '金星' });
    assert.deepEqual(payload(), { 'Planet Mars': '火星', Earth: '地球' });
});

test('invalid or duplicate terms cannot overwrite the active glossary', () => {
    const { editor, payload } = setup();
    editor.show();
    editor.add();
    const added = editor.pageRows.value[2];
    for (const [src, dst, key] of [
        ['  ', 'a', 'glossaryMissing'], ['Moon', '\t', 'glossaryMissing'], [' mars ', '另一个', 'glossaryDuplicate'],
    ]) {
        Object.assign(added, { src, dst });
        assert.deepEqual(editor.error.value, { key, row: 3 });
        editor.save();
        assert.equal(editor.visible.value, true);
        assert.deepEqual(payload(), { Mars: '火星', Venus: '金星' });
    }
});

test('the last row can be removed and an empty glossary sends null', () => {
    const { editor, payload } = setup();
    editor.show();
    for (const row of editor.pageRows.value) editor.remove(row);
    editor.save();
    assert.equal(payload(), null);
});

test('reviewing a generated CSV preserves quoted commas and newlines until saved', async t => {
    const { editor, payload } = setup();
    const url = '/service/attachment/123/glossary';
    t.mock.method(globalThis, 'fetch', async path => {
        assert.equal(path, url);
        return new Response('\ufeffsrc,dst\r\n"Earth, Moon","地球\n月球"\r\n');
    });
    await editor.show(url);
    assert.equal(editor.pageRows.value[0].dst, '地球\n月球');
    assert.deepEqual(payload(), { Mars: '火星', Venus: '金星' });
    editor.pageRows.value[0].dst = '地月';
    editor.save();
    assert.deepEqual(payload(), { 'Earth, Moon': '地月' });
});

test('an expired or malformed attachment cannot clear the current glossary', async t => {
    const { editor, payload } = setup();
    const responses = [new Response('', { status: 404 }), new Response('bad,headers\n1,2'), new Response('src,dst\n')];
    t.mock.method(globalThis, 'fetch', async () => responses.shift());
    while (responses.length) {
        await editor.show('/service/attachment/expired/glossary');
        assert.ok(editor.loadFailed.value);
        editor.save();
        assert.deepEqual(payload(), { Mars: '火星', Venus: '金星' });
    }
});

test('cancelling a pending review keeps a later draft intact', async t => {
    let finish;
    t.mock.method(globalThis, 'fetch', () => new Promise(resolve => { finish = resolve; }));
    const { editor, payload } = setup();
    const pending = editor.show('/service/attachment/old/glossary');
    editor.save();
    assert.ok(editor.visible.value);
    editor.hide();
    editor.show();
    editor.pageRows.value[0].dst = '编辑';
    finish(new Response('src,dst\nOld,旧'));
    await pending;
    editor.save();
    assert.deepEqual(payload(), { Mars: '编辑', Venus: '金星' });
});

test('pagination retains edits and removes an empty last page', () => {
    const { editor, payload } = setup();
    editor.show();
    for (let i = 0; i < 49; i++) {
        editor.add();
        Object.assign(editor.pageRows.value.at(-1), { src: 's' + i, dst: 'd' + i });
    }
    assert.equal(editor.page.value, 2);
    assert.equal(editor.pageRows.value.length, 1);
    editor.remove(editor.pageRows.value[0]);
    assert.equal(editor.page.value, 1);
    editor.save();
    assert.equal(Object.keys(payload()).length, 50);
    assert.equal(payload().s47, 'd47');
});
