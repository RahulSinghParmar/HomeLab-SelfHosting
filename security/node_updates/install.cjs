// Only for the isolated Linux candidate image. No npm install or lifecycle scripts.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const { isMainThread } = require('node:worker_threads');

const app = '/app';
const npm = '/usr/local/lib/node_modules/npm';
const targets = {
    affine: {
        piscina: [app, '5.2.0', '5.4.0'],
        'proxy-addr': [app, '2.0.7', '2.0.8'],
    },
    kuma: {
        jsonata: [app, '2.2.0', '2.3.3'],
        protobufjs: [app, '7.2.6', '7.6.6'],
    },
};

function checked(file, directory = false) {
    assert.equal(fs.realpathSync(file), file, 'Unexpected linked path');
    const stat = fs.lstatSync(file);
    assert(directory ? stat.isDirectory() : stat.isFile(), 'Unexpected file type');
    return file;
}

function readJSON(file) {
    return JSON.parse(fs.readFileSync(checked(file), 'utf8'));
}

function replaceText(file, value) {
    assert.equal(fs.lstatSync(checked(file)).nlink, 1, 'Refusing hard-linked metadata');
    fs.writeFileSync(file, value);
}

function verifyManifest(dir, row, version) {
    const pkg = readJSON(checked(dir, true) + '/package.json');
    assert.equal(pkg.name, row.name);
    assert.equal(pkg.version, version);
    assert.equal(pkg.license, row.license);
    assert(fs.readdirSync(dir).some(f => /^(licen[cs]e|notice)/i.test(f)), 'Missing package notices');
    return pkg;
}

function installFiles(row) {
    // Keep the existing package directory, its owner and any nested dependency tree.
    // The caller verifies both the signed archive and all member paths before build.
    const src = checked(__dirname + '/payload/' + row.name, true);
    assert(!fs.readdirSync(src).includes('node_modules'));
    for (const entry of fs.readdirSync(row.path)) {
        if (entry === 'node_modules') continue;
        fs.rmSync(path.join(row.path, entry), {recursive: true});
    }
    for (const entry of fs.readdirSync(src)) {
        fs.cpSync(path.join(src, entry), path.join(row.path, entry),
                  {recursive: true, force: false, errorOnExist: true});
    }
}

function kumaMetadata(rows, install) {
    // The pinned release includes npm's v3 project lock AND an installed-tree lock.
    // Its direct pins exclude both fixes, so update the declarations together.
    const manifest = app + '/package.json';
    const root = readJSON(manifest);
    const original = {jsonata: '2.2.0', protobufjs: '~7.2.6'};
    for (const row of rows) {
        assert.equal(root.dependencies[row.name], install ? original[row.name] : row.version);
    }
    for (const file of [app + '/package-lock.json', app + '/node_modules/.package-lock.json']) {
        const lock = readJSON(file);
        assert.equal(lock.lockfileVersion, 3);
        if (file === app + '/package-lock.json') assert(lock.packages['']);
        for (const row of rows) {
            const pkg = readJSON(row.path + '/package.json');
            const entry = lock.packages['node_modules/' + row.name];
            if (lock.packages['']) {
                const deps = lock.packages[''].dependencies;
                assert.equal(deps[row.name], root.dependencies[row.name]);
                if (install) deps[row.name] = row.version;
            }
            assert.equal(entry.version, install ? row.before : row.version);
            assert.equal(entry.license, pkg.license);
            if (install) {
                Object.assign(entry, {version: row.version, resolved: row.url, integrity: row.integrity,
                                      dependencies: pkg.dependencies, engines: pkg.engines});
            } else {
                assert.equal(entry.resolved, row.url);
                assert.equal(entry.integrity, row.integrity);
                assert.deepEqual(entry.dependencies, pkg.dependencies);
                assert.deepEqual(entry.engines, pkg.engines);
            }
        }
        if (install) replaceText(file, JSON.stringify(lock, null, 2) + '\n');
    }
    if (install) {
        for (const row of rows) root.dependencies[row.name] = row.version;
        replaceText(manifest, JSON.stringify(root, null, 4) + '\n');
    }
}

function runtimeOnly(install) {
    // The pinned server and migration commands use node directly. Remove only
    // the standalone package manager, after verifying both bin links and paths.
    const tools = ['npm', 'npx'].map(name => '/usr/local/bin/' + name);
    if (install) {
        assert.equal(readJSON(checked(npm, true) + '/package.json').version, '10.9.8');
        assert.equal(readJSON(npm + '/node_modules/tar/package.json').version, '7.5.11');
        for (const bin of tools) {
            assert(fs.lstatSync(bin).isSymbolicLink());
            assert.equal(fs.realpathSync(bin), npm + '/bin/' + path.basename(bin) + '-cli.js');
        }
        for (const bin of tools) fs.unlinkSync(bin);
        fs.rmSync(npm, {recursive: true});
    }
    for (const file of [...tools, npm]) assert.equal(fs.lstatSync(file, {throwIfNoEntry: false}), undefined);
    checked(app + '/dist/main.js');
    checked(app + '/scripts/self-host-predeploy.js');
}

