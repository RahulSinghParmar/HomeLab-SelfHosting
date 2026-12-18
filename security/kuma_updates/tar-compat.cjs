// Only the six pinned archive callers use this bridge. tar 8 accepts an
// async iterable instead of exposing a Node writable for stream extraction.
'use strict';
const { PassThrough, Writable } = require('node:stream');
const tar = require('tar');

function extract({sync, ...options}) {
    if (sync) return tar.extractSync(options);
    if (options.file) return tar.extract(options);
    const input = new PassThrough();
    const result = tar.extract({...options, input});
    const sink = new Writable({
        emitClose: false,
        write(data, encoding, done) { input.write(data, encoding, done); },
        final(done) {
            input.end();
            result.then(() => done(), done);
        },
        destroy(error, done) {
            input.destroy();
            done(error);
        }
    });
    result.catch(error => sink.destroy(error));
    sink.once('finish', () => sink.emit('close'));
    return sink;
}

function create(options, files, callback) {
    const promise = tar.create(options, files);
    if (!callback) return promise;
    promise.then(() => callback(null), callback);
}

module.exports = {extract, x:extract, create};
