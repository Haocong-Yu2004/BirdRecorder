import { configureEditor, openEditor } from "./editor.js";
import { renderChart } from "./chart.js";
import { configureProfile, openProfile } from "./profile.js";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const collator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });
const state = {
  page: "records",
  records: [],
  search: "",
  recordSort: { key: "date", direction: -1 },
  stats: [],
  statsSort: { key: "name", direction: 1 },
  recordsSequence: 0,
  statsSequence: 0,
  toastTimer: 0,
};

export async function callApi(method, ...args) {
  if (!window.pywebview?.api || typeof window.pywebview.api[method] !== "function") {
    throw new Error("本地服务尚未就绪，请稍后重试。");
  }
  const result = await window.pywebview.api[method](...args);
  if (!result || result.ok !== true) {
    throw new Error(result?.error || "操作失败，请重试。");
  }
  return result.data;
}

export function notify(message, kind = "info") {
  const region = $("#toast-region");
  const toast = document.createElement("div");
  toast.className = `toast${kind === "error" ? " kind-error" : ""}`;
  toast.setAttribute("role", kind === "error" ? "alert" : "status");
  toast.textContent = String(message || "操作完成");
  region.replaceChildren(toast);
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => toast.remove(), 4200);
}

function showInlineError(id, message) {
  const region = $(`#${id}`);
  const text = region?.querySelector("span");
  if (!region || !text) return;
  text.textContent = message;
  region.classList.remove("is-hidden");
}

function clearInlineError(id) {
  $(`#${id}`)?.classList.add("is-hidden");
}

function setPage(name) {
  state.page = name;
  const records = name === "records";
  $("#records-page").hidden = !records;
  $("#records-page").classList.toggle("is-current", records);
  $("#stats-page").hidden = records;
  $("#stats-page").classList.toggle("is-current", !records);
  $("#nav-records").classList.toggle("is-active", records);
  $("#nav-stats").classList.toggle("is-active", !records);
  if (!records && !state.stats.length) refreshStatistics();
}

function applyRecordSearch() {
  const needle = state.search.trim().toLocaleLowerCase("zh-CN");
  let rows = state.records.filter((record) => {
    if (!needle) return true;
    return [record.location, ...(record.species_names || [])]
      .some((value) => String(value || "").toLocaleLowerCase("zh-CN").includes(needle));
  });
  const { key, direction } = state.recordSort;
  if (key !== "date") {
    rows = [...rows].sort((a, b) => {
      let left = a[key] || "";
      let right = b[key] || "";
      if (key === "species") {
        left = (a.species_names || []).join("、");
        right = (b.species_names || []).join("、");
      }
      return collator.compare(String(left), String(right)) * direction || Number(a.id) - Number(b.id);
    });
  } else if (direction > 0) {
    rows = [...rows].reverse();
  }
  paintRecordRows(rows);
  $("#records-count-label").textContent = state.search
    ? `筛选出 ${rows.length} 条记录`
    : `共 ${state.records.length} 条记录`;
  $("#records-footer").textContent = state.search
    ? `显示 ${rows.length} / ${state.records.length} 条`
    : `共 ${state.records.length} 条记录`;
  for (const button of $$(".sort-button")) {
    const active = button.dataset.sort === key;
    button.setAttribute("aria-label", `${button.textContent.trim()}${active ? (direction > 0 ? "，升序" : "，降序") : "，点击排序"}`);
    $("span", button).textContent = active ? (direction > 0 ? "↑" : "↓") : "";
  }
}

function addCell(row, className, text, title = "") {
  const cell = document.createElement("td");
  if (className) cell.className = className;
  cell.textContent = String(text ?? "");
  if (title) cell.title = title;
  row.append(cell);
  return cell;
}

function createAction(label, action, className = "") {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `row-action${className ? ` ${className}` : ""}`;
  button.dataset.action = action;
  button.textContent = label;
  return button;
}

