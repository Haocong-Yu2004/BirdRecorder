const SVG_NS = "http://www.w3.org/2000/svg";
const observers = new WeakMap();
const $ = (selector, root = document) => root.querySelector(selector);

function svgNode(name, attributes = {}, text = null) {
  const node = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  if (text !== null) node.textContent = String(text);
  return node;
}

function niceStep(maximum) {
  const raw = Math.max(1, maximum) / 5;
  const power = 10 ** Math.floor(Math.log10(raw));
  const normalized = raw / power;
  const factor = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
  return factor * power;
}

function dateValue(value, index) {
  const parsed = Date.parse(`${value || ""}T00:00:00Z`);
  return Number.isFinite(parsed) ? parsed : index;
}

function measureChartWidth(container) {
  const style = getComputedStyle(container);
  const padding = (Number.parseFloat(style.paddingLeft) || 0)
    + (Number.parseFloat(style.paddingRight) || 0);
  // Use the same integer box for drawing and ResizeObserver comparisons.
  return Math.max(600, Math.floor((container.clientWidth || 808) - padding));
}

function linePath(points, x, y, key) {
  return points.map((point, index) => `${index ? "L" : "M"}${x(point, index)},${y(point[key])}`).join(" ");
}

function createTooltip(container) {
  let tooltip = $(".chart-hovercard", container);
  if (!tooltip) {
    tooltip = document.createElement("div");
    tooltip.className = "chart-hovercard is-hidden";
    tooltip.setAttribute("role", "status");
    tooltip.setAttribute("aria-live", "polite");
    container.append(tooltip);
  }
  return tooltip;
}

function setTooltip(tooltip, point, granularity) {
  const title = document.createElement("strong");
  title.textContent = `日期：${point.label || point.end || "日期未知"}`;
  const first = document.createElement("div");
  const period = granularity === "day"
    ? (point.records > 1 ? "当天" : "当次")
    : ({ month: "当月", quarter: "当季", year: "当年" }[granularity] || "本期");
  first.textContent = `${period}加新：${Number(point.new_species || 0).toLocaleString("zh-CN")} 种`;
  const second = document.createElement("div");
  second.textContent = `累计鸟种：${Number(point.cumulative || 0).toLocaleString("zh-CN")} 种`;
  tooltip.replaceChildren(title, first, second);
  tooltip.classList.remove("is-hidden");
}

function positionTooltip(tooltip, container, clientX, clientY) {
  const box = container.getBoundingClientRect();
  const pointerX = clientX - box.left;
  const pointerY = clientY - box.top;
  const desiredTop = pointerY - tooltip.offsetHeight - 12;
  tooltip.style.left = `${Math.max(8, Math.min(pointerX + 14, container.clientWidth - tooltip.offsetWidth - 8))}px`;
  tooltip.style.top = `${Math.max(8, Math.min(desiredTop >= 8 ? desiredTop : pointerY + 12, container.clientHeight - tooltip.offsetHeight - 8))}px`;
}

function addXAxisLabels(svg, points, x, y, width) {
  const maxLabels = Math.min(7, Math.max(2, Math.floor((width - 84) / 130)), points.length);
  const selected = new Set();
  if (points.length <= maxLabels) {
    points.forEach((_, index) => selected.add(index));
  } else {
    for (let index = 0; index < maxLabels; index += 1) {
      selected.add(Math.round(index * (points.length - 1) / (maxLabels - 1)));
    }
  }
  const createLabel = (index) => {
    const point = points[index];
    return svgNode("text", {
      x: x(point, index), y, class: "chart-axis-label chart-x-label", "text-anchor": index === 0 ? "start" : index === points.length - 1 ? "end" : "middle",
    }, point.label || point.end || "");
  };
  const lastIndex = points.length - 1;
  const last = createLabel(lastIndex);
  svg.append(last);
  const lastLeft = last.getBBox().x;
  let previousRight = Number.NEGATIVE_INFINITY;
  for (const index of selected) {
    if (index === lastIndex) continue;
    const label = createLabel(index);
    svg.append(label);
    const box = label.getBBox();
    if (box.x < previousRight + 14 || box.x + box.width > lastLeft - 14) {
      label.remove();
    } else {
      previousRight = box.x + box.width;
    }
  }
}

