import test from 'node:test'
import assert from 'node:assert/strict'
import { archiveList, archiveTime } from '../lib/backups.ts'

const archives = {
  keep: 2,
  backups: [
    ['new.zip', 5, 33],
    ['base.zip', 4, 31],
    ['test.zip', 3, 23],
    ['old.zip', 2, 14],
  ],
  savedBackups: { 'base.zip': 'Мост у реки', 'old.zip': 'Спаун', 'absent.zip': 'Старый файл' },
}
test('search leaves storage and projected rotation unchanged', () => {
  const { rows, saved, expiring, total } = archiveList(archives, '  МОСТ ', true)
  assert.deepEqual(rows, [archives.backups[1]])
  assert.equal(saved, 2)
  assert.deepEqual([...expiring], ['test.zip'])
  assert.equal(total, 14)
  assert.equal(archiveList(archives, 'test', true).rows.length, 0)
  assert.equal(archiveList(archives, 'test', false).rows.length, 1)
  assert.notEqual(archiveTime(31), archiveTime(33))
  assert.equal(archiveList(archives, archiveTime(33), false).rows.length, 1)
})
test('changing retention accounts for every slot and existing installations without bookmarks', () => {
  const all = { ...archives, savedBackups: undefined }
  assert.deepEqual([...archiveList(all, '', false).expiring], ['base.zip', 'test.zip', 'old.zip'])
  assert.equal(archiveList({ ...archives, keep: 3 }, '', false).expiring.size, 0)
})
