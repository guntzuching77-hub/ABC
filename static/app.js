(() => {
  "use strict";
  const $ = (i) => document.getElementById(i);
  const el = { f: $("f"), id: $("id"), title: $("title"), content: $("content"), save: $("save"), cancel: $("cancel"), list: $("list") };

  // Status element created by JS (no HTML change), placed right after the form.
  const status = document.createElement("p");
  status.id = "status";
  status.setAttribute("role", "alert");
  status.hidden = true;
  el.f.insertAdjacentElement("afterend", status);

  let busy = false;
  let notes = [];

  function showError(msg) { status.textContent = msg; status.hidden = false; }
  function clearError() { status.textContent = ""; status.hidden = true; }

  async function api(url, method = "GET", body) {
    let r;
    try {
      r = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (e) {
      throw new Error("Tidak dapat terhubung ke server.");
    }
    let data = null;
    try { data = await r.json(); } catch (e) { /* non-JSON body */ }
    if (!r.ok) throw new Error((data && data.error) || `Permintaan gagal (${r.status}).`);
    return data;
  }

  function setBusy(v) {
    busy = v;
    el.save.disabled = v;
    el.cancel.disabled = v;
    el.list.querySelectorAll("button").forEach((b) => { b.disabled = v; });
    el.list.setAttribute("aria-busy", String(v));
  }

  function render() {
    el.list.textContent = "";
    if (!notes.length) {
      const p = document.createElement("p");
      p.textContent = "Belum ada catatan.";
      el.list.appendChild(p);
      return;
    }
    const frag = document.createDocumentFragment();
    for (const n of notes) {
      const box = document.createElement("div");
      box.className = "note";
      box.dataset.id = String(n.id);
      const h = document.createElement("h3");
      h.className = "note-title";
      h.textContent = n.title;
      const p = document.createElement("p");
      p.className = "note-content";
      p.textContent = n.content;
      const eb = document.createElement("button");
      eb.type = "button";
      eb.dataset.action = "edit";
      eb.dataset.id = String(n.id);
      eb.textContent = "Edit";
      const db = document.createElement("button");
      db.type = "button";
      db.dataset.action = "delete";
      db.dataset.id = String(n.id);
      db.textContent = "Hapus";
      box.append(h, p, eb, db);
      frag.appendChild(box);
    }
    el.list.appendChild(frag);
  }

  async function load() {
    notes = await api("/api/notes");
    render();
  }

  // Run an async action with busy state and error display.
  async function run(fn) {
    if (busy) return false;
    clearError();
    setBusy(true);
    try {
      await fn();
      return true;
    } catch (e) {
      showError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  function startEdit(n) {
    el.id.value = n.id;
    el.title.value = n.title;
    el.content.value = n.content;
    el.cancel.hidden = false;
    el.title.focus();
  }

  function reset() {
    el.f.reset();
    el.id.value = "";
    el.cancel.hidden = true;
  }

  el.cancel.addEventListener("click", () => { clearError(); reset(); el.title.focus(); });

  // Escape cancels editing.
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !el.cancel.hidden && !busy) { clearError(); reset(); el.title.focus(); }
  });

  el.f.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (busy) return;
    const title = el.title.value.trim();
    const content = el.content.value.trim();
    if (!title) {
      showError("Judul tidak boleh kosong.");
      el.title.value = "";
      el.title.focus();
      return;
    }
    const id = el.id.value;
    const ok = await run(async () => {
      await (id ? api("/api/notes/" + encodeURIComponent(id), "PUT", { title, content }) : api("/api/notes", "POST", { title, content }));
      reset();
      await load();
    });
    if (ok) el.title.focus();
  });

  el.list.addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-action]");
    if (!btn || !el.list.contains(btn) || busy) return;
    const id = btn.dataset.id;
    const n = notes.find((x) => String(x.id) === id);
    if (btn.dataset.action === "edit") {
      if (n) { clearError(); startEdit(n); }
    } else if (btn.dataset.action === "delete") {
      if (!confirm("Hapus catatan ini?")) return;
      await run(async () => {
        await api("/api/notes/" + encodeURIComponent(id), "DELETE");
        if (el.id.value === id) reset();
        await load();
      });
    }
  });

  setBusy(true);
  load().catch((e) => showError(e.message)).finally(() => setBusy(false));
})();
