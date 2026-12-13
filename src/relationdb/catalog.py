"""In-memory schema catalog, search, and relationship discovery."""

from datetime import datetime, timezone

from src.relationdb.base import BaseRelationalConnector
from src.relationdb.models import (
    CatalogSearchHit,
    DatabaseOverview,
    ForeignKeyInfo,
    RelationshipInfo,
    SchemaContextResult,
    SchemaContextTable,
    SchemaInfo,
    SchemaRefreshDiff,
    TableDescription,
    TableSummary,
)


class SchemaCatalog:
    """In-memory discovered metadata catalog for one cached relational connection."""

    def __init__(self) -> None:
        self.version: int = 0
        self.refreshed_at: datetime | None = None
        self.overview: DatabaseOverview | None = None
        self.schemas: list[SchemaInfo] = []
        self.tables: list[TableSummary] = []
        self.table_descriptions: dict[tuple[str, str], TableDescription] = {}
        self.foreign_keys: list[ForeignKeyInfo] = []
        self._detailed_loaded: bool = False

    @property
    def allowed_tables(self) -> set[tuple[str, str]]:
        """Set of (schema_name, table_name) tuples visible to this connection."""
        return {(t.schema_name, t.table_name) for t in self.tables}

    async def refresh(
        self,
        connector: BaseRelationalConnector,
        *,
        include_details: bool = False,
    ) -> "SchemaCatalog":
        """Discover schemas and tables quickly into memory; optionally hydrate full column/FK metadata."""
        overview = await connector.get_database_overview()
        tables = await connector.list_tables(include_views=True)

        self.overview = overview
        self.schemas = overview.schemas
        self.tables = tables
        self.table_descriptions = {}
        self.foreign_keys = []
        self._detailed_loaded = False
        self.version += 1
        self.refreshed_at = datetime.now(timezone.utc)

        if include_details:
            await self.ensure_detailed_metadata(connector)
        return self

    async def refresh_with_diff(
        self,
        connector: BaseRelationalConnector,
        *,
        include_details: bool = False,
    ) -> SchemaRefreshDiff:
        """Refresh catalog and return added/removed tables compared with prior snapshot."""
        old_tables = {f"{t.schema_name}.{t.table_name}" for t in self.tables}
        await self.refresh(connector, include_details=include_details)
        new_tables = {f"{t.schema_name}.{t.table_name}" for t in self.tables}

        return SchemaRefreshDiff(
            catalog_version=self.version,
            total_tables=sum(1 for t in self.tables if t.table_type == "BASE TABLE"),
            total_views=sum(1 for t in self.tables if t.table_type == "VIEW"),
            added_tables=sorted(new_tables - old_tables),
            removed_tables=sorted(old_tables - new_tables),
        )

    async def ensure_detailed_metadata(self, connector: BaseRelationalConnector) -> None:
        """Lazily hydrate column, key, constraint, and index metadata for discovered tables."""
        if self._detailed_loaded:
            return

        descriptions: dict[tuple[str, str], TableDescription] = {}
        all_fks: list[ForeignKeyInfo] = []
        for tbl in self.tables:
            desc = await connector.describe_table(tbl.schema_name, tbl.table_name)
            descriptions[(tbl.schema_name, tbl.table_name)] = desc
            all_fks.extend(desc.foreign_keys)

        self.table_descriptions = descriptions
        self.foreign_keys = all_fks
        self._detailed_loaded = True

    def list_tables(
        self,
        *,
        schema: str | None = None,
        include_views: bool = True,
    ) -> list[TableSummary]:
        """Return cached table/view summaries filtered by schema and view inclusion."""
        return [
            t
            for t in self.tables
            if (schema is None or t.schema_name == schema)
            and (include_views or t.table_type == "BASE TABLE")
        ]

    def search(self, query: str, *, limit: int = 25) -> list[CatalogSearchHit]:
        """Search discovered tables, views, and columns by substring match."""
        needle = query.strip().lower()
        if not needle:
            return []

        hits: list[CatalogSearchHit] = []
        for tbl in self.tables:
            tbl_lower = tbl.table_name.lower()
            qualified_lower = f"{tbl.schema_name}.{tbl.table_name}".lower()
            if needle in tbl_lower or needle in qualified_lower:
                score = 1.0 if tbl_lower == needle else (0.85 if tbl_lower.startswith(needle) else 0.7)
                hits.append(
                    CatalogSearchHit(
                        match_type="view" if tbl.table_type == "VIEW" else "table",
                        schema_name=tbl.schema_name,
                        table_name=tbl.table_name,
                        score=score,
                    )
                )

            desc = self.table_descriptions.get((tbl.schema_name, tbl.table_name))
            if desc:
                for col in desc.columns:
                    col_lower = col.name.lower()
                    if needle in col_lower:
                        score = 0.95 if col_lower == needle else (0.8 if col_lower.startswith(needle) else 0.6)
                        hits.append(
                            CatalogSearchHit(
                                match_type="column",
                                schema_name=tbl.schema_name,
                                table_name=tbl.table_name,
                                column_name=col.name,
                                data_type=col.data_type,
                                score=score,
                            )
                        )

        hits.sort(key=lambda h: (-h.score, h.schema_name, h.table_name, h.column_name or ""))
        return hits[: max(1, limit)]

    def get_relationships(
        self,
        *,
        schema: str | None = None,
        table: str | None = None,
        include_inferred: bool = True,
    ) -> list[RelationshipInfo]:
        """Return declared foreign keys (high confidence) and optional naming heuristics (low confidence)."""
        results: list[RelationshipInfo] = []
        declared_pairs: set[tuple[str, str, str, str]] = set()

        for fk in self.foreign_keys:
            if schema and fk.source_schema != schema and fk.target_schema != schema:
                continue
            if table and fk.source_table != table and fk.target_table != table:
                continue

            results.append(
                RelationshipInfo(
                    source_schema=fk.source_schema,
                    source_table=fk.source_table,
                    source_columns=fk.source_columns,
                    target_schema=fk.target_schema,
                    target_table=fk.target_table,
                    target_columns=fk.target_columns,
                    confidence="high",
                    provenance="declared_fk",
                    constraint_name=fk.constraint_name,
                )
            )
            if len(fk.source_columns) == 1 and len(fk.target_columns) == 1:
                declared_pairs.add(
                    (
                        f"{fk.source_schema}.{fk.source_table}",
                        fk.source_columns[0],
                        f"{fk.target_schema}.{fk.target_table}",
                        fk.target_columns[0],
                    )
                )

        if not include_inferred:
            return results

        pk_targets: dict[str, tuple[str, str, str]] = {}
        for (sch, tbl_name), desc in self.table_descriptions.items():
            if len(desc.primary_keys) == 1 and len(desc.primary_keys[0].columns) == 1:
                pk_col = desc.primary_keys[0].columns[0]
                lower_tbl = tbl_name.lower()
                pk_targets[lower_tbl] = (sch, tbl_name, pk_col)
                if lower_tbl.endswith("s") and len(lower_tbl) > 1:
                    pk_targets.setdefault(lower_tbl[:-1], (sch, tbl_name, pk_col))

        for (sch, tbl_name), desc in self.table_descriptions.items():
            for col in desc.columns:
                lower_col = col.name.lower()
                if not lower_col.endswith("_id") or col.is_primary_key:
                    continue
                stem = lower_col[:-3]
                target = pk_targets.get(stem)
                if not target:
                    continue
                tgt_sch, tgt_tbl, tgt_pk = target
                if tgt_sch == sch and tgt_tbl == tbl_name:
                    continue
                pair_key = (f"{sch}.{tbl_name}", col.name, f"{tgt_sch}.{tgt_tbl}", tgt_pk)
                if pair_key in declared_pairs:
                    continue
                if schema and sch != schema and tgt_sch != schema:
                    continue
                if table and tbl_name != table and tgt_tbl != table:
                    continue

                results.append(
                    RelationshipInfo(
                        source_schema=sch,
                        source_table=tbl_name,
                        source_columns=[col.name],
                        target_schema=tgt_sch,
                        target_table=tgt_tbl,
                        target_columns=[tgt_pk],
                        confidence="low",
                        provenance="naming_heuristic",
                        note="Inferred from column naming only; not backed by a declared foreign key.",
                    )
                )

        return results

    def build_schema_context(
        self,
        connector: BaseRelationalConnector,
        *,
        question: str | None = None,
        schema: str | None = None,
        max_tables: int = 20,
    ) -> SchemaContextResult:
        """Build a compact LLM-ready schema bundle filtered optionally by question keywords."""
        candidate_tables = self.list_tables(schema=schema, include_views=True)

        if question and question.strip() and len(candidate_tables) > max_tables:
            tokens = [tok for tok in question.lower().replace(",", " ").split() if len(tok) >= 3]
            scored: list[tuple[float, TableSummary]] = []
            for tbl in candidate_tables:
                score = 0.0
                desc = self.table_descriptions.get((tbl.schema_name, tbl.table_name))
                col_names = [c.name.lower() for c in desc.columns] if desc else []
                for tok in tokens:
                    if tok in tbl.table_name.lower():
                        score += 2.0
                    if any(tok in c for c in col_names):
                        score += 1.0
                scored.append((score, tbl))
            scored.sort(key=lambda item: (-item[0], item[1].schema_name, item[1].table_name))
            selected_tables = [tbl for _, tbl in scored[:max_tables]]
        else:
            selected_tables = candidate_tables[:max_tables]

        selected_keys = {(t.schema_name, t.table_name) for t in selected_tables}
        context_tables: list[SchemaContextTable] = []
        for tbl in selected_tables:
            desc = self.table_descriptions.get((tbl.schema_name, tbl.table_name))
            pk_cols = [c for pk in desc.primary_keys for c in pk.columns] if desc else []
            context_tables.append(
                SchemaContextTable(
                    schema_name=tbl.schema_name,
                    table_name=tbl.table_name,
                    table_type=tbl.table_type,
                    estimated_rows=tbl.estimated_rows,
                    columns=desc.columns if desc else [],
                    primary_keys=pk_cols,
                    foreign_keys=desc.foreign_keys if desc else [],
                )
            )

        relationships = [
            rel
            for rel in self.get_relationships(schema=schema, include_inferred=True)
            if (rel.source_schema, rel.source_table) in selected_keys
            or (rel.target_schema, rel.target_table) in selected_keys
        ]
        return SchemaContextResult(
            variant=connector.variant,
            dialect=connector.dialect,
            catalog_version=self.version,
            tables=context_tables,
            relationships=relationships,
        )
