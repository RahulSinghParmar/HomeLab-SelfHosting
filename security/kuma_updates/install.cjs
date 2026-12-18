// Executed offline against an immutable Linux parent, with a read-only payload.
'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const path = require('node:path');
const { createRequire } = require('node:module');
const {replacements, consumers} = require('./lock.json');
const npm = '/usr/local/lib/node_modules/npm';
const semver = require(npm+'/node_modules/semver');
const checked = p => {
    assert.equal(fs.realpathSync(p), p);
    return p;
};
const read = p => JSON.parse(fs.readFileSync(checked(p)));
const write = (p,data) => {
    assert.equal(fs.lstatSync(checked(p)).nlink,1);
    fs.writeFileSync(p,JSON.stringify(data,null,2)+'\n');
};
assert.equal(process.getuid(),0);
assert.equal(process.version,'v22.23.5');
assert.equal(process.cwd(),'/app');
const app = read('/app/package.json');
assert.equal(app.version,'2.5.13');
const locks = ['/app/package-lock.json','/app/node_modules/.package-lock.json'].map(file => [file,read(file)]);
const old = {mongodb:'~4.17.2',tar:'~6.2.1'};
for (const [key,was] of Object.entries(old)) {
    for (const target of [app,locks[0][1].packages['']]) {
        assert.equal(target.dependencies[key],was);
        target.dependencies[key] = replacements[key].package.version;
    }
}
assert(!app.overrides);
app.overrides = {tar:'$tar'};
const location = r => '/app/'+r.path;
for (const r of Object.values(replacements)) {
    const dir = location(r);
    if (r.before) assert.equal(read(dir+'/package.json').version,r.before);
    else assert(!fs.existsSync(dir));
    for (const [,lock] of locks) assert.equal(lock.packages[r.path]?.version ?? null,r.before);
}
for (const [,lock] of locks) {
    const stale = 'node_modules/tar/node_modules/minipass';
    assert.equal(lock.packages[stale].version,'5.0.0');
    delete lock.packages[stale];
}
// Replace whole package trees, rebuilding the URL parser's nested tree below.
for (const r of Object.values(replacements)) {
    if (r.before && !r.path.slice('node_modules/'.length).includes('/node_modules/')) {
        fs.rmSync(checked(location(r)),{recursive:true});
    }
}
for (const [name,r] of Object.entries(replacements).sort((a,b)=>a[1].path.length-b[1].path.length)) {
    const dest = location(r);
    const source = checked('/patch/payload/'+name);
    const pkg = read(source+'/package.json');
    assert.equal(pkg.name,name);
    assert.equal(pkg.version,r.package.version);
    assert(!pkg.engines?.node || semver.satisfies(process.version,pkg.engines.node));
    fs.mkdirSync(path.dirname(dest),{recursive:true});
    checked(path.dirname(dest));
    fs.cpSync(source,dest,{recursive:true,force:false,errorOnExist:true});
    const row = {version:pkg.version,resolved:r.package.url,integrity:r.package.integrity,license:pkg.license};
    for (const k of ['dependencies','engines','optionalDependencies','peerDependencies','peerDependenciesMeta'])
        if (pkg[k]) row[k]=pkg[k];
    for (const [,lock] of locks) lock.packages[r.path] = row;
}
for (const r of Object.values(replacements)) {
    const pkg = read(location(r)+'/package.json');
    const req = createRequire(location(r)+'/package.json');
    for (const [name,range] of Object.entries(pkg.dependencies || {})) {
        // A bare "punycode" resolves to a Node builtin. tr46 uses the npm package.
        const file = req.resolve.paths(name+'/package.json').map(p=>p+'/'+name+'/package.json').find(p=>fs.existsSync(p));
        assert(file?.startsWith('/app/node_modules/'));
        assert(semver.satisfies(read(file).version,range));
    }
}
write('/app/package.json',app);
for (const [file,lock] of locks) write(file,lock);
fs.copyFileSync('/patch/tar-compat.cjs','/app/tar-compat.cjs',fs.constants.COPYFILE_EXCL);
for (const relative of Object.keys(consumers)) {
    const file = checked('/'+relative);
    const data = fs.readFileSync(file);
    assert.equal(crypto.createHash('sha256').update(data).digest('hex'),consumers[relative]);
    const text = data.toString();
    const match = /require\((['"])tar\1\)/g;
    assert.equal(text.match(match).length,1);
    assert.equal(fs.lstatSync(file).nlink,1);
    fs.writeFileSync(file,text.replace(match,"require('/app/tar-compat.cjs')"));
}
assert.equal(read(npm+'/package.json').version,'10.9.9');
assert.equal(read(npm+'/node_modules/tar/package.json').version,'7.5.22');
for (const name of ['npm','npx']) {
    const bin = '/usr/local/bin/'+name;
    assert.equal(fs.realpathSync(bin),npm+'/bin/'+name+'-cli.js');
    assert(fs.lstatSync(bin).isSymbolicLink());
    fs.unlinkSync(bin);
}
fs.rmSync(checked(npm),{recursive:true});
