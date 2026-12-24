from types import SimpleNamespace
import pytest
from mlops import train

class Registry:
    def __init__(self):
        self.aliases={'champion':'1'}
        self.versions={'1':SimpleNamespace(version='1',status='READY',tags={'validation_mae':'3','baseline_mae':'4'}),
                       '2':SimpleNamespace(version='2',status='READY',tags={'validation_mae':'2','baseline_mae':'4'}),
                       '3':SimpleNamespace(version='3',status='READY',tags={'validation_mae':'8','baseline_mae':'4'})}
    def get_registered_model(self,name):return SimpleNamespace(aliases=self.aliases)
    def get_model_version(self,name,v):return self.versions[v]
    def get_model_version_by_alias(self,name,alias):return self.versions[self.aliases[alias]]
    def set_registered_model_alias(self,name,alias,v):self.aliases[alias]=v

def test_promotion_and_rollback(monkeypatch):
    c=Registry();monkeypatch.setattr(train,'client',lambda:c)
    with pytest.raises(ValueError):train.promote('3')
    assert train.promote('2')=='2'
    assert c.aliases=={'champion':'2','previous_champion':'1'}
    assert train.rollback()=='1'
