import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const ARCHIVE = require(path.join(ROOT, 'data', 'archive.js'));
const REPORT = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'acquisition-report.json'), 'utf8'));

function isValidImageFile(filePath) {
  if (!fs.existsSync(filePath)) return { ok: false, reason: 'missing' };
  const buf = fs.readFileSync(filePath);
  if (buf.length < 24) return { ok: false, reason: 'too small' };
  const isPng = buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47;
  const isJpg = buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff;
  if (!isPng && !isJpg) return { ok: false, reason: 'invalid magic bytes' };

  if (isPng) {
    const w = buf.readUInt32BE(16);
    const h = buf.readUInt32BE(20);
    if (w === 161 && h === 81) return { ok: false, reason: 'Imgur 161x81 removed placeholder' };
    return { ok: true, w, h };
  }
  return { ok: true };
}

test('data/archive.js schema, 35 entries (30 archival + 5 continuation), order #7 placement, and zero duplicate sha256', () => {
  assert.ok(ARCHIVE && typeof ARCHIVE === 'object');
  assert.ok(Array.isArray(ARCHIVE.entries) && ARCHIVE.entries.length === 35, `Expected exactly 35 entries, got ${ARCHIVE.entries.length}`);
  assert.ok(Array.isArray(ARCHIVE.handles) && ARCHIVE.handles.length > 0);

  const archivalEntries = ARCHIVE.entries.filter((e) => e.status !== 'continuation');
  const contEntries = ARCHIVE.entries.filter((e) => e.status === 'continuation');
  assert.equal(archivalEntries.length, 30, `Expected 30 archival entries, got ${archivalEntries.length}`);
  assert.equal(contEntries.length, 5, `Expected 5 continuation entries, got ${contEntries.length}`);
  assert.deepEqual(contEntries.map((e) => e.order), [31, 32, 33, 34, 35], 'Continuation entries must sit at order 31..35');

  // All 29 AO3 chapters present
  const ao3Nums = new Set(
    ARCHIVE.entries.filter((e) => e.ao3Chapter != null).map((e) => e.ao3Chapter)
  );
  for (let ch = 1; ch <= 29; ch++) {
    assert.ok(ao3Nums.has(ch), `Missing AO3 Chapter ${ch}`);
  }

  // Removed spin-offs must be absent from entries and deleted from assets/
  const removedIds = ['recovered-lun4cy-fucks-up', 'recovered-nm8miym4vcy91'];
  for (const rid of removedIds) {
    assert.ok(!ARCHIVE.entries.some((e) => e.id === rid), `Removed spin-off ${rid} must not be in ARCHIVE.entries`);
    assert.ok(!fs.existsSync(path.join(ROOT, 'assets', 'originals', `${rid}.png`)), `Removed original PNG still exists: ${rid}.png`);
  }
  const inlineFiles = fs.readdirSync(path.join(ROOT, 'assets', 'inline'));
  for (const rid of removedIds) {
    assert.ok(!inlineFiles.some((f) => f.startsWith(rid)), `Removed inline media still exists for ${rid}`);
  }

  // Recovered 7l7htbumnxs91.png present at order 7 (between Ch 6 and Ch 7), matching its pinned SHA-256 and not duplicated
  const EXPECTED_7L7_SHA = '5a9f1280f87b732fc82ed50b35b0b8314302374292d425ef033eccf8895a6dee';
  const localSha = crypto.createHash('sha256').update(fs.readFileSync(path.join(ROOT, 'assets', 'originals', 'recovered-7l7htbumnxs91.png'))).digest('hex');
  assert.equal(localSha, EXPECTED_7L7_SHA, 'assets/originals/recovered-7l7htbumnxs91.png SHA-256 mismatch');
  const localMatches = ARCHIVE.entries.filter((e) => e.originalImage && e.originalImage.sha256 === EXPECTED_7L7_SHA);
  assert.equal(localMatches.length, 1, '7l7htbumnxs91.png must appear exactly once');
  assert.equal(localMatches[0].status, 'recovered');
  assert.equal(localMatches[0].order, 7, 'recovered-7l7htbumnxs91 must sit at order 7 in Complete order');
  assert.equal(localMatches[0].firstSeen?.ts, 1665262073, 'recovered-7l7htbumnxs91 must preserve 4chan firstSeen timestamp for Chronological mode');

  const ch6 = ARCHIVE.entries.find((e) => e.id === 'ao3-ch06');
  const ch7 = ARCHIVE.entries.find((e) => e.id === 'ao3-ch07');
  assert.equal(ch6?.order, 6, 'ao3-ch06 must be at order 6');
  assert.equal(ch7?.order, 8, 'ao3-ch07 must be at order 8');

  // Zero duplicate sha256 (archival) or entry IDs; continuation entries must have originalImage === null
  const seenSha = new Set();
  const seenIds = new Set();
  for (const e of ARCHIVE.entries) {
    assert.ok(e.id && !seenIds.has(e.id), `Duplicate or empty id: ${e.id}`);
    seenIds.add(e.id);
    if (e.status === 'continuation') {
      assert.equal(e.originalImage, null, `Continuation entry ${e.id} must have originalImage === null`);
      assert.equal(e.firstSeen, null, `Continuation entry ${e.id} must have firstSeen === null`);
    } else {
      assert.ok(e.originalImage && e.originalImage.sha256, `Missing sha256 for ${e.id}`);
      assert.ok(!seenSha.has(e.originalImage.sha256), `Duplicate sha256 in ${e.id}`);
      seenSha.add(e.originalImage.sha256);
    }
  }
});

