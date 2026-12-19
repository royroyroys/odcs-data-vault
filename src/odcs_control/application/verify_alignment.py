from __future__ import annotations

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.settings import load_pipeline


def verify_source(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    contract = next(
        contract
        for contract in __import__(
            "odcs_control.settings", fromlist=["contract_locations"]
        ).contract_locations().values()
        if contract.name == pipeline.contract.name
    )
    return DataContractAdapter().test(contract, pipeline.contract.postgres_server)


def verify_raw(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    from odcs_control.settings import contract_locations

    contract = contract_locations()[pipeline.contract.name]
    return DataContractAdapter().test(contract, pipeline.contract.bigquery_server)


def verify_products(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    from odcs_control.settings import contract_locations

    product_name = pipeline.dataform.product_contract.parent.name
    contract = contract_locations()[product_name]
    return DataContractAdapter().test(contract, pipeline.dataform.product_server)
