const SERVER = "http://127.0.0.1:8000";
const $ = (id) => document.getElementById(id);
let data = null;

async function init() {
  try {
    const r = await fetch(`${SERVER}/api/autofill`);
    if (!r.ok) throw new Error();
    data = await r.json();
    $("status").textContent = data.cover_for
      ? `Profile loaded. Cover note is for: ${data.cover_for}. Open another job's Apply kit to switch.`
      : "Profile loaded. Open a job's Apply kit first if you want its cover note filled in.";
    $("fill").disabled = false;
  } catch {
    $("status").innerHTML = "";
    $("status").append("Can't reach the job hunt app. Run start.bat, then reopen this popup.");
    $("status").className = "warn";
  }
}

$("fill").addEventListener("click", async () => {
  $("fill").disabled = true;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id, allFrames: true }, func: fillPage, args: [data],
    });
    const filled = results.flatMap((r) => (r.result && r.result.filled) || []);
    const manual = [...new Set(results.flatMap((r) => (r.result && r.result.manual) || []))];
    let msg = filled.length ? `Filled ${filled.length} field${filled.length > 1 ? "s" : ""}: ${[...new Set(filled)].join(", ")}.` : "No matching empty fields found on this page.";
    if (manual.length) msg += `\n\nFill these yourself: ${manual.slice(0, 12).join("; ")}`;
    $("out").textContent = msg;
  } catch (e) {
    $("out").textContent = `Couldn't fill this page: ${e.message}. If the form sits inside a frame from another site, open the form's own page and try again.`;
  } finally {
    $("fill").disabled = false;
  }
});

