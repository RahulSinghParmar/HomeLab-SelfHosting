'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {pipeline} = require('node:stream/promises');
const {createRequire} = require('node:module');
const app = createRequire('/app/package.json');
const tar = app('/app/tar-compat.cjs');
const cfg = require('./lock.json');
async function check() {
    for (const p of ['/usr/local/bin/npm','/usr/local/bin/npx','/usr/local/lib/node_modules/npm'])
        assert(!fs.lstatSync(p,{throwIfNoEntry:false}));
    for (const r of Object.values(cfg.replacements)) {
        assert.equal(app('/app/'+r.path+'/package.json').version,r.package.version);
        for (const file of ['/app/package-lock.json','/app/node_modules/.package-lock.json']) {
            const row = app(file).packages[r.path];
            assert.equal(row.version,r.package.version);
            assert.equal(row.integrity,r.package.integrity);
        }
    }
    assert.equal(typeof app('mongodb').MongoClient.connect,'function');
    assert.equal(typeof app('cross-spawn').sync,'function');
    const cwd = fs.mkdtempSync('/tmp/archive-');
    const file = cwd+'/example.tgz';
    const bytes = Buffer.from('Kuma archive round trip\n');
    fs.writeFileSync(cwd+'/entry.txt',bytes);
    await new Promise((resolve,reject) => tar.create({cwd,file,gzip:true},['entry.txt'],
        error => error ? reject(error) : resolve()));
    for (const mode of ['sync','promise','stream']) {
        const dir = cwd+'/'+mode;
        fs.mkdirSync(dir);
        if (mode==='stream') await pipeline(fs.createReadStream(file),tar.x({cwd:dir}));
        else await tar.extract({cwd:dir,file,sync:mode==='sync'});
        assert.deepEqual(fs.readFileSync(dir+'/entry.txt'),bytes);
    }
    console.log('archive-and-driver-ok');
}
check().catch(e=>{console.error(e);process.exitCode=1;});
