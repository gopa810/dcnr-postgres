import psycopg
import re
from .pg_datatype_alias import normalize_pg_datatype


"""
Synchronization fo schema is only for version of relational database.
"""
def read_database_tables(con, schema):
    '''
    Reads the list of tables.
    '''
    cursor = con.cursor()
    cursor.execute("""SELECT table_name FROM information_schema.tables
        WHERE table_schema = '{}' AND table_type = 'BASE TABLE' """.format(schema))
    tl = [table[0] for table in cursor.fetchall()]
    cursor.close()
    return tl


def normalize_datatype_text(dt, charmax, num_precision, num_scale):
    '''
    Normalize datatype text from full to brief.
    '''
    dt = normalize_pg_datatype(dt)
    if dt in ['varchar', 'varbit']:
        if charmax is not None:
            return f'{dt}({charmax})'
        else:
            return dt
    if dt in ['numeric', 'decimal']:
        if num_precision is not None and num_scale is not None:
            return f'{dt}({num_precision},{num_scale})'
        elif num_precision is not None:
            return f'{dt}({num_precision})'
    return dt

def normalize_pg_default(pg_default):
    """
    Normalise a raw PostgreSQL column default so it can be directly compared
    against the value produced by read_definition.py (pps / AUTOINC).

    PostgreSQL stores defaults with explicit type casts that are absent in YAML:
        'email'::character varying   ->  'email'
        'active'::text               ->  'active'
        true                         ->  true          (unchanged)
        0                            ->  0             (unchanged)
        nextval('seq'::regclass)     ->  nextval('seq'::regclass)  (unchanged)

    Only the outermost  ::typename  suffix is stripped; nested casts inside
    function calls (like the one inside nextval) are left intact.
    """
    if pg_default is None:
        return None
    v = pg_default.strip()
    # Remove a trailing  ::typename  cast ONLY when it is not inside parentheses,
    # i.e. strip  'value'::some type  but leave  nextval('x'::regclass)  alone.
    if ')' not in v:
        v = re.sub(r'::[a-zA-Z0-9_ ]+$', '', v).strip()
    return v


def get_foreign_column_from_name(constr_name, table_name):
    if not constr_name.startswith(table_name):
        return None
    constr_name = constr_name[len(table_name)+1:]
    if not constr_name.endswith('_fk'):
        return None
    return constr_name[:-3]

def init_column_def(dtype1, dtype2, charmax, nullable, constr, constr_name, col_default, num_precision, num_scale):
    if dtype1=='ARRAY':
        dtype = normalize_datatype_text(dtype2, charmax, num_precision, num_scale) + '[]'
    else:
        dtype = normalize_datatype_text(dtype1, charmax, num_precision, num_scale)
    if nullable is None:
        nullable = True
    elif nullable.lower() == 'yes':
        nullable = True
    else:
        nullable = False

    coldef = {
        'dtype': dtype,
        'constr': constr.upper() if constr is not None else None,
        'constr_name': constr_name,
        'nullable': nullable,
        'default': normalize_pg_default(col_default)
    }
    return coldef

def reassign_foreign_keys(foreign_keys, tables):
    for fk in foreign_keys:
        if fk['s_table'] in tables:
            tables[fk['s_table']]['f_keys'].append(fk)

def read_schema_set_fk(constr, kcu_column, foreign_keys, tablename, column, tcu_table_name, constr_name, constr_data):
    if constr is None:
        return
    if constr == 'FOREIGN KEY':
        if kcu_column is not None:
            foreign_keys.append({
                't_table': tablename, 't_column': column, 
                's_table': tcu_table_name, 's_column': kcu_column,
                'name': constr_name
                })
    elif constr_name in constr_data.get(constr, {}):
        constr_data[constr][constr_name].append(column)
    else:
        constr_data[constr][constr_name] = [ column ]


def read_database_columns(conn: psycopg.Connection, schema: str) -> dict:
    '''
    Read table and columns definitions from PostgreSQL schema tables
    '''
    tables = {}
    foreign_keys = []
    try:
        with conn.cursor() as cur:
            cur.execute(f'''
                select c.table_name, c.column_name, c.data_type, et.data_type, c.character_maximum_length, c.is_nullable, tcu.constraint_type, tcu.constraint_name, c.column_default, tcu.table_name "tcu_table_name", kcu.column_name "kcu_column", c.numeric_precision, c.numeric_scale 
                from information_schema."columns" c 
                left join information_schema.element_types et on c.dtd_identifier = et.collection_type_identifier and c.table_name = et.object_name 
                left join information_schema.constraint_column_usage ccu on ccu.table_schema  = '{schema}' and ccu.table_name = c.table_name and ccu.column_name = c.column_name 
                left join information_schema.table_constraints tcu on tcu.table_schema = '{schema}' and tcu.constraint_name = ccu.constraint_name 
                left join information_schema.key_column_usage kcu on kcu.constraint_name = tcu.constraint_name 
                where c.table_schema  = '{schema}'
                order by c.table_name, c.ordinal_position
                ''')
            for (tablename, column, dtype1, dtype2, charmax, nullable, constr, 
                 constr_name, col_default, tcu_table_name, kcu_column, 
                 num_precision, num_scale) in cur.fetchall():
                if tablename not in tables:
                    tables[tablename] = {
                        'columns': {},
                        'indexes': {},
                        'constraints': {
                            'PRIMARY KEY': {},
                            'UNIQUE': {},
                            'CHECK': {}
                        },
                        'f_keys': []
                    }

                if column not in tables[tablename]['columns']:
                    coldef = init_column_def(dtype1, dtype2, charmax, nullable, constr, constr_name, col_default, num_precision, num_scale)
                    tables[tablename]['columns'][column] = coldef
                else:
                    coldef = tables[tablename]['columns'][column]
                
                read_schema_set_fk(constr, kcu_column, foreign_keys, tablename, column, tcu_table_name, constr_name, tables[tablename]['constraints'])

            cur.execute(f"""
                select tablename, indexname, indexdef from pg_indexes
                where schemaname = '{schema}'
                """)
            for tname, iname, idef in cur:
                if tname in tables:
                    tables[tname]['indexes'][iname] = idef
        reassign_foreign_keys(foreign_keys, tables)
    except psycopg.Error as e:
        print(e)

    return tables

def read_routines(conn, schema):
    sql_stat = f"""
    select r.routine_name 
    from information_schema."routines" r 
    where r.routine_schema  = '{schema}'
    """
    routines = []
    try:
        with conn.cursor() as cur:
            cur.execute(sql_stat)
            for routine_name in cur.fetchall():
                routines.append(routine_name)
    except psycopg.Error as e:
        print(e)
    return routines

def read_triggers(conn, schema):
    sql_stat = f"""
    select t.event_object_table, t.trigger_name 
    from information_schema.triggers t 
    where t.event_object_schema = '{schema}'
    """
    triggers = []
    try:
        with conn.cursor() as cur:
            cur.execute(sql_stat)
            for table, trigger in cur.fetchall():
                triggers.append((table, trigger))
    except psycopg.Error as e:
        print(e)
    return triggers

	
def read_table_columns(conn, schema, tablename):
    schema = read_database_columns(conn, schema)
    if tablename not in schema:
        raise RuntimeError(f'Table {tablename} is not in database schema')
    return schema[tablename].keys()