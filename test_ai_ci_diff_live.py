import unittest
from unittest.mock import Mock
from ai_ci import CIExpectation
from ai_ci_diff_live import collect_diff

class TestLiveDiff(unittest.TestCase):
    def setUp(self):
        cfg=dict(id="p",repo="Owner/Repo",branch="feature/test",ids="1",url="https://chatgpt.com/c/abc")
        self.e=CIExpectation.from_config(cfg,"turn-1","a"*40,"push")
        self.head="b"*40
    def collect(self, **kwargs):
        branch={"name":"feature/test","commit":{"sha":self.head}}
        commit={"sha":self.head,"parents":[{"sha":"a"*40}],
                "files":[{"filename":"timing.py","status":"modified"}]}
        commit.update(kwargs.get("commit",{}))
        extra={"sha":self.head,"files":[]}
        extra.update(kwargs.get("extra",{}))
        client=Mock()
        client.get.side_effect=[branch,commit,extra,kwargs.get("last",branch)]
        result=collect_diff(client,self.e,self.head)
        self.assertEqual(client.get.call_args_list[0].args[0],"/repos/owner/repo/branches/feature%2Ftest")
        return result
    def test_valid(self):
        self.assertTrue(self.collect().complete)
    def test_wrong_parent(self):
        with self.assertRaises(ValueError):
            self.collect(commit={"parents":[{"sha":"c"*40}]})
    def test_wrong_sha(self):
        with self.assertRaises(ValueError):
            self.collect(commit={"sha":"c"*40})
    def test_extra_page(self):
        with self.assertRaises(ValueError):
            self.collect(extra={"files":[{"filename":"other.py","status":"modified"}]})
    def test_branch_changed(self):
        with self.assertRaises(ValueError):
            self.collect(last={"name":"feature/test","commit":{"sha":"c"*40}})
    def test_duplicate(self):
        f={"filename":"timing.py","status":"modified"}
        with self.assertRaises(ValueError):
            self.collect(commit={"files":[f,f]})
    def test_scope_limit(self):
        with self.assertRaises(ValueError):
            self.collect(commit={"files":[{"filename":str(i),"status":"modified"} for i in range(6)]})
