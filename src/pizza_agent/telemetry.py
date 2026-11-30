"""OpenTelemetry setup: traces, metrics and logs sent over OTLP HTTP to lgtm.

Think of it as plumbing with three pipes:
  - TracerProvider  -> spans  -> Tempo
  - MeterProvider   -> metrics -> Prometheus
  - LoggerProvider  -> logs   -> Loki
Each pipe ends in an OTLP *exporter* that POSTs to OTEL_EXPORTER_OTLP_ENDPOINT
(http://localhost:4318, the Collector inside the lgtm container).

All settings come from the standard OTEL_* env vars in `.env`, so nothing is
hard-coded here: OTEL_SERVICE_NAME, OTEL_RESOURCE_ATTRIBUTES, the endpoint and
OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT (NO_CONTENT = no prompts stored, NFR-03).

Call setup_telemetry() once at startup (after .env is loaded, before any
client is created) and shutdown_telemetry() before exiting.
"""

from __future__ import annotations

import logging

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.openai_v2 import OpenAIInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

PROVIDER_ATTR = "gen_ai.provider.name"

_providers: list = []


class ProviderNameSpanProcessor(SpanProcessor):
    """Rewrite gen_ai.provider.name=openai to the real provider (T11, SPEC 5.3).

    The openai-v2 instrumentor hard-codes "openai" because it patches the OpenAI
    SDK, but our SDK points at Groq. It sets the attribute only when the span
    starts, so overwriting it in on_start (which runs right after) sticks.
    Only spans are fixed: the instrumentor's own metrics keep "openai".
    """

    def __init__(self, provider: str = "groq"):
        self.provider = provider

    def on_start(self, span, parent_context=None) -> None:
        if span.attributes.get(PROVIDER_ATTR) == "openai":
            span.set_attribute(PROVIDER_ATTR, self.provider)


def fix_genai_error_type() -> None:
    """Make `error.type` on failed `chat` spans a string, as the semconv requires (T27).

    openai-v2 2.4b0 builds `Error(type=type(error))`, passing the exception CLASS,
    but opentelemetry-util-genai stores `error.type` as-is and expects a string.
    The SDK then warns "Invalid type <class 'type'>" and saves the text
    "<class 'openai.RateLimitError'>". No released version fixes this (checked
    util-genai up to 1.3b0), so we convert the class to its fully qualified name
    (module.Class, like the `exception.type` of the exception event) just before
    the attributes are written. Remove this once upstream is fixed.
    """
    from opentelemetry.util.genai._invocation import GenAIInvocation

    original = GenAIInvocation._apply_error_attributes
    if getattr(original, "_pizza_agent_fix", False):  # already patched
        return

    def _apply_error_attributes(self, error):
        if isinstance(error.type, type):
            cls = error.type
            error.type = cls.__qualname__ if cls.__module__ == "builtins" else f"{cls.__module__}.{cls.__qualname__}"
        return original(self, error)

    _apply_error_attributes._pizza_agent_fix = True
    GenAIInvocation._apply_error_attributes = _apply_error_attributes


def setup_telemetry() -> None:
    # Resource = "who is sending this data". Resource.create() reads
    # OTEL_SERVICE_NAME and OTEL_RESOURCE_ATTRIBUTES, so in Grafana every span,
    # metric and log is labeled service.name=pizza-agent.
    resource = Resource.create()

    # Traces. "Batch" = spans are buffered and sent in groups in the
    # background, so the agent never waits on the network.
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(ProviderNameSpanProcessor())
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    # Metrics. The reader collects every metric periodically and exports it.
    # 5 s (default is 60 s) so short CLI runs still show up quickly.
    reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=5000)
    meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(meter_provider)

    # Logs. LoggingHandler bridges Python's standard `logging` into OTel, so
    # logging.getLogger(...).warning(...) also lands in Loki, linked to the
    # active trace via trace_id.
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logger_provider)
    logging.getLogger("pizza_agent").addHandler(LoggingHandler(logger_provider=logger_provider))
    logging.getLogger("pizza_agent").setLevel(logging.INFO)

    # Automatic instrumentation: these libraries patch the clients so that
    #  - every LLM call becomes a `chat <model>` span (+ token/duration metrics),
    #  - every httpx request (QuickPizza) becomes a `POST`/`GET` CLIENT span
    #    and carries a `traceparent` header (context propagation, T10).
    fix_genai_error_type()
    OpenAIInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()

    _providers[:] = [tracer_provider, meter_provider, logger_provider]


def shutdown_telemetry() -> None:
    """Flush buffered data. Without this a short CLI run can exit before sending."""
    for provider in _providers:
        provider.shutdown()
    _providers.clear()
