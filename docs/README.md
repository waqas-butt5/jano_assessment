# Documentation index

## Integrate the service

- [Quick start and backend responsibilities](../README.md)
- [English interface specification (Word)](<Backend and AI Service API Specification.docx>)
- [API schema](../core/contracts/openapi.json) and [JSON examples](../core/contracts/examples/README.md)
- [Backend context](../core/docs/context-integration.md)
- [Measurements, mixed tasks and repeat provenance](../core/docs/device-measurements.md)
- [Patient confirmation and physician summaries](../core/docs/confirmed-summary.md)
- [Telemetry, operational logs and model context](../core/docs/observability-and-context.md)
- [Runtime package](../core/README.md)

Runtime-specific guides stay with `core/` so the service remains self-contained.

## Demo and verification

- [Manual webpage and mock backend](../demo/README.md)
- [Local interviewer profiles](../model_profiles/README.md)
- [Delivery verification](delivery/DELIVERY_VERIFICATION.md)
- [Delivery file manifest](delivery/DELIVERY_MANIFEST.json)
- [Saved GLM and Qwen evaluation reports](evaluation/README.md)

The reports are static historical results, not a batch-testing tool. This
delivery includes no case input profiles, recorded consultation bundle or
simulated-patient model. Automated tests contain only synthetic test fixtures.
