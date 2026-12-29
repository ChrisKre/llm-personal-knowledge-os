/* Things to save wait here, on the phone, until the server has them.
   Used by both the pages and the service worker. */
"use strict";

const Outbox = (() => {
  function open() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("outbox", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("entries", { keyPath: "share_id" });
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function run(mode, action) {
    const db = await open();
    try {
      return await new Promise((resolve, reject) => {
        const transaction = db.transaction("entries", mode);
        const request = action(transaction.objectStore("entries"));
        transaction.oncomplete = () => resolve(request.result);
        transaction.onabort = transaction.onerror = () => reject(transaction.error);
      });
    } finally {
      db.close();
    }
  }

  const all = () => run("readonly", (store) => store.getAll());
  const remove = (id) => run("readwrite", (store) => store.delete(id));

  /* form: FormData with title, text, url and files */
  async function add(form) {
    const files = form.getAll("files").filter((f) => f instanceof File && f.size > 0);
    const entry = {
      share_id: crypto.randomUUID(),
      title: form.get("title") || "",
      text: form.get("text") || "",
      url: form.get("url") || "",
      // Copy the bytes: Android may take the shared file away again.
      files: await Promise.all(files.map(async (f) => ({
        name: f.name, type: f.type, data: await f.arrayBuffer(),
      }))),
    };
    await run("readwrite", (store) => store.put(entry));
  }

  /* Sends everything that is waiting.
     state: "sent", "offline", "signed-out" or "nothing"; errors: messages to show */
  async function send() {
    const result = { state: "nothing", errors: [] };
    for (const entry of await all()) {
      const form = new FormData();
      for (const key of ["share_id", "title", "text", "url"]) form.append(key, entry[key]);
      for (const f of entry.files) form.append("files", new File([f.data], f.name, { type: f.type }));
      let reply;
      try {
        reply = await fetch("/api/items", { method: "POST", body: form });
      } catch {
        result.state = "offline";
        return result;
      }
      if (reply.status === 401) {
        result.state = "signed-out";
        return result;
      }
      if (reply.status >= 500 || reply.status === 403) {
        result.state = "offline";
        return result;
      }
      if (!reply.ok) {
        const answer = await reply.json().catch(() => ({}));
        result.errors.push(answer.error || "Something could not be saved.");
      }
      await remove(entry.share_id);
      result.state = "sent";
    }
    return result;
  }

  /* One sender at a time, so the page and the service worker never send twice. */
  const flush = () => navigator.locks.request("outbox", send);

  return { add, flush, all };
})();
