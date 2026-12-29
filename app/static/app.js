"use strict";

const notice = document.getElementById("notice");

function say(text) {
  if (!notice) return;
  notice.textContent = text;
  notice.hidden = !text;
}

async function refreshList() {
  const list = document.getElementById("items");
  if (!list) return;
  const reply = await fetch("/").catch(() => null);
  if (!reply || !reply.ok || reply.redirected) return;
  const page = new DOMParser().parseFromString(await reply.text(), "text/html");
  const fresh = page.getElementById("items");
  if (fresh && fresh.innerHTML !== list.innerHTML) list.replaceWith(fresh);
}

async function sendOutbox() {
  if (document.body.dataset.page === "login") return;
  const waiting = await Outbox.all().catch(() => []);
  if (!waiting.length) {
    if (document.body.dataset.page !== "offline") return;
  } else {
    say("Saving…");
  }
  const result = await Outbox.flush();
  if (result.state === "signed-out") {
    location.href = "/login";
  } else if (result.state === "offline") {
    say("Saved on your phone. It will be sent once the app is reachable.");
  } else {
    say(result.errors.join(" "));
    if (result.state === "sent") await refreshList();
  }
}

const form = document.getElementById("add");
if (form) {
  const files = form.elements.files;
  const button = form.querySelector("button[type=submit]");
  const chosen = document.getElementById("chosen");
  files.addEventListener("change", () => {
    chosen.textContent = [...files.files].map((f) => f.name).join(", ");
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.elements.text.value.trim() && !files.files.length) {
      form.elements.text.focus();
      return;
    }
    button.disabled = true;
    try {
      await Outbox.add(new FormData(form));
      form.reset();
      chosen.textContent = "";
      await sendOutbox();
    } catch {
      say("This could not be saved. Please try again.");
    } finally {
      button.disabled = false;
    }
  });
}

for (const element of document.querySelectorAll("form[data-confirm]")) {
  let sure = false;
  element.addEventListener("submit", (event) => {
    if (sure) return;
    event.preventDefault();
    sure = true;
    element.querySelector("button").textContent = element.dataset.confirm;
  });
}

/* While something is being read, look for the result every few seconds. */
setInterval(async () => {
  if (document.hidden || !document.querySelector("[data-busy]")) return;
  if (document.body.dataset.page === "item") {
    const reply = await fetch(location.href).catch(() => null);
    if (reply && reply.ok && !(await reply.text()).includes("data-busy")) location.reload();
  } else {
    await refreshList();
  }
}, 3000);

/* Offer to install the app; the browser only fires this when it is possible. */
const install = document.getElementById("install");
if (install) {
  let prompt;
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    prompt = event;
    install.hidden = false;
  });
  install.querySelector("button").addEventListener("click", async () => {
    await prompt.prompt();
    install.hidden = true;
  });
}

window.addEventListener("online", sendOutbox);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
sendOutbox();
