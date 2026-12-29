(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const ACTUATOR_FAN = 1;
  const ACTUATOR_LAMP = 2;
  const METRICS = {
    temp: {
      label: "温度", unit: "°C", color: "#ca622f", decimals: 1, field: "temperature_c",
      threshold: 30, thresholdLabel: "30.0°C", alarmBit: 1,
    },
    hum: {
      label: "湿度", unit: "%RH", color: "#27808e", decimals: 1, field: "humidity_rh",
      threshold: 70, thresholdLabel: "70.0%RH", alarmBit: 2,
    },
    lux: {
      label: "光照", unit: "lx", color: "#9a7318", decimals: 0, field: "light_lux",
      threshold: 100, thresholdLabel: "100 lx", alarmBit: 4,
    },
  };

  const EVENT_RULES = [
    { mask: "alarm_mask", bit: 1, kind: "alarm",
      on: ["温度告警", "越过 30.0°C 告警线"], off: ["温度告警解除", "回落到 28.5°C 以下"] },
    { mask: "alarm_mask", bit: 2, kind: "alarm",
      on: ["湿度告警", "越过 70.0%RH 告警线"], off: ["湿度告警解除", "回落到 65.0%RH 以下"] },
    { mask: "alarm_mask", bit: 4, kind: "alarm",
      on: ["光照告警", "低于 100 lx 下限"], off: ["光照告警解除", "回到 120 lx 以上"] },
    { mask: "fault_mask", bit: 1, kind: "fault",
      on: ["SHT30 读取失败", "温度、湿度暂不可信，数值留空"], off: ["SHT30 恢复", "温度、湿度重新参与判断"] },
    { mask: "fault_mask", bit: 2, kind: "fault",
      on: ["BH1750 读取失败", "光照暂不可信，数值留空"], off: ["BH1750 恢复", "光照重新参与判断"] },
    { mask: "actuator_mask", bit: ACTUATOR_FAN, kind: "control",
      on: ["风扇启动", "温度或湿度告警驱动"], off: ["风扇停止", "告警解除或传感器故障"] },
    { mask: "actuator_mask", bit: ACTUATOR_LAMP, kind: "control",
      on: ["补光灯启动", "光照偏低告警驱动"], off: ["补光灯停止", "告警解除或传感器故障"] },
  ];

  const state = {
    data: null,
    metric: "temp",
    polling: false,
    busy: false,
    hoverIndex: null,
    scenariosSig: {},
  };

  async function requestJson(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) {
      let detail = `${response.status} ${response.statusText}`;
      try {
        const body = await response.json();
        if (body && body.detail) detail = String(body.detail);
      } catch (_) {
        // Keep the HTTP status as fallback context.
      }
      throw new Error(detail);
    }
    return response.json();
  }

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function clearNode(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
  }

  function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
  }

  function formatUptime(ms) {
    if (!isFiniteNumber(ms)) return "—";
    const total = Math.max(0, Math.floor(ms / 1000));
    const minutes = Math.floor(total / 60);
    const seconds = total % 60;
    if (minutes >= 60) return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
    return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  }

  function formatAge(iso) {
    if (!iso) return "—";
    const when = Date.parse(iso);
    if (!Number.isFinite(when)) return "—";
    const age = Math.max(0, Date.now() - when);
    if (age < 1500) return "刚刚更新";
    if (age < 60000) return `${(age / 1000).toFixed(1)} 秒前`;
    return `${Math.floor(age / 60000)} 分钟前`;
  }

  function formatClock(iso) {
    if (!iso) return "—";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "—";
    return date.toLocaleTimeString("zh-CN", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function setBadge(node, text, kind, base) {
    node.textContent = text;
    node.className = `${base}${kind ? " " + kind : ""}`;
  }

  function hexToRgba(hex, alpha) {
    const value = hex.replace("#", "");
    const r = parseInt(value.slice(0, 2), 16);
    const g = parseInt(value.slice(2, 4), 16);
    const b = parseInt(value.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function heroTitleFor(status, alarmMask, faultMask) {
    if (status === "no_data") return "<span>等第一帧</span><br><span>数据到来。</span>";
    if (status === "stale") return "<span>数据停了一下，</span><br><span>先等等看。</span>";
    if (faultMask && alarmMask) return "<span>有告警，</span><br><span>也有读数失灵。</span>";
    if (faultMask === 1 || faultMask === 3) return "<span>温度和湿度，</span><br><span>暂时看不清。</span>";
    if (faultMask === 2) return "<span>光照读数，</span><br><span>暂时看不清。</span>";
    const titles = {
      0: "<span>此刻，环境</span><br><span>刚刚好。</span>",
      1: "<span>屋里有点</span><br><span>暖和。</span>",
      2: "<span>空气有点</span><br><span>潮湿。</span>",
      4: "<span>光线，</span><br><span>暗下来了。</span>",
      3: "<span>空气有点</span><br><span>闷热。</span>",
      5: "<span>又暖，</span><br><span>又有点暗。</span>",
      6: "<span>有点潮，</span><br><span>也有点暗。</span>",
      7: "<span>又暖又湿，</span><br><span>光线也暗了。</span>",
    };
    return titles[alarmMask] || "<span>有几项读数，</span><br><span>越过了告警线。</span>";
  }

  function storyFor(data, status, alarmMask, faultMask) {
    const latest = data.latest;
    const source = data.source || {};
    if (status === "no_data") {
      if (source.mode === "serial") {
        return `正在等 ${source.serial?.port || "串口"} 的第一帧数据。收到合法的 envlab.v1 帧后，这里才会显示读数。`;
      }
      return "主机端已经就绪。收到第一帧 envlab.v1 后，这里会开始显示温度、湿度和光照。";
    }
    if (status === "stale") {
      return "已经超过一段时间没有收到新帧。先别把旧读数当成现在的环境；检查串口连接或模拟数据源。";
    }

    const bits = [];
    if (alarmMask & 1 && isFiniteNumber(latest.temperature_c)) {
      const diff = latest.temperature_c - 30;
      bits.push(`温度 ${latest.temperature_c.toFixed(1)}°C，${diff >= 0 ? "高出" : "距"} 30.0°C 告警线 ${Math.abs(diff).toFixed(1)}°C`);
    }
    if (alarmMask & 2 && isFiniteNumber(latest.humidity_rh)) {
      const diff = latest.humidity_rh - 70;
      bits.push(`湿度 ${latest.humidity_rh.toFixed(1)}%RH，${diff >= 0 ? "高出" : "距"} 70.0%RH 告警线 ${Math.abs(diff).toFixed(1)}%RH`);
    }
    if (alarmMask & 4 && isFiniteNumber(latest.light_lux)) {
      const diff = 100 - latest.light_lux;
      bits.push(`光照 ${Math.round(latest.light_lux)} lx，${diff >= 0 ? "低于" : "距"} 100 lx 下限 ${Math.abs(diff).toFixed(0)} lx`);
    }
    if (alarmMask) bits.push("告警采用回差判定：读数回落到解除线以下才会清除");

    if (faultMask & 1) bits.push("SHT30 读取失败，温度和湿度暂不可信，已留空");
    if (faultMask & 2) bits.push("BH1750 读取失败，光照暂不可信，已留空");
    if (faultMask && (faultMask === 1 || faultMask === 2)) bits.push("另一路仍正常更新");
    if (faultMask) bits.push("故障位会把对应告警清零，避免拿不可信的数据继续报警");

    if (isFiniteNumber(latest.actuator_mask)) {
      const outputs = [];
      if (latest.actuator_mask & ACTUATOR_FAN) outputs.push("风扇");
      if (latest.actuator_mask & ACTUATOR_LAMP) outputs.push("补光灯");
      if (outputs.length) bits.push(`自动控制已请求开启：${outputs.join("、")}`);
    }

    if (bits.length === 0) {
      return "温度、湿度和光照都在告警线内。主机端正在逐帧校验，暂未发现新的异常。";
    }
    return bits.join("。") + "。";
  }

  function derive(data) {
    const latest = data.latest || null;
    const status = data.stale ? "stale" : data.status || "no_data";
    const alarmMask = latest ? latest.alarm_mask || 0 : 0;
    const faultMask = latest ? latest.fault_mask || 0 : 0;
    return { latest, status, alarmMask, faultMask };
  }

  function renderGauge(latest, alarmMask, faultMask, status) {
    const gauge = $("heroGauge");
    const shtFault = Boolean(faultMask & 1) || status === "stale";
    const value = latest ? latest.temperature_c : null;
    const hasValue = isFiniteNumber(value) && !shtFault;
    const tempAlarm = Boolean(alarmMask & 1) && hasValue;
    gauge.classList.toggle("is-alarm", tempAlarm);
    gauge.classList.toggle("is-fault", shtFault);
    $("tempValue").textContent = hasValue ? value.toFixed(1) : "—";
    if (shtFault) setBadge($("tempBadge"), "读取失败", "fault", "gauge-badge");
    else if (!hasValue) setBadge($("tempBadge"), status === "no_data" ? "等待" : "暂无读数", "", "gauge-badge");
    else if (tempAlarm) setBadge($("tempBadge"), "偏高", "alarm", "gauge-badge");
    else setBadge($("tempBadge"), "正常", "", "gauge-badge");

    const percent = hasValue ? clamp((value - 15) / (40 - 15), 0, 1) : 0;
    $("tempArc").style.strokeDasharray = `${(percent * 75).toFixed(2)} 100`;

    let label = "空气温度";
    if (hasValue) label += tempAlarm ? `，偏高，${value.toFixed(1)} 摄氏度` : `，${value.toFixed(1)} 摄氏度`;
    else if (shtFault) label += "，SHT30 读取失败";
    gauge.setAttribute("aria-label", label);
  }

  function renderVital(options) {
    const { vitalId, valueId, badgeId, fillId, value, alarm, fault, status, rangeMin, rangeMax } = options;
    const vital = $(vitalId);
    const hasValue = isFiniteNumber(value) && !fault;
    vital.classList.toggle("is-alarm", Boolean(alarm && hasValue));
    vital.classList.toggle("is-fault", Boolean(fault));
    $(valueId).textContent = hasValue ? value.toFixed(options.decimals) : "—";
    if (fault) setBadge($(badgeId), "读取失败", "fault", "vital-badge");
    else if (!hasValue) setBadge($(badgeId), status === "no_data" ? "等待" : "暂无读数", "", "vital-badge");
    else if (alarm) setBadge($(badgeId), options.alarmText, "alarm", "vital-badge");
    else setBadge($(badgeId), "正常", "", "vital-badge");
    const percent = hasValue ? clamp((value - rangeMin) / (rangeMax - rangeMin), 0, 1) * 100 : 0;
    $(fillId).style.width = `${percent.toFixed(1)}%`;
  }

  function renderControls(latest, faultMask, status) {
    const mask = latest && Number.isInteger(latest.actuator_mask) ? latest.actuator_mask : null;
    const units = [
      { unitId: "fanControl", stateId: "fanState", bit: ACTUATOR_FAN, faultBit: 1 },
      { unitId: "lampControl", stateId: "lampState", bit: ACTUATOR_LAMP, faultBit: 2 },
    ];
    units.forEach((unit) => {
      const node = $(unit.unitId);
      const stateNode = $(unit.stateId);
      const relativeFault = Boolean(faultMask & unit.faultBit);
      const on = mask !== null && Boolean(mask & unit.bit);
      let text = "等待";
      let showOn = false;
      let showFault = false;
      if (status === "stale") {
        text = "未知";
      } else if (status !== "no_data") {
        if (relativeFault) {
          text = "故障关断";
          showFault = true;
        } else if (mask === null) {
          text = "未上报";
        } else if (on) {
          text = "运行中";
          showOn = true;
        } else {
          text = "待机";
        }
      }
      node.classList.toggle("is-on", showOn);
      node.classList.toggle("is-fault", showFault);
      stateNode.textContent = text;
    });
  }

  function drawChart(data) {
    const meta = METRICS[state.metric];
    const canvas = $("mainChart");
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const width = Math.round(rect.width * dpr);
    const height = Math.round(rect.height * dpr);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width;
    const h = rect.height;
    ctx.clearRect(0, 0, w, h);

    const frames = data.timeline || [];
    const values = frames.map((frame) => frame[meta.field]);
    const valid = values.filter(isFiniteNumber);
    const pad = { left: 5, right: 8, top: 16, bottom: 9 };
    const plotW = Math.max(1, w - pad.left - pad.right);
    const plotH = Math.max(1, h - pad.top - pad.bottom);

    // Faint measuring grid: enough reference to read a change, not enough to compete.
    ctx.lineWidth = 1;
    ctx.setLineDash([1, 6]);
    ctx.strokeStyle = "rgba(24,61,47,.11)";
    for (let i = 0; i < 3; i += 1) {
      const y = Math.round(pad.top + (plotH * i) / 2) + .5;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    if (valid.length === 0) {
      ctx.fillStyle = "rgba(82,104,92,.9)";
      ctx.font = '12px "Microsoft YaHei UI", sans-serif';
      ctx.textAlign = "center";
      ctx.fillText("等待第一帧数据", w / 2, h / 2 + 4);
      $("chartHint").textContent = `告警阈值 ${meta.thresholdLabel} · 等待数据`;
      return;
    }

    const activeAlarm = Boolean(data.latest && ((data.latest.alarm_mask || 0) & meta.alarmBit));
    let low = Math.min(...valid);
    let high = Math.max(...valid);
    if (activeAlarm) {
      low = Math.min(low, meta.threshold);
      high = Math.max(high, meta.threshold);
    }
    if (Math.abs(high - low) < 1e-9) {
      high += meta.threshold * .02;
      low -= meta.threshold * .02;
    }
    const margin = (high - low) * .16;
    low -= margin;
    high += margin;
    const span = high - low || 1;
    const xAt = (index) => pad.left + (values.length <= 1 ? plotW / 2 : (index / (values.length - 1)) * plotW);
    const yAt = (value) => pad.top + (1 - (value - low) / span) * plotH;
    const thresholdVisible = meta.threshold >= low && meta.threshold <= high;
    const lastFrame = frames[frames.length - 1];

    if (thresholdVisible) {
      const ty = yAt(meta.threshold);
      ctx.strokeStyle = activeAlarm ? "rgba(166,82,22,.62)" : "rgba(24,61,47,.28)";
      ctx.setLineDash([3, 5]);
      ctx.beginPath();
      ctx.moveTo(0, ty);
      ctx.lineTo(w, ty);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = activeAlarm ? "rgba(142,75,27,.86)" : "rgba(74,99,86,.68)";
      ctx.font = '9px "Cascadia Mono", Consolas, monospace';
      ctx.textAlign = "right";
      ctx.fillText(`阈值 ${meta.thresholdLabel}`, w - 2, Math.max(10, ty - 5));
      $("chartHint").textContent = `虚线 = 告警阈值 ${meta.thresholdLabel}`;
    } else {
      $("chartHint").textContent = `告警阈值 ${meta.thresholdLabel} · 窗口内未触及`;
    }

    // Gaps are meaningful: null (sensor fault) breaks the trace instead of becoming zero.
    const segments = [];
    let current = [];
    values.forEach((value, index) => {
      if (isFiniteNumber(value)) current.push({ x: xAt(index), y: yAt(value), index });
      else if (current.length) {
        segments.push(current);
        current = [];
      }
    });
    if (current.length) segments.push(current);

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, w, h);
    ctx.clip();
    segments.forEach((segment) => {
      if (segment.length <= 1) return;
      const gradient = ctx.createLinearGradient(0, pad.top, 0, h);
      gradient.addColorStop(0, hexToRgba(meta.color, .25));
      gradient.addColorStop(1, hexToRgba(meta.color, 0));
      ctx.beginPath();
      ctx.moveTo(segment[0].x, h - 1);
      segment.forEach((point) => ctx.lineTo(point.x, point.y));
      ctx.lineTo(segment[segment.length - 1].x, h - 1);
      ctx.closePath();
      ctx.fillStyle = gradient;
      ctx.fill();

      ctx.beginPath();
      segment.forEach((point, index) => {
        if (index === 0) ctx.moveTo(point.x, point.y);
        else ctx.lineTo(point.x, point.y);
      });
      ctx.lineWidth = 2;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      ctx.strokeStyle = meta.color;
      ctx.stroke();
    });

    // last valid point for this series
    let lastPoint = null;
    for (let i = values.length - 1; i >= 0; i -= 1) {
      if (isFiniteNumber(values[i])) {
        lastPoint = { x: xAt(i), y: yAt(values[i]) };
        break;
      }
    }
    if (lastPoint) {
      ctx.beginPath();
      ctx.arc(lastPoint.x, lastPoint.y, 4.3, 0, Math.PI * 2);
      ctx.fillStyle = "#f7f4e8";
      ctx.fill();
      ctx.beginPath();
      ctx.arc(lastPoint.x, lastPoint.y, 2.4, 0, Math.PI * 2);
      ctx.fillStyle = meta.color;
      ctx.fill();
    }

    const hover = state.hoverIndex;
    if (Number.isInteger(hover) && hover >= 0 && hover < values.length) {
      const hx = xAt(hover);
      const hyValue = values[hover];
      ctx.strokeStyle = "rgba(24,61,47,.28)";
      ctx.lineWidth = 1;
      ctx.setLineDash([2, 4]);
      ctx.beginPath();
      ctx.moveTo(hx + .5, pad.top - 4);
      ctx.lineTo(hx + .5, h - pad.bottom + 4);
      ctx.stroke();
      ctx.setLineDash([]);
      if (isFiniteNumber(hyValue)) {
        ctx.beginPath();
        ctx.arc(hx, yAt(hyValue), 4, 0, Math.PI * 2);
        ctx.fillStyle = meta.color;
        ctx.fill();
        ctx.beginPath();
        ctx.arc(hx, yAt(hyValue), 7, 0, Math.PI * 2);
        ctx.strokeStyle = meta.color;
        ctx.globalAlpha = .35;
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
    }
    ctx.restore();
  }

  function chartPointFromEvent(event) {
    const canvas = $("mainChart");
    const rect = canvas.getBoundingClientRect();
    const frames = state.data && state.data.timeline ? state.data.timeline : [];
    if (!frames.length || rect.width <= 0) return null;
    const relative = clamp((event.clientX - rect.left - 5) / Math.max(1, rect.width - 13), 0, 1);
    const index = Math.round(relative * (frames.length - 1));
    return { index, x: clamp(event.clientX - rect.left, 70, rect.width - 70) };
  }

  function updateChartTip() {
    const tip = $("chartTip");
    const frames = state.data && state.data.timeline ? state.data.timeline : [];
    const index = state.hoverIndex;
    const meta = METRICS[state.metric];
    if (!Number.isInteger(index) || index < 0 || index >= frames.length) {
      tip.hidden = true;
      return null;
    }
    const frame = frames[index];
    const value = frame[meta.field];
    if (!isFiniteNumber(value)) {
      tip.hidden = true;
      return null;
    }
    tip.hidden = false;
    $("chartTipTime").textContent = `${formatClock(frame.received_at)} · #${String(frame.seq).padStart(4, "0")}`;
    $("chartTipValue").textContent = `${value.toFixed(meta.decimals)} ${meta.unit}`;
    return value;
  }

  function renderTrend(data) {
    const meta = METRICS[state.metric];
    document.querySelectorAll(".metric-tab").forEach((button) => {
      const active = button.dataset.metric === state.metric;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", String(active));
    });
    $("chartLabel").style.setProperty("--chart-color", meta.color);
    $("chartLabel").innerHTML = `<i></i>${meta.label}`;
    $("mainChart").setAttribute("aria-label", `${meta.label}最近 120 帧趋势`);
    const frames = data.timeline || [];
    $("chartStart").textContent = frames.length ? formatClock(frames[0].received_at) : "—";
    $("chartEnd").textContent = frames.length ? formatClock(frames[frames.length - 1].received_at) : "—";
    $("chartSpan").textContent = frames.length ? `${frames.length} 帧窗口` : "最近 120 帧";
    if (state.hoverIndex !== null) {
      const canvas = $("mainChart");
      const tip = $("chartTip");
      const fromTip = $("chartTip").style.left ? parseFloat($("chartTip").style.left) : null;
      if (fromTip !== null) tip.style.left = `${clamp(fromTip, 70, Math.max(70, canvas.getBoundingClientRect().width - 70))}px`;
    }
    drawChart(data);
    if (state.hoverIndex !== null) updateChartTip();
  }

  function buildEvents(frames) {
    const events = [];
    for (let i = 1; i < frames.length; i += 1) {
      const prev = frames[i - 1];
      const curr = frames[i];
      EVENT_RULES.forEach((rule) => {
        const before = (prev[rule.mask] || 0) & rule.bit;
        const after = (curr[rule.mask] || 0) & rule.bit;
        if (!before && after) {
          events.push({ type: rule.kind, title: rule.on[0], detail: rule.on[1], time: formatClock(curr.received_at), order: i });
        } else if (before && !after) {
          events.push({ type: "recover", title: rule.off[0], detail: rule.off[1], time: formatClock(curr.received_at), order: i });
        }
      });
    }
    return events;
  }

  function renderEvents(frames) {
    const list = $("eventList");
    clearNode(list);
    const events = buildEvents(frames || []);
    if (!events.length) {
      const item = make("li", "event-empty", "这段窗口里还没有越过告警线，也没有发生读取失败。");
      list.appendChild(item);
      return;
    }
    events.slice(-4).reverse().forEach((event) => {
      const item = make("li", `event ${event.type}`);
      item.appendChild(make("time", "", event.time));
      item.appendChild(make("span", "event-marker"));
      const copy = make("div", "event-copy");
      copy.appendChild(make("strong", "", event.title));
      copy.appendChild(make("span", "", event.detail));
      item.appendChild(copy);
      list.appendChild(item);
    });
  }

  function renderFrames(frames) {
    const body = $("frameRows");
    clearNode(body);
    if (!frames || frames.length === 0) {
      const row = document.createElement("tr");
      const cell = make("td", "empty-cell", "等待第一帧数据…");
      cell.colSpan = 7;
      row.appendChild(cell);
      body.appendChild(row);
      return;
    }
    frames.slice(-8).reverse().forEach((frame) => {
      const row = document.createElement("tr");
      row.appendChild(make("td", "num", `#${String(frame.seq).padStart(4, "0")}`));
      row.appendChild(make("td", "num", formatUptime(frame.uptime_ms)));
      row.appendChild(make("td", "num", isFiniteNumber(frame.temperature_c) ? `${frame.temperature_c.toFixed(1)} °C` : "—"));
      row.appendChild(make("td", "num", isFiniteNumber(frame.humidity_rh) ? `${frame.humidity_rh.toFixed(1)} %` : "—"));
      row.appendChild(make("td", "num", isFiniteNumber(frame.light_lux) ? `${Math.round(frame.light_lux)} lx` : "—"));
      const outputs = [];
      if (frame.actuator_mask === null || frame.actuator_mask === undefined) {
        outputs.push("—");
      } else {
        if (frame.actuator_mask & ACTUATOR_FAN) outputs.push("风扇");
        if (frame.actuator_mask & ACTUATOR_LAMP) outputs.push("灯");
      }
      row.appendChild(make("td", "num", outputs.length ? outputs.join("+") : "—"));
      let label = "正常";
      let kind = "okay";
      if (frame.fault_mask) {
        label = "故障";
        kind = "fault";
      } else if (frame.alarm_mask) {
        label = "告警";
        kind = "alarm";
      }
      row.appendChild(make("td", `state-cell ${kind}`, label));
      body.appendChild(row);
    });
  }

  function renderChecks(acceptance) {
    const list = $("checkList");
    clearNode(list);
    const verdictNode = $("verdictChip");
    const verdict = acceptance.verdict;
    let verdictText = "INCOMPLETE";
    let verdictClass = "";
    if (verdict === "HARDWARE_EVIDENCE_COMPLETE") {
      verdictText = "EVIDENCE READY";
      verdictClass = "good";
    } else if (verdict === "SIMULATION_ONLY") {
      verdictText = "SIMULATION ONLY";
      verdictClass = "sim";
    }
    verdictNode.textContent = verdictText;
    verdictNode.className = `verdict-chip${verdictClass ? " " + verdictClass : ""}`;
    (acceptance.checks || []).forEach((check) => {
      const row = make("div", `check-row ${check.pass ? "pass" : "fail"}`);
      row.appendChild(make("span", "check-icon", check.pass ? "✓" : "·"));
      row.appendChild(make("span", "", check.label));
      row.appendChild(make("span", "check-detail", check.detail));
      list.appendChild(row);
    });
    $("acceptanceNote").textContent = acceptance.note || "";
  }

  function renderScenarioBars(data) {
    const source = data.source || {};
    const scenarios = source.mode === "simulation" ? source.scenarios || [] : [];
    const footer = document.querySelector(".footer-controls");
    if (footer) footer.hidden = scenarios.length === 0;
    ["scenarioBar", "drawerScenarioBar"].forEach((id) => {
      const bar = $(id);
      if (!bar) return;
      const signature = JSON.stringify([source.mode, source.scenario, scenarios]);
      if (bar.dataset.signature === signature) return;
      bar.dataset.signature = signature;
      clearNode(bar);
      scenarios.forEach((scenario) => {
        const button = make("button", `scenario-btn${scenario.id === source.scenario ? " active" : ""}`, scenario.label);
        button.type = "button";
        button.dataset.scenario = scenario.id;
        button.setAttribute("aria-pressed", String(scenario.id === source.scenario));
        button.disabled = state.busy;
        button.addEventListener("click", () => selectScenario(scenario.id));
        bar.appendChild(button);
      });
    });
  }

  function renderSource(data) {
    const source = data.source || {};
    const latest = data.latest || null;
    const isStale = Boolean(data.stale);
    const badge = $("sourceBadge");
    if (source.mode === "simulation") {
      badge.textContent = isStale ? "SIMULATION · 已暂停" : "SIMULATION · 非板端实测";
      badge.className = "source-badge warn";
    } else {
      const serial = source.serial || {};
      const detectedSim = Boolean(latest && latest.sim);
      if (detectedSim) {
        badge.textContent = "SERIAL · 检出模拟帧";
        badge.className = "source-badge warn";
      } else if (!serial.connected) {
        badge.textContent = "SERIAL · 未连接";
        badge.className = "source-badge bad";
      } else if (isStale) {
        badge.textContent = "SERIAL · 数据超时";
        badge.className = "source-badge warn";
      } else {
        badge.textContent = "SERIAL · 真实串口";
        badge.className = "source-badge ok";
      }
      const drawerSource = $("drawerSource");
      const detectedNote = detectedSim ? " · 当前帧带 sim=true" : "";
      drawerSource.textContent = `真实串口 ${serial.port || "—"} · ${serial.baud || "—"} baud · ${serial.message || "等待串口"}${detectedNote}`;
    }
    if (source.mode === "simulation") {
      $("drawerSource").textContent = `模拟数据源 · 场景「${source.scenario_label || "—"}」 · 仅用于验证主机端，不是板端实测。`;
    }
  }

  function render(data) {
    state.data = data;
    const { latest, status, alarmMask, faultMask } = derive(data);
    renderSource(data);
    document.body.dataset.state = status;

    $("heroTitle").innerHTML = heroTitleFor(status, alarmMask, faultMask);
    $("heroStory").textContent = storyFor(data, status, alarmMask, faultMask);

    const statusMap = {
      no_data: ["等待数据", ""],
      ok: ["运行平稳", "ok"],
      alarm: ["环境告警", "alarm"],
      fault: ["传感器故障", "fault"],
      stale: ["数据超时", "fault"],
    };
    const statusInfo = statusMap[status] || statusMap.no_data;
    $("stateText").textContent = statusInfo[0];
    $("stateDot").className = statusInfo[1];

    if (latest) {
      $("frameInfo").textContent = `第 ${String(latest.seq).padStart(4, "0")} 帧 · ${formatClock(latest.received_at)}`;
      $("updateInfo").textContent = formatAge(latest.received_at);
    } else {
      $("frameInfo").textContent = "第 — 帧";
      $("updateInfo").textContent = "—";
    }

    renderGauge(latest, alarmMask, faultMask, status);
    renderVital({
      vitalId: "humVital", valueId: "humValue", badgeId: "humBadge", fillId: "humFill",
      value: latest ? latest.humidity_rh : null, decimals: 1, alarm: Boolean(alarmMask & 2),
      fault: Boolean(faultMask & 1) || status === "stale", status, rangeMin: 20, rangeMax: 90, alarmText: "偏高",
    });
    renderVital({
      vitalId: "luxVital", valueId: "luxValue", badgeId: "luxBadge", fillId: "luxFill",
      value: latest ? latest.light_lux : null, decimals: 0, alarm: Boolean(alarmMask & 4),
      fault: Boolean(faultMask & 2) || status === "stale", status, rangeMin: 0, rangeMax: 600, alarmText: "偏低",
    });
    renderControls(latest, faultMask, status);

    renderScenarioBars(data);
    renderTrend(data);
    renderEvents(data.timeline || []);
    renderFrames(data.timeline || []);
    const metrics = data.metrics || {};
    $("statFrames").textContent = metrics.frames_total ?? 0;
    $("statMissing").textContent = metrics.missing_frames ?? 0;
    $("statParseErrors").textContent = metrics.parse_errors ?? 0;
    $("statOutOfOrder").textContent = metrics.out_of_order ?? 0;
    $("statFaultFrames").textContent = metrics.fault_frames ?? 0;
    $("statRecoveries").textContent = metrics.fault_recoveries ?? 0;
    renderChecks(data.acceptance || { verdict: "INCOMPLETE", checks: [], note: "" });

    const errors = [];
    if (data.source_error) errors.push(`数据源：${data.source_error}`);
    if (data.last_parse_error) errors.push(`最近协议错误：${data.last_parse_error}`);
    const errorNode = $("errorText");
    errorNode.hidden = errors.length === 0;
    errorNode.textContent = errors.join(" ｜ ");
  }

  async function refresh() {
    if (state.polling) return;
    state.polling = true;
    try {
      const data = await requestJson("/api/state");
      render(data);
    } catch (error) {
      $("sourceBadge").textContent = "主机端离线";
      $("sourceBadge").className = "source-badge bad";
      $("heroStory").textContent = "暂时连不上主机端。请确认调试台仍在运行；页面会自动重试。";
      document.body.dataset.state = "stale";
      $("errorText").hidden = false;
      $("errorText").textContent = `无法连接本机调试台：${error.message}`;
    } finally {
      state.polling = false;
    }
  }

  async function selectScenario(id) {
    if (state.busy) return;
    state.busy = true;
    document.querySelectorAll(".scenario-btn").forEach((button) => { button.disabled = true; });
    try {
      const data = await requestJson("/api/scenario", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: id }),
      });
      state.busy = false;
      state.hoverIndex = null;
      $("chartTip").hidden = true;
      render(data);
    } catch (error) {
      state.busy = false;
      document.querySelectorAll(".scenario-btn").forEach((button) => { button.disabled = false; });
      $("errorText").hidden = false;
      $("errorText").textContent = `切换模拟场景失败：${error.message}`;
    }
  }

  function selectMetric(metric) {
    if (!METRICS[metric] || state.metric === metric) return;
    state.metric = metric;
    state.hoverIndex = null;
    $("chartTip").hidden = true;
    if (state.data) renderTrend(state.data);
  }

  function bindEvents() {
    const dialog = $("detailsDialog");
    const openDetails = $("openDetails");
    if (openDetails && dialog) {
      openDetails.addEventListener("click", () => {
        if (!dialog.open) dialog.showModal();
      });
      document.querySelectorAll("[data-close-details]").forEach((button) => {
        button.addEventListener("click", () => dialog.close());
      });
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
      });
    }

    document.querySelectorAll(".metric-tab").forEach((button) => {
      button.addEventListener("click", () => selectMetric(button.dataset.metric));
    });

    const canvas = $("mainChart");
    if (canvas) {
      canvas.addEventListener("pointermove", (event) => {
        if (!state.data) return;
        const point = chartPointFromEvent(event);
        if (!point) return;
        state.hoverIndex = point.index;
        const value = updateChartTip();
        if (value === null) {
          if (state.data) drawChart(state.data);
          return;
        }
        $("chartTip").style.left = `${point.x}px`;
        drawChart(state.data);
      });
      canvas.addEventListener("pointerleave", () => {
        state.hoverIndex = null;
        $("chartTip").hidden = true;
        if (state.data) drawChart(state.data);
      });
    }
  }

  let resizeTimer = null;
  window.addEventListener("resize", () => {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(() => {
      if (state.data) drawChart(state.data);
    }, 140);
  });

  window.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    refresh();
    window.setInterval(refresh, 700);
  });
})();
