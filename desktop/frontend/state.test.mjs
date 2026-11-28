import test from "node:test";
import assert from "node:assert/strict";
import { initial, transition, canInstall, counts } from "./state.mjs";
const preview = {
  token: "capability",
  plan: {
    files: [{ action: "add" }, { action: "replace" }, { action: "unchanged" }],
  },
};
test("read-only operations preserve completion and capability on success and failure", () => {
  for (const phase of ["complete", "preview"]) {
    for (const operation of ["diagnose", "select"]) {
      const state = {
        ...initial(),
        phase,
        game: {},
        preview: phase === "preview" ? preview : null,
        launcher: "game/Altiveil-Launch.exe",
      };
      for (const type of ["settled", "failed"]) {
        const busy = transition(state, { type: "begin", operation });
        assert.equal(canInstall(busy), false);
        const result = transition(busy, { type, message: "read failed" });
        assert.equal(result.phase, state.phase);
        assert.equal(result.preview, state.preview);
        assert.equal(result.launcher, state.launcher);
      }
    }
  }
});

test("bounded event sequences keep capability and edit invariants", () => {
  let seed = 0x345678;
  let state = initial();
  for (let i = 0; i < 10000; i++) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    const event =
      state.phase === "busy"
        ? { type: seed % 2 ? "settled" : "failed", message: "injected" }
        : [
            { type: "edit", path: "test" },
            { type: "inspected", game: {} },
            { type: "prepared", preview },
            { type: "installed" },
            { type: "begin", operation: "diagnose" },
            { type: "begin", operation: "select" },
          ][seed % 6];
    state = transition(state, event);
    assert.equal(
      canInstall(state),
      state.phase === "preview" && !!state.preview?.token,
    );
    if (event.type === "edit") {
      assert.equal(state.game, null);
      assert.equal(state.preview, null);
      assert.equal(state.launcher, null);
    }
  }
});
test("only a reviewed capability enables installation", () => {
  let state = initial();
  assert.equal(canInstall(state), false);
  state = transition(state, { type: "inspected", game: {} });
  assert.equal(canInstall(state), false);
  state = transition(state, { type: "prepared", preview });
  assert.equal(canInstall(state), true);
  state = transition(state, { type: "begin", operation: "install" });
  assert.equal(canInstall(state), false);
  state = transition(state, { type: "installed" });
  assert.equal(canInstall(state), false);
  assert.equal(state.preview, null);
});
test("every edit revokes capability and game detection", () => {
  const ready = transition(initial(), { type: "prepared", preview });
  for (const path of ["same", "new", "", "日本語"]) {
    const state = transition(ready, { type: "edit", path });
    assert.equal(state.preview, null);
    assert.equal(state.game, null);
    assert.equal(canInstall(state), false);
  }
});
test("failures revoke preview and recover from busy", () => {
  const state = transition(
    { ...initial(), phase: "busy", preview },
    { type: "failed", message: "failed" },
  );
  assert.equal(state.phase, "idle");
  assert.equal(state.preview, null);
  assert.equal(state.error, "failed");
});
test("overlapping operation is rejected", () => {
  assert.throws(() =>
    transition({ ...initial(), phase: "busy" }, { type: "begin" }),
  );
});
test("failed reinspection cannot leave a previously detected game ready", () => {
  const ready = { ...initial(), phase: "ready", game: { exe: "old.exe" } };
  const busy = transition(ready, { type: "begin", operation: "inspect" });
  const failed = transition(busy, { type: "failed", message: "game removed" });
  assert.equal(failed.game, null);
  assert.equal(failed.phase, "idle");
  assert.equal(canInstall(failed), false);
});
test("preview counters preserve partition", () => {
  assert.deepEqual(counts(preview), [1, 1, 1]);
  assert.deepEqual(counts(null), [0, 0, 0]);
});
test("settings edit cannot preserve an old capability", () => {
  const state = transition(
    { ...initial(), preview },
    { type: "edit", path: "x", options: { profile: "manual" } },
  );
  assert.equal(state.options.profile, "manual");
  assert.equal(state.preview, null);
});

test("launch instructions belong to the installed game only", () => {
  const installed = transition(initial(), {
    type: "installed",
    launcher: "game/Altiveil-Launch.exe",
  });
  assert.equal(installed.launcher, "game/Altiveil-Launch.exe");
  assert.equal(
    transition(installed, { type: "edit", path: "another" }).launcher,
    null,
  );
  assert.equal(transition(installed, { type: "installed" }).launcher, null);
});
