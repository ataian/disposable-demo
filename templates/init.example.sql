-- POSTGRES_DB creates the database before this example migration runs.
CREATE SCHEMA IF NOT EXISTS review;
CREATE TABLE IF NOT EXISTS review.demo_items (
    id integer PRIMARY KEY,
    note text NOT NULL
);
