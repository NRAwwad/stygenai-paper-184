#!/usr/bin/env python3
"""Local browser UI for editing final manual translations."""

from __future__ import annotations

import argparse
import csv
import json
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


CSV_PATH_CANDIDATES = (
    Path("github_upload_package/outputs/manual_translations_final.csv"),
    Path("outputs/manual_translations_final.csv"),
)

DEFAULT_COLUMNS = [
    "id",
    "source_language",
    "target_language",
    "source_text",
    "human_translation",
    "status",
    "flagged",
    "notes",
    "last_updated",
]

REQUIRED_COLUMNS = ["id", "source_text", "human_translation"]
FILE_LOCK = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resolve_csv_path(explicit_path: str | None = None) -> Path:
    if explicit_path:
        return Path(explicit_path).expanduser().resolve()

    script_dir = Path(__file__).resolve().parent
    search_roots = [
        Path.cwd(),
        script_dir,
        script_dir.parent,
        script_dir.parent.parent,
    ]

    seen: set[Path] = set()
    for root in search_roots:
        for relative_path in CSV_PATH_CANDIDATES:
            candidate = (root / relative_path).resolve()
            if candidate in seen:
                continue
            seen.add(candidate)
            if candidate.exists():
                return candidate

    return (Path.cwd() / CSV_PATH_CANDIDATES[0]).resolve()


def read_rows(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        fieldnames = list(reader.fieldnames or [])

        missing = [column for column in REQUIRED_COLUMNS if column not in fieldnames]
        if missing:
            missing_text = ", ".join(missing)
            raise ValueError(f"CSV is missing required column(s): {missing_text}")

        for column in DEFAULT_COLUMNS:
            if column not in fieldnames:
                fieldnames.append(column)

        rows: list[dict[str, str]] = []
        for row in reader:
            rows.append({column: row.get(column, "") or "" for column in fieldnames})

    return fieldnames, rows


def write_rows(csv_path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = csv_path.with_name(f".{csv_path.name}.{int(time.time() * 1000)}.tmp")

    with temp_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in fieldnames})

    temp_path.replace(csv_path)


def truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def row_for_client(row: dict[str, str], index: int) -> dict[str, str | int]:
    client_row: dict[str, str | int] = {"_index": index}
    for column in DEFAULT_COLUMNS:
        client_row[column] = row.get(column, "")
    return client_row


def counts_for(rows: list[dict[str, str]]) -> dict[str, int]:
    translated = sum(1 for row in rows if row.get("human_translation", "").strip())
    flagged = sum(1 for row in rows if truthy(row.get("flagged", "")))
    total = len(rows)
    return {
        "total": total,
        "translated": translated,
        "empty": total - translated,
        "flagged": flagged,
    }


def load_payload(csv_path: Path) -> dict[str, Any]:
    with FILE_LOCK:
        _, rows = read_rows(csv_path)

    return {
        "path": str(csv_path),
        "rows": [row_for_client(row, index) for index, row in enumerate(rows)],
        "counts": counts_for(rows),
    }


