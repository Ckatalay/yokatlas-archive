from __future__ import annotations

import json
import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "yks_aprograms.db"
OUTPUT_PATH = BASE_DIR / "docs" / "index.html"


def fetch_table(conn: sqlite3.Connection, table: str) -> list[dict[str, object]]:
    return [dict(row) for row in conn.execute(f"SELECT * FROM {table}")]


def build_data() -> dict[str, object]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    with conn:
        return {
            "programs": fetch_table(conn, "programs"),
            "yearly_stats": fetch_table(conn, "yearly_stats"),
            "cinsiyet": fetch_table(conn, "cinsiyet"),
            "ogrenim": fetch_table(conn, "ogrenim"),
            "mezuniyet": fetch_table(conn, "mezuniyet"),
        }


HTML_TEMPLATE = """<!doctype html>
<html lang="tr">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>YÖKAtlas Arşiv</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
    <style>
      :root {
        color-scheme: light;
        --bg: #f4efe6;
        --bg-2: #fffaf2;
        --panel: rgba(255, 255, 255, 0.82);
        --panel-strong: #ffffff;
        --text: #1f2328;
        --muted: #6a6f77;
        --accent: #7c4d2e;
        --accent-2: #1c6b5a;
        --line: rgba(31, 35, 40, 0.09);
        --shadow: 0 24px 80px rgba(58, 40, 20, 0.12);
      }
      * { box-sizing: border-box; }
      body {
        margin: 0;
        color: var(--text);
        background:
          radial-gradient(circle at top left, rgba(236, 189, 137, 0.6), transparent 32%),
          radial-gradient(circle at top right, rgba(133, 188, 180, 0.35), transparent 24%),
          linear-gradient(180deg, var(--bg) 0%, #f7f1e7 100%);
        font-family: "Segoe UI", "SF Pro Display", "Avenir Next", sans-serif;
      }
      .wrap { max-width: 1480px; margin: 0 auto; padding: 28px 20px 40px; }
      .hero, .detail-shell, .filter-panel, .table-shell, .empty-state, .pagination {
        background: var(--panel-strong);
        border: 1px solid var(--line);
        border-radius: 24px;
        box-shadow: var(--shadow);
      }
      .hero {
        padding: 30px;
        border-radius: 28px;
        background: linear-gradient(135deg, rgba(255,255,255,.92), rgba(255,249,240,.78));
        backdrop-filter: blur(14px);
      }
      .eyebrow {
        display: inline-flex;
        padding: 8px 12px;
        border-radius: 999px;
        background: rgba(124, 77, 46, 0.08);
        color: var(--accent);
        font-size: 12px;
        letter-spacing: .12em;
        text-transform: uppercase;
        font-weight: 700;
      }
      h1 {
        margin: 14px 0 10px;
        font-size: clamp(2.2rem, 4vw, 4.4rem);
        line-height: .96;
        letter-spacing: -0.05em;
      }
      .hero p { color: var(--muted); max-width: 66ch; margin: 0; font-size: 1.02rem; line-height: 1.6; }
      .hero-foot { margin-top: 18px; color: var(--muted); font-size: .95rem; }
      .layout { display: grid; grid-template-columns: 1fr; gap: 18px; margin-top: 18px; }
      .filter-panel { display: grid; grid-template-columns: 2fr repeat(7, minmax(0, 1fr)); gap: 14px; padding: 18px; align-items: end; }
      .field { display: grid; gap: 8px; }
      .field-compact { min-width: 140px; }
      .field label { font-size: .78rem; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); font-weight: 700; }
      input, select, button {
        width: 100%;
        border-radius: 14px;
        border: 1px solid rgba(31,35,40,.12);
        background: #fff;
        color: var(--text);
        padding: 12px 14px;
        font: inherit;
      }
      button, .ghost, .pager {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        text-decoration: none;
        cursor: pointer;
      }
      button { background: linear-gradient(135deg, var(--accent), #a36b45); color: white; border-color: transparent; font-weight: 700; }
      .ghost { padding: 12px 14px; border-radius: 14px; border: 1px solid rgba(31,35,40,.12); color: var(--text); background: rgba(255,255,255,.72); }
      .actions { display: flex; gap: 10px; align-items: center; grid-column: span 2; }
      .field-wide { grid-column: span 2; }
      .results-bar, .pagination { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 16px 18px; }
      .results-bar { color: var(--muted); }
      .table-shell, .table-wrap { overflow: auto; }
      table { width: 100%; border-collapse: collapse; min-width: 720px; background: white; }
      .table-shell table { min-width: 1180px; }
      thead th {
        position: sticky;
        top: 0;
        background: linear-gradient(180deg, rgba(255,255,255,.98), rgba(255,255,255,.92));
        border-bottom: 1px solid var(--line);
        text-align: left;
        padding: 14px 16px;
        font-size: .78rem;
        letter-spacing: .12em;
        text-transform: uppercase;
        color: var(--muted);
      }
      tbody td { border-bottom: 1px solid rgba(31,35,40,.06); padding: 14px 16px; vertical-align: top; }
      tbody tr:hover { background: rgba(124, 77, 46, 0.035); }
      .rank { font-weight: 800; color: var(--accent); width: 54px; }
      .detail-link { color: var(--text); font-weight: 800; text-decoration: none; }
      .detail-link:hover, .back-link { color: var(--accent-2); }
      .program-name { font-weight: 800; }
      .subtle { color: var(--muted); font-size: .88rem; margin-top: 4px; }
      .tbs-wrap { display: grid; gap: 8px; min-width: 150px; }
      .tbs-pill {
        display: inline-flex;
        width: fit-content;
        padding: 6px 10px;
        border-radius: 999px;
        background: rgba(28, 107, 90, 0.1);
        color: var(--accent-2);
        font-weight: 700;
      }
      .empty-state { padding: 36px; }
      .empty-state h3 { margin: 0 0 8px; }
      .empty-state p { margin: 0; color: var(--muted); }
      .pager { padding: 10px 14px; border-radius: 999px; border: 1px solid rgba(31,35,40,.12); color: var(--text); background: rgba(255,255,255,.72); }
      .pager.disabled { opacity: .45; pointer-events: none; }
      .pager-row { display: flex; gap: 10px; }
      .detail-shell { border-radius: 28px; padding: 24px; }
      .topline { display: flex; justify-content: space-between; gap: 16px; align-items: start; flex-wrap: wrap; }
      .back-link { font-weight: 800; text-decoration: none; }
      .code-chip { display: inline-flex; padding: 8px 12px; border-radius: 999px; background: rgba(28, 107, 90, 0.1); color: var(--accent-2); font-weight: 800; }
      .tag-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
      .tag { padding: 7px 10px; border-radius: 999px; background: rgba(124, 77, 46, 0.08); color: var(--accent); font-size: .85rem; font-weight: 700; }
      .section { margin-top: 18px; }
      .section h2 { margin: 0 0 10px; font-size: 1rem; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); }
      .section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
      .year-selector { padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: white; color: var(--text); font-size: .9rem; cursor: pointer; }
      .chart-container { position: relative; height: 300px; margin-top: 12px; }
      .table-wrap { border-radius: 18px; background: white; border: 1px solid var(--line); }
      .chart-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; margin-top: 28px; }
      .chart-grid .section { margin-top: 0; }
      @media (max-width: 1180px) {
        .filter-panel { grid-template-columns: 1fr; }
        .field-wide, .actions { grid-column: span 1; }
        .chart-grid { grid-template-columns: 1fr; }
      }
      @media (max-width: 760px) {
        .wrap { padding: 16px; }
        .hero, .table-shell, .empty-state, .pagination, .filter-panel, .detail-shell { border-radius: 20px; }
        .pagination, .results-bar { flex-direction: column; align-items: start; }
        .pager-row { width: 100%; }
      }
    </style>
  </head>
  <body>
    <div id="app"></div>
    <script>
      const DATA = __DATA__;
      const YEARS = [2025, 2024, 2023, 2022];
      const DEFAULT_YEAR = 2025;
      const DEFAULT_LIMIT = 25;
      const MISSING_VALUES = new Set(["", "---", "—"]);
      let genderChart = null;
      let educationChart = null;
      let graduationChart = null;

      const yearlyByProgram = new Map();
      const genderByProgram = new Map();
      const educationByProgram = new Map();
      const graduationByProgram = new Map();

      function addGrouped(map, key, value) {
        if (!map.has(key)) map.set(key, []);
        map.get(key).push(value);
      }

      DATA.yearly_stats.forEach(row => addGrouped(yearlyByProgram, row.yop_kodu, row));
      DATA.cinsiyet.forEach(row => addGrouped(genderByProgram, row.yop_kodu, row));
      DATA.ogrenim.forEach(row => addGrouped(educationByProgram, row.yop_kodu, row));
      DATA.mezuniyet.filter(row => row.oran !== null).forEach(row => addGrouped(graduationByProgram, row.yop_kodu, row));

      function esc(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#039;"
        }[char]));
      }

      function cleanStat(value) {
        if (value === null || value === undefined) return null;
        const text = String(value).trim();
        return MISSING_VALUES.has(text) ? null : text;
      }

      function displayStat(value) {
        return cleanStat(value) ?? "—";
      }

      function clampInt(value, fallback, minimum, maximum) {
        const parsed = parseInt(value, 10);
        if (Number.isNaN(parsed)) return fallback;
        return Math.max(minimum, Math.min(maximum, parsed));
      }

      function parseYear(value) {
        const parsed = parseInt(value, 10);
        return YEARS.includes(parsed) ? parsed : DEFAULT_YEAR;
      }

      function normalizeSearchText(value) {
        return String(value ?? "").replace(/[İIıŞşĞğÜüÖöÇç]/g, char => ({
          "İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s",
          "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u", "Ö": "o",
          "ö": "o", "Ç": "c", "ç": "c"
        }[char] ?? char)).toLowerCase();
      }

      function getStats(programCode, year) {
        return (yearlyByProgram.get(programCode) ?? []).find(row => Number(row.year) === Number(year)) ?? {};
      }

      function queryParams() {
        return Object.fromEntries(new URLSearchParams(window.location.search).entries());
      }

      function buildQuery(params) {
        const search = new URLSearchParams();
        Object.entries(params).forEach(([key, value]) => {
          if (value !== undefined && value !== null && String(value) !== "") search.set(key, value);
        });
        return `?${search.toString()}`;
      }

      function matchesNormalized(value, query) {
        return normalizeSearchText(value).includes(normalizeSearchText(query));
      }

      function filteredRows(params) {
        const year = parseYear(params.year);
        const query = String(params.q ?? "").trim();
        const university = String(params.university ?? "").trim();
        const programFilter = String(params.program ?? "").trim();
        const city = String(params.city ?? "").trim();
        const type = String(params.type ?? "").trim();
        const maxTbs = String(params.max_tbs ?? "").trim();

        let rows = DATA.programs.map(program => ({ program, stats: getStats(program.yop_kodu, year) }));

        if (query) {
          rows = rows.filter(({ program }) => [
            program.uni_adi,
            program.fakulte,
            program.program_adi,
            program.program_detay,
            program.sehir_adi
          ].some(value => matchesNormalized(value, query)));
        }
        if (university) rows = rows.filter(({ program }) => matchesNormalized(program.uni_adi, university));
        if (programFilter) rows = rows.filter(({ program }) => matchesNormalized(program.program_adi, programFilter));
        if (city) rows = rows.filter(({ program }) => matchesNormalized(program.sehir_adi, city));
        if (type) rows = rows.filter(({ program }) => String(program.universite_turu ?? "") === type);
        if (maxTbs) {
          const maxValue = parseInt(maxTbs, 10);
          rows = rows.filter(({ stats }) => {
            const tbs = parseInt(cleanStat(stats.tbs), 10);
            return !Number.isNaN(maxValue) && !Number.isNaN(tbs) && tbs <= maxValue;
          });
        }

        rows.sort((left, right) => {
          const leftTbs = parseInt(cleanStat(left.stats.tbs), 10);
          const rightTbs = parseInt(cleanStat(right.stats.tbs), 10);
          const leftMissing = Number.isNaN(leftTbs);
          const rightMissing = Number.isNaN(rightTbs);
          if (leftMissing !== rightMissing) return leftMissing ? 1 : -1;
          if (!leftMissing && leftTbs !== rightTbs) return leftTbs - rightTbs;
          return String(left.program.uni_adi ?? "").localeCompare(String(right.program.uni_adi ?? ""), "tr")
            || String(left.program.program_adi ?? "").localeCompare(String(right.program.program_adi ?? ""), "tr");
        });

        return rows;
      }

      function renderForm(params, totalMatches, page, limit, year) {
        const options = values => values.map(value => `<option value="${value}" ${Number(value) === Number(params.year ?? year) || Number(value) === Number(limit) ? "selected" : ""}>${value}</option>`).join("");
        return `
          <form class="filter-panel" method="get">
            <div class="field field-wide">
              <label for="q">Ara</label>
              <input id="q" name="q" value="${esc(params.q ?? "")}" placeholder="Üniversite, bölüm, şehir veya fakülte" />
            </div>
            <div class="field field-compact">
              <label for="year">Yıl</label>
              <select id="year" name="year">${YEARS.map(value => `<option value="${value}" ${value === year ? "selected" : ""}>${value}</option>`).join("")}</select>
            </div>
            <div class="field field-compact">
              <label for="limit">Satır</label>
              <select id="limit" name="limit">${[10, 25, 50, 100].map(value => `<option value="${value}" ${value === limit ? "selected" : ""}>${value}</option>`).join("")}</select>
            </div>
            <div class="field">
              <label for="max_tbs">En yüksek TBS</label>
              <input id="max_tbs" name="max_tbs" value="${esc(params.max_tbs ?? "")}" placeholder="İsteğe bağlı" />
            </div>
            <div class="field">
              <label for="type">Tür</label>
              <input id="type" name="type" value="${esc(params.type ?? "")}" placeholder="Devlet / Vakıf" />
            </div>
            <div class="field">
              <label for="city">Şehir</label>
              <input id="city" name="city" value="${esc(params.city ?? "")}" placeholder="İstanbul" />
            </div>
            <div class="field">
              <label for="program">Bölüm</label>
              <input id="program" name="program" value="${esc(params.program ?? "")}" placeholder="Mühendislik" />
            </div>
            <div class="field">
              <label for="university">Üniversite</label>
              <input id="university" name="university" value="${esc(params.university ?? "")}" placeholder="Koç" />
            </div>
            <div class="actions">
              <button type="submit">Filtreleri uygula</button>
              <a class="ghost" href="./">Sıfırla</a>
            </div>
            <input type="hidden" name="page" value="1" />
          </form>
          <div class="results-bar">
            <div>${esc(totalMatches)} eşleşen program</div>
            <div>Sayfa ${page} · ${limit} satır gösteriliyor</div>
          </div>
        `;
      }

      function renderTable(rows, year, offset) {
        if (!rows.length) {
          return `<div class="empty-state"><h3>Bu filtrelerle eşleşen program yok.</h3><p>TBS sınırını kaldırmayı veya daha geniş bir terimle aramayı deneyin.</p></div>`;
        }
        const body = rows.map(({ program, stats }, index) => `
          <tr>
            <td class="rank">${offset + index + 1}</td>
            <td>
              <a class="detail-link" href="${buildQuery({ program: program.yop_kodu, year })}">${esc(program.uni_adi)}</a>
              <div class="subtle">${esc(program.sehir_adi)} · ${esc(program.universite_turu)}</div>
            </td>
            <td>
              <div class="program-name">${esc(program.program_adi)}</div>
              <div class="subtle">${esc(program.fakulte)}</div>
            </td>
            <td>${esc(program.program_detay)}</td>
            <td><div class="tbs-wrap"><span class="tbs-pill">${esc(displayStat(stats.tbs))}</span></div></td>
            <td>${esc(displayStat(stats.taban))}</td>
            <td>${esc(displayStat(stats.kontenjan))}</td>
            <td>${esc(displayStat(stats.yerlesen))}</td>
          </tr>
        `).join("");
        return `
          <div class="table-shell">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Üniversite</th>
                  <th>Bölüm</th>
                  <th>Detaylar</th>
                  <th>TBS ${year}</th>
                  <th>Taban</th>
                  <th>Kontenjan</th>
                  <th>Yerleşen</th>
                </tr>
              </thead>
              <tbody>${body}</tbody>
            </table>
          </div>
        `;
      }

      function renderPagination(params, page, limit, totalMatches) {
        const totalPages = Math.max(1, Math.ceil(totalMatches / limit));
        const prevParams = { ...params, page: Math.max(1, page - 1), limit };
        const nextParams = { ...params, page: Math.min(totalPages, page + 1), limit };
        return `
          <div class="pagination">
            <div>Sayfa ${page} / ${totalPages}</div>
            <div class="pager-row">
              <a class="pager ${page <= 1 ? "disabled" : ""}" href="${buildQuery(prevParams)}">Önceki</a>
              <a class="pager ${page >= totalPages ? "disabled" : ""}" href="${buildQuery(nextParams)}">Sonraki</a>
            </div>
          </div>
        `;
      }

      function renderDashboard(params) {
        const year = parseYear(params.year);
        const limit = clampInt(params.limit, DEFAULT_LIMIT, 5, 100);
        const page = clampInt(params.page, 1, 1, 10000);
        const rows = filteredRows(params);
        const offset = (page - 1) * limit;
        const pageRows = rows.slice(offset, offset + limit);

        document.title = "YÖKAtlas Arşiv";
        document.getElementById("app").innerHTML = `
          <div class="wrap">
            <section class="hero">
              <div>
                <div class="eyebrow">YÖKAtlas Arşiv</div>
                <h1>Silinen YÖKAtlas verilerinin bir kısmı</h1>
                <p>Üniversite, şehir, bölüm ve taban değerlerine göre filtreleyin; doğru programa daha kısa yoldan ulaşın.</p>
                <div class="hero-foot">Elinizde data varsa lütfen pull request atın.</div>
              </div>
            </section>
            <section class="layout">
              ${renderForm(params, rows.length, page, limit, year)}
              ${renderTable(pageRows, year, offset)}
              ${renderPagination(params, page, limit, rows.length)}
            </section>
          </div>
        `;
      }

      function rowsByYear(rows) {
        const byYear = {};
        rows.forEach(row => { byYear[row.year] = row; });
        return byYear;
      }

      function graduationRowsByYear(rows) {
        const byYear = {};
        rows.forEach(row => {
          if (!byYear[row.year]) byYear[row.year] = [];
          byYear[row.year].push({ yil: row.mezuniyet_yili, oran: row.oran });
        });
        return byYear;
      }

      function yearsWithObjectValues(dataByYear) {
        return Object.entries(dataByYear)
          .filter(([, values]) => Object.values(values).some(value => value !== null && value !== undefined))
          .map(([year]) => Number(year))
          .sort((a, b) => a - b);
      }

      function renderDetail(params) {
        const year = parseYear(params.year);
        const program = DATA.programs.find(row => row.yop_kodu === params.program);
        if (!program) {
          document.getElementById("app").innerHTML = `<div class="wrap"><div class="empty-state"><h3>Program not found.</h3><p><a class="back-link" href="./">Return to dashboard</a></p></div></div>`;
          return;
        }

        const yearlyStats = [...(yearlyByProgram.get(program.yop_kodu) ?? [])].sort((a, b) => Number(b.year) - Number(a.year));
        const yearlyRows = yearlyStats.map(row => `
          <tr>
            <td>${esc(row.year)}</td>
            <td>${esc(displayStat(row.tbs))}</td>
            <td>${esc(displayStat(row.taban))}</td>
            <td>${esc(displayStat(row.kontenjan))}</td>
            <td>${esc(displayStat(row.yerlesen))}</td>
          </tr>
        `).join("") || `<tr><td colspan="5">Yıllık istatistik bulunamadı.</td></tr>`;
        const tags = [program.universite_turu, program.ucret_burs, program.ogretim_turu].filter(Boolean).map(tag => `<span class="tag">${esc(tag)}</span>`).join("");

        document.title = `${program.uni_adi} · ${program.program_adi} | YÖKAtlas Arşiv`;
        document.getElementById("app").innerHTML = `
          <div class="wrap">
            <div class="detail-shell">
              <div class="topline">
                <div>
                  <a class="back-link" href="${buildQuery({ year })}">← Ana sayfaya dön</a>
                  <div class="code-chip">${esc(program.yop_kodu)}</div>
                  <h1>${esc(program.uni_adi)}<br />${esc(program.program_adi)}</h1>
                  <div class="subtle">${esc(program.fakulte)} · ${esc(program.sehir_adi)}</div>
                  <div class="tag-row">${tags}</div>
                </div>
              </div>
              <div class="section">
                <h2>Yıllık puan ve kontenjan</h2>
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Yıl</th><th>TBS</th><th>Taban</th><th>Kontenjan</th><th>Yerleşen</th></tr></thead>
                    <tbody>${yearlyRows}</tbody>
                  </table>
                </div>
              </div>
              <div class="chart-grid">
                <div class="section">
                  <div class="section-header">
                    <h2 style="margin: 0;">Cinsiyet dağılımı</h2>
                    <select class="year-selector" id="genderYearSelect" onchange="updateGenderChart()"><option value="">— Yıl seçin —</option></select>
                  </div>
                  <div class="chart-container"><canvas id="genderChart"></canvas></div>
                </div>
                <div class="section">
                  <div class="section-header">
                    <h2 style="margin: 0;">Öğrenim durumu</h2>
                    <select class="year-selector" id="educationYearSelect" onchange="updateEducationChart()"><option value="">— Yıl seçin —</option></select>
                  </div>
                  <div class="chart-container"><canvas id="educationChart"></canvas></div>
                </div>
                <div class="section">
                  <div class="section-header">
                    <h2 style="margin: 0;">Mezuniyet yılı dağılımı</h2>
                    <select class="year-selector" id="graduationYearSelect" onchange="updateGraduationChart()"><option value="">— Yıl seçin —</option></select>
                  </div>
                  <div class="chart-container"><canvas id="graduationChart"></canvas></div>
                </div>
              </div>
            </div>
          </div>
        `;

        const cinsiyetData = rowsByYear(genderByProgram.get(program.yop_kodu) ?? []);
        const ogrenimData = rowsByYear(educationByProgram.get(program.yop_kodu) ?? []);
        const mezuniyetData = graduationRowsByYear(graduationByProgram.get(program.yop_kodu) ?? []);
        window.currentChartData = {
          cinsiyetData,
          ogrenimData,
          mezuniyetData,
          cinsiyetYears: yearsWithObjectValues(cinsiyetData),
          ogrenimYears: yearsWithObjectValues(ogrenimData),
          mezuniyetYears: Object.keys(mezuniyetData).map(Number).sort((a, b) => a - b)
        };
        initYearSelects();
        updateGenderChart();
        updateEducationChart();
        updateGraduationChart();
      }

      function formatPercent(value, total) {
        if (!total) return "0%";
        return `${((value / total) * 100).toFixed(1)}%`;
      }

      function pieTooltipLabel(context) {
        const value = Number(context.raw) || 0;
        const data = context.dataset.data.map(Number);
        const total = data.reduce((sum, item) => sum + item, 0);
        return `${context.label}: ${formatPercent(value, total)}`;
      }

      function chartLabel(value) {
        const text = String(value ?? "").trim();
        return text || "Bilinmiyor";
      }

      function createPieChart(canvasId, labels, values, colors, chartRef) {
        const canvas = document.getElementById(canvasId);
        if (!canvas || typeof Chart === "undefined") return chartRef;
        const filtered = labels
          .map((label, index) => ({ label, value: Number(values[index]) || 0, color: colors[index] }))
          .filter(item => item.value > 0);
        const chartLabels = filtered.length ? filtered.map(item => item.label) : labels;
        const chartValues = filtered.length ? filtered.map(item => item.value) : values.map(value => Number(value) || 0);
        const chartColors = filtered.length ? filtered.map(item => item.color) : colors;
        const ctx = canvas.getContext("2d");
        if (chartRef) chartRef.destroy();
        return new Chart(ctx, {
          type: "pie",
          data: {
            labels: chartLabels,
            datasets: [{ data: chartValues, backgroundColor: chartColors, borderColor: "transparent", borderWidth: 0, hoverBorderWidth: 0, hoverOffset: 0 }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: pieTooltipLabel } } }
          }
        });
      }

      function initYearSelect(selectId, years, defaultYear) {
        const select = document.getElementById(selectId);
        if (!select) return;
        years.forEach(year => {
          const option = document.createElement("option");
          option.value = year;
          option.textContent = year;
          select.appendChild(option);
        });
        select.value = String(defaultYear);
      }

      function pickChartYear(selectId, dataByYear, fallbackYears) {
        const select = document.getElementById(selectId);
        const selectedYear = parseInt(select?.value, 10);
        if (selectedYear && dataByYear[selectedYear]) {
          const values = Object.values(dataByYear[selectedYear]).map(Number).filter(value => !Number.isNaN(value));
          if (values.length && values.some(value => value > 0)) return selectedYear;
        }
        for (let index = fallbackYears.length - 1; index >= 0; index -= 1) {
          const year = fallbackYears[index];
          if (!dataByYear[year]) continue;
          const values = Object.values(dataByYear[year]).map(Number).filter(value => !Number.isNaN(value));
          if (values.length && values.some(value => value > 0)) return year;
        }
        return fallbackYears[fallbackYears.length - 1];
      }

      function initYearSelects() {
        const data = window.currentChartData;
        initYearSelect("genderYearSelect", data.cinsiyetYears, data.cinsiyetYears.at(-1));
        initYearSelect("educationYearSelect", data.ogrenimYears, data.ogrenimYears.at(-1));
        initYearSelect("graduationYearSelect", data.mezuniyetYears, data.mezuniyetYears.includes(DEFAULT_YEAR) ? DEFAULT_YEAR : data.mezuniyetYears.at(-1));
      }

      function updateGenderChart() {
        const data = window.currentChartData;
        const selectedYear = pickChartYear("genderYearSelect", data.cinsiyetData, data.cinsiyetYears);
        if (!selectedYear || !data.cinsiyetData[selectedYear]) return;
        const selected = data.cinsiyetData[selectedYear];
        document.getElementById("genderYearSelect").value = String(selectedYear);
        genderChart = createPieChart("genderChart", ["Erkek", "Kadın"], [Number(selected.erkek) || 0, Number(selected.kiz) || 0], ["#7c4d2e", "#1c6b5a"], genderChart);
      }

      function updateEducationChart() {
        const data = window.currentChartData;
        const selectedYear = pickChartYear("educationYearSelect", data.ogrenimData, data.ogrenimYears);
        if (!selectedYear || !data.ogrenimData[selectedYear]) return;
        const selected = data.ogrenimData[selectedYear];
        document.getElementById("educationYearSelect").value = String(selectedYear);
        educationChart = createPieChart(
          "educationChart",
          ["Liseden yeni mezun", "Daha önce hiç üniversiteye yerleşmemiş", "Üniversitede öğrenci iken", "Daha önce bir üniversiteden mezun olmuş", "Diğer"],
          [Number(selected.yeni_mezun) || 0, Number(selected.hic_yerlesmedim) || 0, Number(selected.ogrenci_iken) || 0, Number(selected.uni_mezunu) || 0, Number(selected.diger) || 0],
          ["#7c4d2e", "#c17d51", "#1c6b5a", "#4d9c8a", "#a8d5d0"],
          educationChart
        );
      }

      function updateGraduationChart() {
        const data = window.currentChartData;
        const year = parseInt(document.getElementById("graduationYearSelect").value, 10);
        const selectedYear = year && data.mezuniyetData[year] ? year : data.mezuniyetYears.at(-1);
        if (!selectedYear || !data.mezuniyetData[selectedYear]) return;
        const selected = [...data.mezuniyetData[selectedYear]].sort((a, b) => {
          const left = parseInt(a.yil, 10);
          const right = parseInt(b.yil, 10);
          if (Number.isNaN(left) && Number.isNaN(right)) return 0;
          if (Number.isNaN(left)) return 1;
          if (Number.isNaN(right)) return -1;
          return left - right;
        });
        document.getElementById("graduationYearSelect").value = String(selectedYear);
        graduationChart = createPieChart("graduationChart", selected.map(item => chartLabel(item.yil)), selected.map(item => Number(item.oran) || 0), ["#7c4d2e", "#c17d51", "#1c6b5a", "#4d9c8a", "#a8d5d0", "#9b5e2f", "#b08968", "#2d8370"], graduationChart);
      }

      document.addEventListener("DOMContentLoaded", () => {
        const params = queryParams();
        if (params.program) renderDetail(params);
        else renderDashboard(params);
      });
    </script>
  </body>
</html>
"""


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Database file was not found: {DB_PATH}")

    data = json.dumps(build_data(), ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__DATA__", data)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(html, encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
