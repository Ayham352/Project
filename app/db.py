"""Database connection settings, read from environment variables (or a .env file)."""
import os
import mysql.connector

def _load_dotenv(path=".env"):
    """Tiny .env reader so no extra package is needed."""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())

_load_dotenv()

def connect(mode, host=None, port=None):
    """Open a connection to snl_modern or snl_baseline.

    host/port override the settings (the benchmark uses them to go through
    its network-delay relay, bench/latency.py)."""
    if mode not in ("modern", "baseline"):
        raise ValueError("mode must be 'modern' or 'baseline'")
    settings = dict(
        user=os.environ.get("DB_USER", "snl"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get(f"DB_NAME_{mode.upper()}", f"snl_{mode}"),
        autocommit=True,
    )
    if host is not None:
        settings["host"], settings["port"] = host, port
    elif os.environ.get("DB_SOCKET"):
        settings["unix_socket"] = os.environ["DB_SOCKET"]
    else:
        settings["host"] = os.environ.get("DB_HOST", "localhost")
        settings["port"] = int(os.environ.get("DB_PORT", "3306"))
    return mysql.connector.connect(**settings)

def get_repo(mode, host=None, port=None):
    """Return the repository class for the chosen version."""
    if mode == "modern":
        from app.repo_modern import ModernRepo
        return ModernRepo(connect(mode, host, port))
    from app.repo_baseline import BaselineRepo
    return BaselineRepo(connect(mode, host, port))
