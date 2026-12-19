from __future__ import annotations

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.settings import load_pipeline, pipeline_contracts


def verify_source(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    source, _ = pipeline_contracts(pipeline)
    return DataContractAdapter().test(source, pipeline.contract.postgres_server)


def verify_raw(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    source, _ = pipeline_contracts(pipeline)
    return DataContractAdapter().test(source, pipeline.contract.bigquery_server)


def verify_products(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    _, product = pipeline_contracts(pipeline)
    return DataContractAdapter().test(product, pipeline.dataform.product_server)