def update_translation(
    csv_path: Path,
    row_id: str,
    index: int | None,
    human_translation: str,
) -> dict[str, Any]:
    with FILE_LOCK:
        fieldnames, rows = read_rows(csv_path)
        target_index: int | None = None

        if row_id:
            for current_index, row in enumerate(rows):
                if row.get("id") == row_id:
                    target_index = current_index
                    break

        if target_index is None and index is not None and 0 <= index < len(rows):
            target_index = index

        if target_index is None:
            raise IndexError("Could not find the selected row in the CSV.")

        row = rows[target_index]
        row["human_translation"] = human_translation
        if "status" in fieldnames:
            row["status"] = "translated" if human_translation.strip() else "untranslated"
        if "last_updated" in fieldnames:
            row["last_updated"] = now_iso()

        write_rows(csv_path, fieldnames, rows)

    return {
        "row": row_for_client(row, target_index),
        "counts": counts_for(rows),
        "saved_at": datetime.now().strftime("%H:%M:%S"),
    }


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Manual Translation CSV Editor</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f7f8f5;
      --ink: #17211b;
      --muted: #5f6b63;
      --line: #d7ded8;
      --panel: #ffffff;
      --accent: #0f766e;
      --accent-dark: #115e59;
      --warn: #9a3412;
      --soft: #eef6f3;
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      min-height: 100vh;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }

    header {
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      gap: 24px;
      padding: 24px clamp(16px, 4vw, 48px) 18px;
      border-bottom: 1px solid var(--line);
      background: #ffffff;
    }

    h1,
    h2,
    p {
      margin: 0;
    }

    h1 {
      font-size: 28px;
      line-height: 1.15;
      font-weight: 760;
    }

    h2 {
      font-size: 16px;
      margin-bottom: 10px;
    }

    .eyebrow {
      color: var(--muted);
      font-size: 13px;
      margin-bottom: 5px;
    }

    .save-state {
      min-width: 190px;
      color: var(--muted);
      font-size: 14px;
      text-align: right;
    }

    .save-state.dirty {
      color: var(--warn);
    }

    .save-state.saved {
      color: var(--accent-dark);
    }

    .workspace {
      display: grid;
      grid-template-columns: minmax(260px, 340px) 1fr;
      min-height: calc(100vh - 93px);
    }

    aside {
      padding: 20px;
      border-right: 1px solid var(--line);
      background: #fbfcfa;
    }

    .filters {
      display: grid;
      gap: 12px;
    }

    label {
      display: grid;
      gap: 6px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 650;
    }

    input,
    select,
    textarea,
    button {
      font: inherit;
    }

    input,
    select,
    textarea {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #ffffff;
      color: var(--ink);
      outline: none;
    }

    input,
    select {
      min-height: 40px;
      padding: 8px 10px;
    }

    input:focus,
    select:focus,
    textarea:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(15, 118, 110, 0.15);
    }

    .stats {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
      margin: 16px 0;
    }

    .stat {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      background: #ffffff;
    }

    .stat strong {
      display: block;
      font-size: 20px;
      line-height: 1;
      margin-bottom: 5px;
    }

    .stat span {
      color: var(--muted);
      font-size: 12px;
    }

    .row-list {
      height: min(52vh, 520px);
      margin-top: 12px;
    }

    .editor {
      padding: 20px clamp(16px, 3vw, 36px) 28px;
      min-width: 0;
    }

    .meta {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 16px;
      color: var(--muted);
      font-size: 13px;
    }

    .pill {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 6px 9px;
      background: #ffffff;
    }

    .panels {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 18px;
      align-items: stretch;
    }

    .panel {
      min-width: 0;
    }

    .source-box,
    textarea {
      min-height: 430px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      line-height: 1.75;
      font-size: 18px;
    }

    .source-box {
      padding: 16px;
      overflow: auto;
      white-space: pre-wrap;
    }

    textarea {
      resize: vertical;
      padding: 14px;
    }

    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 12px;
    }

    button {
      min-height: 40px;
      border: 1px solid var(--accent);
      border-radius: 8px;
      padding: 8px 13px;
      color: #ffffff;
      background: var(--accent);
      cursor: pointer;
      font-weight: 700;
    }

    button.secondary {
      color: var(--accent-dark);
      background: var(--soft);
    }

    button:disabled {
      cursor: not-allowed;
      opacity: 0.55;
    }

    .empty {
      margin-top: 32px;
      color: var(--muted);
    }

    @media (max-width: 900px) {
      header {
        align-items: flex-start;
        flex-direction: column;
      }

      .save-state {
        text-align: left;
      }

      .workspace,
      .panels {
        grid-template-columns: 1fr;
      }

      aside {
        border-right: 0;
        border-bottom: 1px solid var(--line);
      }

      .row-list {
        height: 220px;
      }
    }
  </style>
