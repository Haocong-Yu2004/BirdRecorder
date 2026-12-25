const $ = (selector, root = document) => root.querySelector(selector);
let deps = null;
const state = {
  isOpen: false,
  recordId: null,
  readOnly: false,
  species: [],
  original: "",
  trigger: null,
  session: 0,
  suggestSequence: 0,
  suggestTimer: 0,
  liferSequence: 0,
  liferTimer: 0,
  highlight: -1,
  saving: false,
  photoBusy: false,
  resolveBusy: false,
};

export function configureEditor(services) {
  deps = services;
  bindEvents();
}

function bindEvents() {
  const dialog = $("#record-dialog");
  $("#record-form").addEventListener("submit", (event) => {
    event.preventDefault();
    saveRecord();
  });
  $("#dialog-close").addEventListener("click", closeEditor);
  $("#cancel-record").addEventListener("click", closeEditor);
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeEditor();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeEditor();
  });
  $("#species-input").addEventListener("input", onSpeciesInput);
  $("#species-input").addEventListener("keydown", onSpeciesKeydown);
  $("#species-add").addEventListener("click", () => addSpecies($("#species-input").value));
  $("#species-candidates").addEventListener("click", (event) => {
    const option = event.target.closest("button[data-name]");
    if (option) addSpecies(option.dataset.name);
  });
  $("#species-list").addEventListener("click", (event) => {
    const remove = event.target.closest("button[data-remove]");
    if (!remove || state.readOnly || state.saving) return;
    state.species.splice(Number(remove.dataset.remove), 1);
    renderSpecies();
  });
  $("#photo-import").addEventListener("click", importPhoto);
  $("#date-input").addEventListener("input", scheduleLiferPreview);
}

function fieldValue(id) {
  return $(`#${id}`).value;
}

function snapshot() {
  return JSON.stringify({
    location: fieldValue("location-input").trim(),
    date: fieldValue("date-input").trim(),
    equipment: fieldValue("equipment-input").trim(),
    notes: fieldValue("notes-input").trim(),
    species: state.species.map(({ id, species_name }) => ({ id: id ?? null, species_name })),
    pendingName: fieldValue("species-input").trim(),
  });
}

function isDirty() {
  return !state.readOnly && snapshot() !== state.original;
}

function showMessage(text, kind = "info") {
  const message = $("#form-message");
  message.textContent = text || "";
  message.className = `form-message${kind === "warn" ? " kind-warn" : kind === "error" ? " kind-error" : ""}`;
  message.classList.toggle("is-hidden", !text);
}

function setBusy(value) {
  state.saving = Boolean(value);
  $("#save-record").disabled = state.saving || state.readOnly;
  $("#species-add").disabled = state.saving || state.readOnly || state.resolveBusy;
  $("#photo-import").disabled = state.saving || state.readOnly || state.photoBusy;
}

function resetForm() {
  $("#record-form").reset();
  $("#species-input").value = "";
  $("#species-candidates").replaceChildren();
  $("#species-candidates").classList.add("is-hidden");
  $("#species-list").replaceChildren();
  $("#form-message").classList.add("is-hidden");
}

