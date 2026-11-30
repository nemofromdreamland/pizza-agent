"""Tests for ProviderNameSpanProcessor (T11)."""

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from pizza_agent.telemetry import ProviderNameSpanProcessor


def make_tracer():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(ProviderNameSpanProcessor())
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return exporter, provider.get_tracer("test")


def test_openai_provider_is_rewritten_to_groq():
    exporter, tracer = make_tracer()
    # Same shape as the instrumentor: attribute given when the span starts.
    with tracer.start_as_current_span("chat m", attributes={"gen_ai.provider.name": "openai"}):
        pass
    (span,) = exporter.get_finished_spans()
    assert span.attributes["gen_ai.provider.name"] == "groq"


def test_other_spans_are_untouched():
    exporter, tracer = make_tracer()
    with tracer.start_as_current_span("POST", attributes={"http.request.method": "POST"}):
        pass
    with tracer.start_as_current_span("x", attributes={"gen_ai.provider.name": "anthropic"}):
        pass
    plain, other = exporter.get_finished_spans()
    assert "gen_ai.provider.name" not in plain.attributes
    assert other.attributes["gen_ai.provider.name"] == "anthropic"