</head>
<body>
  <header>
    <div>
      <p class="eyebrow" id="csvPath">Loading CSV</p>
      <h1>Source Text and Human Translation</h1>
    </div>
    <div class="save-state" id="saveState">Loading...</div>
  </header>

  <main class="workspace">
    <aside>
      <div class="filters">
        <label>
          Search
          <input id="search" type="search" placeholder="ID, source, or translation">
        </label>
        <label>
          Source language
          <select id="languageFilter">
            <option value="">All source languages</option>
          </select>
        </label>
        <label>
          Translation
          <select id="translationFilter">
            <option value="all">All rows</option>
            <option value="filled">Has human translation</option>
            <option value="empty">Missing human translation</option>
            <option value="flagged">Flagged</option>
          </select>
        </label>
      </div>

      <div class="stats">
        <div class="stat"><strong id="totalCount">0</strong><span>Total</span></div>
        <div class="stat"><strong id="translatedCount">0</strong><span>Translated</span></div>
        <div class="stat"><strong id="emptyCount">0</strong><span>Empty</span></div>
        <div class="stat"><strong id="flaggedCount">0</strong><span>Flagged</span></div>
      </div>

      <label>
        Rows
        <select class="row-list" id="rowList" size="18"></select>
      </label>
    </aside>

    <section class="editor">
      <div id="emptyState" class="empty" hidden>No rows match the current filters.</div>
      <div id="editorContent" hidden>
        <div class="meta" id="meta"></div>
        <div class="panels">
          <section class="panel">
            <h2>Source Text</h2>
            <div class="source-box" id="sourceText"></div>
          </section>
          <section class="panel">
            <h2>Human Translation</h2>
            <textarea id="humanTranslation" spellcheck="true" placeholder="Edit the human translation here"></textarea>
            <div class="actions">
              <button id="saveNow">Save now</button>
              <button class="secondary" id="previousRow">Previous</button>
              <button class="secondary" id="nextRow">Next</button>
              <button class="secondary" id="reloadRows">Reload CSV</button>
            </div>
          </section>
        </div>
      </div>
    </section>
  </main>

  <script>
    const state = {
      rows: [],
      filtered: [],
      activeIndex: null,
      dirty: false,
      applyingRow: false,
      saveTimer: null
    };

    const els = {
      csvPath: document.getElementById("csvPath"),
      saveState: document.getElementById("saveState"),
      search: document.getElementById("search"),
      languageFilter: document.getElementById("languageFilter"),
      translationFilter: document.getElementById("translationFilter"),
      rowList: document.getElementById("rowList"),
      totalCount: document.getElementById("totalCount"),
      translatedCount: document.getElementById("translatedCount"),
      emptyCount: document.getElementById("emptyCount"),
      flaggedCount: document.getElementById("flaggedCount"),
      emptyState: document.getElementById("emptyState"),
      editorContent: document.getElementById("editorContent"),
      meta: document.getElementById("meta"),
      sourceText: document.getElementById("sourceText"),
      humanTranslation: document.getElementById("humanTranslation"),
      saveNow: document.getElementById("saveNow"),
      previousRow: document.getElementById("previousRow"),
      nextRow: document.getElementById("nextRow"),
      reloadRows: document.getElementById("reloadRows")
    };

    function setSaveState(text, mode = "") {
      els.saveState.textContent = text;
      els.saveState.className = "save-state";
      if (mode) {
        els.saveState.classList.add(mode);
      }
    }

    function languageName(code) {
      if (code === "ar") return "Arabic";
      if (code === "en") return "English";
      return code || "Unknown";
    }

    function directionFor(language, text) {
      if (language === "ar") return "rtl";
      if (language === "en") return "ltr";
      return /[\\u0600-\\u06ff]/.test(text || "") ? "rtl" : "ltr";
    }

    function isFlagged(row) {
      return ["1", "true", "yes", "y"].includes(String(row.flagged || "").trim().toLowerCase());
    }

    function preview(text, size = 90) {
      const compact = String(text || "").replace(/\\s+/g, " ").trim();
      return compact.length > size ? `${compact.slice(0, size - 3)}...` : compact;
    }

    function renderCounts(counts) {
      els.totalCount.textContent = counts.total;
      els.translatedCount.textContent = counts.translated;
      els.emptyCount.textContent = counts.empty;
      els.flaggedCount.textContent = counts.flagged;
    }

    function populateLanguageFilter() {
      const existing = els.languageFilter.value;
      const languages = [...new Set(state.rows.map(row => row.source_language).filter(Boolean))].sort();
      els.languageFilter.innerHTML = '<option value="">All source languages</option>';
      for (const language of languages) {
        const option = document.createElement("option");
        option.value = language;
        option.textContent = languageName(language);
        els.languageFilter.appendChild(option);
      }
      els.languageFilter.value = languages.includes(existing) ? existing : "";
    }

    function matchesFilters(row) {
      const query = els.search.value.trim().toLowerCase();
      const language = els.languageFilter.value;
      const translationState = els.translationFilter.value;

      if (language && row.source_language !== language) {
        return false;
      }

      if (translationState === "filled" && !String(row.human_translation || "").trim()) {
        return false;
      }
      if (translationState === "empty" && String(row.human_translation || "").trim()) {
        return false;
      }
      if (translationState === "flagged" && !isFlagged(row)) {
        return false;
      }

      if (!query) {
        return true;
      }

      return [
        row.id,
        row.source_text,
        row.human_translation,
        row.notes,
        row.status
      ].some(value => String(value || "").toLowerCase().includes(query));
    }

    function applyFilters(preferredIndex = state.activeIndex) {
      state.filtered = state.rows
        .map((row, arrayIndex) => ({ row, arrayIndex }))
        .filter(item => matchesFilters(item.row))
        .map(item => item.arrayIndex);

      if (!state.filtered.length) {
        state.activeIndex = null;
      } else if (preferredIndex !== null && state.filtered.includes(preferredIndex)) {
        state.activeIndex = preferredIndex;
      } else {
        state.activeIndex = state.filtered[0];
      }

      renderRowList();
      renderActiveRow();
    }

    function renderRowList() {
      els.rowList.innerHTML = "";
      for (const rowIndex of state.filtered) {
        const row = state.rows[rowIndex];
        const option = document.createElement("option");
        option.value = String(rowIndex);
        option.textContent = `${row._index + 1}. ${row.source_language || "?"}->${row.target_language || "?"} | ${row.id || "no-id"} | ${preview(row.source_text)}`;
        option.selected = rowIndex === state.activeIndex;
        els.rowList.appendChild(option);
      }
    }

    function renderActiveRow() {
      const hasRow = state.activeIndex !== null && state.rows[state.activeIndex];
      els.emptyState.hidden = hasRow;
      els.editorContent.hidden = !hasRow;

      if (!hasRow) {
        return;
      }

      const row = state.rows[state.activeIndex];
      state.applyingRow = true;
      els.sourceText.textContent = row.source_text || "";
      els.sourceText.dir = directionFor(row.source_language, row.source_text);
      els.humanTranslation.value = row.human_translation || "";
      els.humanTranslation.dir = directionFor(row.target_language, row.human_translation);
      state.applyingRow = false;
      state.dirty = false;

      els.meta.innerHTML = "";
      const metaItems = [
        `Row ${row._index + 1} of ${state.rows.length}`,
        `ID: ${row.id || "missing"}`,
        `Source: ${languageName(row.source_language)}`,
        `Target: ${languageName(row.target_language)}`,
        `Status: ${row.status || "blank"}`,
        row.last_updated ? `Updated: ${row.last_updated}` : "Updated: blank"
      ];
      for (const item of metaItems) {
        const pill = document.createElement("span");
        pill.className = "pill";
        pill.textContent = item;
        els.meta.appendChild(pill);
      }

      els.previousRow.disabled = state.filtered.indexOf(state.activeIndex) <= 0;
      els.nextRow.disabled = state.filtered.indexOf(state.activeIndex) >= state.filtered.length - 1;
    }

    async function loadRows() {
      setSaveState("Loading...");
      const response = await fetch("/api/rows");
      if (!response.ok) {
        const message = await response.text();
        throw new Error(message || "Could not load rows.");
      }
      const payload = await response.json();
      state.rows = payload.rows;
      els.csvPath.textContent = payload.path;
      renderCounts(payload.counts);
      populateLanguageFilter();
      applyFilters(state.activeIndex);
      setSaveState("Ready", "saved");
    }

    function scheduleSave() {
      window.clearTimeout(state.saveTimer);
      state.saveTimer = window.setTimeout(() => {
        saveCurrent();
      }, 700);
    }

    async function saveCurrent() {
      window.clearTimeout(state.saveTimer);
      if (!state.dirty || state.activeIndex === null) {
        return;
      }

      const saveIndex = state.activeIndex;
      const row = state.rows[saveIndex];
      const nextTranslation = els.humanTranslation.value;
      state.dirty = false;
      setSaveState("Saving...");

      const response = await fetch("/api/translation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: row.id,
          index: row._index,
          human_translation: nextTranslation
        })
      });

      if (!response.ok) {
        state.dirty = true;
        const message = await response.text();
        setSaveState(message || "Save failed", "dirty");
        return;
      }

      const payload = await response.json();
      const updatedIndex = state.rows.findIndex(item => item._index === payload.row._index);
      if (updatedIndex >= 0) {
        state.rows[updatedIndex] = payload.row;
      }
      renderCounts(payload.counts);
      renderRowList();

      if (state.activeIndex === saveIndex && els.humanTranslation.value !== payload.row.human_translation) {
        state.dirty = true;
        scheduleSave();
      } else {
        setSaveState(`Saved at ${payload.saved_at}`, "saved");
      }
    }

    async function moveBy(offset) {
      await saveCurrent();
      const currentPosition = state.filtered.indexOf(state.activeIndex);
      const nextPosition = currentPosition + offset;
      if (nextPosition < 0 || nextPosition >= state.filtered.length) {
        return;
      }
      state.activeIndex = state.filtered[nextPosition];
      renderRowList();
      renderActiveRow();
    }

    els.search.addEventListener("input", () => applyFilters());
    els.languageFilter.addEventListener("change", () => applyFilters());
    els.translationFilter.addEventListener("change", () => applyFilters());
    els.rowList.addEventListener("change", async () => {
      await saveCurrent();
      state.activeIndex = Number(els.rowList.value);
      renderActiveRow();
    });
    els.humanTranslation.addEventListener("input", () => {
      if (state.applyingRow) return;
      state.dirty = true;
      setSaveState("Unsaved changes", "dirty");
      scheduleSave();
    });
    els.saveNow.addEventListener("click", async () => {
      state.dirty = true;
      await saveCurrent();
    });
    els.previousRow.addEventListener("click", () => moveBy(-1));
    els.nextRow.addEventListener("click", () => moveBy(1));
    els.reloadRows.addEventListener("click", loadRows);

    window.addEventListener("beforeunload", event => {
      if (!state.dirty) return;
      event.preventDefault();
      event.returnValue = "";
    });

    loadRows().catch(error => {
      setSaveState(error.message, "dirty");
      els.emptyState.hidden = false;
      els.emptyState.textContent = error.message;
    });
  </script>
