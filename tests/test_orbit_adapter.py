import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

run = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'ops/sparkdash/glm53-flare-dual.sh'))['run']
HEADER = 'cluster sparks\npersistent glm53-flash: {}; core\nNAME GROUP NODE RANK GPUS STATE\n'
R0 = 'glm53-flash instance spark-696e 0 0 running 1h'
R1 = 'glm53-flash instance spark2 1 0 running 1h'


class OrbitAdapter(unittest.TestCase):
    def test_identity_and_peer_failures(self):
        for lines, api, expected in [(R0+'\n'+R1, True, 0), (R0, True, 1),
                                     (R0+'\n'+R1.replace('instance','other'), True, 1),
                                     (R0+'\n'+R1, False, 1)]:
            with patch.dict(run.__globals__, orbit=Mock(return_value=HEADER.format('running')+lines), api_ready=Mock(return_value=api)):
                self.assertEqual(run('status'), expected)
        with patch.dict(run.__globals__, orbit=Mock(return_value=HEADER.format('stopped')+'spark2 unreachable: timeout')), self.assertRaises(ValueError):
            run('stop')

    def test_running_start_and_stopped_stop_are_idempotent(self):
        for action, state, ready in [('start','running',True), ('stop','stopped',False)]:
            orbit = Mock(return_value=HEADER.format(state)+(R0+'\n'+R1 if ready else ''))
            with patch.dict(run.__globals__, orbit=orbit, api_ready=Mock(return_value=ready)):
                self.assertEqual(run(action), 0)
            self.assertTrue(all(c.args == ('ls',) for c in orbit.call_args_list))

    def test_actions_target_only_saved_group_and_verify(self):
        stopped, running = HEADER.format('stopped'), HEADER.format('running')+R0+'\n'+R1
        for action, replies, expected, ready in [ ('start',[stopped,'',running], ('run','--name','glm53-flash','--detach'),True),
                ('stop',[running,'',stopped], ('stop','glm53-flash'),False) ]:
            orbit = Mock(side_effect=replies)
            with patch.dict(run.__globals__, orbit=orbit, api_ready=Mock(return_value=ready), preflight=lambda:None):
                self.assertEqual(run(action), 0)
            self.assertEqual(orbit.call_args_list[1].args, expected)
