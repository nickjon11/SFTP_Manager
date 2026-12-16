import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app_source'))
from sftp_manager.helm_catalog import search, detail, helm_args
class HelmTests(unittest.TestCase):
    @patch('sftp_manager.helm_catalog.api')
    def test_search(self,api):
        api.return_value={'packages':[{'name':'nginx'}]};self.assertEqual(search('nginx')[0]['name'],'nginx');self.assertEqual(api.call_args.args[1]['kind'],0)
    @patch('sftp_manager.helm_catalog.api')
    def test_detail(self,api):
        detail({'repository':{'name':'a/b'},'name':'nginx'});api.assert_called_once_with('packages/helm/a%2Fb/nginx')
    def test_context(self):
        self.assertEqual(helm_args('test','list','-A'),['helm','--kube-context=test','list','-A'])
        with self.assertRaises(ValueError):helm_args(None,'list')
