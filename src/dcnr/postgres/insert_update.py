from psycopg import Connection, Cursor
from psycopg.rows import dict_row

from .get_sql_params import get_sql_params, stringify_dict


def _insert_update(cursor:Cursor, schema_name, table_name, data, find=None):
    """Inserts or updates entity in DB.

    This function does only one of these operations, depending on value of find parameter.
    """
    result = {}
    if data is None:
        raise RuntimeError('Request data has to be in JSON format.')


    data = {key:stringify_dict(value) for key,value in data.items()}

    # We are going to create values for parametrized statement 
    # for safe SQL operation on database
    # We need the same order of columns, co we create array with triplets
    # where first item in column name, second is placeholder, third 
    # is column value.
    # All column values are in this case TEXT.
    query, params = get_sql_params(schema_name, table_name, data, find)
    cursor.execute(query,params)
    result = cursor.fetchone()

    return result


def insert_update(conn:Cursor, schema_name:str, table_name:str, data:dict, find:dict=None, commit:bool=True, cursor_always=True) -> dict: ...

def insert_update(conn:Connection, schema_name:str, table_name:str, data:dict, find:dict=None, commit:bool=True, cursor_always=True) -> dict: ...

def insert_update(conn, schema_name:str, table_name:str, data:dict, find:dict=None, commit:bool=True, cursor_always=True) -> dict:
    """Inserts or updates entity in DB.

    This function does only one of these operations, depending on value of find parameter.
    """
    # conn 
    if isinstance(conn,Connection):
        with conn.cursor(row_factory=dict_row) as inp_cursor:
            try:
                rec = _insert_update(inp_cursor, schema_name, table_name, data, find)
                conn.commit()
                return rec
            except Exception:
                conn.rollback()
                raise
    elif isinstance(conn,Cursor):
        try:
            rec = _insert_update(conn, schema_name, table_name, data, find)
            if commit:
                conn.connection.commit()
        except Exception:
            conn.connection.rollback()
            raise
        return rec
    else:
        raise RuntimeError('Not cursor, not connection')

def insert0(conn:Connection, schema:str, table:str, data:dict) -> dict: ...

def insert0(conn:Cursor, schema:str, table:str, data:dict) -> dict: ...

def insert0(conn, schema:str, table:str, data:dict) -> dict:
    """
    Inserting data without commit (if cursor is provided)
    """
    return insert_update(conn, schema, table, data, find=None, cursor_always=False, commit=False)

def update0(conn:Connection, schema:str, table:str, data:dict, find:dict) -> dict: ...

def update0(conn:Cursor, schema:str, table:str, data:dict, find:dict) -> dict: ...

def update0(conn, schema:str, table:str, data:dict, find:dict) -> dict:
    """
    Updating data without commit (if cursor is provided)
    """
    return insert_update(conn, schema, table, data, find=find, cursor_always=False, commit=False)

def update_or_insert(curs:Cursor, schema_name:str, table_name:str, data:dict, find:dict=None) -> dict:
    """Updates or inserts entity in DB.

    This function first tries to update given entity according find parameter.
    If not found, then it inserts new entity.
    This method does no commit. The commit to DB has to be done outside of this function.
    """
    result = {}
    if data is None:
        raise RuntimeError('Request data has to be in JSON format.')

    data = {key:stringify_dict(value) for key,value in data.items()}

    # We are going to create values for parametrized statement 
    # for safe SQL operation on database
    # We need the same order of columns, co we create array with triplets
    # where first item in column name, second is placeholder, third 
    # is column value.
    # All column values are in this case TEXT.
    query, params = get_sql_params(schema_name, table_name, data, find)
    try:
        curs.execute(query,params)
        if curs.rowcount == 0 and find is not None:
            data.update(find)
            query,params = get_sql_params(schema_name, table_name, data, None)
            curs.execute(query, params)
        result = curs.fetchone()
    except Exception as x:
        raise RuntimeError('update_or_insert failed') from x

    return result