export async function openEditor(recordId = null, readOnly = false) {
  if (state.isOpen || !deps) return;
  state.session += 1;
  const session = state.session;
  state.isOpen = true;
  state.recordId = recordId == null ? null : Number(recordId);
  state.readOnly = Boolean(readOnly);
  state.species = [];
  state.trigger = document.activeElement;
  state.saving = false;
  state.resolveBusy = false;
  state.photoBusy = false;
  state.suggestSequence += 1;
  window.clearTimeout(state.suggestTimer);
  resetForm();
  try {
    if (!state.readOnly) await deps.callApi("set_editor_open", true);
    if (session !== state.session) return;
    if (state.recordId != null) {
      const result = await deps.callApi("get_record", state.recordId);
      if (session !== state.session) return;
      const { record, species } = result;
      $("#location-input").value = record.location || "";
      $("#date-input").value = record.date || "";
      $("#equipment-input").value = record.equipment || "";
      $("#notes-input").value = record.notes || "";
      state.species = species || [];
    }
    $("#dialog-title").textContent = state.readOnly
      ? "观鸟记录详情"
      : state.recordId == null ? "新建观鸟记录" : "编辑观鸟记录";
    $("#dialog-subtitle").textContent = state.readOnly
      ? "这次野外相遇的记录。"
      : state.recordId == null ? "记下地点、日期与遇见的鸟类。" : "更新这次野外相遇。";
    $("#dialog-kicker").textContent = state.readOnly ? "FIELD NOTE" : "FIELD JOURNAL";
    for (const id of ["location-input", "date-input", "equipment-input", "notes-input", "species-input"]) {
      $(`#${id}`).disabled = state.readOnly;
    }
    $("#edit-photo-row").classList.toggle("is-hidden", state.readOnly);
    $("#species-entry").classList.toggle("is-hidden", state.readOnly);
    $("#cancel-record").textContent = state.readOnly ? "关闭" : "取消";
    $("#save-record").classList.toggle("is-hidden", state.readOnly);
    $(".required-hint").classList.toggle("is-hidden", state.readOnly);
    // A successful save closes the previous session before its finally block.
    // Reset controls when opening a new session, including after a read-only view.
    setBusy(false);
    renderSpecies();
    state.original = snapshot();
    $("#record-dialog").showModal();
    $(state.readOnly ? "#dialog-close" : "#location-input").focus();
  } catch (error) {
    state.isOpen = false;
    state.session += 1;
    if (!state.readOnly) {
      try { await deps.callApi("set_editor_open", false); } catch { /* keep the original error visible */ }
    }
    deps.notify(error.message, "error");
    state.trigger?.focus?.();
  }
}

async function closeEditor() {
  if (!state.isOpen || state.saving || state.photoBusy) return;
  if (isDirty() && !(await deps.confirmUnsaved())) return;
  const readOnly = state.readOnly;
  state.isOpen = false;
  state.session += 1;
  state.suggestSequence += 1;
  state.liferSequence += 1;
  window.clearTimeout(state.suggestTimer);
  window.clearTimeout(state.liferTimer);
  $("#species-candidates").classList.add("is-hidden");
  try {
    if (!readOnly) await deps.callApi("set_editor_open", false);
    $("#record-dialog").close();
    state.trigger?.focus?.();
  } catch (error) {
    state.isOpen = true;
    deps.notify(error.message, "error");
  }
}

function onSpeciesInput() {
  const query = fieldValue("species-input").trim();
  state.highlight = -1;
  state.suggestSequence += 1;
  const sequence = state.suggestSequence;
  const session = state.session;
  window.clearTimeout(state.suggestTimer);
  if (!query) {
    $("#species-candidates").replaceChildren();
    $("#species-candidates").classList.add("is-hidden");
    return;
  }
  state.suggestTimer = window.setTimeout(async () => {
    try {
      const result = await deps.callApi("suggest_species", query);
      if (sequence !== state.suggestSequence || session !== state.session) return;
    renderCandidates(result.names || [], query, result.warning, result.source, result.sources);
    } catch (error) {
      if (sequence === state.suggestSequence) showMessage(error.message, "error");
    }
  }, 180);
}

function renderCandidates(names, query, warning, source, sources) {
  const container = $("#species-candidates");
  container.replaceChildren();
  if (warning) showMessage(warning, "warn");
  if (!names.length) {
    if (!warning) showMessage(`名录中没有匹配“${query}”的鸟种，可以按输入名称添加。`, "info");
    container.classList.add("is-hidden");
    return;
  }
  showMessage("请选择名录中的鸟种；也可以添加未匹配的名称。", "info");
  for (const name of names) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "candidate-option";
    button.dataset.name = name;
    button.setAttribute("role", "option");
    const main = document.createElement("span");
    main.textContent = name;
    const hint = document.createElement("small");
    hint.textContent = sources?.[name] || source || "鸟类名录";
    button.append(main, hint);
    container.append(button);
  }
  container.classList.remove("is-hidden");
}

