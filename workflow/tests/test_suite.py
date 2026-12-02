import importlib.util,json,tempfile,unittest,sys,plistlib
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('workflow_suite',Path(__file__).resolve().parents[1]/'suite.py');suite=importlib.util.module_from_spec(spec);spec.loader.exec_module(suite)
class Suite(unittest.TestCase):
 def test_init_is_private_inactive_and_never_overwrites(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/'space workflow';root.mkdir();(root/'config.example.json').write_text('{"enabled":false,"workers":[]}')
   bridge=Path(d)/'bridge';bridge.mkdir()
   with patch.object(suite,'ROOT',root),patch.object(suite,'BRIDGE',bridge):
    suite.init();c=json.loads((root/'config.local.json').read_text());self.assertFalse(c['enabled']);self.assertIn(str(root),c['command'][1]);self.assertEqual((root/'config.local.json').stat().st_mode&0o777,0o600)
    with self.assertRaises(RuntimeError):suite.init()
 def test_prepare_and_plists_use_current_paths_with_spaces(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/'a workflow';bridge=Path(d)/'b bridge';root.mkdir();(bridge/'.venv/bin').mkdir(parents=True);(bridge/'.venv/bin/python').touch()
   (root/'config.local.json').write_text('{"port":4317,"enabled":false}')
   (bridge/'config.json').write_text('{"database":"var/state.db","workflow":{"enabled":true}}')
   with patch.object(suite,'ROOT',root),patch.object(suite,'BRIDGE',bridge),patch.object(suite,'data_dir',return_value=Path(d)/'data'),patch.object(suite.shutil,'which',return_value=sys.executable):
    c,b,node=suite.prepare();self.assertTrue(c['bridge']['enabled']);self.assertEqual(b['workflow']['mode_database'],c['database']);jobs=list(suite.definitions(c,b,node));self.assertEqual(len(jobs),2)
    for _,job in jobs:self.assertEqual(plistlib.loads(plistlib.dumps(job)),job)
    self.assertEqual(jobs[1][1]['ProgramArguments'][4],str(bridge/'config.json'))

 def test_package_excludes_private_material_in_single_repository(self):
  import zipfile,subprocess
  with tempfile.TemporaryDirectory() as d:
   repo=Path(d);root=repo/'workflow';bridge=repo/'integrations/feishu';root.mkdir();bridge.mkdir(parents=True)
   subprocess.run(['git','init','-q',str(repo)],check=True)
   (repo/'manage.py').write_text('entry')
   for part in (root,bridge):
    for name in ('README.md','config.json','config.local.json','credentials.json','.env.secret','state.sqlite3','workflow.token'):(part/name).write_text('fixture')
    (part/'var').mkdir();(part/'var/private.txt').write_text('private')
   subprocess.run(['git','-C',str(repo),'add','.'],check=True)
   with patch.object(suite,'ROOT',root),patch.object(suite,'BRIDGE',bridge):
    dest=repo/'suite.zip';suite.package(dest)
    with zipfile.ZipFile(dest) as z:self.assertEqual(set(z.namelist()),{'codex-superagent-sample/manage.py','codex-superagent-sample/workflow/README.md','codex-superagent-sample/integrations/feishu/README.md'})

 def test_published_layout_uses_only_embedded_bridge(self):
  import os
  with tempfile.TemporaryDirectory() as d:
   repo=Path(d)/'renamed repository';root=repo/'workflow';root.mkdir(parents=True);(repo/'SKILL.md').write_text('skill')
   module=root/'suite.py';module.write_text(Path(suite.__file__).read_text())
   spec=importlib.util.spec_from_file_location('published_suite',module);published=importlib.util.module_from_spec(spec);spec.loader.exec_module(published)
   self.assertEqual(published.BRIDGE,repo.resolve()/'integrations/feishu');self.assertEqual(published.skill_source(),repo.resolve())
