import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const Search = require('../src/search.js');
const State = require('../src/state.js');

const SAMPLE_HANDLES = [
  { canonical: 'Lun4cy', aliases: ['Lun4cy', 'Lunacy'] },
  { canonical: 'R3n0', aliases: ['R3n0', 'R3N0'] },
  { canonical: 'T-Bug', aliases: ['T-Bug'] },
  { canonical: 'Blue_Milk', aliases: ['Blue_Milk'] },
  { canonical: '8ug8ear', aliases: ['8ug8ear'] },
  { canonical: 'V0rtex', aliases: ['V0rtex'] },
];

const SAMPLE_ENTRIES = [
  {
    id: 'ao3-ch01',
    order: 1,
    ao3Chapter: 1,
    status: 'ao3',
    attribution: 'author',
    title: 'Chapter 1',
    networkHeader: '77Net/Chat',
    channel: '/ntr/-netrunners',
    firstSeen: { board: 'a', thread: 243956414, post: 243956500, ts: 1666000000 },
    authorNotes: {},
    messages: [
      { type: 'chat', handle: 'Lun4cy', text: 'I finally met someone.' },
      { type: 'chat', handle: 'R3N0', text: '>imaginary boyfriend again' },
    ],
  },
  {
    id: 'recovered-7l7htbumnxs91',
    order: 2,
    ao3Chapter: null,
    status: 'recovered',
    attribution: 'author',
    title: 'Recovered: Meeting the In-Law',
    networkHeader: '77Net/Chat',
    channel: '/ntr/-netrunners',
    firstSeen: { board: 'a', thread: 243672284, post: 243672999, ts: 1665400000 },
    authorNotes: {},
    messages: [
      { type: 'chat', handle: 'V0rtex', text: '>The imaginary boyfriend now has a latina mom.', greentext: true },
      { type: 'chat', handle: 'Blue_Milk', text: 'The lore is getting deeper.' },
      { type: 'chat', handle: 'Lun4cy', image: { src: 'assets/inline/test.png', alt: 'Gloria Martinez anime still', width: 200, height: 200 } },
      { type: 'chat', handle: '8ug8ear', text: 'Using obituary pictures for your joytoy larp, now that\'s fucking low.' },
      { type: 'server', text: 'Message from server: T-Bug has connected.' },
      { type: 'chat', handle: 'T-Bug', text: 'NO AMOUNT OF ARISTOTLE CAN FIX THIS BITCH' },
    ],
  },
  {
    id: 'ao3-ch28',
    order: 3,
    ao3Chapter: 28,
    status: 'bonus',
    attribution: 'author',
    title: 'Chapter 28: A Brief Intermission',
    networkHeader: '2020Net/Chat',
    channel: '/old-net/',
    firstSeen: null,
    notFoundOn4chan: true,
    authorNotes: { before: 'Consider this a bonus chapter.', after: 'The regular bullying will resume shortly.' },
    messages: [
      { type: 'chat', handle: 'R3n0', text: 'Old netrunner lore.' },
    ],
  },
  {
    id: 'cont-01',
    order: 4,
    ao3Chapter: null,
    status: 'continuation',
    attribution: 'fan-continuation',
    title: 'Fan Continuation 1: Admin Privileges',
    networkHeader: '77Net/Chat',
    channel: '/ntr/-netrunners',
    firstSeen: null,
    notFoundOn4chan: true,
    authorNotes: {},
    messages: [
      { type: 'chat', handle: 'Blue_Milk', text: 'Never trust a soul in Night City.' },
    ],
  },
];

test('full-text search matches verbatim quotes, greentext, case-insensitivity, and message indices', () => {
  const res1 = Search.searchArchive(SAMPLE_ENTRIES, 'aristotle', SAMPLE_HANDLES);
  assert.equal(res1.length, 1);
  assert.equal(res1[0].entryId, 'recovered-7l7htbumnxs91');
  assert.equal(res1[0].matches[0].messageIndex, 5);
  assert.equal(res1[0].matches[0].handle, 'T-Bug');

  const res2 = Search.searchArchive(SAMPLE_ENTRIES, 'OBITUARY', SAMPLE_HANDLES);
  assert.equal(res2.length, 1);
  assert.equal(res2[0].matches[0].messageIndex, 3);

  const res3 = Search.searchArchive(SAMPLE_ENTRIES, '>The imaginary boyfriend', SAMPLE_HANDLES);
  assert.equal(res3.length, 1);
  assert.equal(res3[0].matches[0].messageIndex, 0);

  const resNote = Search.searchArchive(SAMPLE_ENTRIES, 'regular bullying', SAMPLE_HANDLES);
  assert.equal(resNote.length, 1);
  assert.equal(resNote[0].entryId, 'ao3-ch28');
  assert.equal(resNote[0].matches[0].field, 'note-after');
});

