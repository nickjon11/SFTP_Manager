import sys, unittest, json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app_source'))
from sftp_manager.kubernetes import arguments, rows, execute
class KubernetesTests(unittest.TestCase):
    def test_resources(self):
        self.assertIn('--all-namespaces',arguments('Pods','test'))
        self.assertNotIn('--all-namespaces',arguments('Nodes'))
    def test_logs(self):
        self.assertEqual(arguments('Logs','ctx','pod','ns','app')[-2:],['--','pod'])
        with self.assertRaises(ValueError):arguments('Logs')
    def test_rows(self):self.assertEqual(rows(json.dumps({'items':[{'metadata':{'name':'pod'}}]}))[0]['metadata']['name'],'pod')
    @patch('sftp_manager.kubernetes.subprocess.run')
    def test_local(self,run):
        run.return_value.returncode=0;run.return_value.stdout=b'context';self.assertEqual(execute(arguments('Contexts')),'context')
        self.assertEqual(run.call_args.args[0][0],'kubectl')
