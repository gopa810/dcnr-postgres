# this script expects configuration for PostgreSQL database in variables
# PDB_HOST, PDB_PORT, PDB_DATABASE (name), PDB_USER, PDB_PWD (password)
# in environment variables or in .env file in the same directory as this script

from dcnr.postgres import schema
from dcnr.postgres import get_connection, get_configuration
from os.path import join, abspath, dirname

yaml_path = join(dirname(abspath(__file__)), 'schema_example.yaml')

cdata = get_configuration()
if cdata is None or cdata.get('host') is None or cdata.get('name') is None:
    print(f'Not able to load database configuration from environment variables PDB_*')
    exit(1)

with get_connection(cdata) as conn:
    schema.deploy_schema(yaml_path, conn, cdata, deploy=True, debug=True)
