// Injected into the job page when the user clicks "Fill this page's form".
// Fills empty fields it recognises, attaches the CV to a file input, and highlights
// the submit button. It NEVER clicks submit.
window.__seamanFill = (p, cvB64) => {
  const [first, ...rest] = (p.name || "").split(" ");
  const st = p.sea_time_years || {};
  const about =
    `Experienced Bosun from Pakistan with ${st.bosun_total} years of sea time as Bosun ` +
    `(${st.bosun_bulk_carrier} years on bulk carriers, ${st.bosun_container} years on container ships) ` +
    `and ${st.ab_supplier} years as Able Seaman. Holds STCW basic safety courses, Advanced Fire Fighting, ` +
    `Watchkeeping II/4 and II/5. Looking for Bosun positions on bulk carriers, container or general cargo ships.`;

  // [regex on label/name/placeholder, value]. Order matters: first match wins.
  const rules = [
    [/first.?name|given.?name/i, first],
    [/last.?name|sur.?name|family.?name/i, rest.join(" ")],
    [/full.?name|^name$|your.?name|candidate.?name/i, p.name],
    [/e-?mail/i, p.contact_email],
    [/phone|mobile|whats.?app|contact.?no|tel/i, p.contact_phone],
    [/nationality|citizenship/i, p.nationality],
    [/rank|position|job.?title|designation/i, p.current_rank],
    [/vessel.?type|ship.?type/i, (p.vessel_types || []).join(", ")],
    [/experience.*year|years.*experience|sea.?time/i, String(st.all_ranks_total || "")],
    [/about|summary|cover|message|motivation|comment/i, about],
  ];
  // Never touch these, even if a rule matches.
  const forbidden = /passport|cnic|national.?id|id.?number|birth|dob|password|bank|iban|card|cvv|salary.?expect/i;

  const labelOf = (el) => {
    const parts = [el.name, el.id, el.placeholder, el.getAttribute("aria-label"), el.title];
    if (el.id) {
      const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (l) parts.push(l.textContent);
    }
    const wrap = el.closest("label");
    if (wrap) parts.push(wrap.textContent);
    return parts.filter(Boolean).join(" ").trim();
  };

  const setValue = (el, value) => {
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value); // works with React/Vue forms
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.style.outline = "2px solid #1a7f4b";
  };

  let filled = 0;
  const fields = document.querySelectorAll(
    'input:not([type=hidden]):not([type=file]):not([type=checkbox]):not([type=radio]):not([type=submit]), textarea'
  );
  for (const el of fields) {
    if (el.disabled || el.readOnly || el.value) continue;
    const label = labelOf(el);
    if (!label || forbidden.test(label)) continue;
    const rule = rules.find(([re]) => re.test(label));
    if (rule && rule[1]) { setValue(el, rule[1]); filled++; }
  }

  // Selects: pick the option that contains the wanted text.
  for (const sel of document.querySelectorAll("select")) {
    const label = labelOf(sel);
    if (!label || forbidden.test(label) || sel.value) continue;
    const rule = rules.find(([re]) => re.test(label));
    if (!rule || !rule[1]) continue;
    const opt = [...sel.options].find((o) => o.text.toLowerCase().includes(String(rule[1]).toLowerCase()));
    if (opt) { sel.value = opt.value; sel.dispatchEvent(new Event("change", { bubbles: true })); filled++; }
  }

  // CV upload
  let cv = false;
  const files = [...document.querySelectorAll("input[type=file]")];
  const fileInput = files.find((f) => /cv|resume|curriculum/i.test(labelOf(f)))
    || (files.length === 1 ? files[0] : null); // never guess between several upload boxes (e.g. passport)
  if (fileInput && cvB64) {
    const bytes = Uint8Array.from(atob(cvB64), (c) => c.charCodeAt(0));
    const dt = new DataTransfer();
    dt.items.add(new File([bytes], "Muhammad_Rafiq_CV.pdf", { type: "application/pdf" }));
    fileInput.files = dt.files;
    fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    cv = true;
  }

  // Highlight (do not click) the submit button.
  const submit = [...document.querySelectorAll("button, input[type=submit]")]
    .find((b) => /apply|submit|send/i.test(b.textContent || b.value || ""));
  if (submit) {
    submit.style.outline = "3px solid #e0a100";
    submit.scrollIntoView({ block: "center" });
  }
  return { filled, cv };
};
