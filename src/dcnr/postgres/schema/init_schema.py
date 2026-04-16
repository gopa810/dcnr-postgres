from psycopg import Connection, Cursor


def init_schema_create(conn: Connection, c: Cursor, data:dict, db_user:str):
    """
    Create schema if not exists. Returns True if created, False if already exists.
    """

    created = False
    c.execute('select schema_name from information_schema.schemata')
    schemas = [a[0] for a in c]
    schema_name = data['name']
    if schema_name not in schemas:
        qtcs = input(f'Schema {schema_name} does not exists. Do you want to create one for user {db_user}? (y/n)')
        if qtcs == 'y':
            c.execute(f'CREATE SCHEMA {schema_name} AUTHORIZATION {db_user};')
            conn.commit()
            print('Create schema', schema_name)
            created = True
        else:
            print(f'Answer was not positive.')
            exit(0)
    return created


def init_schema_sequences(conn:Connection, c:Cursor, data:dict, schema_name:str):
    """
    Create missing sequences in the specified schema.
    """

    c.execute("""select sequence_name from information_schema."sequences" s 
                where sequence_schema = %s;""", (schema_name,))
    existing_sequences = [rec[0] for rec in c]
    required_sequences = data.get('sequences', {})
    for seq_name, seq_def in required_sequences.items():
        if seq_name not in existing_sequences:
            if f'{schema_name}.{seq_name}' not in seq_def:
                print(f'This definition is inconsistent with schema.sequence_name: {schema_name}.{seq_name}')
                print(seq_def)
                exit(0)
            print(f'Creating sequence {seq_name}')
            c.execute(seq_def)
            c.connection.commit()

def init_schema_functions(conn:Connection, c:Cursor, data: dict, schema_name: str):
    """
    Create missing functions in the specified schema.
    """

    c.execute("""select routine_name, routine_type, * from information_schema.routines
                where specific_schema = %s""", (schema_name,))
    existing_functions = [rec[0] for rec in c if rec[1]=='FUNCTION']
    required_functions = data.get('functions', {})
    for func_name, func_def in required_functions.items():
        if func_name not in existing_functions:
            script_name = f'{schema_name}.{func_name}'
            if script_name not in func_def:
                print(f'This definition is inconsistent with schema.sequence: {script_name}')
                print(func_def)
                exit(0)
            print(f'Creating function {func_name}')
            c.execute(func_def)
            conn.commit()     



def init_schema(conn: Connection, data: dict, conn_data: dict):
    db_user = conn_data.get('user')
    schema_name = data['name']

    with conn.cursor() as c:
        init_schema_create(conn, c, data, db_user)
        init_schema_sequences(conn, c, data, schema_name)
        init_schema_functions(conn, c, data, schema_name)