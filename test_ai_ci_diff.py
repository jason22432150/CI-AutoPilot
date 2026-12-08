import unittest
from dataclasses import replace
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck, TaskAcceptance
from ai_ci_repair import RepairProposal
from ai_ci_diff import ChangedFile, DiffEvidence, review_diff, replacement_ci_candidate

class TestDiff(unittest.TestCase):
    def setUp(self):
        cfg=dict(id="p",repo="Owner/Repo",branch="main",ids="1",url="https://chatgpt.com/c/abc")
        self.e=CIExpectation.from_config(cfg,"turn-1","a"*40,"push")
        self.o=CIObservation(self.e.scope,"owner/repo","main","a"*40,1,"push",123,4,2)
        self.f=CompletedCheck(self.o,"completed","failure")
        self.p=RepairProposal("proposal_requires_explicit_authorization",("timing.py",))
        self.d=DiffEvidence("owner/repo","main","a"*40,"b"*40,("a"*40,), (ChangedFile("timing.py","modified"),),True)
        self.new=CompletedCheck(replace(self.o,sha="b"*40,run_id=124,run_number=5,attempt=1),"completed","success")
        self.a=TaskAcceptance(self.e.scope,"b"*40,True)
    def test_scope(self):
        self.assertTrue(review_diff(self.e,self.f,self.p,self.d))
    def test_protected_or_unapproved(self):
        for path in ("test_timing.py",".github/workflows/ci.yml","notifications.py"):
            self.assertFalse(review_diff(self.e,self.f,self.p,replace(self.d,files=(ChangedFile(path,"modified"),))))
    def test_incomplete_or_wrong_parent(self):
        for diff in (replace(self.d,complete=False),replace(self.d,parents=("c"*40,)),replace(self.d,head_sha="a"*40)):
            self.assertFalse(review_diff(self.e,self.f,self.p,diff))
    def test_rename_or_delete(self):
        for status in ("renamed","removed","added"):
            self.assertFalse(review_diff(self.e,self.f,self.p,replace(self.d,files=(ChangedFile("timing.py",status),))))
    def test_new_ci(self):
        self.assertTrue(replacement_ci_candidate((self.e,),self.f,self.p,self.d,(self.new,),self.a))
    def test_old_run(self):
        stale=replace(self.new,observation=replace(self.new.observation,run_id=123))
        self.assertFalse(replacement_ci_candidate((self.e,),self.f,self.p,self.d,(stale,),self.a))
    def test_required_events(self):
        pr=replace(self.e,event="pull_request")
        self.assertFalse(replacement_ci_candidate((self.e,pr),self.f,self.p,self.d,(self.new,),self.a))
        newpr=replace(self.new,observation=replace(self.new.observation,event="pull_request",run_id=125))
        self.assertTrue(replacement_ci_candidate((self.e,pr),self.f,self.p,self.d,(self.new,newpr),self.a))
    def test_acceptance_required(self):
        self.assertFalse(replacement_ci_candidate((self.e,),self.f,self.p,self.d,(self.new,),replace(self.a,accepted=False)))