test('every entry is verified, has non-empty messages, valid firstSeen/notFoundOn4chan, and valid local images', () => {
  for (const e of ARCHIVE.entries) {
    assert.equal(e.verified, true, `Entry ${e.id} must have verified: true`);
    assert.ok(Array.isArray(e.messages) && e.messages.length > 0, `Entry ${e.id} must have non-empty messages`);
    for (const m of e.messages) {
      assert.ok(['chat', 'server', 'raw'].includes(m.type), `Invalid message type in ${e.id}: ${m.type}`);
      if (m.image) {
        assert.ok(m.image.src, `Missing image.src in ${e.id}`);
        const imgCheck = isValidImageFile(path.join(ROOT, m.image.src));
        assert.ok(imgCheck.ok, `Invalid inline image ${m.image.src} in ${e.id}: ${imgCheck.reason}`);
      }
    }

    if (e.status !== 'continuation') {
      const origCheck = isValidImageFile(path.join(ROOT, e.originalImage.src));
      assert.ok(origCheck.ok, `Invalid original image ${e.originalImage.src} in ${e.id}: ${origCheck.reason}`);
    }

    if (e.ao3Chapter != null) {
      const hasFirstSeen = Boolean(
        e.firstSeen &&
        e.firstSeen.board &&
        typeof e.firstSeen.thread === 'number' &&
        typeof e.firstSeen.post === 'number' &&
        typeof e.firstSeen.ts === 'number' &&
        e.firstSeen.ts > 0
      );
      assert.ok(
        hasFirstSeen || e.notFoundOn4chan === true,
        `AO3 entry ${e.id} must have valid firstSeen or explicit notFoundOn4chan: true`
      );
    }
  }
});

test('discovery coverage: every discovered 860x1200 hash maps to an entry or excluded[] with a reason', () => {
  assert.ok(Array.isArray(REPORT.discoveredHashes), 'acquisition-report.json must include discoveredHashes[]');
  assert.ok(Array.isArray(REPORT.excluded), 'acquisition-report.json must include excluded[]');

  const entryMd5s = new Set(
    ARCHIVE.entries.filter((e) => e.originalImage && e.originalImage.md5Base64).map((e) => e.originalImage.md5Base64)
  );
  const excludedMap = new Map();
  for (const ex of REPORT.excluded) {
    assert.ok(ex.md5Base64, 'excluded entry must have md5Base64');
    assert.ok(ex.reason && ex.reason.trim().length > 0, `excluded hash ${ex.md5Base64} must have a reason`);
    excludedMap.set(ex.md5Base64, ex.reason);
  }

  // Both removed spin-off hashes must be explicitly recorded in excluded[]
  for (const removedHash of ['NlsUFAivUvavyCuyoAw5Pw==', 'QC7u2TRFOtJtVD49rTU/+g==']) {
    assert.ok(excludedMap.has(removedHash), `Removed spin-off hash ${removedHash} must appear in excluded[]`);
  }

  for (const h of REPORT.discoveredHashes) {
    const inEntries = entryMd5s.has(h);
    const inExcluded = excludedMap.has(h);
    assert.ok(
      inEntries || inExcluded,
      `Discovered 860x1200 hash ${h} is neither in data/archive.js nor in acquisition-report.json excluded[]`
    );
  }
});

