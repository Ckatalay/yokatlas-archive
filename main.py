from __future__ import annotations
import argparse
import html
import json
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "yks_aprograms.db"
DEFAULT_YEAR = 2025
DEFAULT_LIMIT = 25
MAX_LIMIT = 100
MISSING_STAT_VALUES = {"", "---", "—"}


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def display_stat(value: object) -> object:
    if value is None:
        return "—"
    text = str(value).strip()
    return "—" if text in MISSING_STAT_VALUES else value


def clamp_int(value: object, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(str(value))
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def parse_year(value: object) -> int:
    try:
        year = int(str(value))
    except (TypeError, ValueError):
        return DEFAULT_YEAR
    return year if 2020 <= year <= 2030 else DEFAULT_YEAR


def parse_tbs(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        cleaned = "".join(ch for ch in str(value) if ch.isdigit())
        return int(cleaned) if cleaned else None
    except (TypeError, ValueError):
        return None


def parse_query_params(path: str) -> dict[str, str]:
    query = parse_qs(urlparse(path).query)
    return {key: values[-1] for key, values in query.items() if values}


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalize_search_text(value: str) -> str:
    normalized = value.translate(
        str.maketrans(
            {
                "İ": "i",
                "I": "i",
                "ı": "i",
                "Ş": "s",
                "ş": "s",
                "Ğ": "g",
                "ğ": "g",
                "Ü": "u",
                "ü": "u",
                "Ö": "o",
                "ö": "o",
                "Ç": "c",
                "ç": "c",
            }
        )
    )
    return normalized.casefold()


def normalized_column_expr(column: str) -> str:
    expr = column
    for source, target in [
        ("İ", "i"),
        ("I", "i"),
        ("ı", "i"),
        ("Ş", "s"),
        ("ş", "s"),
        ("Ğ", "g"),
        ("ğ", "g"),
        ("Ü", "u"),
        ("ü", "u"),
        ("Ö", "o"),
        ("ö", "o"),
        ("Ç", "c"),
        ("ç", "c"),
    ]:
        expr = f"replace({expr}, '{source}', '{target}')"
    return f"lower({expr})"


def build_where_clause(filters: dict[str, str]) -> tuple[str, list[object]]:
    parts: list[str] = []
    params: list[object] = []
    
    uni_norm = normalized_column_expr("p.uni_adi")
    fakulte_norm = normalized_column_expr("p.fakulte")
    program_norm = normalized_column_expr("p.program_adi")
    detay_norm = normalized_column_expr("p.program_detay")
    city_norm = normalized_column_expr("p.sehir_adi")

    query = filters.get("q", "").strip()
    if query:
        pattern = f"%{escape_like(query)}%"
        normalized_pattern = f"%{escape_like(normalize_search_text(query))}%"
        parts.append(
            "("
            "p.uni_adi LIKE ? ESCAPE '\\' OR "
            "p.fakulte LIKE ? ESCAPE '\\' OR "
            "p.program_adi LIKE ? ESCAPE '\\' OR "
            "p.program_detay LIKE ? ESCAPE '\\' OR "
            "p.sehir_adi LIKE ? ESCAPE '\\' OR "
            f"{uni_norm} LIKE ? ESCAPE '\\' OR "
            f"{fakulte_norm} LIKE ? ESCAPE '\\' OR "
            f"{program_norm} LIKE ? ESCAPE '\\' OR "
            f"{detay_norm} LIKE ? ESCAPE '\\' OR "
            f"{city_norm} LIKE ? ESCAPE '\\'"
            ")"
        )
        params.extend([pattern] * 5)
        params.extend([normalized_pattern] * 5)

    if filters.get("university"):
        university = filters["university"]
        parts.append(f"(p.uni_adi LIKE ? ESCAPE '\\' OR {uni_norm} LIKE ? ESCAPE '\\')")
        params.append(f"%{escape_like(university)}%")
        params.append(f"%{escape_like(normalize_search_text(university))}%")

    if filters.get("program"):
        program = filters["program"]
        parts.append(f"(p.program_adi LIKE ? ESCAPE '\\' OR {program_norm} LIKE ? ESCAPE '\\')")
        params.append(f"%{escape_like(program)}%")
        params.append(f"%{escape_like(normalize_search_text(program))}%")

    if filters.get("city"):
        city = filters["city"]
        parts.append(f"(p.sehir_adi LIKE ? ESCAPE '\\' OR {city_norm} LIKE ? ESCAPE '\\')")
        params.append(f"%{escape_like(city)}%")
        params.append(f"%{escape_like(normalize_search_text(city))}%")

    if filters.get("type"):
        parts.append("p.universite_turu = ?")
        params.append(filters["type"])

    max_tbs = filters.get("max_tbs")
    if max_tbs:
        clean_tbs = "NULLIF(NULLIF(NULLIF(TRIM(ys.tbs), ''), '---'), '—')"
        parts.append(f"CAST({clean_tbs} AS INTEGER) <= ?")
        params.append(max_tbs)

    return (("WHERE " + " AND ".join(parts)), params) if parts else ("", params)


def fetch_dashboard_rows(filters: dict[str, str]) -> tuple[list[sqlite3.Row], int, dict[str, int], int, int]:
    year = parse_year(filters.get("year"))
    limit = clamp_int(filters.get("limit"), DEFAULT_LIMIT, 5, MAX_LIMIT)
    page = clamp_int(filters.get("page"), 1, 1, 10_000)
    offset = (page - 1) * limit

    where_clause, where_params = build_where_clause(filters)

    with connect() as conn:
        count_sql = f"""
            SELECT COUNT(*)
            FROM programs p
            LEFT JOIN yearly_stats ys ON ys.yop_kodu = p.yop_kodu AND ys.year = ?
            {where_clause}
        """
        total_matches = conn.execute(count_sql, [year, *where_params]).fetchone()[0]

        rows_sql = f"""
            SELECT
                p.yop_kodu,
                p.uni_adi,
                p.fakulte,
                p.program_adi,
                p.program_detay,
                p.sehir_adi,
                p.universite_turu,
                p.ucret_burs,
                p.ogretim_turu,
                p.muhendis,
                NULLIF(NULLIF(NULLIF(TRIM(ys.tbs), ''), '---'), '—') AS tbs,
                NULLIF(NULLIF(NULLIF(TRIM(ys.taban), ''), '---'), '—') AS taban,
                ys.kontenjan,
                ys.yerlesen
            FROM programs p
            LEFT JOIN yearly_stats ys ON ys.yop_kodu = p.yop_kodu AND ys.year = ?
            {where_clause}
            ORDER BY
                CASE WHEN NULLIF(NULLIF(NULLIF(TRIM(ys.tbs), ''), '---'), '—') IS NULL THEN 1 ELSE 0 END,
                CAST(NULLIF(NULLIF(NULLIF(TRIM(ys.tbs), ''), '---'), '—') AS INTEGER) ASC,
                p.uni_adi ASC,
                p.program_adi ASC
            LIMIT ? OFFSET ?
        """
        rows = conn.execute(rows_sql, [year, *where_params, limit, offset]).fetchall()

        summary = {
            "total_programs": conn.execute("SELECT COUNT(*) FROM programs").fetchone()[0],
            "universities": conn.execute("SELECT COUNT(DISTINCT uni_adi) FROM programs").fetchone()[0],
            "with_year_stats": conn.execute("SELECT COUNT(*) FROM yearly_stats WHERE year = ?", (year,)).fetchone()[0],
            "engineer_programs": conn.execute("SELECT COUNT(*) FROM programs WHERE muhendis = 1").fetchone()[0],
        }

    return rows, total_matches, summary, year, page


def fetch_program_detail(yop_kodu: str) -> dict[str, object] | None:
    with connect() as conn:
        program = conn.execute("SELECT * FROM programs WHERE yop_kodu = ?", (yop_kodu,)).fetchone()
        if not program:
            return None

        yearly_stats = conn.execute(
            "SELECT * FROM yearly_stats WHERE yop_kodu = ? ORDER BY year DESC",
            (yop_kodu,),
        ).fetchall()
        cinsiyet = conn.execute(
            "SELECT * FROM cinsiyet WHERE yop_kodu = ? ORDER BY year DESC",
            (yop_kodu,),
        ).fetchall()
        ogrenim = conn.execute(
            "SELECT * FROM ogrenim WHERE yop_kodu = ? ORDER BY year DESC",
            (yop_kodu,),
        ).fetchall()
        mezuniyet = conn.execute(
            "SELECT * FROM mezuniyet WHERE yop_kodu = ? ORDER BY year DESC, mezuniyet_yili DESC",
            (yop_kodu,),
        ).fetchall()

    return {
        "program": program,
        "yearly_stats": yearly_stats,
        "cinsiyet": cinsiyet,
        "ogrenim": ogrenim,
        "mezuniyet": mezuniyet,
    }


def metric_card(label: str, value: object, note: str = "") -> str:
    return f"""
    <div class=\"metric-card\">
      <div class=\"metric-label\">{esc(label)}</div>
      <div class=\"metric-value\">{esc(value)}</div>
      <div class=\"metric-note\">{esc(note)}</div>
    </div>
    """


def build_form(filters: dict[str, str], total_matches: int, page: int, limit: int, year: int) -> str:
    def option_list(values: list[int], selected: int) -> str:
        return "".join(
            f'<option value="{value}" {"selected" if value == selected else ""}>{value}</option>'
            for value in values
        )

    return f"""
    <form class=\"filter-panel\" method=\"get\">
      <div class=\"field field-wide\">
        <label for=\"q\">Ara</label>
        <input id=\"q\" name=\"q\" value=\"{esc(filters.get('q', ''))}\" placeholder=\"Üniversite, bölüm, şehir veya fakülte\" />
      </div>
      <div class=\"field field-compact\">
        <label for=\"year\">Yıl</label>
        <select id=\"year\" name=\"year\">{option_list([2025, 2024, 2023, 2022], year)}</select>
      </div>
      <div class=\"field field-compact\">
        <label for=\"limit\">Satır</label>
        <select id=\"limit\" name=\"limit\">{option_list([10, 25, 50, 100], limit)}</select>
      </div>
      <div class=\"field\">
        <label for=\"max_tbs\">En yüksek TBS</label>
        <input id=\"max_tbs\" name=\"max_tbs\" value=\"{esc(filters.get('max_tbs', ''))}\" placeholder=\"İsteğe bağlı\" />
      </div>
      <div class=\"field\">
        <label for=\"type\">Tür</label>
        <input id=\"type\" name=\"type\" value=\"{esc(filters.get('type', ''))}\" placeholder=\"Devlet / Vakıf\" />
      </div>
      <div class=\"field\">
        <label for=\"city\">Şehir</label>
        <input id=\"city\" name=\"city\" value=\"{esc(filters.get('city', ''))}\" placeholder=\"İstanbul\" />
      </div>
      <div class=\"field\">
        <label for=\"program\">Bölüm</label>
        <input id=\"program\" name=\"program\" value=\"{esc(filters.get('program', ''))}\" placeholder=\"Mühendislik\" />
      </div>
      <div class=\"field\">
        <label for=\"university\">Üniversite</label>
        <input id=\"university\" name=\"university\" value=\"{esc(filters.get('university', ''))}\" placeholder=\"Koç\" />
      </div>
      <div class=\"actions\">
        <button type=\"submit\">Filtreleri uygula</button>
        <a class=\"ghost\" href=\"/\">Sıfırla</a>
      </div>
      <input type=\"hidden\" name=\"page\" value=\"1\" />
    </form>
    <div class=\"results-bar\">
      <div>{esc(total_matches)} eşleşen program</div>
      <div>Sayfa {page} · {limit} satır gösteriliyor</div>
    </div>
    """

def build_table(rows: list[sqlite3.Row], year: int) -> str:
    if not rows:
        return """
        <div class=\"empty-state\">
          <h3>Bu filtrelerle eşleşen program yok.</h3>
          <p>TBS sınırını kaldırmayı veya daha geniş bir terimle aramayı deneyin.</p>
        </div>
        """

    body = []
    for index, row in enumerate(rows, 1):
        tbs = display_stat(row["tbs"])
        body.append(
            f"""
            <tr>
              <td class=\"rank\">{index}</td>
              <td>
                <a class=\"detail-link\" href=\"/?program={esc(row['yop_kodu'])}&year={year}\">{esc(row['uni_adi'])}</a>
                <div class=\"subtle\">{esc(row['sehir_adi'])} · {esc(row['universite_turu'])}</div>
              </td>
              <td>
                <div class=\"program-name\">{esc(row['program_adi'])}</div>
                <div class=\"subtle\">{esc(row['fakulte'])}</div>
              </td>
              <td>{esc(row['program_detay'])}</td>
              <td>
                <div class=\"tbs-wrap\">
                  <span class=\"tbs-pill\">{esc(tbs)}</span>
                </div>
              </td>
              <td>{esc(display_stat(row['taban']))}</td>
              <td>{esc(display_stat(row['kontenjan']))}</td>
              <td>{esc(display_stat(row['yerlesen']))}</td>
            </tr>
            """
        )

    return f"""
    <div class=\"table-shell\">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Üniversite</th>
            <th>Bölüm</th>
            <th>Detaylar</th>
            <th>TBS {year}</th>
            <th>Taban</th>
            <th>Kontenjan</th>
            <th>Yerleşen</th>
          </tr>
        </thead>
        <tbody>
          {''.join(body)}
        </tbody>
      </table>
    </div>
    """


def build_pagination(filters: dict[str, str], page: int, limit: int, total_matches: int) -> str:
    total_pages = max(1, (total_matches + limit - 1) // limit)
    nav = []
    for label, target_page, disabled in [
        ("Önceki", max(1, page - 1), page <= 1),
        ("Sonraki", min(total_pages, page + 1), page >= total_pages),
    ]:
        params = dict(filters)
        params["page"] = str(target_page)
        params["limit"] = str(limit)
        href = "?" + urlencode(params)
        nav.append(f'<a class="pager {"disabled" if disabled else ""}" href="{href}">{label}</a>')

    return f"""
    <div class=\"pagination\">
      <div>Sayfa {page} / {total_pages}</div>
      <div class=\"pager-row\">{''.join(nav)}</div>
    </div>
    """


def render_dashboard(filters: dict[str, str]) -> str:
    rows, total_matches, summary, year, page = fetch_dashboard_rows(filters)
    limit = clamp_int(filters.get("limit"), DEFAULT_LIMIT, 5, MAX_LIMIT)

    body = f"""
    <html lang=\"en\">
      <head>
        <meta charset=\"utf-8\" />
        <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
        <title>YÖKAtlas Arşiv</title>
        <style>
          :root {{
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
          }}
          * {{ box-sizing: border-box; }}
          body {{
            margin: 0;
            color: var(--text);
            background:
              radial-gradient(circle at top left, rgba(236, 189, 137, 0.6), transparent 32%),
              radial-gradient(circle at top right, rgba(133, 188, 180, 0.35), transparent 24%),
              linear-gradient(180deg, var(--bg) 0%, #f7f1e7 100%);
            font-family: "Segoe UI", "SF Pro Display", "Avenir Next", sans-serif;
          }}
          .wrap {{ max-width: 1480px; margin: 0 auto; padding: 28px 20px 40px; }}
          .hero {{
            padding: 30px;
            border: 1px solid var(--line);
            border-radius: 28px;
            background: linear-gradient(135deg, rgba(255,255,255,.92), rgba(255,249,240,.78));
            box-shadow: var(--shadow);
            backdrop-filter: blur(14px);
          }}
          .eyebrow {{
            display: inline-flex;
            gap: 8px;
            align-items: center;
            padding: 8px 12px;
            border-radius: 999px;
            background: rgba(124, 77, 46, 0.08);
            color: var(--accent);
            font-size: 12px;
            letter-spacing: .12em;
            text-transform: uppercase;
            font-weight: 700;
          }}
          h1 {{
            margin: 14px 0 10px;
            font-size: clamp(2.2rem, 4vw, 4.4rem);
            line-height: .96;
            letter-spacing: -0.05em;
          }}
          .hero p {{ color: var(--muted); max-width: 66ch; margin: 0; font-size: 1.02rem; line-height: 1.6; }}
          .hero-foot {{ margin-top: 18px; color: var(--muted); font-size: .95rem; }}
          .layout {{ display: grid; grid-template-columns: 1fr; gap: 18px; margin-top: 18px; }}
          .filter-panel, .table-shell, .empty-state, .pagination {{
            background: var(--panel-strong);
            border: 1px solid var(--line);
            border-radius: 24px;
            box-shadow: var(--shadow);
          }}
          .filter-panel {{
            display: grid;
            grid-template-columns: 2fr repeat(7, minmax(0, 1fr));
            gap: 14px;
            padding: 18px;
            align-items: end;
          }}
          .field {{ display: grid; gap: 8px; }}
          .field-compact {{ min-width: 140px; }}
          .field label {{ font-size: .78rem; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); font-weight: 700; }}
          input, select, button {{
            width: 100%;
            border-radius: 14px;
            border: 1px solid rgba(31,35,40,.12);
            background: #fff;
            color: var(--text);
            padding: 12px 14px;
            font: inherit;
          }}
          button, .ghost, .pager {{
            display: inline-flex; align-items: center; justify-content: center; gap: 8px;
            text-decoration: none; cursor: pointer;
          }}
          button {{ background: linear-gradient(135deg, var(--accent), #a36b45); color: white; border-color: transparent; font-weight: 700; }}
          .ghost {{ padding: 12px 14px; border-radius: 14px; border: 1px solid rgba(31,35,40,.12); color: var(--text); background: rgba(255,255,255,.72); }}
          .actions {{ display: flex; gap: 10px; align-items: center; grid-column: span 2; }}
          .field-wide {{ grid-column: span 2; }}
          .results-bar, .pagination {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 16px 18px; }}
          .results-bar {{ color: var(--muted); }}
          .table-shell {{ overflow: auto; }}
          table {{ width: 100%; border-collapse: collapse; min-width: 1180px; }}
          thead th {{
            position: sticky; top: 0;
            background: linear-gradient(180deg, rgba(255,255,255,.98), rgba(255,255,255,.92));
            border-bottom: 1px solid var(--line);
            text-align: left;
            padding: 14px 16px;
            font-size: .78rem;
            letter-spacing: .12em;
            text-transform: uppercase;
            color: var(--muted);
          }}
          tbody td {{ border-bottom: 1px solid rgba(31,35,40,.06); padding: 14px 16px; vertical-align: top; }}
          tbody tr:hover {{ background: rgba(124, 77, 46, 0.035); }}
          .rank {{ font-weight: 800; color: var(--accent); width: 54px; }}
          .detail-link {{ color: var(--text); font-weight: 800; text-decoration: none; }}
          .detail-link:hover {{ color: var(--accent-2); }}
          .program-name {{ font-weight: 800; }}
          .subtle {{ color: var(--muted); font-size: .88rem; margin-top: 4px; }}
          .tbs-wrap {{ display: grid; gap: 8px; min-width: 150px; }}
          .tbs-pill {{
            display: inline-flex; width: fit-content; padding: 6px 10px;
            border-radius: 999px; background: rgba(28, 107, 90, 0.1); color: var(--accent-2);
            font-weight: 700;
          }}
          .tbs-bar {{ height: 7px; border-radius: 999px; background: rgba(31,35,40,.08); overflow: hidden; }}
          .tbs-bar span {{ display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #1c6b5a, #8dbd57); }}
          .empty-state {{ padding: 36px; }}
          .empty-state h3 {{ margin: 0 0 8px; }}
          .empty-state p {{ margin: 0; color: var(--muted); }}
          .pager {{ padding: 10px 14px; border-radius: 999px; border: 1px solid rgba(31,35,40,.12); color: var(--text); background: rgba(255,255,255,.72); }}
          .pager.disabled {{ opacity: .45; pointer-events: none; }}
          .pager-row {{ display: flex; gap: 10px; }}
          @media (max-width: 1180px) {{
            .filter-panel {{ grid-template-columns: 1fr; }}
            .field-wide, .actions {{ grid-column: span 1; }}
          }}
          @media (max-width: 760px) {{
            .wrap {{ padding: 16px; }}
            .hero, .table-shell, .empty-state, .pagination, .filter-panel {{ border-radius: 20px; }}
            .pagination, .results-bar {{ flex-direction: column; align-items: start; }}
            .pager-row {{ width: 100%; }}
          }}
        </style>
      </head>
      <body>
        <div class=\"wrap\">
          <section class=\"hero\">
            <div>
              <div class=\"eyebrow\">YÖKAtlas Arşiv</div>
              <h1>Silinen YÖKAtlas verilerinin bir kısmı</h1>
              <p>Elinizde data varsa lütfen pull request atın.</p>
            </div>
          </section>

          <section class=\"layout\">
            {build_form(filters, total_matches, page, limit, year)}
            {build_table(rows, year)}
            {build_pagination(filters, page, limit, total_matches)}
          </section>
        </div>
      </body>
    </html>
    """
    return body


def render_detail(yop_kodu: str, year: int) -> str:
    data = fetch_program_detail(yop_kodu)
    if not data:
        return render_error_page(f"Program {yop_kodu} was not found.")

    program = data["program"]
    yearly_stats = data["yearly_stats"]
    cinsiyet = data["cinsiyet"]
    ogrenim = data["ogrenim"]
    mezuniyet = data["mezuniyet"]

    tags = [program["universite_turu"], program["ucret_burs"], program["ogretim_turu"]]
    tag_html = "".join(f'<span class="tag">{esc(tag)}</span>' for tag in tags if tag)

    yearly_rows = [
        f"<tr><td>{esc(row['year'])}</td><td>{esc(display_stat(row['tbs']))}</td><td>{esc(display_stat(row['taban']))}</td><td>{esc(display_stat(row['kontenjan']))}</td><td>{esc(display_stat(row['yerlesen']))}</td></tr>"
        for row in yearly_stats
    ] or ['<tr><td colspan="5">Yıllık istatistik bulunamadı.</td></tr>']

    # Prepare data for pie charts
    cinsiyet_by_year = {row['year']: {'erkek': row['erkek'], 'kiz': row['kiz']} for row in cinsiyet}
    ogrenim_by_year = {row['year']: {'yeni_mezun': row['yeni_mezun'], 'hic_yerlesmedim': row['hic_yerlesmedim'], 'ogrenci_iken': row['ogrenci_iken'], 'uni_mezunu': row['uni_mezunu'], 'diger': row['diger']} for row in ogrenim}
    mezuniyet_by_year = {}
    for row in mezuniyet:
        if row['oran'] is None:
            continue
        if row['year'] not in mezuniyet_by_year:
            mezuniyet_by_year[row['year']] = []
        mezuniyet_by_year[row['year']].append({'yil': row['mezuniyet_yili'], 'oran': row['oran']})

    cinsiyet_years = sorted(
      y for y, values in cinsiyet_by_year.items()
      if any(value is not None for value in values.values())
    ) or [year]
    ogrenim_years = sorted(
      y for y, values in ogrenim_by_year.items()
      if any(value is not None for value in values.values())
    ) or [year]
    mezuniyet_years = sorted(mezuniyet_by_year.keys()) or [year]
    default_gender_year = cinsiyet_years[-1]
    default_education_year = ogrenim_years[-1]
    default_graduation_year = DEFAULT_YEAR if DEFAULT_YEAR in mezuniyet_years else mezuniyet_years[-1]

    cinsiyet_json = json.dumps(cinsiyet_by_year)
    ogrenim_json = json.dumps(ogrenim_by_year)
    mezuniyet_json = json.dumps(mezuniyet_by_year)
    cinsiyet_years_json = json.dumps(cinsiyet_years)
    ogrenim_years_json = json.dumps(ogrenim_years)
    mezuniyet_years_json = json.dumps(mezuniyet_years)

    body = f"""
    <html lang=\"tr\">
      <head>
        <meta charset=\"utf-8\" />
        <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
        <title>{esc(program['uni_adi'])} · {esc(program['program_adi'])} | YÖKAtlas Arşiv</title>
        <script src=\"https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js\"></script>
        <style>
          :root {{
            color-scheme: light;
            --bg: #f4efe6;
            --panel: rgba(255,255,255,.88);
            --text: #1f2328;
            --muted: #6a6f77;
            --accent: #7c4d2e;
            --accent-2: #1c6b5a;
            --line: rgba(31,35,40,.09);
            --shadow: 0 24px 80px rgba(58, 40, 20, 0.12);
          }}
          * {{ box-sizing: border-box; }}
          body {{ margin: 0; color: var(--text); background: linear-gradient(180deg, var(--bg), #f7f1e7); font-family: "Segoe UI", "SF Pro Display", "Avenir Next", sans-serif; }}
          .wrap {{ max-width: 1280px; margin: 0 auto; padding: 28px 20px 40px; }}
          .detail-shell {{ background: var(--panel); border: 1px solid var(--line); border-radius: 28px; box-shadow: var(--shadow); padding: 24px; }}
          .topline {{ display: flex; justify-content: space-between; gap: 16px; align-items: start; flex-wrap: wrap; }}
          h1 {{ margin: 8px 0 8px; font-size: clamp(2rem, 4vw, 3.8rem); line-height: .98; letter-spacing: -0.05em; }}
          .subtle {{ color: var(--muted); }}
          .back-link {{ color: var(--accent-2); font-weight: 800; text-decoration: none; }}
          .code-chip {{ display: inline-flex; padding: 8px 12px; border-radius: 999px; background: rgba(28, 107, 90, 0.1); color: var(--accent-2); font-weight: 800; }}
          .tag-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
          .tag {{ padding: 7px 10px; border-radius: 999px; background: rgba(124, 77, 46, 0.08); color: var(--accent); font-size: .85rem; font-weight: 700; }}
          .metric-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 18px; }}
          .metric-card {{ border-radius: 20px; background: linear-gradient(180deg, #fff, #fff9f1); border: 1px solid var(--line); padding: 16px; }}
          .metric-label {{ font-size: .76rem; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); font-weight: 700; }}
          .metric-value {{ font-size: 1.8rem; letter-spacing: -0.04em; margin-top: 8px; font-weight: 800; }}
          .section {{ margin-top: 18px; }}
          .section h2 {{ margin: 0 0 10px; font-size: 1rem; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); }}
          .section-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
          .year-selector {{ padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: white; color: var(--text); font-size: .9rem; cursor: pointer; }}
          .chart-container {{ position: relative; height: 300px; margin-top: 12px; }}
          .table-wrap {{ overflow: auto; border-radius: 18px; background: white; border: 1px solid var(--line); }}
          table {{ width: 100%; min-width: 720px; border-collapse: collapse; overflow: hidden; background: white; }}
          th, td {{ padding: 11px 12px; border-bottom: 1px solid rgba(31,35,40,.08); text-align: left; }}
          th {{ color: var(--muted); text-transform: uppercase; letter-spacing: .12em; font-size: .74rem; }}
          .grid {{ display: grid; grid-template-columns: 1fr; gap: 18px; margin-top: 18px; }}
          .chart-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; margin-top: 28px; }}
          .chart-grid .section {{ margin-top: 0; }}
          @media (max-width: 1080px) {{ .metric-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
          @media (max-width: 1180px) {{ .chart-grid {{ grid-template-columns: 1fr; }} }}
          @media (max-width: 760px) {{ .wrap {{ padding: 16px; }} .metric-grid {{ grid-template-columns: 1fr; }} }}
        </style>
      </head>
      <body>
        <div class=\"wrap\">
          <div class=\"detail-shell\">
            <div class=\"topline\">
              <div>
                <a class=\"back-link\" href=\"/?year={year}\">← Ana sayfaya dön</a>
                <div class=\"code-chip\">{esc(program['yop_kodu'])}</div>
                <h1>{esc(program['uni_adi'])}<br />{esc(program['program_adi'])}</h1>
                <div class=\"subtle\">{esc(program['fakulte'])} · {esc(program['sehir_adi'])}</div>
                <div class=\"tag-row\">{tag_html}</div>
              </div>
            </div>

            <div class="section">
              <h2>Yıllık puan ve kontenjan</h2>
              <div class="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Yıl</th>
                      <th>TBS</th>
                      <th>Taban</th>
                      <th>Kontenjan</th>
                      <th>Yerleşen</th>
                    </tr>
                  </thead>
                  <tbody>
                    {''.join(yearly_rows)}
                  </tbody>
                </table>
              </div>
            </div>

              <div class="chart-grid">
                <div class="section">
                  <div class="section-header">
                    <h2 style="margin: 0;">Cinsiyet dağılımı</h2>
                    <select class="year-selector" id="genderYearSelect" onchange="updateGenderChart()">
                      <option value="">— Yıl seçin —</option>
                    </select>
                  </div>
                  <div class="chart-container"><canvas id="genderChart"></canvas></div>
                </div>

                <div class="section">
                  <div class="section-header">
                    <h2 style="margin: 0;">Öğrenim durumu</h2>
                    <select class="year-selector" id="educationYearSelect" onchange="updateEducationChart()">
                      <option value="">— Yıl seçin —</option>
                    </select>
                  </div>
                  <div class="chart-container"><canvas id="educationChart"></canvas></div>
                </div>

                <div class="section">
                  <div class="section-header">
                    <h2 style="margin: 0;">Mezuniyet yılı dağılımı</h2>
                    <select class="year-selector" id="graduationYearSelect" onchange="updateGraduationChart()">
                      <option value="">— Yıl seçin —</option>
                    </select>
                  </div>
                  <div class="chart-container"><canvas id="graduationChart"></canvas></div>
                </div>
            </div>
          </div>
        </div>

        <script>
          const cinsiyet_data = {cinsiyet_json};
          const ogrenim_data = {ogrenim_json};
          const mezuniyet_data = {mezuniyet_json};
          const cinsiyet_years = {cinsiyet_years_json};
          const ogrenim_years = {ogrenim_years_json};
          const mezuniyet_years = {mezuniyet_years_json};
          const default_gender_year = {default_gender_year};
          const default_education_year = {default_education_year};
          const default_graduation_year = {default_graduation_year};

          let genderChart = null;
          let educationChart = null;
          let graduationChart = null;

          function formatPercent(value, total) {{
            if (!total) return '0%';
            return `${{((value / total) * 100).toFixed(1)}}%`;
          }}

          function pieTooltipLabel(context) {{
            const value = Number(context.raw) || 0;
            const data = context.dataset.data.map(Number);
            const total = data.reduce((sum, item) => sum + item, 0);
            return `${{context.label}}: ${{formatPercent(value, total)}}`;
          }}

          function chartLabel(value) {{
            const text = String(value ?? '').trim();
            return text || 'Bilinmiyor';
          }}

          function createPieChart(canvasId, labels, values, colors, chartRef) {{
            const canvas = document.getElementById(canvasId);
            if (!canvas) return chartRef;
            const filtered = labels
              .map((label, index) => ({{ label, value: Number(values[index]) || 0, color: colors[index] }}))
              .filter(item => item.value > 0);
            const chartLabels = filtered.length ? filtered.map(item => item.label) : labels;
            const chartValues = filtered.length ? filtered.map(item => item.value) : values.map(value => Number(value) || 0);
            const chartColors = filtered.length ? filtered.map(item => item.color) : colors;
            const ctx = canvas.getContext('2d');
            if (chartRef) chartRef.destroy();
            return new Chart(ctx, {{
              type: 'pie',
              data: {{
                labels: chartLabels,
                datasets: [{{
                  data: chartValues,
                  backgroundColor: chartColors,
                    borderColor: 'transparent',
                  borderWidth: 0,
                  hoverBorderWidth: 0,
                  hoverOffset: 0
                }}]
              }},
              options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                  legend: {{ position: 'bottom' }},
                  tooltip: {{ callbacks: {{ label: pieTooltipLabel }} }}
                }}
              }}
            }});
          }}

          function initYearSelect(selectId, years, defaultYear) {{
            const select = document.getElementById(selectId);
            if (!select) return;
            years.forEach(y => {{
              const option = document.createElement('option');
              option.value = y;
              option.textContent = y;
              select.appendChild(option);
            }});
            select.value = String(defaultYear);
          }}

          function pickChartYear(selectId, dataByYear, fallbackYears) {{
            const select = document.getElementById(selectId);
            const selectedYear = parseInt(select?.value);
            if (selectedYear && dataByYear[selectedYear]) {{
              const values = Object.values(dataByYear[selectedYear]).map(Number).filter(value => !Number.isNaN(value));
              if (values.length && values.some(value => value > 0)) return selectedYear;
            }}
            for (let index = fallbackYears.length - 1; index >= 0; index -= 1) {{
              const year = fallbackYears[index];
              if (!dataByYear[year]) continue;
              const values = Object.values(dataByYear[year]).map(Number).filter(value => !Number.isNaN(value));
              if (values.length && values.some(value => value > 0)) return year;
            }}
            return fallbackYears[fallbackYears.length - 1];
          }}

          function initYearSelects() {{
            initYearSelect('genderYearSelect', cinsiyet_years, default_gender_year);
            initYearSelect('educationYearSelect', ogrenim_years, default_education_year);
            initYearSelect('graduationYearSelect', mezuniyet_years, default_graduation_year);
          }}

          function updateGenderChart() {{
            const selectedYear = pickChartYear('genderYearSelect', cinsiyet_data, cinsiyet_years);
            if (!selectedYear || !cinsiyet_data[selectedYear]) return;
            const data = cinsiyet_data[selectedYear];
            const select = document.getElementById('genderYearSelect');
            if (select) select.value = String(selectedYear);
            genderChart = createPieChart(
              'genderChart',
              ['Erkek', 'Kadın'],
              [Number(data.erkek) || 0, Number(data.kiz) || 0],
              ['#7c4d2e', '#1c6b5a'],
              genderChart
            );
          }}

          function updateEducationChart() {{
            const selectedYear = pickChartYear('educationYearSelect', ogrenim_data, ogrenim_years);
            if (!selectedYear || !ogrenim_data[selectedYear]) return;
            const data = ogrenim_data[selectedYear];
            const select = document.getElementById('educationYearSelect');
            if (select) select.value = String(selectedYear);
            educationChart = createPieChart(
              'educationChart',
              ['Liseden yeni mezun', 'Daha önce hiç üniversiteye yerleşmemiş', 'Üniversitede öğrenci iken', 'Daha önce bir üniversiteden mezun olmuş', 'Diğer'],
              [Number(data.yeni_mezun) || 0, Number(data.hic_yerlesmedim) || 0, Number(data.ogrenci_iken) || 0, Number(data.uni_mezunu) || 0, Number(data.diger) || 0],
              ['#7c4d2e', '#c17d51', '#1c6b5a', '#4d9c8a', '#a8d5d0'],
              educationChart
            );
          }}

          function updateGraduationChart() {{
            const year = parseInt(document.getElementById('graduationYearSelect').value);
            const selectedYear = year && mezuniyet_data[year] ? year : mezuniyet_years[mezuniyet_years.length - 1];
            if (!selectedYear || !mezuniyet_data[selectedYear]) return;
            const data = mezuniyet_data[selectedYear].sort((a, b) => {{
              const left = parseInt(a.yil);
              const right = parseInt(b.yil);
              if (Number.isNaN(left) && Number.isNaN(right)) return 0;
              if (Number.isNaN(left)) return 1;
              if (Number.isNaN(right)) return -1;
              return left - right;
            }});
            const select = document.getElementById('graduationYearSelect');
            if (select) select.value = String(selectedYear);
            graduationChart = createPieChart(
              'graduationChart',
              data.map(d => chartLabel(d.yil)),
              data.map(d => Number(d.oran) || 0),
              ['#7c4d2e', '#c17d51', '#1c6b5a', '#4d9c8a', '#a8d5d0', '#9b5e2f', '#b08968', '#2d8370'],
              graduationChart
            );
          }}

          document.addEventListener('DOMContentLoaded', () => {{
            initYearSelects();
            updateGenderChart();
            updateEducationChart();
            updateGraduationChart();
          }});
        </script>
      </body>
    </html>
    """
    return body


def render_error_page(message: str) -> str:
    return f"""
    <html lang="tr"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>YÖKAtlas Arşiv</title>
    <style>
      body {{ margin: 0; font-family: "Segoe UI", sans-serif; background: linear-gradient(180deg, #f4efe6, #f7f1e7); color: #1f2328; }}
      .wrap {{ max-width: 900px; margin: 0 auto; padding: 40px 20px; }}
      .card {{ background: rgba(255,255,255,.9); border: 1px solid rgba(31,35,40,.09); border-radius: 24px; padding: 28px; box-shadow: 0 24px 80px rgba(58, 40, 20, 0.12); }}
      a {{ color: #1c6b5a; font-weight: 800; text-decoration: none; }}
    </style>
    </head><body><div class="wrap"><div class="card"><h1>Bir hata oluştu</h1><p>{esc(message)}</p><p><a href="/">Ana sayfaya dön</a></p></div></div></body></html>
    """


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        try:
            params = parse_query_params(self.path)
            program_code = params.get("program", "").strip()
            year = parse_year(params.get("year"))
            if program_code:
                html_page = render_detail(program_code, year)
            else:
                html_page = render_dashboard(params)
            payload = html_page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except Exception as exc:  # pragma: no cover - defensive fallback for the web server
            payload = render_error_page(str(exc)).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        sys.stdout.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), format % args))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run YÖKAtlas Arşiv.")
    parser.add_argument("--host", default="127.0.0.1", help="Address to bind")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind")
    args = parser.parse_args()

    if not DB_PATH.exists():
        raise SystemExit(f"Database file was not found: {DB_PATH}")

    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"YÖKAtlas Arşiv is running at: http://{args.host}:{args.port}")
    print(f"Using database: {DB_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
