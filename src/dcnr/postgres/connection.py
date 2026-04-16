import psycopg
from .config import get_configuration


def get_connection(creds:dict=None) -> psycopg.Connection:
    '''
    The creds should contain dictionary with keys like PDB_HOST, PDB_PORT, PDB_NAME, ...
    or keys like 'host', 'port', 'database', ....
    '''
    if creds is None:
        creds = get_configuration()
    elif isinstance(creds,dict):
        if 'host' in creds:
            cschema = creds.get('schema')
            creds = {
                "host": creds.get('host'),
                "port": creds.get('port', '5432'),
                "dbname": creds.get('dbname'),
                "user": creds.get('user'),
                "password": creds.get('password')
            }
            if cschema is not None:
                creds['options'] = '-c search_path=' + cschema                
    else:
        raise TypeError('The method get_connection requires dict object of credentials.')
    try:
        conn = psycopg.connect(**creds)
        if conn.info.encoding != 'UTF8':
            conn.execute("SET client_encoding TO 'UTF8'")
        return conn
    except Exception:
        raise


