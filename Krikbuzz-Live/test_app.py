import os, tempfile, unittest
os.environ["DISABLE_SIMULATOR"]="1"
os.environ["DB_PATH"]=tempfile.mktemp(suffix=".db")
import app as service

class MatchTests(unittest.TestCase):
    def setUp(self):
        self.client=service.app.test_client()
    def test_health(self):
        self.assertEqual(self.client.get("/api/health").status_code,200)
    def test_replay(self):
        service.tick()
        self.assertTrue(self.client.get("/api/matches/demo/balls?since=0").json["balls"])
    def test_auth(self):
        self.assertEqual(self.client.post("/api/matches/demo/chat",json={"text":"hello"}).status_code,401)
        r=self.client.post("/api/auth/signup",json={"email":"fan@example.com","password":"password123","name":"Fan"})
        self.assertEqual(r.status_code,201)
        h={"Authorization":"Bearer "+r.json["token"]}
        self.assertEqual(self.client.post("/api/matches/demo/chat",json={"text":"hello"},headers=h).status_code,201)
        self.assertEqual(self.client.post("/api/matches/demo/chat",json={"text":"shit"},headers=h).status_code,422)
if __name__=="__main__": unittest.main()
