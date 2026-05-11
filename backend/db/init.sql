-- DistLog: Distributed Log Collection System
-- Database initialization script for PostgreSQL

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- 1. LOG ENTRIES
-- ============================================================
CREATE TABLE IF NOT EXISTS log_entries (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    timestamp     TIMESTAMPTZ NOT NULL,
    level         VARCHAR(10) NOT NULL CHECK (level IN ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')),
    message       TEXT NOT NULL,
    source        VARCHAR(255) NOT NULL,
    node_id       VARCHAR(100) NOT NULL,
    metadata      JSONB DEFAULT '{}',
    received_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    received_by   VARCHAR(100)
);

-- Performance indexes
CREATE INDEX IF NOT EXISTS idx_log_entries_timestamp ON log_entries (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_log_entries_level     ON log_entries (level);
CREATE INDEX IF NOT EXISTS idx_log_entries_source    ON log_entries (source);

-- Full-text search index on message
CREATE INDEX IF NOT EXISTS idx_log_entries_message_fts ON log_entries USING GIN (to_tsvector('english', message));

-- ============================================================
-- 2. USERS
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL CHECK (role IN ('admin', 'analyst', 'agent')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    active        BOOLEAN      NOT NULL DEFAULT TRUE
);

-- ============================================================
-- 3. AUDIT TRAIL
-- ============================================================
CREATE TABLE IF NOT EXISTS audit_trail (
    id         BIGSERIAL PRIMARY KEY,
    timestamp  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor      VARCHAR(150) NOT NULL,
    action     VARCHAR(100) NOT NULL,
    resource   VARCHAR(255),
    ip_address INET,
    status     VARCHAR(10) NOT NULL CHECK (status IN ('success', 'failure')),
    details    JSONB DEFAULT '{}'
);

-- Immutability rules - prevent UPDATE and DELETE on audit_trail
CREATE OR REPLACE RULE audit_trail_no_update AS
    ON UPDATE TO audit_trail
    DO INSTEAD NOTHING;

CREATE OR REPLACE RULE audit_trail_no_delete AS
    ON DELETE TO audit_trail
    DO INSTEAD NOTHING;

-- ============================================================
-- 4. DEFAULT ADMIN USER
-- ============================================================
-- password_hash is a placeholder - replace with a real bcrypt hash before production
INSERT INTO users (username, password_hash, role)
VALUES ('admin', '$2b$12$PLACEHOLDER_HASH_REPLACE_ME', 'admin')
ON CONFLICT (username) DO NOTHING;
