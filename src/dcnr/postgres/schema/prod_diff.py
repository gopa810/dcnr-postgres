from psycopg import Connection, Cursor
from .read_schema import read_database_columns, read_triggers


def get_column_definition(column, props):
    text = f'"{column}"'
    text += ' ' + props['dtype']
    if props.get('nullable', True):
        text += ' NULL'
    else:
        text += ' NOT NULL'
    if 'default' in props:
        text += ' DEFAULT ' + props['default']
    return text

def compare_datatypes(d1, d2):
    res = d1 == d2
    if res:
        return True
    compatibles = [
        ['integer', 'bigint', 'int8', 'serial8', 'int4'],
        ['boolean', 'bool'],
        ['float', 'float8'],
        ['timestamp with time zone', 'timestamptz', 'timestamp without time zone', 'timestamp']
    ]
    for c in compatibles:
        if d1 in c and d2 in c:
            res = True
            break
    return res

def find_fk(fk, fk_array):
    for item in fk_array:
        ne = 0 # this is count of different key-value pairs
        for k,v in item.items():
            if k == 'name':
                continue
            if fk[k] != v:
                ne += 1
        if ne==0: # if no difference between dictionaries, then we have found item
            return item
    return None


def trigger_exists(triggers, tname):
    for tb in triggers:
        if tb[1] == tname:
            return True
    return False

def remove_unwanted_triggers(schema, triggers, trig_cols):
    for tbname, trgname in triggers:
        found = False
        for table, column, funcname in trig_cols:
            if tbname == table and trgname == f't_{table}_{column}_{funcname}':
                found = True
                break
        if found == False:
            yield f"DROP TRIGGER IF EXISTS {trgname} ON {schema}.{tbname}"

def add_missing_triggers(schema, triggers, trig_cols):
    for table, column, funcname in trig_cols:
        exp_trig_name = f't_{table}_{column}_{funcname}'
        if not trigger_exists(triggers, exp_trig_name):
            yield f"""
            create trigger {exp_trig_name} before update or insert on
            {schema}.{table} for each row 
            execute function {schema}.{funcname}();
            """

def add_explicit_triggers(triggers, target_schema):
    for _, deftable in target_schema.items():
        # add triggers
        for tname, tdef in deftable['triggers'].items():
            if not trigger_exists(triggers, tname):
                yield tdef


def produce_direct_statements(schema, tablename, deftable, before_tables, after_tables, trig_col):
    fields_list = []
    # add columns
    for column, props in deftable['columns'].items():
        text = get_column_definition(column, props)
        for trigger_name in props.get('triggers',[]):
            trig_col.append( (tablename, column, trigger_name) )
        fields_list.append(text)
    # add foreign keys
    for fk_def in deftable['f_keys']:
        after_tables.append( f'''ALTER TABLE {schema}.{fk_def["s_table"]} ADD CONSTRAINT {fk_def["name"]} 
                FOREIGN KEY ({fk_def["s_column"]}) REFERENCES {schema}.{fk_def["t_table"]}({fk_def["t_column"]})
                ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED;''' )
    before_tables.append( 'CREATE TABLE {}.{}({});'.format(schema, tablename, ', '.join(fields_list)) )
    for key_type, key_items in deftable['constraints'].items():
        if key_type == 'CHECK':
            continue
        for key_name, columns in key_items.items():
            before_tables.append( f'ALTER TABLE {schema}.{tablename} ADD CONSTRAINT {key_name} {key_type} ({",".join(columns)});' )
    for index_name, columns in deftable['indexes'].items():
        before_tables.append( f'CREATE INDEX {index_name} ON {schema}.{tablename} ({",".join(columns)});' )

def produce_diffs_foreign_keys(schema, existable, deftable, before_tables):
    for fk_now in existable['f_keys']:
        fk_fut = find_fk(fk_now, deftable['f_keys'])
        if fk_fut is None:
            before_tables.append( f'ALTER TABLE {schema}.{fk_now["s_table"]} DROP CONSTRAINT {fk_now["name"]};' )

    for fk_fut in deftable['f_keys']:
        fk_now = find_fk(fk_fut, existable['f_keys'])
        if fk_now is None:
            before_tables.append( f'''ALTER TABLE {schema}.{fk_fut["s_table"]} ADD CONSTRAINT {fk_fut["name"]} 
                FOREIGN KEY ({fk_fut["s_column"]}) REFERENCES {schema}.{fk_fut["t_table"]}({fk_fut["t_column"]})
                ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED;''' )

