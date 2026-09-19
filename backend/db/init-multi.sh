#!/bin/bash
# Kreira sve tri baze - init.sql se pokrene za svaku, plus seed korisnika
set -e

for db in distlog_node1 distlog_node2 distlog_node3; do
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<EOSQL
        SELECT 'CREATE DATABASE $db' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$db')\gexec
EOSQL
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" -f /docker-entrypoint-initdb.d/01-init.sql
done

# Kreira sva 3 korisnika sa validnim bcrypt hash-evima
for db in distlog_node1 distlog_node2 distlog_node3; do
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" <<EOSQL
INSERT INTO users (username, password_hash, role) VALUES
  ('admin',    '\$2b\$12\$uyeXj15paSKAvnIfaUuBEuyady6Ch1FMFtuKqcWrvxfiRE.ER5/9y', 'admin'),
  ('analyst',  '\$2b\$12\$FRM3N1/reLSiOHJH8auRUOyzJA1IT967hlZd.SUwGfuM1DWLrjC.S', 'analyst'),
  ('agent-01', '\$2b\$12\$1bWPWaFyO5qImnWFo1wKcupsEDYpc3yJDyOVxBhYA.4Zn4adTilti', 'agent')
ON CONFLICT (username) DO UPDATE SET password_hash = EXCLUDED.password_hash;
EOSQL
done
