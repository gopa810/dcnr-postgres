import os, os.path
from psycopg import Connection
from psycopg.errors import ForeignKeyViolation

from ..connection import get_connection
from .init_schema import init_schema
from .prod_diff import produce_differential_statements
from . import read_definition
from . import uploads


def _append_message(msg:str, results:dict=None):
    if results is None:
        print(msg)
    else:
        if 'messages' in results:
            results['messages'].append(msg)
        else:
            results['messages'] = [msg]


def load_env_values(env_file):
    """
    Reading ENV values. The file should contain lines in format KEY=VALUE, 
    and can also contain comments starting with #.
    """
    values = {}
    with open(env_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        for line in lines:
            valid, _ = line.split('#', 1) if '#' in line else (line, '')
            if not valid.strip():
                continue
            key, value = valid.strip().split('=', 1)
            values[key] = value.strip()
    return values

def synchronize_schema(conn:Connection, schema:str, target_schema:dict, results:dict):
    '''
    Execute statements on PostgreSQL connection for creating missing tables
    or corrections of existing ones.
    '''
    stats = produce_differential_statements(conn, schema, target_schema)

    count = 0
    with conn.cursor() as curs:
        stat_executed = []
        for statement in stats:
            _append_message(statement, results)
            try:
                if statement not in stat_executed:
                    curs.execute(statement)
                    conn.commit()
                    stat_executed.append(statement)
            except ForeignKeyViolation as x:
                _append_message(str(x), results)
                conn.rollback()
            count += 1

    return count


def deploy_initial_data(conn:Connection, schema_dir, target, results:dict):
    for tablename, tdef in target.items():
        if tdef['init_data'] is None:
            continue
        filename = os.path.join(schema_dir, *(tdef['init_data'].split('/')))
        if not os.path.exists(filename):

            _append_message(f'File {filename} does not exist.', results)
            continue

        with conn.cursor() as c:
            _append_message(f'Checking initial data for {tablename}...', results)
            c.execute(f'select count(1) from {schema_name}.{tablename};')
            if c.fetchone()[0] == 0:
                _append_message('Will load initial data to: {}'.format(tablename), results)
                try:
                    if filename.endswith('.csv'):
                        uploads.upload_csv(conn, filename, schema_name, tablename)
                    elif filename.endswith('.yml') or filename.endswith('.yaml'):
                        uploads.upload_file_to_table(conn, filename, schema_name, tablename)
                except Exception as e:
                    _append_message(f'Failed loading initial data: {e}', results)

def deploy_schema(yaml_path:str, conn: Connection, cdata: dict, deploy=None, debug=False) -> dict:
    """
    Params:
    yaml_path - path to the YAML file containing schema definition
    conn - PostgreSQL connection
    cdata - connection data, used for schema initialization
            Data should contain keys host, database, user, password, and optionally port and schema.
    deploy - if None, the function will ask user to type 'DEPLOY' to proceed with deployment.
             if True, the function will proceed with deployment without asking.
             default is None.
    debug - if True, the function will print debug information during the deployment process.
            default is False.

    Returns:
    A dictionary containing the results of the deployment process. 
    The dictionary has a key 'messages' which is a list of messages generated during 
    the deployment, including executed statements and any errors encountered.
    """
    result_messages = []
    results = {
        'messages': result_messages,
    }
    abs_path = os.path.abspath(yaml_path)
    schema_dir = os.path.dirname(abs_path)
    target, schema_data = read_definition.read_definition(abs_path)
    schema_name = schema_data.get('name')

    init_schema(conn, schema_data, cdata)

    diffs = 0
    for a in produce_differential_statements(conn, schema_name, target):
        if debug:
            print(a)
            print('-----------------------------')
        diffs += 1

    if diffs == 0:
        if debug:
            print('No differences.')
        result_messages.append('No differences.')
    else:
        if debug:
            print(f'Differences: {diffs}')
        result_messages.append(f'Differences: {diffs}')
        #
        # SECOND: deploy after explicit writing 'DEPLOY'
        #
        answer = ''
        if deploy is None:
            answer = input('Type DEPLOY (case sensitive) to deploy the changes, otherwise type anything to cancel\n:>')
        elif deploy:
            answer = 'DEPLOY'
        if answer == 'DEPLOY':
            count = synchronize_schema(conn, schema_name, target, results)
            print(f'Executed {count} statements.')


    deploy_initial_data(conn, schema_dir, target, results)

    return results


if __name__ == '__main__':
    env_file = ''
    while True:
        env_file = input('Environment file path:')
        if len(env_file)==0:
            exit(0)
        env_file = os.path.abspath(env_file)
        if not os.path.exists(env_file) or not os.path.isfile(env_file):
            print(f"File does not exist at path {env_file}. Please try again.")
            continue
        try:
            creds = load_env_values(env_file)
            if 'host' not in creds or 'name' not in creds:
                print(f"Missing required environment variables in {env_file}.")
                continue
        except Exception as e:
            print(f"Error loading environment variables from {env_file}: {e}")
            continue
        break
    while True:
        schema_name = input('Schema file path:')
        if len(schema_name) == 0:
            print("Exiting deployment.")
            exit(0)
        schema_name = os.path.abspath(schema_name)
        if not read_definition.check_file(schema_name):
            print(f'Schema definition YAML for {schema_name} not found.')
            continue
        break
        

    print('**************************************************************')
    print('     ', f'Environment file: {env_file}')
    print('**************************************************************')
    
    cdata = load_env_values(env_file)
    if cdata is None:
        print(f'Not able to load environment variables from {env_file}')
        exit(0)
    with get_connection(cdata) as conn:
        deploy_schema(schema_name, conn, cdata)

