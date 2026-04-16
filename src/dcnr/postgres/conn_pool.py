# db_pool.py
import atexit
import psycopg
from psycopg_pool import ConnectionPool
import threading
from .config import get_configuration


POOL = None
POOL_LOCK = threading.Lock()



def _get_dsn_from_env() -> str:
    cfg = get_configuration()
    dsn = (f'host={cfg.get("host")} '
           f'port={cfg.get("port", "5432")} '
           f'dbname={cfg.get("dbname")} '
           f'user={cfg.get("user")} '
           f'password={cfg.get("password")} ')
    print(f"Using DSN: {dsn}")
    return dsn


def _get_pool_raw() -> ConnectionPool:
    pool = ConnectionPool(
        conninfo=_get_dsn_from_env(),
        min_size=1,              # keep at least 1 warm connection
        max_size=10,             # cap total connections
        max_idle=300,            # seconds; recycle if idle too long
        max_lifetime=3600,       # seconds; recycle old connections
        timeout=30,              # wait up to 30s for a connection
        # Configure newly-opened connections (e.g., session settings)
        configure=None,
        open=True,               # open immediately (else first checkout opens)
        # Reset is called before returning a conn to pool (default rolls back)
        # reset=None,
        kwargs={                 # passed to psycopg.connect(...)
            "autocommit": False, # usually prefer explicit transactions
            # TCP keepalives (optional but good for long-lived conns)
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 10,
            "keepalives_count": 3
        },
    )

    atexit.register(pool.close)

    return pool

def get_pool() -> ConnectionPool:
    global POOL
    with POOL_LOCK:
        if POOL is None:
            POOL = _get_pool_raw()
    return POOL

def get_shared_connection() -> psycopg.Connection:
    """
    Acquire a pooled connection as a context manager.
    Usage:
        with get_shared_connection() as conn:
            ...
    """
    return get_pool().connection()


