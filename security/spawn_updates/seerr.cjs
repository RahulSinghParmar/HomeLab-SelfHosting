// Verify Next's compiled copy separately from package-manager metadata.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {createRequire} = require('node:module');
const {pathToFileURL} = require('node:url');

const store = '/app/node_modules/.pnpm';
const expected = {
    'index.js':'d491d28d390ba0da47cdf9b376f4adf1f1e1bec32ca2c201cbc2bfd6ea3119ce',
    'package.json':'427908598a096747431c250f457a5440b2b4828d6243db1c98d89ac8467b84a3',
    LICENSE:'aaa78451b6fecd1b9c4594c796c133c0e90cad100372ff8bc6de615e9ef9adf1',
};
function hash(file) {
    assert(fs.lstatSync(file).isFile());
    return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

async function main() {
    const mode = process.argv[2];
    assert(['install','smoke'].includes(mode));
    const slots = fs.readdirSync(store).filter(s=>s.startsWith('next@16.4.2_'));
    assert.equal(slots.length,1);
    const next = store+'/'+slots[0]+'/node_modules/next';
    const dir = next+'/dist/compiled/cross-spawn';
    const target = store+'/cross-spawn@7.1.2/node_modules/cross-spawn';
    assert.equal(fs.realpathSync(target),target);
    assert.equal(require(target+'/package.json').version,'7.1.2');
    assert.equal(hash(target+'/LICENSE'),expected.LICENSE);
    if (mode==='install') {
        assert.equal(process.getuid(),0);
        assert.equal(fs.realpathSync(dir),dir);
        assert.deepEqual(fs.readdirSync(dir).sort(),Object.keys(expected).sort());
        for (const [file,checksum] of Object.entries(expected))
            assert.equal(hash(dir+'/'+file),checksum);
        // The target has the identical license. Keep only one implementation.
        for (const file of Object.keys(expected)) fs.unlinkSync(dir+'/'+file);
        fs.rmdirSync(dir);
        fs.symlinkSync(path.relative(path.dirname(dir),target),dir);
    }
    assert.equal(fs.realpathSync(dir),target);
    const caller = createRequire(next+'/dist/lib/helpers/install.js');
    const imported = caller('../../compiled/cross-spawn');
    assert.equal(imported, require(target));
    assert.equal((await import(pathToFileURL(dir+'/index.js').href)).default,imported);
    if (mode==='smoke') {
        const r = imported.sync(process.execPath,['-p','6*7'],{encoding:'utf8',shell:false,timeout:8000});
        assert.equal(r.status,0);
        assert.equal(r.stdout.trim(),'42');
        console.log('verified-next-bundle');
    }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
