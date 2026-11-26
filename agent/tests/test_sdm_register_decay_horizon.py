"""The native registration interface must persist explicit factor metadata."""
import json
import pytest
from src.strategy_store.sqlite_store import SqliteStrategyStore
from src.tools.sdm_register_tool import SdmRegisterTool

@pytest.fixture
def registration(tmp_path,monkeypatch):
    store=SqliteStrategyStore(tmp_path/'store.db')
    monkeypatch.setattr('src.tools.sdm_register_tool._get_store',lambda:store)
    return SdmRegisterTool(),store

def call(tool,**kw):
    return json.loads(tool.execute(artifact_type='factor',name='declared_horizon',universe='equity_us',**kw))

@pytest.mark.parametrize('horizon',[0,21,512])
def test_explicit_horizon_survives_real_sqlite_roundtrip(registration,horizon):
    tool,store=registration;r=call(tool,decay_horizon=horizon)
    assert r['status']=='ok'
    assert store.get_artifact(r['artifact']['id']).decay_horizon==horizon
    assert r['artifact']['decay_horizon']==horizon

def test_omitted_horizon_preserves_default(registration):
    tool,store=registration;r=call(tool)
    assert r['status']=='ok'and store.get_artifact(r['artifact']['id']).decay_horizon==20

@pytest.mark.parametrize('value',[True,-1,513,21.0,'21',None])
def test_bad_horizon_cannot_create_an_artifact(registration,value):
    tool,store=registration;r=call(tool,decay_horizon=value)
    assert r['status']=='error'and 'decay_horizon'in r['error']
    assert len(store.list_artifacts())==0

def test_schema_exposes_same_constraints_as_registry():
    field=SdmRegisterTool.parameters['properties']['decay_horizon']
    assert field['type']=='integer'and field['minimum']==0 and field['maximum']==512 and field['default']==20