</body>
</html>
"""


def make_handler(csv_path: Path) -> type[BaseHTTPRequestHandler]:
    class TranslationEditorHandler(BaseHTTPRequestHandler):
        def send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_text(self, message: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            body = message.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                body = INDEX_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/rows":
                try:
                    self.send_json(load_payload(csv_path))
                except Exception as exc:
                    self.send_text(str(exc), HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            self.send_text("Not found", HTTPStatus.NOT_FOUND)

        def do_HEAD(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                body = INDEX_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                return

            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path != "/api/translation":
                self.send_text("Not found", HTTPStatus.NOT_FOUND)
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length).decode("utf-8")
                payload = json.loads(raw_body or "{}")
                index_value = payload.get("index")
                index = int(index_value) if index_value is not None else None
                result = update_translation(
                    csv_path=csv_path,
                    row_id=str(payload.get("id", "")),
                    index=index,
                    human_translation=str(payload.get("human_translation", "")),
                )
                self.send_json(result)
            except Exception as exc:
                self.send_text(str(exc), HTTPStatus.BAD_REQUEST)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"{self.address_string()} - {format % args}")

    return TranslationEditorHandler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Edit manual translations in a browser.")
    parser.add_argument(
        "--csv",
        help="Path to manual_translations_final.csv. Defaults to the packaged output CSV.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", type=int, default=8501, help="Port to bind.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    csv_path = resolve_csv_path(args.csv)
    handler = make_handler(csv_path)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    url = f"http://{args.host}:{args.port}"

    print(f"Editing CSV: {csv_path}")
    print(f"Open UI: {url}")
    print("Press Ctrl+C to stop the server.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
