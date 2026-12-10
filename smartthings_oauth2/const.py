"""Constants for the SmartThings OAuth2 integration."""
DOMAIN = "smartthings_oauth2"

CONF_OAUTH_CLIENT_ID = "oauth_client_id"
CONF_OAUTH_CLIENT_SECRET = "oauth_client_secret"
CONF_SEED_REFRESH_TOKEN = "seed_oauth_refresh_token"

# Configure (options): devices this integration leaves alone -- no entities, no new-device alert
CONF_EXCLUDE_DEVICES = "exclude_devices"   # SmartThings device ids
CONF_EXCLUDE_NAMES = "exclude_names"       # comma-separated words; a device whose name has one is left out
CONF_EVENT_STREAM = "event_stream"         # live updates over SmartThings' event stream (events.py); off by default
CONF_DETAILED_LOGS = "detailed_logs"       # debug lines too, in the in-memory log (logs.py)
