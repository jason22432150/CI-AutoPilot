import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CAPABILITIES, HOST, hello, verifyHello, take, verifyTake, report, verifyReport, checkedNativeCall, IncompatibleHost } from "../dist/native-protocol.js";
const id = "0123456789abcdef".repeat(2);
const req = hello(id);
const ack = {version:2,type:"hello_ack",id,host:HOST,capabilities:[...CAPABILITIES]};
test("strict handshake version, ID and capability validation", () => {
  assert.doesNotThrow(() => verifyHello(ack,req));
  assert.throws(() => hello("bad"));
  for (const change of [{version:1},{type:"execute"},{id:"a".repeat(32)},
                       {host:"wrong"},{capabilities:["hello"]},{capabilities:["hello","execute","take_handoff"]},
                       {extra:1}])
    assert.throws(() => verifyHello({...ack,...change},req));
  assert.throws(() => verifyHello(null,req));
});
test("TypeScript request and real Python native host agree", () => {
  const ext="a".repeat(32);
  const path=fileURLToPath(new URL("../../native_host.py",import.meta.url));
  const payload=Buffer.from(JSON.stringify(req),"utf8");
  const header=Buffer.alloc(4);
  // CI tests this on Linux; Python tests cover native byte order on all OSes.
  header.writeUInt32LE(payload.length);
  const python=process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
  const run=spawnSync(python, [path,"--extension-id",ext,
    "chrome-extension://"+ext+"/"], {input:Buffer.concat([header,payload]),timeout:10000});
  assert.ifError(run.error);
  assert.equal(run.status,0);
  assert.equal(run.stderr.length,0);
  assert.equal(run.stdout.readUInt32LE(0),run.stdout.length-4);
  verifyHello(JSON.parse(run.stdout.subarray(4).toString("utf8")),req);
});

test("handoff reply binds request ID, turn and exact conversation; no automatic action", () => {
  const req = take(id,"https://chatgpt.com/c/abc");
  const empty={version:2,type:"handoff_result",id,handoff:null};
  assert.equal(verifyTake(empty,req),null);
  const turn="f".repeat(32);
  assert.deepEqual(verifyTake({...empty,handoff:{url:req.url,message:"繼續",turn_id:turn}},req),
                   {url:req.url,message:"繼續",turn_id:turn});
  for (const bad of [{...empty,id:"b".repeat(32)},
     {...empty,handoff:{url:"https://chatgpt.com/c/other",message:"繼續",turn_id:turn}},
     {...empty,handoff:{url:req.url,message:"",turn_id:turn}},
     {...empty,handoff:{url:req.url,message:"繼續",turn_id:"bad"}}])
    assert.throws(()=>verifyTake(bad,req));
});

test("status report binds turn_id and conversation; rejection is explicit", () => {
  const req = report(id,"https://chatgpt.com/c/abc","f".repeat(32),"[AUTO:WAIT_CI]");
  assert.equal(verifyReport({version:2,type:"status_ack",id,accepted:true},req),true);
  assert.equal(verifyReport({version:2,type:"status_ack",id,accepted:false},req),false);
  assert.throws(() => report(id,"https://chatgpt.com/c/abc","bad","[AUTO:WAIT_CI]"));
  assert.throws(() => verifyReport({version:2,type:"status_ack",id:"b".repeat(32),accepted:true},req));
});

test("preflight rejects legacy versions or capabilities without side effect",async()=>{
  const req=take(id,"https://chatgpt.com/c/abc");
  for(const changed of [{version:1},{capabilities:["hello","take_handoff"]},{id:"b".repeat(32)}]){
    const calls=[];
    await assert.rejects(checkedNativeCall(async r=>{
      calls.push(r.type); return {...ack,...changed};
    },id,req),IncompatibleHost);
    assert.deepEqual(calls,["hello"]);
  }
});
test("preflight timeout never sends report; verified host sends exactly once",async()=>{
  const req=report(id,"https://chatgpt.com/c/abc","f".repeat(32),"[AUTO:WAIT_CI]");
  let calls=[];
  await assert.rejects(checkedNativeCall(async r=>{calls.push(r.type);throw Error("timeout");},id,req),IncompatibleHost);
  assert.deepEqual(calls,["hello"]);
  calls=[];
  const result=await checkedNativeCall(async r=>{
    calls.push(r.type);
    return r.type==="hello"?ack:{version:2,type:"status_ack",id,accepted:true};
  },id,req);
  assert.equal(verifyReport(result,req),true);
  assert.deepEqual(calls,["hello","report_status"]);
});
test("uncertain operation after handshake is not retried or mislabeled preflight",async()=>{
  const calls=[];
  const req=take(id,"https://chatgpt.com/c/abc");
  await assert.rejects(checkedNativeCall(async r=>{
    calls.push(r.type);
    if(r.type==="hello")return ack;
    throw Error("lost ACK");
  },id,req),e=>e.message==="lost ACK" && !(e instanceof IncompatibleHost));
  assert.deepEqual(calls,["hello","take_handoff"]);
});
