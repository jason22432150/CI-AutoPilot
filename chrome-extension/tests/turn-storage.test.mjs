import test from "node:test";
import assert from "node:assert/strict";
import { TurnStore, SETTINGS_KEY, exclusiveLock, turnKey } from "../dist/turn-storage.js";

const A = "https://chatgpt.com/c/a";
const B = "https://chatgpt.com/g/g-demo/c/b";
const first = {url:A, turn_id:"a".repeat(32)};
const second = {url:B, turn_id:"b".repeat(32)};
const newer = {url:A, turn_id:"c".repeat(32)};
const payload = turn => ({...turn, message:"繼續下一步"});
function fixture(initial = {}) {
  const data = structuredClone(initial);
  const storage = {
    get: async keys => Object.fromEntries((Array.isArray(keys) ? keys : [keys])
      .filter(k => Object.hasOwn(data,k)).map(k => [k, structuredClone(data[k])])),
    set: async items => { Object.assign(data,structuredClone(items)); },
    remove: async keys => { for (const k of Array.isArray(keys) ? keys : [keys]) delete data[k]; },
  };
  let held = false;
  const locks = {request:async (name,options,callback) => {
    assert.equal(name,"ci-autopilot-turn-storage-v1");
    assert.deepEqual(options,{ifAvailable:true});
    if (held) return callback(null);
    held = true;
    try { return await callback({name}); } finally { held = false; }
  }};
  const open = () => new TurnStore(storage,exclusiveLock(locks));
  return {data,storage,open,store:open()};
}
test("two conversations persist and report independently",async()=>{
  const {store,open,data}=fixture();
  await store.take(A,async()=>payload(first));
  await open().take(B,async()=>payload(second));
  assert.deepEqual(await open().load(A+"?x=1"),first);
  assert.deepEqual(await store.load(B),second);
  assert.equal(await store.report(first,async()=>true),"accepted");
  assert.equal(await open().load(A),null);
  assert.deepEqual(await open().load(B),second);
  assert.deepEqual(data[SETTINGS_KEY],{url:B,message:"繼續下一步"});
  assert.equal(await open().report(second,async()=>true),"accepted");
});
test("stale popup cannot report or clear a newer turn",async()=>{
  const {store,open}=fixture();
  await store.take(A,async()=>payload(first));
  const old=await store.load(A);
  await open().take(A,async()=>payload(newer));
  assert.equal(await store.report(old,async()=>{assert.fail("stale report sent");}),"stale");
  assert.equal(await store.clear(A,old),false);
  assert.deepEqual(await open().load(A),newer);
});
test("clear selected conversation preserves other turn and last settings",async()=>{
  const {store,data}=fixture();
  await store.take(A,async()=>payload(first));
  await store.take(B,async()=>payload(second));
  assert.equal(await store.clear(A,first),true);
  assert.equal(await store.load(A),null);
  assert.deepEqual(await store.load(B),second);
  assert.equal(data[SETTINGS_KEY].url,B);
  assert.equal(await store.clear(B,second),true);
  assert.equal(data[SETTINGS_KEY],undefined);
});
test("legacy migration only for matching URL and new record wins",async()=>{
  const {store,data}=fixture({activeTurn:first,[turnKey(A)]:newer});
  assert.equal(await store.load(B),null);
  assert.deepEqual(data.activeTurn,first);
  assert.deepEqual(await store.load(A),newer);
  assert.equal(data.activeTurn,undefined);
  const legacy=fixture({activeTurn:second});
  assert.deepEqual(await legacy.store.load(B),second);
  assert.deepEqual(legacy.data[turnKey(B)],second);
  assert.equal(legacy.data.activeTurn,undefined);
});
test("failed migration write retains legacy and never calls host",async()=>{
  const {store,data,storage}=fixture({activeTurn:first});
  storage.set=async()=>{throw Error("quota");};
  await assert.rejects(store.take(A,async()=>assert.fail("host called")),/quota/);
  assert.deepEqual(data.activeTurn,first);
});
test("lock held across ACK; another popup does not queue or mutate",async()=>{
  const {store,open}=fixture();
  await store.take(A,async()=>payload(first));
  let enter,release;
  const started=new Promise(resolve=>{enter=resolve;});
  const pending=new Promise(resolve=>{release=resolve;});
  const report=store.report(first,async()=>{enter();await pending;return true;});
  await started;
  await assert.rejects(open().take(A,async()=>assert.fail("competing host call")),/Another popup/);
  await assert.rejects(open().clear(A,first),/Another popup/);
  release();
  assert.equal(await report,"accepted");
  await open().take(A,async()=>payload(newer));
  assert.deepEqual(await store.load(A),newer);
});
test("no lock, wrong conversation, malformed record and rejected ACK fail closed",async()=>{
  const {storage,store,data}=fixture();
  await assert.rejects(new TurnStore(storage,exclusiveLock(undefined)).take(A,async()=>assert.fail("host called")),/Web Locks/);
  await assert.rejects(store.take(A,async()=>payload(second)),/Wrong handoff/);
  assert.equal(await store.load(A),null);
  data[turnKey(A)]={...first,url:B};
  await assert.rejects(store.take(A,async()=>assert.fail("host called")),/Wrong stored/);
  delete data[turnKey(A)];
  await store.take(A,async()=>payload(first));
  assert.equal(await store.report(first,async()=>false),"rejected");
  assert.deepEqual(await store.load(A),first);
  await assert.rejects(store.report(first,async()=>{throw Error("timeout");}),/timeout/);
  assert.deepEqual(await store.load(A),first);
});
test("accepted old ACK cannot delete externally changed record",async()=>{
  const {store,data}=fixture();
  await store.take(A,async()=>payload(first));
  assert.equal(await store.report(first,async()=>{data[turnKey(A)]=newer;return true;}),"accepted");
  assert.deepEqual(await store.load(A),newer);
});
test("legacy cleanup failure retains migrated turn without host side effect",async()=>{
  const {store,data,storage}=fixture({activeTurn:first});
  const remove=storage.remove;
  storage.remove=async()=>{throw Error("storage failure");};
  await assert.rejects(store.take(A,async()=>assert.fail("host called")),/storage failure/);
  assert.deepEqual(data[turnKey(A)],first);
  assert.deepEqual(data.activeTurn,first);
  storage.remove=remove;
  assert.deepEqual(await store.load(A),first);
  assert.equal(data.activeTurn,undefined);
});
