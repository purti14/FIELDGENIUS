-- FIELDGENIUS PostgreSQL Migration 001 (DOWN / Rollback)
-- WARNING: Destructive rollback intended only for fresh staging environments.

DROP TABLE IF EXISTS knowledge_entries CASCADE;
DROP TABLE IF EXISTS inspections CASCADE;
DROP TABLE IF EXISTS assets CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS workspaces CASCADE;