function paintRecordRows(records) {
  const body = $("#records-body");
  body.replaceChildren();
  for (const [index, record] of records.entries()) {
    const row = document.createElement("tr");
    row.dataset.id = String(record.id);
    addCell(row, "row-number", index + 1);
    const place = addCell(row, "", "");
    const placeMain = document.createElement("div");
    placeMain.className = "cell-main";
    placeMain.textContent = record.location || "未填写地点";
    placeMain.title = record.location || "";
    place.append(placeMain);
    if (record.notes) {
      const note = document.createElement("div");
      note.className = "cell-meta";
      note.textContent = record.notes;
      note.title = record.notes;
      place.append(note);
    }
    addCell(row, "cell-date", record.date || "日期未知", record.date || "");
    const names = record.species_names || [];
    const birds = addCell(row, "bird-summary", "");
    const count = document.createElement("span");
    count.className = "bird-count";
    count.textContent = String(record.species_count ?? names.length);
    birds.append(count, document.createTextNode(names.join("、") || "鸟种信息缺失"));
    birds.title = names.join("、");
    addCell(row, "equipment-text", record.equipment || "—", record.equipment || "");
    const actions = document.createElement("td");
    actions.className = "action-cell";
    actions.append(
      createAction("查看", "view"),
      createAction("编辑", "edit"),
      createAction("删除", "delete", "delete-action"),
    );
    row.append(actions);
    body.append(row);
  }
  const hasRows = records.length > 0;
  $("#records-table-wrap").classList.toggle("is-hidden", !hasRows);
  $("#records-empty").classList.toggle("is-hidden", hasRows || state.records.length > 0);
  $("#records-empty").querySelector("p").textContent = state.records.length
    ? "没有找到符合条件的记录，试试其他关键词。"
    : "从第一次出发开始，收集你的野外相遇。";
  $("#records-empty h3").textContent = state.records.length ? "没有匹配结果" : "还没有观鸟记录";
  $("#records-empty [data-create-record]").classList.toggle("is-hidden", state.records.length > 0);
}

async function refreshRecords() {
  const sequence = ++state.recordsSequence;
  clearInlineError("records-error");
  try {
    const data = await callApi("list_records");
    if (sequence !== state.recordsSequence) return true;
    state.records = data.records || [];
    $("#summary-species").textContent = Number(data.total_species || 0).toLocaleString("zh-CN");
    $("#summary-last-date").textContent = data.summary?.last_observation_date || "暂无记录";
    $("#summary-days").textContent = Number(data.summary?.watching_days || 0).toLocaleString("zh-CN");
    $("#summary-days").closest(".summary-card").title = data.summary?.first_observation_date
      ? `从 ${data.summary.first_observation_date} 起至今天，包含首日`
      : "添加有效日期的观鸟记录后开始计算";
    $("#nav-record-count").textContent = Number(data.total_records || 0).toLocaleString("zh-CN");
    applyRecordSearch();
    return true;
  } catch (error) {
    if (sequence === state.recordsSequence) {
      showInlineError("records-error", error.message);
      $("#records-count-label").textContent = "载入失败";
    }
    return false;
  }
}

function sortStatistics() {
  const { key, direction } = state.statsSort;
  const rows = [...state.stats].sort((a, b) => {
    const fields = { name: "species_name", count: "record_count", date: "first_date", place: "first_location" };
    const field = fields[key];
    const left = a[field] ?? "";
    const right = b[field] ?? "";
    const compared = key === "count"
      ? Number(left) - Number(right)
      : collator.compare(String(left), String(right));
    return compared * direction;
  });
  const body = $("#stats-body");
  body.replaceChildren();
  for (const item of rows) {
    const tr = document.createElement("tr");
    const nameCell = addCell(tr, "", "");
    const profileButton = document.createElement("button");
    profileButton.type = "button";
    profileButton.className = "species-profile-link";
    profileButton.dataset.speciesName = item.species_name;
    const nameLabel = document.createElement("span");
    nameLabel.className = "species-name-label";
    nameLabel.textContent = item.display_name || item.species_name;
    profileButton.append(nameLabel);
    for (const badge of item.badges || []) {
      const tag = document.createElement("span");
      tag.className = "species-status-tag";
      tag.dataset.kind = badge.kind;
      tag.textContent = badge.text;
      tag.title = badge.title;
      profileButton.append(tag);
    }
    const statusLabel = (item.badges || []).map((badge) => `${badge.kind === "iucn" ? "IUCN " : "国家保护"}${badge.text}`).join("，");
    profileButton.setAttribute("aria-label", `查看 ${item.species_name} 的鸟种档案${statusLabel ? `，${statusLabel}` : ""}`);
    nameCell.append(profileButton);
    addCell(tr, "", Number(item.record_count || 0), String(item.record_count || 0));
    addCell(tr, "", item.first_date || "—", item.first_date || "");
    addCell(tr, "", item.first_location || "—", item.first_location || "");
    body.append(tr);
  }
  $(".stats-table-wrap").classList.toggle("is-hidden", rows.length === 0);
  $("#species-stats-empty").classList.toggle("is-hidden", rows.length > 0);
  for (const button of $$(".stats-sort")) {
    const active = button.dataset.statsSort === key;
    $("span", button).textContent = active ? (direction > 0 ? "↑" : "↓") : "";
  }
}

