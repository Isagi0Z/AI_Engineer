"""
runtime.db.models
=================
Typed runtime metadata — no ORM entity classes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple


class MigrationOpType(str, Enum):
    CREATE_TABLE = "create_table"
    ADD_COLUMN = "add_column"
    REBUILD_TABLE = "rebuild_table"
    ENABLE_FOREIGN_KEYS = "enable_foreign_keys"
    NOOP = "noop"


@dataclass(frozen=True)
class CompiledColumn:
    name: str
    sql_type: str
    sqlite_type: str
    nullable: bool
    primary_key: bool
    unique: bool
    indexed: bool
    foreign_key: Optional[str]
    default_sql: Optional[str]
    check_expr: Optional[str] = None


@dataclass(frozen=True)
class CompiledTable:
    name: str
    source_entity: str
    columns: Tuple[CompiledColumn, ...]
    primary_key_columns: Tuple[str, ...]
    create_sql: str
    index_sql: Tuple[str, ...] = ()
    constraint_sql: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CompiledSchema:
    schema_version: str
    db_engine: str
    tables: Tuple[CompiledTable, ...]
    table_by_name: Dict[str, CompiledTable]
    entity_to_table: Dict[str, str]
    creation_order: Tuple[str, ...]


@dataclass(frozen=True)
class LiveColumn:
    name: str
    type_decl: str
    notnull: bool
    pk: bool
    default_value: Optional[str]


@dataclass
class LiveTable:
    name: str
    columns: Dict[str, LiveColumn] = field(default_factory=dict)


@dataclass
class LiveSchema:
    tables: Dict[str, LiveTable] = field(default_factory=dict)


@dataclass(frozen=True)
class MigrationOperation:
    op_type: MigrationOpType
    table_name: str
    sql: str
    reason: str = ""
    preserve_data: bool = True


@dataclass
class MigrationPlan:
    operations: List[MigrationOperation] = field(default_factory=list)
    tables_touched: List[str] = field(default_factory=list)
    tables_preserved: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class SchemaValidationIssue:
    code: str
    message: str
    table_name: Optional[str] = None
    column_name: Optional[str] = None
    blocking: bool = True


@dataclass
class SchemaValidationResult:
    passed: bool
    issues: List[SchemaValidationIssue] = field(default_factory=list)

    @property
    def blocking_count(self) -> int:
        return sum(1 for i in self.issues if i.blocking)


@dataclass
class RuntimeDatabaseHandle:
    database_id: str
    path: str
    schema_version: str


@dataclass
class CrudResult:
    table: str
    rowcount: int
    lastrowid: Optional[int] = None
    rows: Optional[List[Dict[str, Any]]] = None
