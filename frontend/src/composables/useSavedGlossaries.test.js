import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ref } from 'vue';
import { useSavedGlossaries } from './useSavedGlossaries.js';
import { useTasks } from './useTasks.js';

const planets = { '地球': 'Earth', '火星': 'Mars' };

function setup() {
    const items = new Map([['translator_platform_custom_apikey', 'unrelated']]);
    const storage = {
        get length() { return items.size; },
        key: i => [...items.keys()][i],
        getItem(key) {
            assert.ok(!key.includes('apikey'));
            return items.get(key) ?? null;
        },
        setItem: (key, value) => items.set(key, value),
        removeItem: key => items.delete(key),
    };
    const host = { localStorage: storage, confirm: () => true };
    const open = (terms = {}) => {
        const glossaryData = ref({ ...terms });
        const library = useSavedGlossaries(glossaryData, key => key, host);
        library.refresh();
        const tasks = useTasks({
            form: { workflow_type: 'txt' }, workflowParams: {}, default_workflows: {}, queue_concurrent: ref(1)
        }, { glossaryData }, { t: key => key });
        return { ...library, glossaryData, payload: () => tasks.buildPayload().glossary_dict };
    };
    const first = open(planets);
    first.name.value = '  Planets  ';
    return { first, items, host, open };
}

test('a fresh tab lists names without automatically submitting saved terms', () => {
    const { first, items, open } = setup();
    assert.equal(items.size, 1);
    first.save();
    first.glossaryData.value['火星'] = 'edited';
    assert.equal(items.size, 2);
    const second = open();
    assert.deepEqual(second.names.value, ['Planets']);
    assert.equal(second.payload(), null);
    second.selected.value = 'Planets';
    assert.ok(second.load());
    assert.deepEqual(second.payload(), planets);
    second.glossaryData.value['地球'] = 'changed';
    second.load();
    assert.deepEqual(second.payload(), planets);
    assert.equal(items.get('translator_platform_custom_apikey'), 'unrelated');
});

test('cancelled overwrite, load and delete preserve both current and saved terms', () => {
    const { first, items, host } = setup();
    first.save();
    const before = new Map(items);
    first.glossaryData.value = { '月球': 'Moon' };
    const prompts = [];
    host.confirm = message => { prompts.push(message); return false; };
    first.save();
    first.load();
    first.remove();
    assert.equal(prompts.length, 3);
    assert.ok(prompts.every(msg => msg.includes('Planets')));
    assert.deepEqual(items, before);
    assert.deepEqual(first.payload(), { '月球': 'Moon' });
});

test('explicit overwrite affects one name and deletion leaves active terms usable', () => {
    const { first, items, open } = setup();
    first.save();
    first.name.value = '星系';
    first.glossaryData.value = { '银河': 'Galaxy' };
    first.save();
    first.glossaryData.value = { '银河': 'Milky Way' };
    first.save();
    const second = open();
    assert.equal(second.names.value.length, 2);
    second.selected.value = '星系';
    second.load();
    second.remove();
    assert.deepEqual(second.names.value, ['Planets']);
    assert.equal(second.selected.value, '');
    assert.deepEqual(second.payload(), { '银河': 'Milky Way' });
    second.selected.value = 'Planets';
    second.load();
    assert.deepEqual(second.payload(), planets);
    assert.equal(items.size, 2);
});

test('denied storage and a full quota leave changes in memory', () => {
    const { host, first, items, open } = setup();
    first.save();
    const saved = new Map(items);
    host.localStorage.setItem = () => { throw new Error('quota'); };
    first.glossaryData.value = { Water: '水' };
    first.save();
    assert.equal(first.error.value, 'glossaryStorageError');
    assert.equal(first.message.value, '');
    assert.deepEqual(items, saved);
    assert.deepEqual(first.payload(), { Water: '水' });
    Object.defineProperty(host, 'localStorage', { get() { throw new Error('blocked'); } });
    assert.equal(open().error.value, 'glossaryStorageError');
    first.load();
    assert.equal(first.error.value, 'glossaryStorageError');
    assert.deepEqual(first.payload(), { Water: '水' });
});

test('missing and malformed records never clear the active glossary', () => {
    const { first, items } = setup();
    first.save();
    const key = [...items.keys()].at(-1);
    for (const invalid of ['{', '[]', 'null', '1', '{}', '{"term":" "}', '{" ":1}', '{"term":{}}']) {
        items.set(key, invalid);
        first.load();
        assert.equal(first.error.value, 'glossaryInvalid');
        assert.deepEqual(first.payload(), planets);
    }
    items.delete(key);
    first.load();
    assert.equal(first.error.value, 'glossaryInvalid');
    assert.deepEqual(first.names.value, []);
    assert.deepEqual(first.payload(), planets);
});

test('empty names and empty or invalid glossaries cannot replace a saved copy', () => {
    const { first, items } = setup();
    first.name.value = ' ';
    first.save();
    assert.equal(items.size, 1);
    first.name.value = 'Planets';
    first.save();
    const saved = new Map(items);
    for (const empty of [{}, { '   ': 'Moon' }, { Earth: '' }]) {
        first.glossaryData.value = empty;
        first.save();
        assert.equal(first.error.value, 'glossaryInvalid');
        assert.deepEqual(items, saved);
    }
});

test('tabs saving different glossaries do not lose each other’s changes', () => {
    const { first, items, open } = setup();
    const second = open({ '水': 'water' });
    first.save();
    second.name.value = '__proto__';
    second.save();
    first.onStorage({ key: [...items.keys()].at(-1) });
    assert.equal(first.names.value.length, 2);
    first.selected.value = '__proto__';
    first.load();
    assert.deepEqual(first.payload(), { '水': 'water' });
    first.remove();
    second.onStorage({ key: null });
    assert.deepEqual(second.names.value, ['Planets']);
    assert.equal(second.selected.value, '');
});
