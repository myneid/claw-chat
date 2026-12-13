import json
import time
import unittest
from unittest.mock import Mock, patch
import blink_questions as b


class Questions(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time()*1000)
        self.q = dict(questionId='tree', question='Pick a tree', header='Tree',
                      options=[dict(label='Oak', value='oak_id'), dict(label='Pine')])
        self.r = dict(id='request', sessionKey='chat', createdAtMs=self.now,
                      expiresAtMs=self.now+90000, status='pending', questions=[self.q])
        self.done = Mock()
        self.done.is_set.return_value = False
        self.done.wait.side_effect = [False, False, True]

    def test_flow(self):
        def response(*args, **kwargs):
            cmd = args[0]
            if cmd[0] == 'ring':
                self.assertEqual(cmd[:3], ['ring','ask','--json'])
                self.assertNotIn('oak_id', kwargs['input'])
                self.assertNotIn('Oak', str(cmd))
                return Mock(stdout='[["Oak"]]')
            method = cmd[3]
            params = json.loads(cmd[5])
            if method == 'question.list':
                data = {'questions':[dict(self.r,sessionKey='elsewhere'),self.r]}
            elif method == 'question.get':
                self.assertEqual(params, {'id':'request'})
                data = {'question':self.r}
            else:
                self.assertEqual(method, 'question.resolve')
                self.assertEqual(params, {'id':'request','answers':{'answers':{'tree':['oak_id']}}})
                data = {'status':'answered'}
            return Mock(stdout=json.dumps(data))
        with patch('blink_questions.subprocess.run',side_effect=response) as run:
            b.watch('chat',self.now,self.done,self.fail)
            self.assertEqual(run.call_count,5)

    def test_filters(self):
        for change in [dict(sessionKey='other'),dict(status='answered'),
                       dict(createdAtMs=self.now-1),dict(expiresAtMs=self.now)]:
            self.assertFalse(b.pending(dict(self.r,**change),'chat',self.now))

    def test_skip_whole_form(self):
        for change in [dict(isSecret=True),dict(secretStore={}),dict(options=[]),
                       dict(questionId='required_action'),dict(resource={}),
                       dict(options=[dict(label='A'),dict(label='A')])]:
            self.assertIsNone(b.form_for(dict(self.r,questions=[self.q,dict(self.q,**change)])))

    def test_bad_answers(self):
        for reply in [[],[[]],[['Elm']],[['Oak','Pine']],['Oak'],[['Oak'],['Pine']]]:
            with self.assertRaises(ValueError):
                b.answers_for(self.r,reply)

    def test_multi(self):
        self.q['multiSelect'] = True
        self.assertTrue(b.form_for(self.r)['questions'][0]['multiSelect'])
        self.assertEqual(b.answers_for(self.r,[['Oak','Pine']])['answers']['answers']['tree'],
                         ['oak_id','Pine'])

    def test_race(self):
        for change in [dict(status='answered'),dict(sessionKey='other'),dict(questions=[])]:
            with patch('blink_questions.gateway',return_value={'question':dict(self.r,**change)}) as rpc, patch('blink_questions.subprocess.run',return_value=Mock(stdout='[["Oak"]]')):
                b.forward(self.r,b.form_for(self.r),self.done,time.time()+60)
                rpc.assert_called_once_with('question.get',{'id':'request'})

    def test_turn_ended(self):
        self.done.is_set.side_effect = [False, True]
        with patch('blink_questions.gateway') as rpc, patch('blink_questions.subprocess.run'):
            b.forward(self.r,b.form_for(self.r),self.done,time.time()+60)
            rpc.assert_not_called()

    def test_opt_in_only(self):
        import runpy
        for flags, enabled in [([],False),(['--blink-questions'],True),
                               (['--blink-questions','--quiet'],False),
                               (['--blink-questions','--private-alerts'],False),
                               (['--blink-questions','--demo'],False)]:
            with patch('sys.argv',['clawchat',*flags]), patch('threading.Thread') as thread, patch('subprocess.run',return_value=Mock(returncode=0,stdout='{"payloads":[{"text":"ok"}]}')), patch('time.sleep'):
                chat = runpy.run_path('claw-chat')
                chat['reply'](0,'my-session','test')
                self.assertEqual(any(c.kwargs['target'] is b.watch for c in thread.call_args_list),enabled)