function onSpeciesKeydown(event) {
  const options = [...$$("button[data-name]", $("#species-candidates"))];
  if (event.key === "ArrowDown" && options.length) {
    event.preventDefault();
    state.highlight = (state.highlight + 1) % options.length;
    updateHighlighted(options);
  } else if (event.key === "ArrowUp" && options.length) {
    event.preventDefault();
    state.highlight = (state.highlight - 1 + options.length) % options.length;
    updateHighlighted(options);
  } else if (event.key === "Enter") {
    event.preventDefault();
    if (state.highlight >= 0 && options[state.highlight]) addSpecies(options[state.highlight].dataset.name);
    else if (options.length === 1) addSpecies(options[0].dataset.name);
    else addSpecies(fieldValue("species-input"));
  } else if (event.key === "Escape" && !$("#species-candidates").classList.contains("is-hidden")) {
    event.preventDefault();
    $("#species-candidates").classList.add("is-hidden");
  }
}

function updateHighlighted(options) {
  options.forEach((option, index) => {
    option.setAttribute("aria-selected", String(index === state.highlight));
    if (index === state.highlight) option.scrollIntoView({ block: "nearest" });
  });
}

async function addSpecies(rawName) {
  if (state.readOnly || state.saving || state.resolveBusy) return;
  const name = String(rawName || "").replace(/[\s\u3000]+/g, "");
  if (!name) {
    showMessage("请输入鸟种名称。", "warn");
    $("#species-input").focus();
    return;
  }
  const token = ++state.suggestSequence;
  const session = state.session;
  state.resolveBusy = true;
  setBusy(false);
  try {
    const result = await deps.callApi("resolve_species", name, fieldValue("date-input"));
    if (session !== state.session || token !== state.suggestSequence) return;
    const item = result.species;
    if (state.species.some((existing) => existing.key && existing.key === item.key)) {
      showMessage(`「${item.species_name}」已经在这条记录中。`, "warn");
      $("#species-input").select();
      return;
    }
    state.species.push(item);
    $("#species-input").value = "";
    $("#species-candidates").replaceChildren();
    $("#species-candidates").classList.add("is-hidden");
    renderSpecies();
    showMessage(result.warning || `已添加「${item.species_name}」。`, result.warning ? "warn" : "info");
    $("#species-input").focus();
  } catch (error) {
    if (session === state.session) showMessage(error.message, "error");
  } finally {
    state.resolveBusy = false;
    setBusy(false);
  }
}

function renderSpecies() {
  const list = $("#species-list");
  list.replaceChildren();
  const keyed = new Set(state.species.map((item) => item.key).filter(Boolean));
  const uniqueCount = keyed.size;
  $("#species-count").textContent = state.species.length === uniqueCount
    ? `已添加 ${uniqueCount} 种`
    : `已添加 ${uniqueCount} 种（共 ${state.species.length} 条，含重复记录）`;
  for (const [index, item] of state.species.entries()) {
    const card = document.createElement("article");
    card.className = "species-card";
    const main = document.createElement("div");
    main.className = "species-main";
    const title = document.createElement("div");
    title.className = "species-name-line";
    const name = document.createElement("span");
    name.className = "species-name-text";
    name.textContent = item.display_name || item.species_name || "未命名鸟种";
    name.title = item.display_name || item.species_name || "";
    title.append(name);
    if (item.is_lifer) {
      const badge = document.createElement("span");
      badge.className = "species-tag";
      badge.textContent = "加新";
      title.append(badge);
    }
    const keyCount = state.species.filter((entry) => entry.key === item.key).length;
    if (keyCount > 1) {
      const duplicate = document.createElement("span");
      duplicate.className = "species-tag tag-warning";
      duplicate.textContent = "重复";
      title.append(duplicate);
    }
    main.append(title);
    const details = [];
    if (item.english_name) details.push(item.english_name);
    if (item.iucn_status) details.push(`IUCN ${item.iucn_status}`);
    if (item.protection_level && !["-", ""].includes(item.protection_level)) details.push(item.protection_level);
    if (item.matched_name && item.key !== normalizeKey(item.matched_name)) details.push(`名录名：${item.matched_name}`);
    const meta = document.createElement("div");
    meta.className = "species-meta-line";
    if (details.length) {
      for (const detail of details) {
        const span = document.createElement("span");
        span.textContent = detail;
        meta.append(span);
      }
    } else {
      const span = document.createElement("span");
      span.textContent = "名录未匹配，按输入名称记录";
      meta.append(span);
    }
    main.append(meta);
    card.append(main);
    if (!state.readOnly) {
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "remove-species";
      remove.dataset.remove = String(index);
      remove.setAttribute("aria-label", `删除鸟种 ${item.species_name}`);
      const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      icon.setAttribute("aria-hidden", "true");
      const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
      use.setAttribute("href", "#i-trash");
      icon.append(use);
      remove.append(icon);
      card.append(remove);
    }
    list.append(card);
  }
}

