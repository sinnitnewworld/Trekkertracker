/* Partner form: checks the fields, sends them to contact.php, and shows the result.
   If the server can't take the message (for example on a static preview), it offers
   to open the visitor's email app with the message already written. */
(() => {
  "use strict";
  const TO = "hello@trekkertracker.com";
  const form = document.getElementById("partnerForm"), msg = document.getElementById("formMsg");
  document.getElementById("f-t").value = Date.now();

  const say = (text, kind) => { msg.textContent = ""; msg.className = "form-msg " + (kind || ""); if (typeof text === "string") msg.textContent = text; else msg.appendChild(text); };

  function invalid() {
    for (const el of form.querySelectorAll("[required]")) {
      const ok = el.type === "checkbox" ? el.checked : el.value.trim() !== "" && el.checkValidity();
      el.toggleAttribute("aria-invalid", !ok);
      if (!ok) return el;
    }
    return null;
  }

  function mailtoFallback(data) {
    const body = `Name: ${data.get("name")}\nOrganisation: ${data.get("organisation")}\nYou are: ${data.get("type")}\nPhone: ${data.get("phone") || "-"}\n\n${data.get("message")}`;
    const a = document.createElement("a");
    a.href = `mailto:${TO}?subject=${encodeURIComponent("Partnering with Trekker Tracker: " + data.get("organisation"))}&body=${encodeURIComponent(body)}`;
    a.textContent = "Open your email app with your message ready";
    const p = document.createElement("span");
    p.append("We couldn't send this from the page just now. ", a, `, or write to ${TO}.`);
    return p;
  }

  form.addEventListener("submit", async e => {
    e.preventDefault();
    const bad = invalid();
    if (bad) { say(bad.type === "checkbox" ? "Please tick the box so we can reply to you." : "Please fill in the highlighted field.", "err"); bad.focus(); return; }
    const data = new FormData(form), btn = form.querySelector("button");
    btn.disabled = true; say("Sending…");
    try {
      const r = await fetch(form.action, { method: "POST", body: data, headers: { Accept: "application/json" } });
      const j = r.ok ? await r.json().catch(() => null) : null;
      if (j && j.ok) { form.reset(); form.classList.add("sent"); say("Thank you. Your message is on its way, and we'll reply soon.", "ok"); return; }
      if (j && j.error) { say(j.error, "err"); return; }
      say(mailtoFallback(data), "err");
    } catch { say(mailtoFallback(data), "err"); }
    finally { btn.disabled = false; }
  });
})();