function affineMetadata(rows, install, semver) {
    // The published app ships Yarn's installed state, without the monorepo lock.
    const state = app + '/node_modules/.yarn-state.yml';
    let text = fs.readFileSync(checked(state), 'utf8');
    for (const row of rows) {
        const locator = version => '"' + row.name + '@npm:' + version +
            '":\n  locations:\n    - "node_modules/' + row.name + '"\n';
        const old = locator(row.before);
        const next = locator(row.version);
        assert.equal(text.split(install ? old : next).length, 2, 'Unexpected Yarn locator');
        assert(!text.includes(install ? next : old));
        if (install) text = text.replace(old, next);
    }
    if (install) replaceText(state, text);
    const root = readJSON(app + '/package.json');
    assert(semver.satisfies(rows.find(r => r.name === 'piscina').version, root.dependencies.piscina));
    assert.equal(readJSON(app + '/node_modules/tar/package.json').version, '7.5.22');
}

function verifyDependencies(row, owner, semver) {
    const pkg = verifyManifest(row.path, row, row.version);
    assert(semver.satisfies(process.versions.node, pkg.engines.node));
    const importer = createRequire(row.path + '/package.json');
    for (const [name, range] of Object.entries({...pkg.dependencies, ...pkg.optionalDependencies})) {
        // @types/node has no runtime entry point. Follow the Node search order for its manifest.
        const dir = importer.resolve.paths(name).map(p => path.join(p, name))
            .find(p => fs.existsSync(p + '/package.json'));
        assert(dir && dir.startsWith(owner + '/node_modules/'), 'Dependency escaped package tree');
        const dep = readJSON(dir + '/package.json');
        assert.equal(dep.name, name);
        assert(semver.satisfies(dep.version, range), 'Dependency mismatch for ' + name);
    }
    const fromOwner = createRequire(owner + '/package.json');
    assert(fromOwner.resolve(row.name).startsWith(row.path + '/'), 'Wrong runtime package');
}

async function smoke(profile) {
    const fromApp = createRequire(app + '/package.json');
    if (profile === 'kuma') {
        const { jsonataSandbox } = fromApp('./server/jsonata-sandbox.js');
        assert.equal(await jsonataSandbox('sensor.count + 1', {sensor: {count: 4}}), 5);
        const pb = fromApp('protobufjs');
        const type = pb.parse('syntax = "proto3"; message Sensor { int32 count = 1; }')
            .root.lookupType('Sensor');
        const bytes = type.encode(type.create({count: 7})).finish();
        assert.equal(type.decode(bytes).count, 7);
    } else {
        const proxy = fromApp('proxy-addr');
        const request = {socket: {remoteAddress: '127.0.0.1'}, headers: {'x-forwarded-for': '192.0.2.1'}};
        assert.equal(proxy(request, 'loopback'), '192.0.2.1');
        assert.equal(proxy(request, () => false), '127.0.0.1');
        const Piscina = fromApp('piscina');
        const pool = new Piscina({filename: __filename, minThreads: 1, maxThreads: 1});
        try {
            assert.equal(await pool.run(41), 42);
        } finally {
            await pool.destroy();
        }
        const tar = fromApp('tar');
        const entries = [];
        const archive = tar.create({cwd: app, portable: true}, ['package.json']);
        const list = tar.list({onentry: entry => entries.push(entry.path)});
        for await (const chunk of archive) list.write(chunk);
        list.end();
        assert.deepEqual(entries, ['package.json']);
    }
}

async function main() {
    const [action, profile] = process.argv.slice(2);
    assert.equal(process.argv.length, 4);
    assert.equal(process.platform, 'linux');
    assert.equal(__dirname, '/patch');
    assert(['install', 'smoke'].includes(action) && Object.hasOwn(targets, profile));
    const install = action === 'install';
    if (install) assert.equal(process.getuid(), 0);
    const rows = readJSON(__dirname + '/lock.json').profiles[profile];
    const allowed = targets[profile];
    assert.deepEqual(rows.map(row => row.name).sort(), Object.keys(allowed).sort());
    const semver = require((profile === 'affine' ? app : npm) + '/node_modules/semver');
    for (const row of rows) {
        const [owner, before, version] = allowed[row.name];
        assert.equal(row.path, owner + '/node_modules/' + row.name);
        assert.equal(row.before, before);
        assert.equal(row.version, version);
        if (install) {
            verifyManifest(row.path, row, before);
            verifyManifest(__dirname + '/payload/' + row.name, row, version);
        }
    }
    if (install) rows.forEach(installFiles);
    const metadata = profile === 'kuma' ? kumaMetadata : affineMetadata;
    if (install) metadata(rows, true, semver);
    metadata(rows, false, semver);
    for (const row of rows) verifyDependencies(row, allowed[row.name][0], semver);
    if (profile === 'affine') runtimeOnly(install);
    if (!install) {
        await smoke(profile);
        console.log('verified-' + profile);
    }
}

if (isMainThread) {
    main().catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
} else {
    // A real Piscina worker can load this read-only file without any extra fixture.
    module.exports = number => number + 1;
}
