import unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from mac import public as server


class QuotaTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'test.sqlite'
        server.initialize(self.path)
        server.configure(self.path,'demo.test','FAKE_ONLY')
        self.client=server.app.test_client()
        self.headers={'Host':'demo.test','Origin':'https://demo.test','X-Puzzle':'1',
                      'CF-Connecting-IP':'192.0.2.1','X-Reference-Bytes':'5'}

    def test_cutoff(self):
        with ThreadPoolExecutor(12) as pool:
            results=list(pool.map(lambda i:server.quota(self.path,str(i),True),range(160)))
        self.assertEqual(sorted(results),[0]*60+list(range(1,101)))
        with self.assertRaises(FileExistsError):
            server.initialize(self.path)
        server.configure(self.path,'demo.test','RESTARTED')
        self.assertEqual(self.client.get('/availability',headers=self.headers).json,{'remaining':0})
        with patch.object(server,'ask') as api:
            response=self.client.post('/search',headers=self.headers,data=b'x'*20)
            self.assertEqual(response.status_code,429)
            api.assert_not_called()

    def test_hourly(self):
        for _ in range(5):server.quota(self.path,'visitor',True)
        self.assertEqual(server.quota(self.path,'visitor',True),-1)
        self.assertEqual(server.quota(self.path),95)

    def test_missing(self):
        self.path.unlink()
        self.assertEqual(self.client.get('/availability',headers=self.headers).status_code,503)
        self.assertFalse(self.path.exists())

    def test_rejections(self):
        for field in ['Origin','CF-Connecting-IP','X-Puzzle']:
            self.assertEqual(self.client.post('/search',headers={k:v for k,v in self.headers.items() if k!=field}).status_code,403)
        self.assertEqual(self.client.post('/search',headers=self.headers,data=b'bad file data').status_code,400)
        self.assertEqual(server.quota(self.path),100)

    @patch.object(server,'ask')
    def test_dispatch(self,api):
        img=np.zeros((300,300,3),np.uint8)
        img[80:220,80:220]=255
        png=cv2.imencode('.png',img)[1].tobytes()
        self.headers['X-Reference-Bytes']=str(len(png))
        api.return_value={'answers':{'target':{'noul':.99},'q0':{'probabilities':{'left':.93}}},'usage':{'input_tokens':123}}
        r=self.client.post('/search',headers=self.headers,data=png*2)
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(r.json['remaining'],99)
        self.assertNotIn(b'FAKE_ONLY',r.data)
        self.assertEqual(api.call_count,1)

    @patch.object(server,'ask')
    @patch.object(server,'prepare')
    def test_live_draw(self,prepare,ask):
        ticket='ab'*16
        self.headers['X-Draw']=ticket
        boxes=[[0,0,20,20],[30,0,20,20],[60,0,20,20]]
        def stage():
            return server.app.test_client().get('/progress',headers=self.headers).json
        def detect(*args):
            self.assertEqual(stage()['stage'],'extracting')
            return boxes,[2,0,1],{},False
        def score(*args):
            self.assertEqual(stage()['stage'],'judging')
            self.assertEqual(stage()['preview'][0],[3,boxes[2]])
            self.assertEqual(self.client.get('/progress',headers={'Host':'demo.test'}).json,{})
            return {'usage':{'input_tokens':123},'answers':{
                'q0':{'probabilities':{'left':.1,'right':.1,'neither':.8}},
                'q1':{'probabilities':{'left':.9,'right':.01,'neither':.09}},
                'target':{'noul':.98}}}
        prepare.side_effect=detect
        ask.side_effect=score
        r=self.client.post('/search',headers=self.headers,data=b'x'*20)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json['scores'],[.1,.1,.9])
        self.assertEqual(r.json['neither'],[.8,.09])
        self.assertEqual(r.json['top'][0]['id'],2)
        self.assertEqual(stage(),{})
        ask.assert_called_once()
        self.assertEqual(server.quota(self.path),99)
