_g_credentials = {
    "host": "",
    "port": 5432,
    "dbname": "",
    "user": "",
    "password": ""
}

def set_configuration(host:str=None, port:str=None, dbname:str=None, user:str=None, password:str=None, schema:str=None) -> dict:
    global _g_credentials
    if isinstance(host,str) and len(host) > 0:
        _g_credentials['host'] = host
    if isinstance(port,str) and len(port) > 0:
        _g_credentials['port'] = int(port)
    elif isinstance(port,int):
        _g_credentials['port'] = port
    if isinstance(dbname,str) and len(dbname) > 0:
        _g_credentials['dbname'] = dbname
    if isinstance(user,str) and len(user) > 0:
        _g_credentials['user'] = user
    if isinstance(password,str) and len(password) > 0:
        _g_credentials['password'] = password
    if isinstance(schema,str) and len(schema) > 0:
        _g_credentials['options'] = '-c search_path=' + schema
    return _g_credentials

def get_configuration(schema:str=None) -> dict:
    creds = dict(_g_credentials)
    if schema is not None :
        creds['options'] = '-c search_path=' + schema
    return creds