async function refreshStatistics() {
  const sequence = ++state.statsSequence;
  clearInlineError("stats-error");
  const granularity = $("#granularity").value;
  try {
    const data = await callApi("statistics", granularity);
    if (sequence !== state.statsSequence) return true;
    $("#stat-species").textContent = Number(data.totals.species || 0).toLocaleString("zh-CN");
    $("#stat-records").textContent = Number(data.totals.records || 0).toLocaleString("zh-CN");
    $("#stat-level1").textContent = Number(data.totals.level1 || 0).toLocaleString("zh-CN");
    $("#stat-level2").textContent = Number(data.totals.level2 || 0).toLocaleString("zh-CN");
    state.stats = data.species_stats || [];
    const catalogue = data.catalogue || {};
    $("#checklist-source").textContent = catalogue.source
      ? `名录：${catalogue.source}，${Number(catalogue.species_count || 0).toLocaleString("zh-CN")} 个鸟种名称${catalogue.legacy_added_names ? `（含 ${catalogue.legacy_added_names} 个旧名录补充名称）` : ""}。${catalogue.warning || "历史记录未按分类拆分或合并，保留原有统计口径。"}`
      : "鸟种名称按统一口径合并；无效日期会从时间曲线中略过。";
    sortStatistics();
    renderChart($("#timeline-chart"), data.timeline || {});
    const invalid = data.timeline?.invalid_records || [];
    const warning = $("#timeline-warning");
    warning.textContent = invalid.length
      ? `有 ${invalid.length} 条记录的历史日期无法识别，已计入总量，但未绘制在时间曲线上。`
      : "";
    warning.classList.toggle("is-hidden", invalid.length === 0);
    $("#timeline-subtitle").textContent = data.timeline?.first_date && data.timeline?.last_date
      ? `${data.timeline.first_date} — ${data.timeline.last_date}`
      : "随时间积累的观察";
    return true;
  } catch (error) {
    if (sequence === state.statsSequence) showInlineError("stats-error", error.message);
    return false;
  }
}

export async function refreshAll() {
  const tasks = [refreshRecords()];
  if (state.page === "stats" || state.stats.length) tasks.push(refreshStatistics());
  return (await Promise.all(tasks)).every(Boolean);
}

function confirmAction({ title, copy, accept = "确定", danger = false }) {
  return new Promise((resolve) => {
    const dialog = $("#confirm-dialog");
    const cancel = $("#confirm-cancel");
    const yes = $("#confirm-accept");
    $("#confirm-title").textContent = title;
    $("#confirm-copy").textContent = copy;
    yes.textContent = accept;
    yes.classList.toggle("button-danger", danger);
    yes.classList.toggle("button-primary", !danger);
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      cancel.removeEventListener("click", no);
      yes.removeEventListener("click", ok);
      dialog.removeEventListener("cancel", esc);
      dialog.close();
      resolve(value);
    };
    const no = () => finish(false);
    const ok = () => finish(true);
    const esc = (event) => { event.preventDefault(); finish(false); };
    cancel.addEventListener("click", no);
    yes.addEventListener("click", ok);
    dialog.addEventListener("cancel", esc);
    dialog.showModal();
    cancel.focus();
  });
}

export function confirmUnsaved() {
  return confirmAction({
    title: "放弃尚未保存的修改？",
    copy: "关闭后，本次编辑的内容不会保留。",
    accept: "放弃修改",
    danger: true,
  });
}

async function deleteRecord(recordId) {
  const record = state.records.find((item) => Number(item.id) === Number(recordId));
  if (!record) return;
  const accepted = await confirmAction({
    title: "删除这条记录？",
    copy: `${record.location || "这条观鸟记录"} · ${record.date || "日期未知"}。删除后无法恢复。`,
    accept: "删除记录",
    danger: true,
  });
  if (!accepted) return;
  let reserved = false;
  let deleted = false;
  try {
    await callApi("set_write_active", true);
    reserved = true;
    await callApi("delete_record", Number(recordId));
    deleted = true;
    await callApi("set_write_active", false);
    reserved = false;
    notify("记录已删除。");
    if (!(await refreshAll())) notify("记录已删除，但页面刷新失败，请重试。", "error");
  } catch (error) {
    notify(deleted ? `记录已删除，但后续状态更新失败：${error.message}` : error.message, "error");
  } finally {
    if (reserved) {
      try { await callApi("set_write_active", false); }
      catch (error) { notify(`删除操作结束，但关闭保护未能复位：${error.message}`, "error"); }
    }
  }
}