test('normalized handle filtering matches aliases like R3n0 / R3N0, T-Bug, Blue_Milk', () => {
  const r3n0Entries = Search.filterEntries(SAMPLE_ENTRIES, { handle: 'R3n0' }, SAMPLE_HANDLES);
  assert.deepEqual(r3n0Entries.map((e) => e.id), ['ao3-ch01', 'ao3-ch28']);

  const r3N0Upper = Search.filterEntries(SAMPLE_ENTRIES, { handle: 'R3N0' }, SAMPLE_HANDLES);
  assert.deepEqual(r3N0Upper.map((e) => e.id), ['ao3-ch01', 'ao3-ch28']);

  const tbug = Search.filterEntries(SAMPLE_ENTRIES, { handle: 'T-Bug' }, SAMPLE_HANDLES);
  assert.deepEqual(tbug.map((e) => e.id), ['recovered-7l7htbumnxs91']);

  const blueMilk = Search.filterEntries(SAMPLE_ENTRIES, { handle: 'Blue_Milk' }, SAMPLE_HANDLES);
  assert.deepEqual(blueMilk.map((e) => e.id), ['recovered-7l7htbumnxs91', 'cont-01']);
});

test('subset filters and all 3 sort orders behave accurately', () => {
  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'all', orderMode: 'complete' }, SAMPLE_HANDLES).map((e) => e.id),
    ['ao3-ch01', 'recovered-7l7htbumnxs91', 'ao3-ch28', 'cont-01']
  );

  // Archival subset excludes continuation; continuation subset includes only continuation
  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'archival', orderMode: 'complete' }, SAMPLE_HANDLES).map((e) => e.id),
    ['ao3-ch01', 'recovered-7l7htbumnxs91', 'ao3-ch28']
  );
  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'continuation', orderMode: 'complete' }, SAMPLE_HANDLES).map((e) => e.id),
    ['cont-01']
  );

  // Chronological puts ts=1665400000 before ts=1666000000, and notFoundOn4chan last
  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'all', orderMode: 'chronological' }, SAMPLE_HANDLES).map((e) => e.id),
    ['recovered-7l7htbumnxs91', 'ao3-ch01', 'ao3-ch28', 'cont-01']
  );

  // AO3 order excludes recovered and continuation pages
  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'all', orderMode: 'ao3' }, SAMPLE_HANDLES).map((e) => e.id),
    ['ao3-ch01', 'ao3-ch28']
  );

  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'recovered' }, SAMPLE_HANDLES).map((e) => e.id),
    ['recovered-7l7htbumnxs91']
  );

  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'bonus' }, SAMPLE_HANDLES).map((e) => e.id),
    ['ao3-ch28']
  );

  assert.deepEqual(
    Search.filterEntries(SAMPLE_ENTRIES, { subset: 'media' }, SAMPLE_HANDLES).map((e) => e.id),
    ['recovered-7l7htbumnxs91']
  );
});

test('hash routing and prev/next navigation edge cases', () => {
  assert.deepEqual(State.parseHash('#ao3-ch01'), { entryId: 'ao3-ch01', messageIndex: null });
  assert.deepEqual(State.parseHash('#recovered-7l7htbumnxs91:m15'), { entryId: 'recovered-7l7htbumnxs91', messageIndex: 15 });
  assert.deepEqual(State.parseHash(''), { entryId: null, messageIndex: null });
  assert.deepEqual(State.parseHash('#invalid hash!'), { entryId: null, messageIndex: null });

  assert.equal(State.serializeHash('ao3-ch01', null), '#ao3-ch01');
  assert.equal(State.serializeHash('ao3-ch01', 0), '#ao3-ch01:m0');
  assert.equal(State.serializeHash('recovered-7l7htbumnxs91', 15), '#recovered-7l7htbumnxs91:m15');

  // Prev/next boundaries
  assert.equal(State.getAdjacentEntryId(SAMPLE_ENTRIES, 'ao3-ch01', -1), null);
  assert.equal(State.getAdjacentEntryId(SAMPLE_ENTRIES, 'ao3-ch01', 1), 'recovered-7l7htbumnxs91');
  assert.equal(State.getAdjacentEntryId(SAMPLE_ENTRIES, 'cont-01', 1), null);
  assert.equal(State.getAdjacentEntryId(SAMPLE_ENTRIES, 'cont-01', -1), 'ao3-ch28');
  assert.equal(State.getAdjacentEntryId([], 'ao3-ch01', 1), null);

  // loadState whitelists archival & continuation subsets
  const mockStorage = {
    data: {},
    getItem(k) { return this.data[k] || null; },
    setItem(k, v) { this.data[k] = v; },
  };
  State.saveState(mockStorage, { ...State.DEFAULT_STATE, subset: 'archival' });
  assert.equal(State.loadState(mockStorage).subset, 'archival');
  State.saveState(mockStorage, { ...State.DEFAULT_STATE, subset: 'continuation' });
  assert.equal(State.loadState(mockStorage).subset, 'continuation');

  // loadState persists theme: 'light' and falls back stale 'hivis' to 'classic'
  State.saveState(mockStorage, { ...State.DEFAULT_STATE, theme: 'light' });
  assert.equal(State.loadState(mockStorage).theme, 'light');
  mockStorage.setItem(State.STORAGE_KEY, JSON.stringify({ theme: 'hivis' }));
  assert.equal(State.loadState(mockStorage).theme, 'classic');

  // Desktop-only Split Compare guard
  assert.equal(State.clampViewMode('split', true), 'split');
  assert.equal(State.clampViewMode('split', false), 'remastered');
  assert.equal(State.clampViewMode('original', false), 'original');
});

test('highlightText escapes HTML safely while wrapping matches', () => {
  const html = Search.highlightText('<Lun4cy>: >test & "ARISTOTLE"', 'aristotle');
  assert.equal(html, '&lt;Lun4cy&gt;: &gt;test &amp; &quot;<mark class="search-hit">ARISTOTLE</mark>&quot;');
});