/* Runs inside the job site's page. Must be self-contained. */
function fillPage(d) {
  const RULES = [
    [/\b(first|given)[\s_-]*name\b|^fname$/i, "first_name"],
    [/\b(last|family|sur)[\s_-]*name\b|surname|^lname$/i, "last_name"],
    [/\bfull[\s_-]*name\b|\byour name\b|^name$|candidate name|applicant name/i, "full_name"],
    [/e-?mail/i, "email"],
    [/phone|mobile|contact number|telephone|whatsapp/i, "phone"],
    [/linked\s*in/i, "linkedin"],
    [/git\s*hub/i, "github"],
    [/portfolio|personal (web)?site|website|blog/i, "portfolio"],
    [/current (location|city)|^city$|\bcity\b/i, "city"],
    [/\bstate\b|province/i, "state"],
    [/\bcountry\b/i, "country"],
    [/\blocation\b|where are you based|address/i, "location"],
    [/college|university|school|institut/i, "school"],
    [/field of study|major|speciali[sz]ation|branch|discipline/i, "field"],
    [/degree|qualification/i, "degree"],
    [/graduat\w* (year|date)|year of (passing|graduation)|passing year|batch/i, "grad_year"],
    [/cgpa|\bgpa\b|percentage|grade/i, "cgpa"],
    [/current (company|employer|organi[sz]ation)|most recent (company|employer)/i, "current_company"],
    [/current (title|role|designation|position)|job title/i, "current_title"],
    [/(total|years of|relevant) (work )?experience|experience \(years\)|years experience/i, "total_experience"],
    [/current (ctc|salary|compensation|package)/i, "current_ctc"],
    [/expected (ctc|salary|compensation|package)|salary expectation|desired (salary|pay)/i, "expected_ctc"],
    [/notice period|when can you (start|join)|joining date|earliest start|availability to (start|join)/i, "notice_period"],
    [/relocat/i, "relocate"],
    [/authori[sz]ed to work|work authori[sz]ation|right to work/i, "work_auth"],
    [/cover letter|why (do )?you want|why .*(us|company|role|join)|motivation|additional information|message to (the )?(hiring|recruit)/i, "cover_letter"],
    [/headline/i, "headline"],
    [/summary|about (you|yourself)|tell us about/i, "summary"],
    [/\bskills?\b/i, "skills_csv"],
  ];
  const AUTOCOMPLETE = { "given-name": "first_name", "family-name": "last_name", name: "full_name", email: "email", tel: "phone",
    "tel-national": "phone_national", "address-level2": "city", "address-level1": "state", "country-name": "country",
    country: "country", organization: "current_company", "organization-title": "current_title", url: "portfolio" };
  const LABELS = { first_name: "First name", last_name: "Last name", full_name: "Name", email: "Email", phone: "Phone", linkedin: "LinkedIn",
    github: "GitHub", portfolio: "Website", city: "City", state: "State", country: "Country", location: "Location", school: "College",
    field: "Field of study", degree: "Degree", grad_year: "Graduation year", cgpa: "CGPA", current_company: "Current company",
    current_title: "Current title", total_experience: "Experience", current_ctc: "Current CTC", expected_ctc: "Expected CTC",
    notice_period: "Notice period", relocate: "Relocation", work_auth: "Work authorization", cover_letter: "Cover letter",
    headline: "Headline", summary: "Summary", skills_csv: "Skills", phone_national: "Phone" };

  const text = (el) => (el ? (el.innerText || el.textContent || "") : "").replace(/\s+/g, " ").trim();
  function describe(el) {
    const parts = [];
    if (el.labels) for (const l of el.labels) parts.push(text(l));
    const lb = el.getAttribute("aria-labelledby");
    if (lb) for (const id of lb.split(/\s+/)) parts.push(text(document.getElementById(id)));
    parts.push(el.getAttribute("aria-label") || "", el.placeholder || "", el.name || "", el.id || "");
    const wrap = el.closest("label, .field, .form-group, .application-question, [class*='question'], [class*='field'], li, fieldset");
    if (wrap) { const t = text(wrap.querySelector("label, legend, .label, [class*='label']") || wrap); parts.push(t.slice(0, 160)); }
    return parts.filter(Boolean).join(" | ");
  }
  function visible(el) {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
  }
  function setValue(el, val) {
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : el.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, val);   // works with React-controlled inputs
    for (const t of ["input", "change", "blur"]) el.dispatchEvent(new Event(t, { bubbles: true }));
  }
  function pickOption(sel, val) {
    const v = String(val).toLowerCase();
    const opts = [...sel.options].filter((o) => o.value !== "");
    const o = opts.find((o) => o.text.trim().toLowerCase() === v) || opts.find((o) => o.text.toLowerCase().includes(v)) ||
      opts.find((o) => v.includes(o.text.trim().toLowerCase()) && o.text.trim().length > 2);
    if (!o) return false;
    setValue(sel, o.value);
    return true;
  }

  const filled = [], manual = [];
  const fields = document.querySelectorAll("input, textarea, select");
  for (const el of fields) {
    const type = (el.type || "").toLowerCase();
    if (["hidden", "submit", "button", "reset", "image", "password", "search"].includes(type) || el.disabled || el.readOnly || !visible(el)) continue;
    const desc = describe(el);
    if (type === "file") { if (/resume|cv/i.test(desc)) manual.push("Resume upload"); continue; }
    if (type === "checkbox" || type === "radio") {
      if (el.required && !manual.includes(desc.split("|")[0])) manual.push(desc.split("|")[0].slice(0, 60));
      continue;
    }
    if (el.tagName !== "SELECT" && el.value && el.value.trim()) continue;   // never overwrite what's there
    if (el.tagName === "SELECT" && el.selectedIndex > 0) continue;
    let key = AUTOCOMPLETE[(el.getAttribute("autocomplete") || "").toLowerCase()];
    if (!key) for (const [rx, k] of RULES) if (rx.test(desc)) { key = k; break; }
    if (type === "tel" && (!key || key === "phone")) key = d.phone_national && /\+91|country code/i.test(desc) ? "phone_national" : "phone";
    if (type === "email") key = "email";
    if (type === "url" && !key) key = "portfolio";
    if (key === "cover_letter" && el.tagName !== "TEXTAREA") key = null;
    const val = key ? d[key] : "";
    if (!val) { if (el.required || el.getAttribute("aria-required") === "true") manual.push(desc.split("|")[0].slice(0, 60) || "Required field"); continue; }
    if (el.tagName === "SELECT") { if (pickOption(el, val)) filled.push(LABELS[key]); else manual.push(LABELS[key]); continue; }
    setValue(el, val);
    el.style.outline = "2px solid #0d7a63";
    filled.push(LABELS[key] || key);
  }
  return { filled, manual: manual.filter(Boolean) };
}

init();