function draw(container, timeline) {
  const oldObserver = observers.get(container);
  if (oldObserver) {
    oldObserver.disconnect();
    observers.delete(container);
  }
  container.replaceChildren();
  container.onpointermove = null;
  container.onpointerleave = null;
  const points = Array.isArray(timeline?.points) ? timeline.points : [];
  if (!points.length) {
    const empty = document.createElement("div");
    empty.className = "chart-empty";
    empty.textContent = (timeline?.invalid_records || []).length
      ? "暂无有效日期记录可绘制。"
      : "保存观鸟记录后，这里会显示你的发现趋势。";
    container.append(empty);
    return;
  }

  const tooltip = createTooltip(container);
  const width = measureChartWidth(container);
  const height = 300;
  const left = 61;
  const right = width - 23;
  const top = 23;
  const bottom = height - 46;
  const plotWidth = Math.max(1, right - left);
  const plotHeight = Math.max(1, bottom - top);
  const maximum = points.reduce((largest, item) => Math.max(
    largest,
    Number(item.new_species) || 0,
    Number(item.cumulative) || 0,
  ), 0);
  const step = niceStep(maximum);
  const maxY = Math.max(step, Math.ceil(maximum / step) * step);
  const xValues = points.map((point, index) => dateValue(point.end, index));
  const minX = xValues.reduce((minimum, value) => Math.min(minimum, value), Number.POSITIVE_INFINITY);
  const maxX = xValues.reduce((maximumValue, value) => Math.max(maximumValue, value), Number.NEGATIVE_INFINITY);
  const x = (point, index = 0) => maxX === minX
    ? left + plotWidth / 2
    : left + ((xValues[index] - minX) / (maxX - minX)) * plotWidth;
  const y = (value) => bottom - ((Number(value) || 0) / maxY) * plotHeight;

  const svg = svgNode("svg", {
    class: "chart-svg",
    viewBox: `0 0 ${width} ${height}`,
    preserveAspectRatio: "none",
    role: "group",
    "aria-label": `共 ${points.length} 个时间点；可用 Tab 浏览各点的新增和累计鸟种数。`,
  });
  const defs = svgNode("defs");
  const gradient = svgNode("linearGradient", { id: "chart-area-fill", x1: "0", x2: "0", y1: "0", y2: "1" });
  gradient.append(
    svgNode("stop", { offset: "0%", "stop-color": "#84b592", "stop-opacity": ".27" }),
    svgNode("stop", { offset: "100%", "stop-color": "#84b592", "stop-opacity": ".015" }),
  );
  defs.append(gradient);
  svg.append(defs);

  for (let tick = 0; tick <= maxY; tick += step) {
    const tickY = y(tick);
    svg.append(svgNode("line", { x1: left, y1: tickY, x2: right, y2: tickY, class: "chart-grid-line" }));
    svg.append(svgNode("text", {
      x: left - 11, y: tickY + 4, class: "chart-axis-label", "text-anchor": "end",
    }, Number(tick).toLocaleString("zh-CN")));
  }

  const totalPath = linePath(points, x, y, "cumulative");
  const areaPath = `${totalPath} L ${x(points.at(-1), points.length - 1)},${bottom} L ${x(points[0], 0)},${bottom} Z`;
  svg.append(svgNode("path", { d: areaPath, class: "chart-area", fill: "url(#chart-area-fill)" }));
  const positions = points.map((point, index) => x(point, index));
  points.forEach((point, index) => {
    const previousGap = index ? positions[index] - positions[index - 1] : Number.POSITIVE_INFINITY;
    const nextGap = index < points.length - 1 ? positions[index + 1] - positions[index] : Number.POSITIVE_INFINITY;
    const barWidth = Math.min(24, Math.max(2, Math.min(previousGap, nextGap) * .55));
    const value = Math.max(0, Number(point.new_species) || 0);
    svg.append(svgNode("rect", {
      x: Math.max(left, Math.min(right - barWidth, positions[index] - barWidth / 2)),
      y: y(value), width: barWidth, height: bottom - y(value), rx: 1,
      class: "chart-bar", "data-new-species": value,
    }));
  });
  svg.append(svgNode("path", { d: totalPath, class: "chart-line-total" }));

  points.forEach((point, index) => {
      const value = Number(point.cumulative) || 0;
      const circle = svgNode("circle", {
        cx: x(point, index), cy: y(value), r: points.length === 1 ? 5 : 3.5,
        class: "chart-point chart-point-total", tabindex: "0", role: "img",
        "aria-label": `${point.label || point.end || "日期未知"}，本期加新 ${Number(point.new_species) || 0} 种，累计 ${value} 种`,
      });
      circle.addEventListener("focus", () => {
        setTooltip(tooltip, point, timeline.granularity);
        const box = circle.getBoundingClientRect();
        positionTooltip(tooltip, container, box.left + box.width / 2, box.top);
      });
      circle.addEventListener("blur", () => tooltip.classList.add("is-hidden"));
      svg.append(circle);
  });

  // Match the old chart: hovering above a point in its x column shows details.
  container.onpointermove = (event) => {
    const box = svg.getBoundingClientRect();
    const pointerX = (event.clientX - box.left) * width / box.width;
    const pointerY = (event.clientY - box.top) * height / box.height;
    if (pointerY < top - 5 || pointerY > bottom + 5) {
      tooltip.classList.add("is-hidden");
      return;
    }
    let nearest = 0;
    positions.forEach((position, index) => {
      if (Math.abs(position - pointerX) < Math.abs(positions[nearest] - pointerX)) nearest = index;
    });
    const tolerance = timeline.granularity === "day" ? 30 : Math.max(16, plotWidth / points.length / 2);
    if (Math.abs(positions[nearest] - pointerX) > tolerance) {
      tooltip.classList.add("is-hidden");
      return;
    }
    setTooltip(tooltip, points[nearest], timeline.granularity);
    positionTooltip(tooltip, container, event.clientX, event.clientY);
  };
  container.onpointerleave = () => tooltip.classList.add("is-hidden");

  container.append(svg, tooltip);
  // The SVG must be attached before measuring text for collision avoidance.
  addXAxisLabels(svg, points, x, height - 13, width);
  if (typeof ResizeObserver === "function") {
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry?.contentRect.width > 0 && measureChartWidth(container) !== width) draw(container, timeline);
    });
    observer.observe(container);
    observers.set(container, observer);
  }
}

export function renderChart(container, timeline) {
  if (!(container instanceof Element)) return;
  draw(container, timeline || {});
}
