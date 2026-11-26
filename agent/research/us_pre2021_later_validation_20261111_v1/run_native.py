"""Reuse the existing owning native lifecycle, with this study's frozen inputs."""
import importlib.util
from common import HERE,STUDIES


def main():
    path=STUDIES/'early_corporate_actions_native_20261111_v1/run_native.py'
    spec=importlib.util.spec_from_file_location('reused_native_account_lifecycle',path)
    owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    assert owner.HERE==HERE,'Native lifecycle must use this isolated research root'
    owner.main()


if __name__=='__main__':main()
