# Schema Definition File Reference

This document describes the structure of the YAML file used by `dcnr.postgres.schema.deploy_schema()` to define a PostgreSQL schema, including its tables, columns, constraints, indexes, foreign keys, triggers, sequences, functions, and seed data.

---

## Table of Contents

1. [File Overview](#file-overview)
2. [Top-level Structure](#top-level-structure)
3. [schema Block](#schema-block)
   - [sequences](#sequences)
   - [functions](#functions)
4. [tables Block](#tables-block)
   - [Column Definition Syntax](#column-definition-syntax)
   - [Data Types](#data-types)
   - [Column Attributes](#column-attributes)
5. [Attribute Reference](#attribute-reference)
   - [PRIMARY](#primary)
   - [NOT NULL / NULL](#not-null--null)
   - [UNIQUE](#unique)
   - [INDEX](#index)
   - [AUTOINC](#autoinc)
   - [DEFAULT](#default)
   - [FOREIGN](#foreign)
   - [TRIGGER](#trigger)
   - [JIDX](#jidx)
6. [Special Table Keys](#special-table-keys)
   - [\_\_triggers](#__triggers)
   - [\_\_data](#__data)
7. [Generated Names](#generated-names)
8. [Complete Example](#complete-example)

---

## File Overview

The definition file is a YAML file read by `deploy_schema()`. It is typically named `definition.yaml` and placed in the directory that represents the schema. The directory path is also used as the base when resolving relative paths for seed data files.

```
schemas/
└── myschema/
    ├── definition.yaml       ← this file
    ├── ref_status.yaml       ← seed data (referenced by __data)
    └── migrations/
        └── V01_init.sql
```

---

## Top-level Structure

A definition file has two top-level keys:

```yaml
schema:
  # schema-level metadata, sequences, functions

tables:
  # table definitions
```

Both keys are optional, but in practice both are always present.

---

## `schema` Block

Defines metadata for the PostgreSQL schema and any database objects that must exist before tables are created.

```yaml
schema:
  name: myschema
  sequences:
    seq_user_id: >
      CREATE SEQUENCE myschema.seq_user_id START 1000 INCREMENT BY 1;
  functions:
    set_updated_at: |
      CREATE OR REPLACE FUNCTION myschema.set_updated_at()
      RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        NEW.updated_at = now();
        RETURN NEW;
      END;
      $$;
```

| Key | Type | Required | Description |
|-----|------|----------|-------------|
| `name` | string | **yes** | PostgreSQL schema name. Used in every generated DDL statement. |
| `sequences` | mapping | no | Named sequences to create if missing. |
| `functions` | mapping | no | Named functions/procedures to create if missing. |

### sequences

Each entry is a **sequence name → full SQL DDL string** pair. The SQL **must** reference the sequence as `<schema_name>.<sequence_name>` — deployment validates this and aborts if the names do not match.

```yaml
sequences:
  seq_order_id: >
    CREATE SEQUENCE myschema.seq_order_id START 1 INCREMENT BY 1;
  seq_line_id: >
    CREATE SEQUENCE myschema.seq_line_id START 1 INCREMENT BY 1;
```

Sequences are created if missing. They are **never dropped** by the deployment process.

### functions

Each entry is a **function name → full SQL DDL string** pair. The SQL **must** reference the function as `<schema_name>.<function_name>`. Functions are typically used as trigger procedures (referenced via the `TRIGGER:` column attribute).

```yaml
functions:
  set_updated_at: |
    CREATE OR REPLACE FUNCTION myschema.set_updated_at()
    RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.updated_at = now();
      RETURN NEW;
    END;
    $$;
```

Functions are created if missing. They are **never dropped** by the deployment process.

---

## `tables` Block

Defines the tables that should exist in the schema. Each key is a table name; its value is a mapping of column names to their definitions.

```yaml
tables:
  users:
    id:         integer PRIMARY NOT NULL AUTOINC(myschema.seq_user_id)
    username:   varchar(80) NOT NULL UNIQUE
    email:      varchar(255) NOT NULL
    active:     boolean NOT NULL DEFAULT:true
    created_at: timestamptz NOT NULL DEFAULT:now()
```

### Column Definition Syntax

Each column value is a **single string** that encodes the data type plus zero or more space-separated attribute tokens:

```
<data_type> [ATTRIBUTE] [ATTRIBUTE] ...
```

The first token is always the **data type**. All subsequent tokens are **attributes**.

```yaml
id:          integer PRIMARY NOT NULL AUTOINC(myschema.seq_id)
name:        varchar(120) NOT NULL UNIQUE
description: text NULL
price:       numeric(12,2) NOT NULL DEFAULT:0.00
parent_id:   integer NULL FOREIGN(parent_table.id)
updated_at:  timestamptz NULL TRIGGER:set_updated_at
tags:        jsonb NULL JIDX:category
```

> **Important:** `NOT NULL` is treated as a two-word token. Write it exactly as `NOT NULL` (with a space); the parser handles the conversion internally before splitting the rest of the string.

---

### Data Types

Any PostgreSQL data type is valid. The parser normalises common aliases to a canonical internal form, so either spelling may be used in the YAML:

| Aliases accepted in YAML | Canonical form |
|--------------------------|----------------|
| `bigint`, `int8` | `int8` |
| `integer`, `int`, `int4` | `int4` |
| `smallint`, `int2` | `int2` |
| `bigserial`, `serial8` | `serial8` |
| `serial`, `serial4` | `serial4` |
| `smallserial`, `serial2` | `serial2` |
| `boolean`, `bool` | `bool` |
| `double precision`, `float`, `float8` | `float8` |
| `real`, `float4` | `float4` |
| `timestamp without time zone`, `timestamp` | `timestamp` |
| `timestamp with time zone`, `timestamptz` | `timestamptz` |
| `character varying`, `varchar` | `varchar` |
| `character`, `char` | `char` |
| `numeric`, `decimal` | `decimal` |
| `bit varying`, `varbit` | `varbit` |

Types with parameters are written inline: `varchar(80)`, `numeric(10,2)`.  
Array types use the `[]` suffix: `integer[]`, `text[]`.

---

### Column Attributes

All attributes are appended after the data type, separated by spaces. Order does not matter, except that `NOT NULL` must be written as a single two-word phrase.

| Attribute | Description |
|-----------|-------------|
| `PRIMARY` | Declares the column as part of the primary key. Implies `NOT NULL`. |
| `NOT NULL` | Column is non-nullable. |
| `NULL` | Column is explicitly nullable (default when omitted). |
| `UNIQUE` | Adds a unique constraint on this column. |
| `UNIQUE(<name>)` | Adds a named multi-column unique constraint; columns sharing the same `<name>` are grouped. |
| `INDEX` | Creates a plain B-tree index on this column. |
| `INDEX(<name>)` | Creates a named multi-column index; columns sharing the same `<name>` are grouped. |
| `AUTOINC(<seq>)` | Sets the default to `nextval('<seq>'::regclass)` and implies `NOT NULL`. |
| `DEFAULT:<value>` | Sets a literal column default. |
| `FOREIGN(<table>.<col>)` | Creates a foreign key referencing another table column. |
| `TRIGGER:<func>` | Attaches a `BEFORE INSERT OR UPDATE` row trigger calling `<schema>.<func>()`. |
| `JIDX:<field>` | Creates a functional index on the JSON expression `(column ->> 'field')`. |

---

## Attribute Reference

### PRIMARY

Marks the column as part of the primary key. Implies `NOT NULL`.

**Single-column primary key** — use plain `PRIMARY`:

```yaml
users:
  id: integer PRIMARY NOT NULL AUTOINC(myschema.seq_user_id)
```

Generated DDL:

```sql
ALTER TABLE myschema.users ADD CONSTRAINT users_id_pk PRIMARY KEY (id);
```

**Composite primary key** — use `PRIMARY(<groupname>)` on every column belonging to the key. All columns with the same group name are combined into one constraint:

```yaml
order_lines:
  order_id: integer PRIMARY(line_pk) NOT NULL
  line_no:  integer PRIMARY(line_pk) NOT NULL
```

Generated DDL:

```sql
ALTER TABLE myschema.order_lines ADD CONSTRAINT order_lines_line_pk_pk PRIMARY KEY (order_id, line_no);
```

---

### NOT NULL / NULL

Controls column nullability explicitly.

```yaml
email:   varchar(255) NOT NULL   # non-nullable
comment: text NULL               # nullable
note:    text                    # also nullable (NULL is the default)
```

`NULL` is the default when neither `NULL` nor `NOT NULL` is specified. `NOT NULL` is also implied automatically by `PRIMARY` and `AUTOINC`.

---

### UNIQUE

Adds a unique constraint.

**Single-column** — auto-generated constraint name is `<table>_<col>_un`:

```yaml
products:
  sku: varchar(40) NOT NULL UNIQUE
```

**Multi-column** — columns sharing the same group name `<name>` are combined into one constraint named `<table>_<name>_un`:

```yaml
locations:
  country: varchar(3)  NOT NULL UNIQUE(country_city_un)
  city:    varchar(80) NOT NULL UNIQUE(country_city_un)
```

Generated DDL:

```sql
ALTER TABLE myschema.locations ADD CONSTRAINT locations_country_city_un_un UNIQUE (country, city);
```

---

### INDEX

Creates a non-unique B-tree index.

**Single-column** — auto-generated index name is `<table>_<col>_idx`:

```yaml
orders:
  customer_id: integer NOT NULL INDEX
```

**Multi-column** — columns sharing the same group name `<name>` are combined into one index named `<table>_<name>_idx`:

```yaml
orders:
  created_at: timestamptz NOT NULL INDEX(date_status_idx)
  status:     varchar(20) NOT NULL INDEX(date_status_idx)
```

Generated DDL:

```sql
CREATE INDEX orders_date_status_idx_idx ON myschema.orders (created_at, status);
```

---

### AUTOINC

Links the column default to a PostgreSQL sequence.

```
AUTOINC(<schema>.<sequence_name>)
```

- Sets `DEFAULT nextval('<schema>.<sequence_name>'::regclass)`.
- Implies `NOT NULL`.
- The sequence must be declared in the [`sequences`](#sequences) block or already exist in the database.

```yaml
schema:
  name: myschema
  sequences:
    seq_product_id: >
      CREATE SEQUENCE myschema.seq_product_id START 1 INCREMENT BY 1;

tables:
  products:
    id: integer PRIMARY NOT NULL AUTOINC(myschema.seq_product_id)
```

---

### DEFAULT

Sets a literal default value for the column. The value is passed verbatim to the SQL `DEFAULT` clause — no quoting is added automatically.

```
DEFAULT:<value>
```

```yaml
active:     boolean NOT NULL DEFAULT:true
created_at: timestamptz NOT NULL DEFAULT:now()
priority:   integer NOT NULL DEFAULT:0
status:     varchar(20) NOT NULL DEFAULT:'pending'
```

> **Note:** String literals must include their own single quotes: `DEFAULT:'pending'`.

---

### FOREIGN

Declares a foreign key referencing another table.

```
FOREIGN(<target_table>.<target_column>)
```

- Generated constraint name: `<source_table>_<source_column>_fk`.
- The generated DDL uses `ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED`.

```yaml
order_lines:
  order_id:   integer NOT NULL FOREIGN(orders.id)
  product_id: integer NOT NULL FOREIGN(products.id)
```

Generated DDL:

```sql
ALTER TABLE myschema.order_lines
  ADD CONSTRAINT order_lines_order_id_fk
  FOREIGN KEY (order_id) REFERENCES myschema.orders(id)
  ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED;
```

---

### TRIGGER

Attaches a `BEFORE INSERT OR UPDATE` row-level trigger to the column. The function must be declared in the [`functions`](#functions) block or already exist in the database.

```
TRIGGER:<function_name>
```

Generated trigger name: `t_<table>_<column>_<function_name>`

```yaml
schema:
  name: myschema
  functions:
    set_updated_at: |
      CREATE OR REPLACE FUNCTION myschema.set_updated_at() ...

tables:
  documents:
    updated_at: timestamptz NULL TRIGGER:set_updated_at
```

Generated DDL:

```sql
CREATE TRIGGER t_documents_updated_at_set_updated_at
  BEFORE UPDATE OR INSERT ON myschema.documents
  FOR EACH ROW EXECUTE FUNCTION myschema.set_updated_at();
```

> **Warning:** Triggers that exist in the live database but are **not** declared via any `TRIGGER:` attribute or `__triggers` key will be **dropped** during deployment.

---

### JIDX

Creates a functional index that extracts a field from a `jsonb` / `json` column using the `->>` operator.

```
JIDX:<json_field_name>
```

Generated index name: `json_<table>__<column>__<json_field_name>`

```yaml
events:
  payload: jsonb NULL JIDX:event_type JIDX:source
```

Generated DDL:

```sql
CREATE INDEX json_events__payload__event_type ON myschema.events((payload ->> 'event_type'));
CREATE INDEX json_events__payload__source     ON myschema.events((payload ->> 'source'));
```

Multiple `JIDX:` tokens on the same column each produce a separate index.

---

## Special Table Keys

These pseudo-column keys appear inside a table definition but are **not** treated as columns.

### `__triggers`

Defines explicit, verbatim trigger DDL for the table. Use this when the `TRIGGER:` column attribute is not flexible enough (e.g. `AFTER` triggers, statement-level triggers, or triggers requiring custom arguments).

The value is a mapping of **trigger name → complete `CREATE TRIGGER` SQL string**.

```yaml
tables:
  orders:
    id:     integer PRIMARY NOT NULL AUTOINC(myschema.seq_order_id)
    status: varchar(20) NOT NULL
    __triggers:
      trg_orders_audit: |
        CREATE TRIGGER trg_orders_audit
          AFTER INSERT OR UPDATE ON myschema.orders
          FOR EACH ROW EXECUTE FUNCTION myschema.audit_order();
```

Triggers declared in `__triggers` that are absent from the database are created during deployment.

---

### `__data`

Specifies a seed data file to load into the table. The value is a path relative to the **directory containing the definition YAML file**, using `/` as the separator.

```yaml
tables:
  ref_status:
    id:    integer PRIMARY NOT NULL AUTOINC(myschema.seq_status_id)
    code:  varchar(20) NOT NULL UNIQUE
    label: varchar(80) NOT NULL
    __data: ref_status.yaml
```

- Seed data is loaded **only when the table is empty** (row count = 0).
- Supported file formats:

| Extension | Format |
|-----------|--------|
| `.yaml` / `.yml` | List of objects; each object is one row, keys are column names. |
| `.csv` | Tab-delimited; first row is the header with column names. |

Seed YAML example (`ref_status.yaml`):

```yaml
- code: active
  label: Active
- code: inactive
  label: Inactive
- code: pending
  label: Pending
```

---

## Generated Names

The deployment engine generates constraint and index names automatically from table and column names:

| Object | Name pattern | Example |
|--------|-------------|---------|
| Single-column primary key | `<table>_<col>_pk` | `users_id_pk` |
| Composite primary key | `<table>_<groupname>_pk` | `order_lines_line_pk_pk` |
| Single-column unique constraint | `<table>_<col>_un` | `products_sku_un` |
| Multi-column unique constraint | `<table>_<groupname>_un` | `locations_country_city_un_un` |
| Single-column index | `<table>_<col>_idx` | `orders_customer_id_idx` |
| Multi-column index | `<table>_<groupname>_idx` | `orders_date_status_idx_idx` |
| Foreign key constraint | `<source_table>_<source_col>_fk` | `order_lines_order_id_fk` |
| Column trigger | `t_<table>_<col>_<func>` | `t_documents_updated_at_set_updated_at` |
| JSON functional index | `json_<table>__<col>__<field>` | `json_events__payload__event_type` |

---

## Complete Example

```yaml
schema:
  name: shop

  sequences:
    seq_user_id: >
      CREATE SEQUENCE shop.seq_user_id START 1000 INCREMENT BY 1;
    seq_product_id: >
      CREATE SEQUENCE shop.seq_product_id START 1 INCREMENT BY 1;
    seq_order_id: >
      CREATE SEQUENCE shop.seq_order_id START 1 INCREMENT BY 1;
    seq_line_id: >
      CREATE SEQUENCE shop.seq_line_id START 1 INCREMENT BY 1;
    seq_status_id: >
      CREATE SEQUENCE shop.seq_status_id START 1 INCREMENT BY 1;

  functions:
    set_updated_at: |
      CREATE OR REPLACE FUNCTION shop.set_updated_at()
      RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN
        NEW.updated_at = now();
        RETURN NEW;
      END;
      $$;

tables:

  # Reference table with seed data
  ref_status:
    id:    integer PRIMARY NOT NULL AUTOINC(shop.seq_status_id)
    code:  varchar(20) NOT NULL UNIQUE
    label: varchar(80) NOT NULL
    __data: ref_status.yaml

  # Users with auto-increment, triggers, and JSON indexes
  users:
    id:         integer PRIMARY NOT NULL AUTOINC(shop.seq_user_id)
    username:   varchar(80) NOT NULL UNIQUE
    email:      varchar(255) NOT NULL UNIQUE
    active:     boolean NOT NULL DEFAULT:true
    created_at: timestamptz NOT NULL DEFAULT:now()
    updated_at: timestamptz NULL TRIGGER:set_updated_at
    profile:    jsonb NULL JIDX:country JIDX:tier

  # Products with foreign key and JSON index
  products:
    id:         integer PRIMARY NOT NULL AUTOINC(shop.seq_product_id)
    sku:        varchar(40) NOT NULL UNIQUE
    name:       varchar(200) NOT NULL INDEX
    price:      numeric(12,2) NOT NULL DEFAULT:0.00
    status_id:  integer NOT NULL FOREIGN(ref_status.id)
    attributes: jsonb NULL JIDX:brand

  # Orders with multi-column index, trigger, and explicit __triggers
  orders:
    id:          integer PRIMARY NOT NULL AUTOINC(shop.seq_order_id)
    user_id:     integer NOT NULL FOREIGN(users.id) INDEX
    status_id:   integer NOT NULL FOREIGN(ref_status.id)
    created_at:  timestamptz NOT NULL DEFAULT:now() INDEX(date_status_idx)
    status_code: varchar(20) NOT NULL INDEX(date_status_idx)
    notes:       text NULL
    updated_at:  timestamptz NULL TRIGGER:set_updated_at
    __triggers:
      trg_orders_audit: |
        CREATE TRIGGER trg_orders_audit
          AFTER INSERT OR UPDATE ON shop.orders
          FOR EACH ROW EXECUTE FUNCTION shop.audit_order();

  # Order lines with composite primary key and foreign keys
  order_lines:
    id:         integer PRIMARY NOT NULL AUTOINC(shop.seq_line_id)
    order_id:   integer NOT NULL FOREIGN(orders.id) INDEX
    product_id: integer NOT NULL FOREIGN(products.id)
    qty:        integer NOT NULL DEFAULT:1
    unit_price: numeric(12,2) NOT NULL
```
