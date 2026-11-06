try:
    from local_settings import POSTGRES_CREDS
except ModuleNotFoundError as exc:
    if exc.name != "local_settings":
        raise
    from local_settings_template import POSTGRES_CREDS
