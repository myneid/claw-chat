import base64
import io
import json
import runpy
import time
import unittest
from unittest.mock import Mock, patch

import blink_questions as b
import question_pipe as pipe


class PipeTests(unittest.TestCase):
    def setUp(self):
        now = int(time.time()*1000)
        self.record = dict(id='test', sessionKey='chat', status='pending',
                           createdAtMs=now, expiresAtMs=now+90000, questions=[
                               dict(questionId='tree', question='What tree? 🌳', options=[
                                   dict(label='Oak', value='private-value'), dict(label='Pine')])])
        self.target = 'clawchat/10/1'

    def test_split_packet_and_phone_answer(self):
        raw = pipe.packet(self.target, self.record).encode()
        stream = b'ordinary output' + raw + b'end'
        source = Mock()
        source.read1.side_effect = [bytes([x]) for x in stream] + [b'']
        sink = io.BytesIO()
        received = []
        pipe.scan(source, sink, received.append)
        self.assertEqual(sink.getvalue(), stream)
        self.assertEqual(len(received), 1)
        data = base64.b64decode(received[0])
        self.assertNotIn(b'private-value', data)
        with patch.object(b, 'gateway', side_effect=[{'question': self.record}]*2 +
                          [{'status':'answered'}]) as rpc, patch.object(
                              b.subprocess, 'run', return_value=Mock(stdout='[["Oak"]]')) as ring:
            pipe.relay(*json.loads(data))
            self.assertEqual(ring.call_args.args[0][:3], ['ring','ask','--json'])
            rpc.assert_called_with('question.resolve', {'id':'test','answers':{
                'answers':{'tree':['private-value']}}})

    def test_reject_stale_or_forged(self):
        form = b.form_for(self.record)
        self.record['questions'][0]['question'] = 'Changed'
        with patch.object(b,'gateway',return_value={'question': self.record}), patch.object(b,'forward') as send:
            pipe.relay('test',form)
            self.record['status']='answered'
            pipe.relay('test',b.form_for(self.record))
            send.assert_not_called()

    def test_multiple(self):
        self.record['questions'].append(dict(self.record['questions'][0], questionId='more', multiSelect=True))
        self.assertIn('2. Pine', b.display(self.record))
        self.assertEqual(b.numbered(self.record, '2 1,2')['answers']['answers'],
                         {'tree':['Pine'], 'more':['private-value','Pine']})
        for invalid in ('1', '1,2 1', '0 1', '1 2,2', '2 3'):
            with self.assertRaises((KeyError, ValueError)):
                b.numbered(self.record, invalid)

    def test_scope_and_limits(self):
        self.assertFalse(b.active([self.record], {'other'}))
        self.assertEqual(b.active([self.record], {'chat'}), {'chat':self.record})
        q = self.record['questions'][0]
        q['isSecret'] = True
        self.assertIsNone(pipe.packet(self.target,self.record))
        self.assertFalse(b.active([self.record], {'chat'}))
        q['isSecret'] = False
        q['question'] = 'a'*9000
        self.assertIsNone(pipe.packet(self.target,self.record))

    def test_privacy(self):
        for flag in ('--quiet','--private-alerts','--demo'):
            with patch('sys.argv',['claw-chat',flag]), patch('subprocess.check_output') as tmux:
                self.assertIsNone(runpy.run_path('claw-chat')['question_target']())
                tmux.assert_not_called()

    def test_custom_phone_round_trip(self):
        self.record['questions'][0]['isOther'] = True
        raw = pipe.packet(self.target, self.record).encode()
        key, form = json.loads(base64.b64decode(raw.split(b':form=')[1][:-2]))
        with patch.object(b, 'gateway', side_effect=[{'question':self.record}]*2 +
                          [{'status':'answered'}]) as rpc, patch.object(
                              b.subprocess, 'run', return_value=Mock(stdout='[["Red maple 🍁"]]')) as ring:
            pipe.relay(key, form)
            self.assertTrue(json.loads(ring.call_args.kwargs['input'])['questions'][0]['other'])
            rpc.assert_called_with('question.resolve', {'id':'test','answers':{
                'answers':{'tree':['Red maple 🍁']}}})

    def test_custom_local(self):
        q = self.record['questions'][0]
        q['isOther'] = True
        self.assertIn('/answer other', b.display(self.record))
        answer = "I'd prefer a maple, please 🍁"
        self.assertEqual(b.numbered(self.record, 'other '+answer)['answers']['answers']['tree'], [answer])
        self.record['questions'].append(dict(q, questionId='more', isOther=False))
        self.assertEqual(b.numbered(self.record, '"other:Red maple" 1')['answers']['answers'],
                         {'tree':['Red maple'], 'more':['private-value']})
        with self.assertRaises(ValueError):
            b.numbered(self.record, '1 other:Oak')

    def test_custom_limits(self):
        q = self.record['questions'][0]
        q.update(isOther=False, multiSelect=True)
        self.assertFalse(b.form_for(self.record)['questions'][0]['other'])
        self.assertNotIn('Other', b.display(self.record))
        with self.assertRaises(ValueError):
            b.answers_for(self.record, [['Elm']])
        q['isOther'] = True
        for invalid in ([' '], [None], ['Oak','Elm'], ['Elm','Ash']):
            with self.assertRaises(ValueError):
                b.answers_for(self.record, [invalid])
        with self.assertRaises(ValueError):
            b.numbered(self.record, 'other')

    def test_direct_requires_opt_in_and_no_reader(self):
        with patch.dict('os.environ', TMUX='test', TMUX_PANE='%1'):
            for flag in ('--quiet','--private-alerts','--demo','--blink-questions',None):
                with patch('sys.argv',['claw-chat']+([flag] if flag else [])), patch('subprocess.check_output') as tmux:
                    direct = runpy.run_path('claw-chat')['direct_questions']
                    for flags in ('1 on on','0 off on','0 on off','0 on on'):
                        tmux.return_value = flags
                        self.assertEqual(direct(), not flag and flags == '0 on on')
