_PG_ALIAS = [
    ['varbit', 'bit varying'],
    ['int8', 'bigint'],
    ['int4', 'integer', 'int'],
    ['int2', 'smallint'],
    ['serial8', 'bigserial'],
    ['serial4', 'serial'],
    ['serial2', 'smallserial'],
    ['bool', 'boolean'],
    ['float8', 'double precision', 'float'],
    ['float4', 'real'],
    ['timestamp', 'timestamp without time zone'],
    ['timestamptz', 'timestamp with time zone'],
    ['varchar', 'character varying'],
    ['char', 'character'],
    ['decimal', 'numeric']
]

def normalize_pg_datatype(dt):
    dt = dt.strip().lower()
    for group in _PG_ALIAS:
        for alias in group:
            if dt == alias:
                return group[0]
    return dt