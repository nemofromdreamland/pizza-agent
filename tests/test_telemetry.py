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


def test_failed_chat_span_has_string_error_type(caplog):
    """openai-v2 passes the exception class as error.type; our shim turns it into text (T27)."""
    import httpx
    import openai
    from opentelemetry.instrumentation.openai_v2 import OpenAIInstrumentor

    from pizza_agent.telemetry import fix_genai_error_type

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    fix_genai_error_type()
    instrumentor = OpenAIInstrumentor()
    instrumentor.instrument(tracer_provider=provider)
    try:
        transport = httpx.MockTransport(lambda req: httpx.Response(429, json={"error": {"message": "slow down"}}))
        llm = openai.OpenAI(api_key="test", base_url="http://llm.test/v1", max_retries=0,
                            http_client=httpx.Client(transport=transport))
        try:
            llm.chat.completions.create(model="m", messages=[{"role": "user", "content": "hi"}])
        except openai.RateLimitError:
            pass
    finally:
        instrumentor.uninstrument()

    [span] = exporter.get_finished_spans()
    assert span.attributes["error.type"] == "openai.RateLimitError"
    assert "Invalid type" not in caplog.text
