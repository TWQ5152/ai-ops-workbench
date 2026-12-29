/* 单均监控工作台 · Demo 前端（纯静态，无依赖；数据来自 window.DJ_DEMO） */
(function () {
  "use strict";

  var D = window.DJ_DEMO;
  var $ = function (id) { return document.getElementById(id); };
  if (!D) {
    document.body.innerHTML = '<div class="empty">未找到演示数据，请先运行 <code>python mock/make_mock.py &amp;&amp; python pipeline/run_daily.py</code></div>';
    return;
  }

  var META = D.meta, K = D.kpis, ST = D.stations;
  var TIER_ORDER = { red: 0, yellow: 1, blue: 2, ok: 3 };
  var TIER_CLS = { red: "b-red", yellow: "b-yellow", blue: "b-blue", ok: "b-ok" };
  var state = { tier: "all", q: "", owner: "all", sort: "gap", sel: ST.length ? ST[0].name : null, limit: 120 };

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); }
  function n0(x) { return Math.round(x).toLocaleString("zh-CN"); }
  function n1(x) { return (Math.round(x * 10) / 10).toFixed(1); }
  function n2(x) { return (Math.round(x * 100) / 100).toFixed(2); }
  function signed(x, d) { return (x > 0 ? "+" : "") + x.toFixed(d == null ? 2 : d); }
  function pct(x, d) { return signed(x * 100, d == null ? 1 : d) + "%"; }
  function money(x) { return (x < 0 ? "-" : "") + "¥" + n0(Math.abs(x)); }
  function cls(x) { return x < 0 ? "neg" : x > 0 ? "pos" : "muted"; }

  /* ---------------------------------------------------------------- 顶栏 / KPI */
  function renderHeader() {
    $("asof").textContent = "数据截至 " + META.periodEnd + " · 本年第 " + META.daysElapsed + "/" + META.daysInMonth + " 天";
    $("notice").textContent = META.notice + " 面板为纯静态页，由 pipeline 产出的数据包直接驱动。";
    $("footer").innerHTML = "ai-ops-workbench · 脱敏演示版 · 公式：单均 = 毛利 ÷ 订单；预期单均 = 上月单均 + " + META.b + " × 价差变化 · <a href=\"https://github.com/TWQ5152/ai-ops-workbench\" target=\"_blank\" rel=\"noopener\">GitHub 仓库</a>";
  }

  function kpiCard(item) {
    return '<div class="kpi ' + (item.tone || "") + '">' +
      '<div class="lab"><span>' + esc(item.label) + '</span></div>' +
      '<div class="val num">' + esc(item.value) + '</div>' +
      '<div class="sub">' + item.sub + '</div></div>';
  }

  function renderKpis() {
    var c = K.counts;
    var cards = [
      { label: "在管站点", value: n0(K.stations), sub: "重点站口径 · 全部纳入，不按价差方向筛" },
      { label: "待处理（红 + 黄）", value: n0(K.pending), tone: "red", sub: "红 " + c.red + " · 黄 " + c.yellow + " · 蓝（观察）" + c.blue },
      { label: "达标率", value: n1(c.ok / K.stations * 100) + "%", tone: "grn", sub: "本月单均 ≥ 预期单均 · " + c.ok + " 站" },
      { label: "责任缺口（只算负向）", value: money(K.gapTotal), tone: "red", sub: "红黄站、未与超额站相抵" },
      { label: "全池单均 / 预期", value: n2(K.avg), tone: "pri", sub: "预期 " + n2(K.expectedAvg) + " 元/单 · 订单加权" }
    ];
    $("kpis").innerHTML = cards.map(kpiCard).join("");
  }

  /* ---------------------------------------------------------------- 筛选 */
  function filtered() {
    var q = state.q.trim().toLowerCase();
    var out = ST.filter(function (s) {
      if (state.tier !== "all" && s.tier !== state.tier) return false;
      if (state.owner !== "all" && s.owner !== state.owner) return false;
      if (q && (s.name + s.owner + s.region).toLowerCase().indexOf(q) < 0) return false;
      return true;
    });
    if (state.sort === "dev") out.sort(function (a, b) { return a.devPct - b.devPct; });
    else if (state.sort === "impact") out.sort(function (a, b) { return a.monthImpact - b.monthImpact; });
    else if (state.sort === "name") out.sort(function (a, b) { return a.name.localeCompare(b.name, "zh"); });
    else out.sort(function (a, b) { return (TIER_ORDER[a.tier] - TIER_ORDER[b.tier]) || (a.gap - b.gap); });
    return out;
  }

  function renderChips() {
    var counts = { all: ST.length, red: K.counts.red, yellow: K.counts.yellow, blue: K.counts.blue, ok: K.counts.ok };
    var defs = [["all", "全部"], ["red", "红"], ["yellow", "黄"], ["blue", "蓝（观察）"], ["ok", "达标"]];
    $("tierChips").innerHTML = defs.map(function (d) {
      var clsName = d[0] === "all" ? "" : " t-" + d[0];
      return '<button class="chip' + clsName + (state.tier === d[0] ? " on" : "") + '" data-tier="' + d[0] + '">' +
        d[1] + '<b class="num">' + counts[d[0]] + '</b></button>';
    }).join("");
  }

  function renderOwnerOptions() {
    var sel = $("ownerSel");
    sel.innerHTML = '<option value="all">全部商务</option>' + D.groups.map(function (g) {
      return '<option value="' + esc(g.owner) + '">' + esc(g.owner) + '（待处理 ' + g.pending + '）</option>';
    }).join("");
  }

  /* ---------------------------------------------------------------- 表格 */
  function rowHtml(s) {
    var dsp = s.dSpread;
    return '<tr data-name="' + esc(s.name) + '"' + (state.sel === s.name ? ' class="sel"' : "") + '>' +
      '<td><span class="stname">' + esc(s.name) + '</span></td>' +
      '<td class="muted hide-sm">' + esc(s.region) + '</td>' +
      '<td>' + esc(s.owner) + '</td>' +
      '<td class="r num">' + n2(s.avg) + '</td>' +
      '<td class="r num muted">' + n2(s.expected) + '</td>' +
      '<td class="r num ' + cls(s.devPct) + '"><b>' + pct(s.devPct) + '</b></td>' +
      '<td class="r num ' + cls(dsp) + '">' + signed(dsp, 2) + '</td>' +
      '<td class="r num ' + cls(s.gap) + '">' + (s.gap < 0 ? money(s.gap) : "—") + '</td>' +
      '<td class="r"><span class="badge ' + TIER_CLS[s.tier] + '">' + META.tierLabel[s.tier] + '</span></td>' +
      '</tr>';
  }

  function renderTable() {
    var rows = filtered();
    var shown = rows.slice(0, state.limit);
    var body = $("tbody");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="9"><div class="empty">没有符合条件的站点</div></td></tr>';
    } else {
      body.innerHTML = shown.map(rowHtml).join("");
    }
    var rest = rows.length - shown.length;
    $("more").innerHTML = rest > 0
      ? '<button id="btnMore">还有 ' + rest + ' 条，点击展开</button>'
      : '<span>共 ' + rows.length + ' 条' + (rows.length > shown.length ? '' : ' · 已全部显示') + '</span>';
    var btn = $("btnMore");
    if (btn) btn.onclick = function () { state.limit += 200; renderTable(); };
  }

  /* ---------------------------------------------------------------- 详情 */
  function sparkline(s) {
    var vals = (s.trend || []).filter(function (v) { return v != null; });
    if (vals.length < 2) return "";
    var W = 320, H = 74, padX = 6, padY = 8;
    var all = vals.concat([s.expected]);
    var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    if (hi - lo < 1e-6) { hi += 0.1; lo -= 0.1; }
    var x = function (i) { return padX + i * (W - padX * 2) / (vals.length - 1); };
    var y = function (v) { return padY + (hi - v) * (H - padY * 2) / (hi - lo); };
    var pts = vals.map(function (v, i) { return x(i).toFixed(1) + "," + y(v).toFixed(1); }).join(" ");
    var area = "M" + x(0).toFixed(1) + "," + (H - 1) + " L" + vals.map(function (v, i) { return x(i).toFixed(1) + "," + y(v).toFixed(1); }).join(" L") + " L" + x(vals.length - 1).toFixed(1) + "," + (H - 1) + " Z";
    var ye = y(s.expected).toFixed(1);
    var last = vals[vals.length - 1];
    var dotColor = s.tier === "ok" ? "#0f7a46" : (s.tier === "blue" ? "#1764ff" : (s.tier === "yellow" ? "#a86400" : "#d92b2b"));
    return '<svg class="spark" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" aria-label="近 ' + vals.length + ' 日单均走势">' +
      '<path d="' + area + '" fill="#e9f0ff" opacity=".7"/>' +
      '<line x1="0" y1="' + ye + '" x2="' + W + '" y2="' + ye + '" stroke="#8b97aa" stroke-dasharray="4 4" stroke-width="1"/>' +
      '<polyline points="' + pts + '" fill="none" stroke="#1764ff" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' +
      '<circle cx="' + x(vals.length - 1).toFixed(1) + '" cy="' + y(last).toFixed(1) + '" r="3.2" fill="' + dotColor + '"/>' +
      '</svg>';
  }

  function advice(s) {
    var t = s.tier, parts = [];
    var dir = s.dSpread > META.thresholds.structuralBand ? "扩大" : (s.dSpread < -META.thresholds.structuralBand ? "缩小" : "基本持平");
    parts.push("本月价差较上月<b>" + dir + "</b>（" + signed(s.dSpread, 2) + " 元/升），按弹性 " + META.b + " 推算，单均应达到 <b>" + n2(s.expected) + "</b>；实际 <b>" + n2(s.avg) + "</b>（" + pct(s.devPct) + "）。");
    if (t === "red" || t === "yellow") {
      parts.push("缺口 " + (s.gap < 0 ? money(s.gap) : "—") + "，月影响 " + money(s.monthImpact) + "。追平需提价差约 <b>" + n2(s.needSpread) + " 元/升</b>（" + spreadLevel(s.needLevel) + "），其余缺口靠优惠收缩 / 渠道结构消化。");
    } else if (t === "blue") {
      parts.push("小幅低于预期，列入观察：不满足「收入让利换单均」的解释，先看近 14 日走势是否继续走弱。");
    } else {
      parts.push("达到预期，保持当前价差与优惠节奏，无需干预。");
    }
    return parts.join("");
  }

  function spreadLevel(lv) { return ({ easy: "容易", ok: "可行", hard: "偏难", none: "无需" })[lv] || "—"; }

  function broadcast(s) {
    var t = META.tierLabel[s.tier];
    var head = s.tier === "red" || s.tier === "yellow"
      ? "【待处理 · " + t + "】"
      : "【" + t + "】";
    return head + s.name + "（" + s.owner + "）\n" +
      "本月单均 " + n2(s.avg) + " 元，预期 " + n2(s.expected) + "（" + pct(s.devPct) + "），价差 " + signed(s.dSpread, 2) + "；\n" +
      (s.gap < 0 ? "责任缺口 " + money(s.gap) + "，月影响 " + money(s.monthImpact) + "；需提价差约 " + n2(s.needSpread) + " 元/升（" + spreadLevel(s.needLevel) + "）。" : "无缺口，月影响 " + money(s.monthImpact) + "。");
  }

  function renderDetail() {
    var s = ST.filter(function (x) { return x.name === state.sel; })[0] || filtered()[0];
    if (!s) { $("detail").innerHTML = '<div class="empty">选择左侧站点查看详情</div>'; return; }
    state.sel = s.name;
    var trendVals = (s.trend || []).filter(function (v) { return v != null; });
    var html = '<h2>' + esc(s.name) + ' <span class="badge ' + TIER_CLS[s.tier] + '">' + META.tierLabel[s.tier] + '</span></h2>' +
      '<div class="meta">' + esc(s.region) + ' · ' + esc(s.owner) + ' · 本月订单 ' + n0(s.orders) + ' · 毛利 ' + money(s.profit) + '</div>' +
      sparkline(s) +
      '<div class="sparklab"><span>近 ' + trendVals.length + ' 日单均</span><span>虚线 = 预期单均 ' + n2(s.expected) + '</span></div>' +
      '<div class="dgrid">' +
      cell("本月单均", n2(s.avg) + " 元", "上月 " + n2(s.lastAvg)) +
      cell("预期单均", n2(s.expected) + " 元", "弹性 b=" + META.b + " × Δ价差") +
      cell("偏差率", pct(s.devPct), s.dev > 0 ? "高于预期 " + n2(s.dev) + " 元" : "低于预期 " + n2(-s.dev) + " 元", cls(s.devPct)) +
      cell("本月价差", n2(s.spread) + " 元/升", "上月 " + n2(s.lastSpread) + " · " + signed(s.dSpread, 2)) +
      cell("月影响", money(s.monthImpact), "全月预估毛利 − 上月毛利", cls(s.monthImpact)) +
      cell("责任缺口", s.gap < 0 ? money(s.gap) : "—", "只算负向 · 全月预估订单", cls(s.gap)) +
      cell("价差需提", n2(s.needSpread) + " 元/升", "可行性：" + spreadLevel(s.needLevel), "") +
      cell("达标率 ρ", s.rho == null ? "—" : (s.rho * 100).toFixed(0) + "%", s.rho == null ? "价差持平，不计算" : "实际变化 ÷ (b × Δ价差)", "") +
      '</div>' +
      '<div class="advice">' + advice(s) + '</div>' +
      '<div class="copybox"><div class="row"><span class="muted">一键播报文案（复制发钉钉）</span><button id="btnCopy">复制</button></div>' +
      '<textarea id="bcText" readonly>' + esc(broadcast(s)) + '</textarea></div>';
    $("detail").innerHTML = html;
    $("btnCopy").onclick = function () {
      var ta = $("bcText");
      ta.select();
      var done = function () { $("btnCopy").textContent = "已复制"; setTimeout(function () { $("btnCopy").textContent = "复制"; }, 1200); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(ta.value).then(done, function () { document.execCommand("copy"); done(); });
      else { document.execCommand("copy"); done(); }
    };
  }

  function cell(k, v, h, tone) {
    return '<div class="dcell"><div class="k">' + k + '</div><div class="v num ' + (tone || "") + '">' + v + '</div><div class="h">' + h + '</div></div>';
  }

  /* ---------------------------------------------------------------- 商务播报视图 */
  function ownerText(g) {
    var list = ST.filter(function (s) { return s.owner === g.owner && (s.tier === "red" || s.tier === "yellow"); })
      .sort(function (a, b) { return a.gap - b.gap; }).slice(0, 3);
    var lines = ["【单均播报 · " + META.periodEnd.slice(5) + "】" + g.owner,
      "待处理 " + g.pending + " 站（红黄），缺口 " + money(g.gap) + "，月影响 " + money(g.monthImpact) + "。"];
    list.forEach(function (s, i) {
      lines.push((i + 1) + ". " + s.name + "（" + META.tierLabel[s.tier] + "）：单均 " + n2(s.avg) + " / 预期 " + n2(s.expected) +
        "（" + pct(s.devPct) + "），缺口 " + money(s.gap) + "，需提价差约 " + n2(s.needSpread) + " 元/升（" + spreadLevel(s.needLevel) + "）");
    });
    lines.push("请今天内反馈需要协调的站点，未回复视为按现有政策执行。");
    return lines.join("\n");
  }

  function renderOwners() {
    $("owners").innerHTML = '<div class="owners">' + D.groups.map(function (g) {
      var list = ST.filter(function (s) { return s.owner === g.owner && (s.tier === "red" || s.tier === "yellow"); })
        .sort(function (a, b) { return a.gap - b.gap; }).slice(0, 3);
      return '<div class="owner"><h3>' + esc(g.owner) + ' <span class="muted" style="font-weight:400;font-size:12px">' + g.stations + ' 站</span></h3>' +
        '<div class="tot">待处理 <b class="neg">' + g.pending + '</b> · 缺口 <b class="neg">' + money(g.gap) + '</b> · 月影响 <b class="' + cls(g.monthImpact) + '">' + money(g.monthImpact) + '</b></div>' +
        '<ul>' + (list.length ? list.map(function (s) {
          return '<li><span class="badge ' + TIER_CLS[s.tier] + '">' + META.tierLabel[s.tier] + '</span><span class="nm">' + esc(s.name) + '</span>' +
            '<span class="num muted">' + pct(s.devPct) + '</span><span class="num gap">' + money(s.gap) + '</span></li>';
        }).join("") : '<li class="muted">本商务无红黄站</li>') + '</ul>' +
        '<textarea readonly>' + esc(ownerText(g)) + '</textarea>' +
        '<div class="row"><button data-copy-owner="' + esc(g.owner) + '">复制播报</button></div></div>';
    }).join("") + '</div>';

    Array.prototype.forEach.call(document.querySelectorAll("[data-copy-owner]"), function (btn) {
      btn.onclick = function () {
        var owner = btn.getAttribute("data-copy-owner");
        var g = D.groups.filter(function (x) { return x.owner === owner; })[0];
        var txt = ownerText(g);
        var done = function () { btn.textContent = "已复制"; setTimeout(function () { btn.textContent = "复制播报"; }, 1200); };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done, function () {});
        else done();
      };
    });
  }

  /* ---------------------------------------------------------------- 事件绑定 */
  function bind() {
    $("tierChips").addEventListener("click", function (e) {
      var b = e.target.closest("[data-tier]");
      if (!b) return;
      state.tier = b.getAttribute("data-tier");
      state.limit = 120;
      renderChips(); renderTable();
    });
    $("q").addEventListener("input", function (e) { state.q = e.target.value; state.limit = 120; renderTable(); });
    $("ownerSel").addEventListener("change", function (e) { state.owner = e.target.value; state.limit = 120; renderTable(); });
    $("sortSel").addEventListener("change", function (e) { state.sort = e.target.value; renderTable(); });
    $("tbody").addEventListener("click", function (e) {
      var tr = e.target.closest("tr[data-name]");
      if (!tr) return;
      state.sel = tr.getAttribute("data-name");
      renderTable(); renderDetail();
    });
    Array.prototype.forEach.call(document.querySelectorAll(".viewtabs button"), function (b) {
      b.onclick = function () {
        var v = b.getAttribute("data-view");
        document.querySelectorAll(".viewtabs button").forEach(function (x) { x.classList.toggle("on", x === b); });
        $("viewStations").hidden = v !== "stations";
        $("viewOwners").hidden = v !== "owners";
      };
    });
    // 支持 ?view=owners 直接打开「商务播报」视图（方便截图 / 分享）
    var want = new URLSearchParams(location.search).get("view");
    if (want === "owners") document.querySelector('.viewtabs button[data-view="owners"]').click();
  }

  renderHeader();
  renderKpis();
  renderChips();
  renderOwnerOptions();
  renderTable();
  renderDetail();
  renderOwners();
  bind();
})();
