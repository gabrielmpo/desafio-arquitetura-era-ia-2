"""Traces da aplicação, exportados por OTLP/HTTP ao Collector."""

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanLimits, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from . import config
from .redact import redact_text


class RedactingSpanProcessor(SpanProcessor):
    """Última barreira na aplicação: CPF e salário não saem em atributo nenhum."""

    def on_end(self, span) -> None:
        attributes = getattr(span, "_attributes", None)
        if not attributes:
            return
        for key in list(attributes.keys()):
            value = attributes.get(key)
            if isinstance(value, str):
                redacted = redact_text(value)
                if redacted != value:
                    attributes[key] = redacted
        name = getattr(span, "_name", None)
        if isinstance(name, str):
            redacted_name = redact_text(name)
            if redacted_name != name:
                span._name = redacted_name


def setup() -> None:
    resource = Resource.create({
        "service.name": config.OTEL_SERVICE_NAME,
        "deployment.environment.name": config.APP_ENV,
    })
    provider = TracerProvider(
        resource=resource,
        span_limits=SpanLimits(max_span_attribute_length=65536),
    )
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(RedactingSpanProcessor())
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=500))
    trace.set_tracer_provider(provider)


tracer = trace.get_tracer("assistant")