function normalizeKey(value) {
  return String(value || "").replace(/[\s\u3000]+/g, "").replaceAll("鷉", "䴘").replaceAll("鸊", "䴙").toLocaleLowerCase("zh-CN");
}

async function importPhoto() {
  if (state.readOnly || state.photoBusy || state.saving) return;
  state.photoBusy = true;
  const session = state.session;
  setBusy(false);
  try {
    const result = await deps.callApi("import_photo");
    if (session !== state.session || result.cancelled) return;
    if (result.date) $("#date-input").value = result.date;
    if (result.equipment) $("#equipment-input").value = result.equipment;
    if (result.warning) showMessage(result.warning, "warn");
    else if (result.date || result.equipment) showMessage("照片信息已填入，可继续补充或修改。", "info");
    if (result.date) scheduleLiferPreview();
  } catch (error) {
    if (session === state.session) showMessage(error.message, "error");
  } finally {
    state.photoBusy = false;
    setBusy(false);
  }
}

function scheduleLiferPreview() {
  if (!state.isOpen || state.readOnly || !state.species.length) return;
  const session = state.session;
  const sequence = ++state.liferSequence;
  const date = fieldValue("date-input");
  window.clearTimeout(state.liferTimer);
  state.liferTimer = window.setTimeout(async () => {
    for (const item of state.species) {
      try {
        const result = await deps.callApi("resolve_species", item.species_name, date);
        if (session !== state.session || sequence !== state.liferSequence) return;
        item.is_lifer = Boolean(result.species.is_lifer);
      } catch { /* the save result remains authoritative */ }
    }
    if (session === state.session && sequence === state.liferSequence) renderSpecies();
  }, 260);
}

async function saveRecord() {
  if (state.readOnly || state.saving || state.photoBusy || state.resolveBusy) return;
  const location = fieldValue("location-input").trim();
  const date = fieldValue("date-input").trim();
  if (!location) {
    showMessage("请输入观鸟地点。", "error");
    $("#location-input").focus();
    return;
  }
  if (!date) {
    showMessage("请输入观鸟日期。", "error");
    $("#date-input").focus();
    return;
  }
  if (!state.species.length && !fieldValue("species-input").trim()) {
    showMessage("请至少添加一种鸟种。", "error");
    $("#species-input").focus();
    return;
  }
  if (fieldValue("species-input").trim()) {
    await addSpecies(fieldValue("species-input"));
    if (state.resolveBusy || fieldValue("species-input").trim()) return;
  }
  const session = state.session;
  const submit = {
    id: state.recordId,
    location,
    date,
    equipment: fieldValue("equipment-input"),
    notes: fieldValue("notes-input"),
    species: state.species.map(({ id, species_name }) => ({ id: id ?? null, species_name })),
  };
  state.saving = true;
  setBusy(true);
  let reserved = false;
  try {
    await deps.callApi("set_write_active", true);
    reserved = true;
    const result = await deps.callApi("save_record", submit);
    const wasCreate = state.recordId == null;
    state.recordId = Number(result.record_id);
    if (session !== state.session) return;
    await deps.callApi("set_write_active", false);
    reserved = false;
    state.saving = false;
    await deps.callApi("set_editor_open", false);
    state.isOpen = false;
    state.session += 1;
    $("#record-dialog").close();
    state.trigger?.focus?.();
    deps.notify(wasCreate ? "观鸟记录已保存。" : "观鸟记录已更新。");
    try {
      const refreshed = await deps.refreshAll();
      if (!refreshed) throw new Error("刷新未完成");
    } catch {
      deps.notify(`记录已保存（编号 ${result.record_id}），但页面刷新失败，请重试。`, "error");
    }
  } catch (error) {
    if (session === state.session) showMessage(error.message, "error");
  } finally {
    if (reserved) {
      try { await deps.callApi("set_write_active", false); }
      catch (error) { deps.notify(`写入操作结束，但关闭保护未能复位：${error.message}`, "error"); }
    }
    if (session === state.session) {
      state.saving = false;
      setBusy(false);
    }
  }
}
