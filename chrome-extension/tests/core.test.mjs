import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { conversationUrl, settings, selectTab, handoff } from "../dist/core.js";
const url = "https://chatgpt.com/c/abc-123";
const cfg = {url,message:"繼續下一步"};
const tab = {id:7,windowId:2,url};
test("exact conversation URLs; query and fragment removed", () => {
  assert.equal(conversationUrl(url + "/?x=1#x"),url);
  const project="https://chatgpt.com/g/g-project/c/abc-123";
  assert.equal(conversationUrl(project),project);
  for (const bad of ["http://chatgpt.com/c/a","https://chatgpt.com.evil/c/a","https://chatgpt.com@evil/c/a","https://evil@chatgpt.com/c/a","https://chatgpt.com:443/c/a","https://chatgpt.com/","https://chatgpt.com/c/a/../b","https://chatgpt.com/c/a%2fb","https://chatgpt.com/c/a\\b","javascript:alert(1)"]) assert.throws(() => conversationUrl(bad));
  assert.throws(() => settings(url," "));
  assert.throws(() => settings(url,"x".repeat(2001)));
});
test("reject ambiguity; ignore incognito, navigating and other-project tabs", () => {
  assert.equal(selectTab([{...tab,url:url+"?x=1"}],url).id,7);
  assert.equal(selectTab([{...tab,incognito:true}],url),undefined);
  assert.equal(selectTab([{...tab,pendingUrl:"https://chatgpt.com/c/other"}],url),undefined);
  assert.equal(selectTab([{...tab,url:"https://chatgpt.com/g/g-other/c/abc-123"}],url),undefined);
  assert.throws(() => selectTab([tab,{...tab,id:8}],url));
});
function mock(tabs=[tab]) {
  const calls=[];
  return {calls,query:async()=>tabs,get:async id=>{calls.push(["get",id]);return tab;},
    activate:async id=>calls.push(["activate",id]),focus:async id=>calls.push(["focus",id]),
    create:async u=>calls.push(["create",u]),copy:async text=>calls.push(["copy",text])};
}
test("explicit copy precedes focus of exact existing tab", async () => {
  const b=mock();
  assert.equal(await handoff(b,cfg,true),"focused");
  assert.deepEqual(b.calls,[["get",7],["copy",cfg.message],["get",7],["activate",7],["focus",2]]);
});
test("missing tab opens exact URL; open-only does not touch clipboard", async () => {
  const b=mock([]);
  assert.equal(await handoff(b,cfg,false),"opened");
  assert.deepEqual(b.calls,[["create",url]]);
});
test("copy failure and duplicate tabs fail closed", async () => {
  const b=mock(); b.copy=async()=>{throw new Error("clipboard");};
  await assert.rejects(handoff(b,cfg,true));
  assert.deepEqual(b.calls,[["get",7]]);
  const duplicate=mock([tab,{...tab,id:8}]);
  await assert.rejects(handoff(duplicate,cfg,true));
  assert.deepEqual(duplicate.calls,[]);
});
test("navigation after copying cannot activate wrong tab", async () => {
  const b=mock(); let count=0;
  b.get=async()=> ++count===1 ? tab : {...tab,url:"https://chatgpt.com/c/other"};
  await assert.rejects(handoff(b,cfg,true));
  assert.deepEqual(b.calls,[["copy",cfg.message]]);
});
test("manifest permissions and build output", async () => {
  const m=JSON.parse(await readFile(new URL("../dist/manifest.json",import.meta.url),"utf8"));
  assert.equal(m.manifest_version,3);
  assert.deepEqual(m.permissions,["storage","clipboardWrite","nativeMessaging"]);
  assert.deepEqual(m.host_permissions,["https://chatgpt.com/*"]);
  assert.equal(m.content_scripts,undefined);
  assert.equal(m.background,undefined);
  assert.equal(m.externally_connectable,undefined);
  for (const file of ["popup.html","popup.css","popup.js","core.js"]) assert.ok((await readFile(new URL("../dist/"+file,import.meta.url))).length);
});
