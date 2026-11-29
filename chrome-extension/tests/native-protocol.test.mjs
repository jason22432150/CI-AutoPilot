import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { HOST, hello, verifyHello, take, verifyTake } from "../dist/native-protocol.js";
const id = "0123456789abcdef".repeat(2);
const req = hello(id);
const ack = {version:1,type:"hello_ack",id,host:HOST,capabilities:["hello"]};
test("strict handshake version, ID and capability validation", () => {
  assert.doesNotThrow(() => verifyHello(ack,req));
  assert.throws(() => hello("bad"));
  for (const change of [{version:2},{type:"execute"},{id:"a".repeat(32)},
                       {host:"wrong"},{capabilities:["hello","execute"]},{extra:1}])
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
  const run=spawnSync(process.env.PYTHON || "python", [path,"--extension-id",ext,
    "chrome-extension://"+ext+"/"], {input:Buffer.concat([header,payload]),timeout:10000});
  assert.ifError(run.error);
  assert.equal(run.status,0);
  assert.equal(run.stderr.length,0);
  assert.equal(run.stdout.readUInt32LE(0),run.stdout.length-4);
  verifyHello(JSON.parse(run.stdout.subarray(4).toString("utf8")),req);
});

test("handoff reply binds request ID and exact conversation; no automatic action", () => {
  const req = take(id,"https://chatgpt.com/c/abc");
  const empty={version:1,type:"handoff_result",id,handoff:null};
  assert.equal(verifyTake(empty,req),null);
  assert.deepEqual(verifyTake({...empty,handoff:{url:req.url,message:"繼續"}},req),
                   {url:req.url,message:"繼續"});
  for (const bad of [{...empty,id:"b".repeat(32)},
     {...empty,handoff:{url:"https://chatgpt.com/c/other",message:"繼續"}},
     {...empty,handoff:{url:req.url,message:""}}])
    assert.throws(()=>verifyTake(bad,req));
});