function attachColumnResize() {
  const colgroup = $("#records-table colgroup");
  for (const handle of $$(".col-resize")) {
    handle.addEventListener("pointerdown", (startEvent) => {
      if (startEvent.button !== 0) return;
      startEvent.preventDefault();
      const th = handle.parentElement;
      const index = [...th.parentElement.children].indexOf(th);
      const cols = [...colgroup.children];
      const table = $("#records-table");
      const widths = cols.map((col) => col.getBoundingClientRect().width);
      for (const [colIndex, col] of cols.entries()) col.style.width = `${widths[colIndex]}px`;
      table.style.width = `${Math.max(table.getBoundingClientRect().width, widths.reduce((a, b) => a + b, 0))}px`;
      const minWidths = [56, 180, 120, 240, 180, 184];
      const startX = startEvent.clientX;
      const startWidth = widths[index];
      handle.classList.add("is-dragging");
      handle.setPointerCapture(startEvent.pointerId);
      const move = (event) => {
        const next = Math.max(minWidths[index] || 100, startWidth + event.clientX - startX);
        cols[index].style.width = `${next}px`;
      };
      const finish = () => {
        handle.classList.remove("is-dragging");
        handle.releasePointerCapture(startEvent.pointerId);
        handle.removeEventListener("pointermove", move);
        handle.removeEventListener("pointerup", finish);
        handle.removeEventListener("pointercancel", finish);
      };
      handle.addEventListener("pointermove", move);
      handle.addEventListener("pointerup", finish);
      handle.addEventListener("pointercancel", finish);
    });
    handle.addEventListener("click", (event) => event.stopPropagation());
    handle.addEventListener("dblclick", (event) => {
      event.stopPropagation();
      const col = colgroup.children[[...handle.parentElement.parentElement.children].indexOf(handle.parentElement)];
      if (col) col.style.width = "";
    });
  }
}

function bindEvents() {
  configureEditor({ callApi, notify, refreshAll, confirmUnsaved });
  configureProfile({ callApi, openRecord: (id) => openEditor(id, true) });
  $("#stats-body").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-species-name]");
    if (button) openProfile(button.dataset.speciesName);
  });
  $("#nav-records").addEventListener("click", () => setPage("records"));
  $("#nav-stats").addEventListener("click", () => setPage("stats"));
  $("#new-record").addEventListener("click", () => openEditor(null, false));
  $("#records-empty [data-create-record]").addEventListener("click", () => openEditor(null, false));
  $("#record-search").addEventListener("input", (event) => {
    state.search = event.target.value;
    applyRecordSearch();
  });
  $("#records-retry").addEventListener("click", refreshRecords);
  $("#stats-retry").addEventListener("click", refreshStatistics);
  $("#granularity").addEventListener("change", refreshStatistics);
  $("#records-body").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    const row = button?.closest("tr[data-id]");
    if (!button || !row) return;
    const id = Number(row.dataset.id);
    if (button.dataset.action === "view") openEditor(id, true);
    if (button.dataset.action === "edit") openEditor(id, false);
    if (button.dataset.action === "delete") deleteRecord(id);
  });
  for (const button of $$(".sort-button")) {
    button.addEventListener("click", () => {
      const key = button.dataset.sort;
      state.recordSort = {
        key,
        direction: state.recordSort.key === key ? -state.recordSort.direction : (key === "date" ? -1 : 1),
      };
      applyRecordSearch();
    });
  }
  for (const button of $$(".stats-sort")) {
    button.addEventListener("click", () => {
      const key = button.dataset.statsSort;
      state.statsSort = { key, direction: state.statsSort.key === key ? -state.statsSort.direction : 1 };
      sortStatistics();
    });
  }
  attachColumnResize();
  // The chart's ResizeObserver handles layout changes without replacing table
  // buttons that may currently own keyboard focus or a dossier's return focus.
}

let appStarted = false;
let startupTimer = 0;

function bridgeReady() {
  return typeof window.pywebview?.api?.list_records === "function";
}

async function start() {
  if (appStarted || !bridgeReady()) return;
  appStarted = true;
  window.clearTimeout(startupTimer);
  $("#startup-error").classList.add("is-hidden");
  bindEvents();
  await refreshRecords();
}

window.addEventListener("pywebviewready", start, { once: true });
if (bridgeReady()) void start();
else startupTimer = window.setTimeout(() => {
  if (bridgeReady()) void start();
  else $("#startup-error").classList.remove("is-hidden");
}, 4500);
