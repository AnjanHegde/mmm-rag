"""Read-only SQL over the MMM database, safe to expose to an LLM.

Safety layers:
1. Read-only connection.
2. External access disabled and configuration locked: no file, network or extension access.
3. Exactly one statement, and it must be a SELECT (DuckDB's own parser decides, not a regex).
4. Row cap and query timeout.
Errors are returned as text so the agent can correct its query.
"""

from __future__ import annotations

import threading
from pathlib import Path

import duckdb

from mmm_rag.brand import get_brand
from mmm_rag.ingest.structured import describe_schema
from mmm_rag.tools.base import Citation, ToolResult, markdown_table

MAX_ROWS = 200
TIMEOUT_SECONDS = 10

SQL_GUIDANCE = """Rules for writing SQL:
- DuckDB SQL. One SELECT (or WITH ... SELECT) statement only.
- Money is in {unit}. ROI and mROI are ratios (1.8 means 1.8 {word}s of sales per {word} spent).
- Shares are fractions (0.25 = 25%).
- channel_summary has one row per period AND market: always filter both. period = 'FULL' is the whole model
  period; market = 'ALL' is all markets combined.
- Prefer the views: v_channel_roi (headline results), v_roi_by_market, v_roi_by_year.
- Channel codes are lower case ({codes}); channel_label has display names."""


def sql_guidance(cfg: dict) -> str:
    return SQL_GUIDANCE.format(unit=cfg["currency_unit"], word=cfg["currency_word"],
                               codes=", ".join(cfg["channels"]))


class SQLTool:
    name = "query_mmm_data"

    def __init__(self, db_path: Path | None = None, cfg: dict | None = None):
        self.db_path = db_path or get_brand().db_path
        self.cfg = cfg or get_brand().config
        self._schema: str | None = None

    def _connect(self):
        return duckdb.connect(str(self.db_path), read_only=True,
                              config={"enable_external_access": False, "lock_configuration": True})

    @property
    def schema(self) -> str:
        if self._schema is None:
            self._schema = describe_schema(self.db_path)
        return self._schema

    def description(self) -> str:
        return (f"Run a read-only SQL query against the {self.cfg['brand']} MMM results database and get the "
                "rows back. Use this for any number: ROI, mROI, spend, contribution, shares, fit, budget "
                f"scenarios.\n\n{sql_guidance(self.cfg)}\n\nSchema:\n{self.schema}")

    def spec(self) -> dict:
        return {
            "name": self.name,
            "description": self.description(),
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "A single DuckDB SELECT statement."}},
                "required": ["sql"],
            },
        }

    def validate(self, con, sql: str) -> str | None:
        """Returns an error message, or None if the SQL is allowed."""
        if not sql or not sql.strip():
            return "empty query"
        try:
            statements = con.extract_statements(sql)
        except duckdb.Error as e:
            return f"could not parse SQL: {e}"
        if len(statements) != 1:
            return f"exactly one statement is allowed, got {len(statements)}"
        if statements[0].type != duckdb.StatementType.SELECT:
            return f"only SELECT queries are allowed, got {statements[0].type.name}"
        return None

    def query(self, sql: str) -> tuple[list[str], list[tuple], bool] | str:
        """(columns, up to MAX_ROWS rows, whether more rows exist), or an error message."""
        con = self._connect()
        timer = threading.Timer(TIMEOUT_SECONDS, con.interrupt)
        try:
            problem = self.validate(con, sql)
            if problem:
                return problem
            timer.start()
            cursor = con.execute(sql)
            columns = [d[0] for d in cursor.description]
            rows = cursor.fetchmany(MAX_ROWS + 1)
        except duckdb.InterruptException:
            return f"query took longer than {TIMEOUT_SECONDS} seconds and was stopped"
        except duckdb.Error as e:
            return f"{type(e).__name__}: {e}"
        finally:
            timer.cancel()
            con.close()
        return columns, rows[:MAX_ROWS], len(rows) > MAX_ROWS

    def run(self, sql: str) -> ToolResult:
        result = self.query(sql)
        if isinstance(result, str):
            return ToolResult.error(result)
        columns, rows, truncated = result
        if not rows:
            content = "The query returned no rows. Check the filters (period, market, channel codes)."
        else:
            content = markdown_table(columns, rows)
            if truncated:
                content += f"\n\n(Showing the first {MAX_ROWS} rows; aggregate or filter for fewer.)"
        return ToolResult(ok=True, content=content, citations=[Citation("duckdb", sql.strip())])
