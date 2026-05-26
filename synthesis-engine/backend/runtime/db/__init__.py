"""SQLite contract interpreter — schema compilation and CRUD at runtime."""

from runtime.db.engine import SqliteEngineManager, get_engine_manager
from runtime.db.models import (
    CompiledColumn,
    CompiledSchema,
    CompiledTable,
    MigrationOperation,
    MigrationPlan,
    SchemaValidationIssue,
    SchemaValidationResult,
)
from runtime.db.schema_compiler import SchemaCompiler
from runtime.db.sqlite_runtime import SqliteRuntime

__all__ = [
    "CompiledColumn",
    "CompiledSchema",
    "CompiledTable",
    "MigrationOperation",
    "MigrationPlan",
    "SchemaCompiler",
    "SchemaValidationIssue",
    "SchemaValidationResult",
    "SqliteEngineManager",
    "SqliteRuntime",
    "get_engine_manager",
]
