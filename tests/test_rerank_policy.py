from common.retrieval import rerank_shortlist
import pytest

class Scorer:
    def __init__(self, scores):
        self.scores=scores
        self.calls=[]
    def predict(self,pairs):
        self.calls.append(len(pairs))
        return [self.scores[int(text)] for _,text in pairs]

def docs(n=15):return [{'id':str(i),'text':str(i)} for i in range(n)]

def test_shortlist_keeps_top_scores():
    m=Scorer([1,3]+[-1]*13)
    r,n,expanded=rerank_shortlist('q',docs(),5,m,10,0)
    assert [d['id'] for d in r]==['1','0']
    assert n==10 and not expanded and m.calls==[10]

def test_expansion_recovers_relevant_passage():
    m=Scorer([-1]*14+[2])
    r,n,expanded=rerank_shortlist('q',docs(),5,m,10,0)
    assert [d['id'] for d in r]==['14']
    assert n==15 and expanded and m.calls==[10,5]

def test_one_passage_extends_and_merges():
    m=Scorer([1]+[-1]*13+[3])
    r,n,expanded=rerank_shortlist('q',docs(),5,m,10,0)
    assert [d['id'] for d in r]==['14','0']
    assert n==15 and expanded

def test_requested_limit_not_truncated():
    m=Scorer([1]*15)
    r,n,expanded=rerank_shortlist('q',docs(),12,m,10,0)
    assert n==12 and len(r)==12 and not expanded

def test_small_corpus_never_expands():
    m=Scorer([-1,2])
    r,n,expanded=rerank_shortlist('q',docs(2),5,m,10,0)
    assert n==2 and not expanded and len(r)==1

def test_threshold_kept():
    m=Scorer([0.2]*15)
    r,n,expanded=rerank_shortlist('q',docs(),5,m,10,0.3)
    assert not r and n==15 and expanded

def test_invalid_scores_not_returned():
    with pytest.raises(ValueError):
        rerank_shortlist('q',docs(),5,Scorer([float('nan')]*15),10,0)
