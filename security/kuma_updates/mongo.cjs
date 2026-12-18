// Only synthetic credentials arrive over stdin. Never print a connection string.
'use strict';
const assert = require('node:assert/strict');
const args = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const { MongoClient } = require('mongodb');
const { io } = require('socket.io-client');
const delay = ms => new Promise(resolve=>setTimeout(resolve,ms));
const deadline = setTimeout(()=>process.exit(20),128000);
const uri = 'mongodb://reader:'+args.password+'@records:27017/fixture?directConnection=true&serverSelectionTimeoutMS=4000';
let stage = 1;

async function data() {
    const root = new MongoClient('mongodb://primary:'+args.root+'@records:27017/admin?directConnection=true&serverSelectionTimeoutMS=3000');
    try {
        for (let n=0;n<30;n++) {
            try { await root.connect(); break; } catch { await delay(1200); }
        }
        const db = root.db('fixture');
        const rows = db.collection('checks');
        if (args.initialize) {
            await db.command({createUser:'reader',pwd:args.password,roles:[{role:'read',db:'fixture'}]});
            await rows.insertOne({_id:1,ready:true});
        }
        assert.equal((await db.admin().serverStatus()).version,'8.0.40');
        assert.equal(await rows.countDocuments({ready:true}),1);
    } finally { await root.close(); }
}

async function authenticate() {
    const reader = new MongoClient(uri);
    try {
        await reader.connect();
        assert.equal((await reader.db().command({ping:1})).ok,1);
        assert.equal(await reader.db().collection('checks').countDocuments({ready:true}),1);
    } finally { await reader.close(); }
    const wrong = new MongoClient(uri.replace(args.password,'invalid'));
    try { await assert.rejects(wrong.connect(),error=>error.code===18); }
    finally { await wrong.close(); }
}

async function monitor() {
    const socket = io('http://127.0.0.1:3001',{transports:['websocket'],reconnection:false,timeout:12000});
    const ready = new Promise(resolve=>socket.once('info',resolve));
    const call = (event,...params)=>new Promise((resolve,reject)=>socket.timeout(12000).emit(event,...params,
        (error,result)=>error||result?.ok===false?reject(new Error('API failed')):resolve(result)));
    const query = JSON.stringify({count:'checks',query:{ready:true}});
    try {
        await ready;
        assert.equal(Boolean(await call('needSetup')),args.seed);
        if (args.seed) await call('setup','trial-admin',args.account);
        await call('login',{username:'trial-admin',password:args.account,token:''});
        stage = 5;
        let id = args.id;
        if (args.seed) {
            const result = await call('add',{name:'Local record count',type:'mongodb',
                databaseConnectionString:uri,databaseQuery:query,jsonPath:'n',expectedValue:'1',
                interval:20,retryInterval:20,maxretries:0,timeout:5,active:true,
                accepted_statuscodes:['200-299'],method:'GET',ignoreTls:false,maxredirects:3,
                notificationIDList:{},upsideDown:false,resendInterval:0,conditions:[],
                kafkaProducerBrokers:[],kafkaProducerSaslOptions:{},rabbitmqNodes:[]});
            id = result.monitorID;
        }
        stage = 6;
        const {monitor:m} = await call('getMonitor',id);
        assert(m.type==='mongodb' && m.databaseQuery===query && m.jsonPath==='n'
            && m.expectedValue==='1' && m.name==='Local record count');
        stage = 7;
        for(let i=0;i<45;i++) {
            const {data:beats} = await call('getMonitorBeats',id,24);
            if (beats.length > args.count && beats.at(-1).status===1) {
                assert(beats.some(b=>b.id===args.first)||!args.first);
                return {id,first:beats[0].id,count:beats.length,latest:beats.at(-1).id};
            }
            await delay(1200);
        }
        throw new Error('Heartbeat timeout');
    } finally { socket.disconnect(); }
}

(async()=>{
    await data();
    stage = 2;
    await authenticate();
    stage = 3;
    const stats = await monitor();
    clearTimeout(deadline);
    process.stdout.write(JSON.stringify(stats));
    process.exit(0);
})().catch(()=>process.exit(30+stage));
