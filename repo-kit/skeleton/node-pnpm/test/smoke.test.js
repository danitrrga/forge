// The one test the kit's first commit carries, so CI's `pnpm run test` has something to run.
// Replace it with the project's own.
const test = require('node:test');
const assert = require('node:assert/strict');

test('the test runner runs', () => {
  assert.equal(1 + 1, 2);
});
