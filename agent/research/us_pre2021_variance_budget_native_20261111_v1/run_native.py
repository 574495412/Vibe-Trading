"""Reuse actual owning native lifecycle; no externally simulated account."""
import importlib.util
from common import HERE,STUDIES


def main():
    path=STUDIES/'equity_variance_budget_native_20261111_v1/run_native.py'
    spec=importlib.util.spec_from_file_location('existing_native_risk_lifecycle',path)
    owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    assert owner.HERE==HERE
    owner.main()


if __name__=='__main__':main()
