"""
phase3.generators.db_synthesizer
===============================
DB schema synthesis — tables, columns, relationships, constraints.
"""

from __future__ import annotations

from core.contracts.phase3_contracts import ColumnDefinition, DBSchemaContract, TableDefinition
from phase3.state import Phase3ExecutionState
from phase3.types.canonical_resolver import field_type_to_sql


class DBSchemaSynthesizer:
    async def synthesize(self, state: Phase3ExecutionState) -> Phase3ExecutionState:
        bp = state.blueprint
        tables: list[TableDefinition] = []
        rel_fks: dict[tuple[str, str], str] = {}

        for rel in bp.data_relationships.relationships:
            rel_fks[(rel.source_entity, rel.relationship_name)] = rel.target_entity

        for ent in bp.data_relationships.entities:
            columns: list[ColumnDefinition] = []
            if ent.has_uuid_pk:
                columns.append(
                    ColumnDefinition(
                        column_name="id",
                        sql_type="VARCHAR(36)",
                        nullable=False,
                        unique=True,
                        primary_key=True,
                    )
                )
            for field in ent.fields:
                fk = None
                if field.references_entity:
                    tgt_table = field.references_entity.lower() + "s"
                    if not tgt_table.endswith("s"):
                        tgt_table = field.references_entity.lower()
                    fk = f"{tgt_table}.id"
                elif (ent.name, field.name) in rel_fks:
                    tgt = rel_fks[(ent.name, field.name)].lower()
                    fk = f"{tgt}s.id" if not tgt.endswith("s") else f"{tgt}.id"

                columns.append(
                    ColumnDefinition(
                        column_name=field.name,
                        sql_type=field_type_to_sql(field),
                        nullable=not field.constraints.required,
                        unique=field.constraints.unique,
                        indexed=field.constraints.indexed,
                        foreign_key=fk,
                        default=field.constraints.default_value,
                        check_expr=(
                            f"length({field.name}) <= {field.constraints.max_length}"
                            if field.constraints.max_length
                            else None
                        ),
                    )
                )
            if ent.has_timestamps:
                columns.extend([
                    ColumnDefinition(column_name="created_at", sql_type="TIMESTAMPTZ", nullable=False),
                    ColumnDefinition(column_name="updated_at", sql_type="TIMESTAMPTZ", nullable=False),
                ])
            if ent.soft_delete:
                columns.append(
                    ColumnDefinition(column_name="deleted_at", sql_type="TIMESTAMPTZ", nullable=True)
                )

            table_constraints = []
            for c in bp.data_relationships.constraints:
                if ent.name in c.affected_entities and c.constraint_type == "uniqueness":
                    table_constraints.append({"type": "unique", "expression": c.expression})

            tables.append(
                TableDefinition(
                    table_name=ent.plural_name.lower(),
                    source_entity_name=ent.name,
                    columns=columns,
                    constraints=table_constraints,
                )
            )

        state.db_schema = DBSchemaContract(
            tables=tables,
            db_engine="sqlite",
            migration_strategy="auto",
            schema_version="1.0.0",
        )
        return state
