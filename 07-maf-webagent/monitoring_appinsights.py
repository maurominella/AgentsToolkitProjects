import os
import logging
from dotenv import load_dotenv
load_dotenv()  # MUST be first: env vars must be set before any import reads them

DEFAULT_SERVICE_NAME = "unnamed-app"
# Standard OpenTelemetry variable, with a generic default
SERVICE_NAME = (os.environ.get("OTEL_SERVICE_NAME")
                or DEFAULT_SERVICE_NAME)

 
# --- Azure Monitor setup ---------------------------------------------------
# The unified OpenTelemetry distro configures Azure Monitor together with the
# Agent 365 exporter below, using a single provider.
# In Application Insights Logs, you can filter for our logs with:
# traces
# | where cloud_RoleName == "<your OTEL_SERVICE_NAME>"
if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    # Give this app a distinct cloud role name so ALL its telemetry (traces, requests,
    # dependencies) is stamped with cloud_RoleName == this value. This is what lets you
    # isolate it in a shared Application Insights resource (e.g. away from APIM noise).
    # Must be set before OpenTelemetry initialization reads the environment.
    os.environ.setdefault("OTEL_SERVICE_NAME", SERVICE_NAME)  # it is set only if not already defined


# Configure logging - WARNING for everything else, while INFO for this module only
logging.basicConfig(level=logging.WARNING)  # "father" logger at WARNING to avoid noise from other modules
logger = logging.getLogger(__name__)        # "child" logger for this module
logger.setLevel(logging.INFO)               # INFO for more detailed logs from our module

class _AppLogFilter(logging.Filter):
    """Stamp every record from OUR logger with a custom dimension so it can be
    isolated in Application Insights, independently of severity level.
    In App Insights it lands in customDimensions['log_source'] == 'app'."""
    def filter(self, record: logging.LogRecord) -> bool:
        record.log_source = "app"
        if not hasattr(record, "log_kind"):
            record.log_kind = "app"
        return True

logger.addFilter(_AppLogFilter())           # only records going through THIS logger get tagged

if not logger.handlers:                     # avoid duplicate handlers on reload
    _handler = logging.StreamHandler()
    _handler.setLevel(logging.INFO)
    logger.addHandler(_handler)
    logger.propagate = True                 # (default) so logs also reach the root logger

# A365 Observability — best-effort instrumentation (verify against official sample)
# Configure both exporters through the unified distro so they share one OTel provider.
from microsoft.opentelemetry import use_microsoft_opentelemetry
from observability import token_cache

_azure_monitor_connection_string = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
_a365_exporter_enabled = os.environ.get("ENABLE_A365_OBSERVABILITY_EXPORTER", "false").lower() == "true"
_otel_options: dict[str, object] = {
    "enable_a365": True,
    "a365_enable_observability_exporter": _a365_exporter_enabled,
    "a365_use_s2s_endpoint": True,
    "a365_token_resolver": token_cache.get_cached_token,
    "a365_exporter_disable_offline_storage": True,
    "enable_sensitive_data": os.environ.get("ENABLE_SENSITIVE_DATA", "false").lower() == "true",
}
if _azure_monitor_connection_string:
    _otel_options.update(
        {
            "enable_azure_monitor": True,
            "azure_monitor_connection_string": _azure_monitor_connection_string,
            "logging_level": logging.INFO,
        }
    )
use_microsoft_opentelemetry(**_otel_options)

if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    logger.info("Azure Monitor is active.")
else:
    logger.info("Azure Monitor is not configured. No connection string found in environment variables.")