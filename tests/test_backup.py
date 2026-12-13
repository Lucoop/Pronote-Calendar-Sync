import sqlite3
import tempfile
import unittest
from pathlib import Path

from cryptography.exceptions import InvalidTag

from cloche.backup import MAGIC, OLD_MAGIC, decrypt_backup, make_backup
from cloche.db import Database
from cloche.secrets_box import SecretBox


class Backup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.db = Database(self.dir / "cloche.sqlite")
        self.db.upsert_user("id", "Élève Secret", "Lycée", "hash")
        self.box = SecretBox.from_file(self.dir / "secret.key")

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip_and_encrypted(self):
        path = make_backup(self.dir / "cloche.sqlite", self.box, self.dir / "backups")
        self.assertTrue(path.name.startswith("cloche-") and path.name.endswith(".sqlite.enc"))
        raw = path.read_bytes()
        self.assertNotIn("Élève Secret".encode(), raw)
        self.assertNotIn(b"SQLite format", raw)
        self.assertEqual(list((self.dir / "backups").iterdir()), [path])  # pas de fichier temporaire

        out = decrypt_backup(path, self.box, self.dir / "restored.sqlite")
        c = sqlite3.connect(out)
        try:
            self.assertEqual(c.execute("SELECT name FROM users").fetchone()[0], "Élève Secret")
        finally:
            c.close()

    def test_backup_from_before_rename_readable(self):
        path = make_backup(self.dir / "cloche.sqlite", self.box, self.dir / "backups")
        old = self.dir / "old.sqlite.enc"
        old.write_bytes(OLD_MAGIC + path.read_bytes()[len(MAGIC):])
        decrypt_backup(old, self.box, self.dir / "restored.sqlite")

    def test_wrong_key_refused(self):
        path = make_backup(self.dir / "cloche.sqlite", self.box, self.dir / "backups")
        other = SecretBox.from_file(self.dir / "other.key")
        with self.assertRaises(InvalidTag):
            decrypt_backup(path, other, self.dir / "restored.sqlite")
        self.assertFalse((self.dir / "restored.sqlite").exists())

    def test_not_a_backup(self):
        bad = self.dir / "x.enc"
        bad.write_bytes(b"hello")
        with self.assertRaises(ValueError):
            decrypt_backup(bad, self.box, self.dir / "restored.sqlite")


if __name__ == "__main__":
    unittest.main()
