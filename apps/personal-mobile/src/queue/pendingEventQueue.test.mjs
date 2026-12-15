/**
 * Automated Node.js unit tests for AEGIS Personal pendingEventQueue (Phase 14 P0).
 * Run: node --test apps/personal-mobile/src/queue/pendingEventQueue.test.mjs
 */

import assert from "node:assert/strict";
import test from "node:test";

import {
  LEGACY_QUEUE_KEY,
  QUARANTINE_KEY,
  QUEUE_KEY_V2,
  QueueCapacityError,
  QueueCorruptionError,
  createPendingEventQueue,
} from "./pendingEventQueue.ts";

function makeMemoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    map,
    async getItemAsync(k) { return map.has(k) ? map.get(k) : null; },
    async setItemAsync(k, v) { map.set(k, v); },
    async deleteItemAsync(k) { map.delete(k); },
  };
}

function makeEvent(idempotencyKey) {
  return {
    idempotencyKey,
    eventType: "SOS_ACTIVATED",
    occurredAt: "2026-12-15T17:00:00Z",
    communicationPreference: "silent",
    attempts: 0,
  };
}

test("queue refuses silent overwrite when full and preserves existing SOS", async () => {
  const store = makeMemoryStorage();
  const q = createPendingEventQueue(store, 2);
  await q.enqueue(makeEvent("k1"));
  await q.enqueue(makeEvent("k2"));

  await assert.rejects(() => q.enqueue(makeEvent("k3")), QueueCapacityError);

  const items = await q.loadAll();
  assert.equal(items.length, 2);
  assert.deepEqual(items.map((i) => i.idempotencyKey), ["k1", "k2"]);
});

test("duplicate idempotencyKey does not create duplicate queued entry", async () => {
  const store = makeMemoryStorage();
  const q = createPendingEventQueue(store, 5);
  const first = await q.enqueue(makeEvent("dup-1"));
  const second = await q.enqueue(makeEvent("dup-1"));
  assert.equal(first.eventId, second.eventId);
  assert.equal((await q.loadAll()).length, 1);
});

test("concurrent enqueues are serialised with zero lost events", async () => {
  const store = makeMemoryStorage();
  const q = createPendingEventQueue(store, 20);
  await Promise.all(Array.from({ length: 10 }, (_, i) => q.enqueue(makeEvent(`c-${i}`))));
  const items = await q.loadAll();
  assert.equal(items.length, 10);
});

test("corrupt queue payload is quarantined and raises QueueCorruptionError", async () => {
  const store = makeMemoryStorage({ [QUEUE_KEY_V2]: "{corrupt-json" });
  const q = createPendingEventQueue(store, 5);
  await assert.rejects(() => q.loadAll(), QueueCorruptionError);
  assert.equal(store.map.get(QUARANTINE_KEY), "{corrupt-json");
});

test("legacy v1 queue migrates cleanly to v2", async () => {
  const legacy = JSON.stringify([makeEvent("legacy-1")]);
  const store = makeMemoryStorage({ [LEGACY_QUEUE_KEY]: legacy });
  const q = createPendingEventQueue(store, 5);
  const items = await q.loadAll();
  assert.equal(items.length, 1);
  assert.equal(items[0].schemaVersion, 2);
  assert.ok(items[0].eventId.startsWith("evt-"));
  assert.equal(store.map.has(LEGACY_QUEUE_KEY), false);
});

test("storage write failure propagates error without claiming success", async () => {
  const failingStore = {
    async getItemAsync() { return null; },
    async setItemAsync() { throw new Error("Keystore full"); },
    async deleteItemAsync() {},
  };
  const q = createPendingEventQueue(failingStore, 5);
  await assert.rejects(() => q.enqueue(makeEvent("fail-1")), /Keystore full/);
});