def produce_diffs_contraints(schema, tablename, existable, deftable, before_tables):
    for key_type, key_items in existable['constraints'].items():
        if key_type == 'CHECK':
            continue
        for key_name, columns in key_items.items():
            if key_name not in deftable['constraints'].get(key_type, {}):
                before_tables.append( f'ALTER TABLE {schema}.{tablename} DROP CONSTRAINT {key_name};' )

    for key_type, key_items in deftable['constraints'].items():
        if key_type == 'CHECK':
            continue
        for key_name, columns in key_items.items():
            if key_name not in existable['constraints'].get(key_type, {}):
                before_tables.append( f'ALTER TABLE {schema}.{tablename} ADD CONSTRAINT {key_name} {key_type} ({",".join(columns)});' )

def produce_diffs_indices(schema, tablename, existable, deftable, before_tables):
    for iname, columns in deftable['indexes'].items():
        if iname not in existable['indexes']:
            before_tables.append( f'CREATE INDEX {iname} ON {schema}.{tablename} ({",".join(columns)});' )
    for dt_c1_name, dt_c1 in deftable['columns'].items():
        for dt_c1_js in dt_c1['json_index']:
            index_name = f'json_{tablename}__{dt_c1_name}__{dt_c1_js}'
            if index_name not in existable['indexes']:
                before_tables.append( f"CREATE INDEX {index_name} ON {schema}.{tablename}(({dt_c1_name} ->> '{dt_c1_js}'));" )

def produce_diffs_remove_cols(schema, tablename, existable, deftable, before_tables):
    for column in existable['columns']:
        if column not in deftable['columns']:
            before_tables.append( f'ALTER TABLE {schema}.{tablename} DROP {column};' )

def produce_diffs_column(schema, tablename, existable, column, coldef, props, before_tables):
    if not compare_datatypes(existable['columns'][column]['dtype'], props['dtype']):
        # print('### ', existable['columns'][column], props['dtype'])
        before_tables.append( f'ALTER TABLE {schema}.{tablename} DROP {column};' )
        before_tables.append( f'ALTER TABLE {schema}.{tablename} ADD {coldef};' )
    if existable['columns'][column]['nullable'] != props['nullable']:
        if props['nullable']:
            before_tables.append( f'ALTER TABLE {schema}.{tablename} ALTER COLUMN {column} DROP NOT NULL;' )
        else:
            before_tables.append( f'ALTER TABLE {schema}.{tablename} ALTER COLUMN {column} SET NOT NULL;' )
    if 'default' in props and existable['columns'][column].get('default') != props['default']:
        col_default = props['default']
        # print (f'TEST--- ALTER TABLE {schema}.{tablename} ALTER COLUMN {column} SET DEFAULT {col_default};')
        before_tables.append( f'ALTER TABLE {schema}.{tablename} ALTER COLUMN {column} SET DEFAULT {col_default};' )


def produce_differential_statements_updates(schema, tablename, deftable, existable, before_tables, trig_col):
    # check columns that should exist
    for column, props in deftable['columns'].items():
        for trigger_name in props.get('triggers',[]):
            trig_col.append( (tablename, column, trigger_name) )
        coldef = get_column_definition(column, props)
        if column not in existable['columns']:
            before_tables.append( f'ALTER TABLE {schema}.{tablename} ADD {coldef};' )
        else:
            produce_diffs_column(schema, tablename, existable, column, coldef, props, before_tables)

    produce_diffs_foreign_keys(schema, existable, deftable, before_tables)
    produce_diffs_contraints(schema, tablename, existable, deftable, before_tables)
    produce_diffs_indices(schema, tablename, existable, deftable, before_tables)
    produce_diffs_remove_cols(schema, tablename, existable, deftable, before_tables)


def deploy_table_columns(schema, cdef, target_schema):
    before_tables_list = []
    after_tables_list = []
    trig_cols = []
    for tablename, deftable in target_schema.items():
        #print(tablename, deftable)
        existable = cdef.get(tablename)
        if existable is None:
            produce_direct_statements(schema, tablename, deftable, before_tables_list, after_tables_list, trig_cols)
        else:
            produce_differential_statements_updates(schema, tablename, deftable, existable, before_tables_list, trig_cols)
    return before_tables_list + after_tables_list, trig_cols

def produce_differential_statements(conn:Connection, schema:str, target_schema:dict):
    '''
    Generates statements of creating missing tables or correctional statements
    for adding/modification of column definitions.
    '''
    # existing database definitions
    cdef = read_database_columns(conn, schema)

    # target definitions
    after_tables_list, trig_cols = deploy_table_columns(schema, cdef, target_schema)

    for atl in after_tables_list:
        yield atl


    # check existence of triggers
    triggers = read_triggers(conn, schema)

    # remove unwanted triggers
    for st in remove_unwanted_triggers(schema, triggers, trig_cols):
        yield st

    # add missing triggers
    for st in add_missing_triggers(schema, triggers, trig_cols):
        yield st

    # deployment of triggers defined in __triggers section of table definition
    for st in add_explicit_triggers(triggers, target_schema):
        yield st

