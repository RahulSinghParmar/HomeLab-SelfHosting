// Executed only in the pinned Linux images. No package manager or install hooks.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createRequire} = require('node:module');
const crypto = require('node:crypto');

const app = '/app/node_modules';
const npm = '/usr/local/lib/node_modules/npm';
const store = app + '/.pnpm';
const name = 'cross-spawn';
const old = '7.0.6';
const fixed = '7.1.2';
const previous = 'sha512-uV2QOWP2nWzsy2aMp8aRibhi9dlzF5Hgh5SHaB9OiTGEyDTiJJyx0uy51QXdyWbtAHNua4XJzUKca3OzKUd3vA==';
const [mode, profile] = process.argv.slice(2);
const install = mode === 'install';
const row = require('./lock.json').package;
const paths = [];
assert.equal(process.platform, 'linux');
assert.equal(__dirname, '/patch');
assert(['affine','kuma','seerr'].includes(profile));
assert(['install','smoke'].includes(mode));
assert.equal(row.name, name);
assert.equal(row.before, old);
assert.equal(row.version, fixed);
if (install) assert.equal(process.getuid(), 0);

function checked(p, dir = false) {
    assert.equal(fs.realpathSync(p), p);
    const stat = fs.lstatSync(p);
    assert(dir ? stat.isDirectory() : stat.isFile());
    return p;
}

function read(file) {
    return fs.readFileSync(checked(file), 'utf8');
}

function write(file, text) {
    assert.equal(fs.lstatSync(checked(file)).nlink, 1);
    fs.writeFileSync(file, text);
}

function edit(file, changes) {
    let text = read(file);
    for (const [before, after, count] of changes) {
        assert.equal(text.split(install ? before : after).length - 1, count, file);
        assert(!text.includes(install ? after : before));
        if (install) text = text.replaceAll(before, after);
    }
    if (install) write(file,text);
}

function pkg(dir) {
    return JSON.parse(read(checked(dir,true) + '/package.json'));
}

function replace(dir) {
    const current = pkg(dir);
    assert.equal(current.name, name);
    assert.equal(current.version, install ? old : fixed);
    if (install) {
        const source = checked('/patch/package',true);
        const target = pkg(source);
        assert.equal(target.name, name);
        assert.equal(target.version, fixed);
        assert.equal(target.license, 'MIT');
        assert.deepEqual(current.dependencies,target.dependencies);
        for (const f of fs.readdirSync(dir)) {
            if (f !== 'node_modules') fs.rmSync(path.join(dir,f),{recursive:true});
        }
        for (const f of fs.readdirSync(source)) {
            assert.notEqual(f,'node_modules');
            fs.cpSync(path.join(source,f),path.join(dir,f),{recursive:true,force:false,errorOnExist:true});
        }
    }
    assert.equal(pkg(dir).version, fixed);
    assert.equal(crypto.createHash('sha256').update(fs.readFileSync(checked(dir+'/LICENSE'))).digest('hex'),
                 require('./lock.json').expected.licenses.LICENSE);
    paths.push(dir);
}

function npmLock(file, dir) {
    const lock = JSON.parse(read(file));
    const entry = lock.packages['node_modules/cross-spawn'];
    assert.equal(entry.version, install ? old : fixed);
    assert.equal(entry.integrity,install ? previous : row.integrity);
    if (install) {
        Object.assign(entry,{version:fixed,integrity:row.integrity,resolved:row.url,
                             dependencies:pkg(dir).dependencies,engines:pkg(dir).engines});
        write(file,JSON.stringify(lock,null,2)+'\n');
    }
    assert.equal(entry.resolved,row.url);
}

function pnpm() {
    const slot = v => store + '/cross-spawn@' + v;
    const metadata = [['cross-spawn@'+old+':','cross-spawn@'+fixed+':',2],[previous,row.integrity,1]];
    for (const [file, count] of [['/app/pnpm-lock.yaml',4],[store+'/lock.yaml',2]]) {
        edit(file,[...metadata,['cross-spawn: '+old,'cross-spawn: '+fixed,count]]);
    }
    edit(app+'/.modules.yaml', [['cross-spawn@'+old+':','cross-spawn@'+fixed+':',1]]);
    const suffix = '/node_modules/cross-spawn';
    const links = ['','/execa@5.1.1','/foreground-child@3.2.1'].map(x=>store+x+suffix);
    if (install) {
        const prior = checked(slot(old),true);
        assert(!fs.existsSync(slot(fixed)));
        for (const link of links) assert.equal(fs.realpathSync(link),prior+suffix);
        // Preserve dependency links relative to the new pnpm store directory.
        fs.cpSync(prior,slot(fixed),{recursive:true,verbatimSymlinks:true,errorOnExist:true,force:false});
        for (const link of links) {
            const value = fs.readlinkSync(link);
            assert(value.includes('cross-spawn@'+old+'/'));
            fs.unlinkSync(link);
            fs.symlinkSync(value.replace('cross-spawn@'+old+'/', 'cross-spawn@'+fixed+'/'),link);
        }
        fs.rmSync(prior,{recursive:true});
    }
    assert(!fs.existsSync(slot(old)));
    const dir = slot(fixed)+suffix;
    replace(dir);
    for (const link of links) {
        assert.equal(fs.realpathSync(link),dir);
        const caller = createRequire(path.dirname(path.dirname(link))+'/package.json');
        assert.equal(caller.resolve(name),dir+'/index.js');
    }
}

if (profile === 'seerr') {
    pnpm();
} else {
    const dir = app+'/'+name;
    replace(dir);
    if (profile === 'affine') {
        edit(app+'/.yarn-state.yml',[['"cross-spawn@npm:'+old+'"','"cross-spawn@npm:'+fixed+'"',1]]);
    } else {
        for (const file of ['/app/package-lock.json',app+'/.package-lock.json']) npmLock(file,dir);
    }
    assert.equal(createRequire('/app/package.json').resolve(name),dir+'/index.js');
}
if (profile !== 'affine') {
    const dir = npm+'/node_modules/'+name;
    assert.equal(pkg(npm).version,'10.9.9');
    replace(dir);
    for (const file of [npm+'/node_modules/.package-lock.json',npm+'/package-lock.json']) {
        if (fs.existsSync(file)) npmLock(file,dir);
    }
    assert.equal(createRequire(npm+'/package.json').resolve(name),dir+'/index.js');
}

async function smoke(dir) {
    const from = createRequire(dir+'/package.json');
    for (const [dep,version] of Object.entries({'path-key':'3.1.1','shebang-command':'2.0.0',which:'2.0.2'}))
        assert.equal(from(dep+'/package.json').version, version);
    const spawn = require(dir);
    const args = ['-e','process.stdout.write(JSON.stringify(process.argv.slice(1)))','two words','café',''];
    const result = spawn.sync(process.execPath,args,{encoding:'utf8',timeout:8000,shell:false});
    assert.equal(result.status,0);
    assert.deepEqual(JSON.parse(result.stdout),args.slice(2));
    const child = spawn(process.execPath,['-e','process.exitCode = 7'],{stdio:'ignore',shell:false,timeout:8000});
    const [status] = await require('node:events').once(child,'close');
    assert.equal(status,7);
}
if (!install) {
    (async () => {
        for (const dir of paths) await smoke(dir);
        console.log(JSON.stringify(paths));
    })().catch(e=>{console.error(e);process.exitCode=1;});
}
