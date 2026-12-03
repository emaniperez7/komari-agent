import concurrent.futures
import hashlib
import json
import secrets
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from enrollment import EnrollmentServer, EnrollmentStore


class FakeStore(EnrollmentStore):
    def __init__(self, settings):
        super().__init__(settings)
        self.create_count=0
        self.count_lock=threading.Lock()
        self.lose_response=False

    def create_client(self,name):
        with self.count_lock:
            self.create_count+=1
        client={"uuid":str(uuid.uuid4()),"token":secrets.token_hex(24)}
        with sqlite3.connect(self.main_path,timeout=20) as db:
            db.execute("INSERT INTO clients(uuid,token,name) VALUES (?,?,?)",(client["uuid"],client["token"],"Auto-"+name))
        if self.lose_response:
            self.lose_response=False
            raise OSError("simulated lost native response")
        return client


class EnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        main=root/"komari.db"
        with sqlite3.connect(main) as db:
            db.execute("CREATE TABLE clients(uuid TEXT PRIMARY KEY,token TEXT,name TEXT)")
        self.store=FakeStore({"state_db":str(root/"enrollment.db"),"komari_db":str(main),"backend":"http://127.0.0.1:1","auto_discovery_key":"test-only"})

    def test_restarts_and_hostname_changes_reuse_one_device(self):
        key=secrets.token_hex(32)
        first=self.store.enroll(key,"ubuntu")
        again=self.store.enroll(key,"renamed")
        self.assertEqual(first,again)
        self.assertEqual(self.store.create_count,1)

    def test_identical_hostnames_get_independent_nodes(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            clients=list(pool.map(lambda _:self.store.enroll(secrets.token_hex(32),"ubuntu"),range(64)))
        self.assertEqual(len({x["uuid"] for x in clients}),64)
        self.assertEqual(len({x["token"] for x in clients}),64)

    def test_concurrent_retries_register_once(self):
        key=secrets.token_hex(32)
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            clients=list(pool.map(lambda _:self.store.enroll(key,"same"),range(64)))
        self.assertEqual(len({x["uuid"] for x in clients}),1)
        self.assertEqual(self.store.create_count,1)

    def test_lost_native_response_is_reconciled_after_restart(self):
        key=secrets.token_hex(32);self.store.lose_response=True
        with self.assertRaises(OSError):self.store.enroll(key,"ubuntu")
        replacement=FakeStore(self.store.settings)
        client=replacement.enroll(key,"ubuntu")
        self.assertTrue(client["uuid"])
        self.assertEqual(replacement.create_count,0)
        self.assertEqual(self.store.create_count,1)

    def test_deleted_node_can_enroll_again_with_same_installation(self):
        key=secrets.token_hex(32);first=self.store.enroll(key,"ubuntu")
        with sqlite3.connect(self.store.main_path) as db:db.execute("DELETE FROM clients WHERE uuid=?",(first["uuid"],))
        second=self.store.enroll(key,"ubuntu")
        self.assertNotEqual(first["uuid"],second["uuid"])

    def test_installation_secret_is_not_stored_in_database(self):
        key=secrets.token_hex(32);self.store.enroll(key,"ubuntu")
        with self.store.state() as db:
            row=db.execute("SELECT * FROM identities").fetchone()
        self.assertEqual(row["identity_hash"],hashlib.sha256(key.encode()).hexdigest())
        self.assertNotIn(key,str(tuple(row)))

    def test_invalid_request_is_rejected_without_creating_nodes(self):
        for key in (None,"", "a"*63, "g"*64, 123, []):
            with self.assertRaises(ValueError):self.store.enroll(key,"ubuntu")
        self.assertEqual(self.store.create_count,0)

    def test_public_http_api_only_returns_own_identity_and_does_not_cache(self):
        server=EnrollmentServer(("127.0.0.1",0),self.store)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            target="http://127.0.0.1:"+str(server.server_address[1])+"/api/agent/enroll"
            victim=self.store.enroll(secrets.token_hex(32),"victim")
            body=json.dumps({"install_key":secrets.token_hex(32),"name":"new","uuid":victim["uuid"]}).encode()
            request=urllib.request.Request(target,data=body,headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(request,timeout=5) as response:
                self.assertEqual(response.headers["Cache-Control"],"no-store")
                result=json.load(response)["data"]
            self.assertNotEqual(result["token"],victim["token"])
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(target,timeout=5)
            self.assertEqual(error.exception.code,405)
            bad=urllib.request.Request(target,data=b'{}',headers={"Content-Type":"application/json"})
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(bad,timeout=5)
            self.assertEqual(error.exception.code,400)
        finally:
            server.shutdown();server.server_close();thread.join(5)


if __name__=="__main__":unittest.main()
