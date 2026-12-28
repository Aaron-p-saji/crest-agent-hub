import { test } from "node:test";
import assert from "node:assert/strict";
import { newerRelease, releaseVersion } from "./agentHubRelease.ts";
test("version ordering is numeric and only accepts stable versions", () => {
  assert.equal(newerRelease("1.5.9","v1.5.10"),"1.5.10");
  assert.equal(newerRelease("1.5.10","v1.5.9"),null);
  assert.equal(newerRelease("1.5.10","v1.5.10"),null);
  assert.equal(newerRelease("1.5.10","v1.6.0-beta"),null);
  assert.equal(newerRelease("1.5.10","https://other.example"),null);
});
test("only published stable releases with a named installer are offered", () => {
  const release = {tag_name:"v1.5.11", draft:false, prerelease:false, assets:[{name:"Crest-Agent-Hub-1.5.11-x64-setup.exe"}]};
  assert.equal(releaseVersion("1.5.10",release),"1.5.11");
  assert.equal(releaseVersion("1.5.10",{...release,draft:true}),null);
  assert.equal(releaseVersion("1.5.10",{...release,prerelease:true}),null);
  assert.equal(releaseVersion("1.5.10",{...release,assets:[]}),null);
  assert.equal(releaseVersion("1.5.10",{...release,assets:[{name:"Crest-Agent-Hub-1.5.12-x64-setup.exe"}]}),null);
});