test('self-contained runtime loads: zero external http(s):// src=, <link href=, or CSS url()', () => {
  const filesToCheck = [
    'index.html',
    'styles/terminal.css',
    'src/search.js',
    'src/state.js',
    'src/renderer.js',
    'src/app.js',
  ];
  const externalLoadPatterns = [
    /\bsrc\s*=\s*["']https?:\/\//i,
    /<link\b[^>]*\bhref\s*=\s*["']https?:\/\//i,
    /\burl\(\s*["']?https?:\/\//i,
  ];
  for (const rel of filesToCheck) {
    const content = fs.readFileSync(path.join(ROOT, rel), 'utf8');
    for (const pat of externalLoadPatterns) {
      assert.ok(!pat.test(content), `External runtime load matched ${pat} in ${rel}`);
    }
  }
});

test('77ChatArchives.complete.html and index.html are 100% standalone single-file HTMLs with all 19 base64 inline images and zero external/relative runtime loads', () => {
  const completePath = path.join(ROOT, '77ChatArchives.complete.html');
  const indexPath = path.join(ROOT, 'index.html');
  assert.ok(fs.existsSync(completePath), '77ChatArchives.complete.html must exist');
  assert.ok(fs.existsSync(indexPath), 'index.html must exist');
  const html = fs.readFileSync(completePath, 'utf8');
  const indexHtml = fs.readFileSync(indexPath, 'utf8');

  // Strict single-file standalone checks on BOTH HTML files
  for (const [name, doc] of [['77ChatArchives.complete.html', html], ['index.html', indexHtml]]) {
    assert.ok(!/<script\b[^>]*\bsrc\s*=/i.test(doc), `${name} must not have external/relative <script src=...> tags`);
    assert.ok(!/<link\b[^>]*\brel\s*=\s*["']stylesheet["']/i.test(doc), `${name} must not have external/relative stylesheet <link> tags`);
    assert.ok(!/\bsrc\s*=\s*["']https?:\/\//i.test(doc), `${name} must not load remote http(s):// src=`);
    assert.ok(!/<link\b[^>]*\bhref\s*=\s*["']https?:\/\//i.test(doc), `${name} must not load remote http(s):// <link href=`);
    assert.ok(!/\burl\(\s*["']?https?:\/\//i.test(doc), `${name} must not load remote http(s):// CSS url()`);
    assert.ok(!/<img\b[^>]*\bsrc\s*=\s*(["'])\s*\1/i.test(doc), `${name} must not contain empty <img src=""> tags`);
    assert.ok(!doc.includes('assets/originals/'), `${name} must not reference assets/originals/`);
    assert.ok(!doc.includes('assets/inline/'), `${name} must embed inline images as base64 data URIs, not assets/inline/ paths`);
    assert.ok(doc.includes('id="btn-theme"'), `${name} must include the top-right #btn-theme Light/Dark toggle`);
    assert.ok(doc.includes('data-theme="light"'), `${name} must include data-theme="light" styling rules`);
    assert.ok(doc.includes('--text-primary: #e01a1a'), `${name} must use #e01a1a for default-mode --text-primary`);
    assert.ok(doc.includes('--text-primary: #111111'), `${name} must preserve #111111 light-mode --text-primary`);
    assert.ok(doc.includes('ui-monospace'), `${name} must lead monospace stack with ui-monospace`);
    assert.ok(doc.includes('font-weight: 500'), `${name} must set normal font-weight: 500`);
    assert.ok(doc.includes('font-weight: 800'), `${name} must set bold terminal font-weight: 800`);
    assert.ok(!doc.includes('-webkit-font-smoothing: antialiased'), `${name} must not apply -webkit-font-smoothing: antialiased`);
    assert.ok(!doc.includes('inline-media-caption'), `${name} must not render visible inline-media-caption subtitles`);
    assert.ok(!doc.includes('lightbox-caption'), `${name} must not render lightbox-caption subtitles`);
  }
  assert.ok(indexHtml.includes('max-width: min(366px, 100%);'), 'index.html must cap .inline-media-btn to min(366px, 100%) to prevent border overhang');

  let expectedInlineCount = 0;
  for (const e of ARCHIVE.entries) {
    assert.ok(html.includes(`id="chapter-${e.id}"`), `Missing #chapter-${e.id} container`);
    assert.ok(html.includes(e.networkHeader), `Missing networkHeader ${e.networkHeader} for ${e.id}`);
    // Verify at least one verbatim message text snippet from each entry appears as HTML text
    const textMsg = e.messages.find((m) => m.text && m.text.trim().length > 3);
    assert.ok(textMsg, `Entry ${e.id} has no text message`);
    const escapedSample = textMsg.text
      .slice(0, 24)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#x27;');
    assert.ok(
      html.includes(escapedSample) || html.includes(textMsg.text.slice(0, 24).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')),
      `Entry ${e.id} verbatim text not found in 77ChatArchives.complete.html`
    );

    if (e.status === 'recovered') {
      assert.ok(
        html.includes('RECOVERED PAGE') && html.includes(`chapter-${e.id}`),
        `Recovered entry ${e.id} must be clearly marked in 77ChatArchives.complete.html`
      );
    }

    for (const m of e.messages) {
      if (m.image && m.image.src) {
        expectedInlineCount += 1;
        const imgAbs = path.join(ROOT, m.image.src);
        assert.ok(fs.existsSync(imgAbs), `Inline image missing on disk: ${m.image.src}`);
        const expectedDataUri = `data:image/png;base64,${fs.readFileSync(imgAbs).toString('base64')}`;
        assert.ok(html.includes(`src="${expectedDataUri}"`), `Missing base64 inline image for ${m.image.src} in 77ChatArchives.complete.html`);
        assert.ok(indexHtml.includes(expectedDataUri), `Missing base64 inline image for ${m.image.src} in standalone index.html`);
      }
    }
  }

  // Exact <img> tag count must equal the 19 actual inline images in 77ChatArchives.complete.html
  const imgTags = html.match(/<img\b[^>]*>/gi) || [];
  assert.equal(imgTags.length, expectedInlineCount, `Expected exactly ${expectedInlineCount} <img> tags, found ${imgTags.length}`);
  assert.equal(expectedInlineCount, 19, 'Expected 19 inline images');

  // Fidelity checks: Ch 6 strikethrough + bold WARNING., Ch 28 20Net/Chat green phosphor
  assert.ok(html.includes('msg-server is-strikethrough'), 'Missing ao3-ch06 strikethrough server line');
  assert.ok(html.includes('<strong class="msg-bold-token">WARNING.</strong>'), 'Missing ao3-ch06 bold WARNING. token');
  assert.ok(html.includes('terminal-outer is-2020'), 'Missing ao3-ch28 .is-2020 green phosphor terminal card');

  // Verify 5 FAN CONTINUATION chapters appear after ao3-ch29
  const idxCh29 = html.indexOf('id="chapter-ao3-ch29"');
  assert.ok(idxCh29 !== -1, 'Missing chapter-ao3-ch29 in complete HTML');
  for (let i = 1; i <= 5; i++) {
    const cid = `cont-0${i}`;
    const idxC = html.indexOf(`id="chapter-${cid}"`);
    assert.ok(idxC > idxCh29, `Continuation chapter ${cid} must appear after ao3-ch29 in complete HTML`);
  }
  assert.ok(html.includes('FAN CONTINUATION'), 'Continuation chapters must be clearly marked FAN CONTINUATION in complete HTML');

  // Verify recovered-7l7htbumnxs91 appears strictly between Chapter 6 and Chapter 7, and removed spin-offs are absent
  const idxCh6 = html.indexOf('id="chapter-ao3-ch06"');
  const idxRec = html.indexOf('id="chapter-recovered-7l7htbumnxs91"');
  const idxCh7 = html.indexOf('id="chapter-ao3-ch07"');
  assert.ok(idxCh6 !== -1 && idxRec !== -1 && idxCh7 !== -1, 'Missing Ch 6, recovered-7l7htbumnxs91, or Ch 7 in complete HTML');
  assert.ok(idxCh6 < idxRec && idxRec < idxCh7, 'recovered-7l7htbumnxs91 must be positioned between Chapter 6 and Chapter 7 in complete HTML');
  assert.ok(!html.includes('recovered-lun4cy-fucks-up'), 'Removed N54 News spin-off must not appear in complete HTML');
  assert.ok(!html.includes('recovered-nm8miym4vcy91'), 'Removed NCHAT v1.612 spin-off must not appear in complete HTML');
});
