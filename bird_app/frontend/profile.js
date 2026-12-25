// A read-only dossier. Every field is rendered as text, including imported notes.
const $ = (selector) => document.querySelector(selector);
let deps;
let sequence = 0;
let selectedName = "";
let trigger = null;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function configureProfile(services) {
  deps = services;
  const dialog = $("#profile-dialog");
  $("#profile-close").addEventListener("click", () => dialog.close());
  $("#profile-done").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener("close", () => {
    if (dialog.open) return;
    sequence += 1;
    dialog.setAttribute("aria-busy", "false");
    const target = trigger?.isConnected ? trigger : [...document.querySelectorAll("button[data-species-name]")]
      .find((button) => button.dataset.speciesName === selectedName);
    target?.focus?.();
  });
  $("#profile-retry").addEventListener("click", () => loadProfile(selectedName));
  $("#profile-history").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-record-id]");
    if (button) {
      button.focus();
      deps.openRecord(Number(button.dataset.recordId));
    }
  });
}

export async function openProfile(name) {
  if (!deps || $("#profile-dialog").open) return;
  trigger = document.activeElement;
  selectedName = name;
  $("#profile-title").textContent = name;
  $("#profile-dialog").showModal();
  $("#profile-content").scrollTop = 0;
  $("#profile-close").focus();
  await loadProfile(name);
}

async function loadProfile(name) {
  const request = ++sequence;
  $("#profile-body").classList.add("is-hidden");
  $("#profile-error").classList.add("is-hidden");
  $("#profile-loading").classList.remove("is-hidden");
  $("#profile-identity").textContent = "";
  $("#profile-dialog").setAttribute("aria-busy", "true");
  try {
    const data = await deps.callApi("get_species_profile", name);
    if (request !== sequence || !$("#profile-dialog").open) return;
    renderProfile(data);
    $("#profile-body").classList.remove("is-hidden");
  } catch (error) {
    if (request !== sequence || !$("#profile-dialog").open) return;
    $("#profile-error-text").textContent = error.message;
    $("#profile-error").classList.remove("is-hidden");
  } finally {
    if (request === sequence) {
      $("#profile-loading").classList.add("is-hidden");
      $("#profile-dialog").setAttribute("aria-busy", "false");
    }
  }
}

function renderProfile(data) {
  $("#profile-title").textContent = data.species_name;
  $("#profile-identity").textContent = [data.english_name, data.scientific_name].filter(Boolean).join(" · ");
  const summary = data.summary;
  $("#profile-first").textContent = summary.first_date || "日期未知";
  $("#profile-last").textContent = summary.last_date || "日期未知";
  $("#profile-first-place").textContent = summary.first_date ? summary.first_location || "未填写地点" : "没有有效日期的记录";
  $("#profile-last-place").textContent = summary.last_date ? summary.last_location || "未填写地点" : "没有有效日期的记录";
  $("#profile-count").textContent = summary.record_count;
  $("#profile-place-count").textContent = summary.location_count;
  $("#profile-protection").textContent = data.protection.label;
  $("#profile-protection-copy").textContent = data.protection.explanation;
  $("#profile-risk").textContent = data.conservation.label;
  $("#profile-risk-copy").textContent = data.conservation.explanation;
  $("#profile-source").textContent = `资料来源：${data.metadata_source}。等级随附带资料展示，不自动更新。`;
  const warning = $("#profile-date-warning");
  warning.textContent = summary.invalid_date_count
    ? `${summary.invalid_date_count} 次记录的日期无法识别，已计入记录次数，列在历史末尾；首次与最近观察仅使用有效日期。` : "";
  warning.classList.toggle("is-hidden", !summary.invalid_date_count);
  $("#profile-locations").replaceChildren(...data.locations.map((place) => {
    const item = element("li", "profile-place");
    item.append(element("span", "", place.name), element("small", "", `${place.record_count} 次`));
    return item;
  }));
  $("#profile-locations-empty").classList.toggle("is-hidden", data.locations.length > 0);
  $("#profile-history-count").textContent = `共 ${summary.record_count} 次记录，按时间从近到远`;
  $("#profile-history").replaceChildren(...data.records.map((record) => {
    const item = element("li", "profile-visit");
    const heading = element("div", "profile-visit-heading");
    const copy = element("div", "profile-visit-identity");
    copy.append(element("time", "", record.normalized_date || `日期待确认：${record.date || "未填写"}`),
      element("h4", "", record.location || "未填写地点"));
    const view = element("button", "button button-quiet profile-record-link", "查看行程");
    view.type = "button";
    view.dataset.recordId = record.id;
    view.setAttribute("aria-label", `查看 ${record.date} ${record.location} 的行程`);
    heading.append(copy, view);
    item.append(heading);
    if (record.notes) {
      item.append(element("span", "profile-note-label", "行程笔记"), element("p", "profile-note", record.notes));
    } else item.append(element("p", "profile-no-note", "这次行程没有填写笔记。"));
    if (record.equipment) item.append(element("p", "profile-equipment", `器材：${record.equipment}`));
    return item;
  }));
}
