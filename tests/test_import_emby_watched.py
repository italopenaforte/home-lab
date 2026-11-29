"""Exercise the Emby -> Jellyfin watched-state import against fake servers."""
import importlib.util
import io
import json
import os
from pathlib import Path
import unittest
from unittest import mock
import urllib.error

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/import-emby-watched.py"
spec = importlib.util.spec_from_file_location("import_emby_watched", SCRIPT)
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)

SEEN = "2026-11-20T23:10:00.0000000Z"


def emby_item(path, played=False, ticks=0, date=SEEN, count=1):
    return {"Name": Path(path).stem, "Path": path,
            "UserData": {"Played": played, "PlaybackPositionTicks": ticks,
                         "LastPlayedDate": date, "PlayCount": count}}


def jellyfin_item(item_id, path, played=False, ticks=0):
    return {"Id": item_id, "Path": path,
            "UserData": {"Played": played, "PlaybackPositionTicks": ticks}}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeServer:
    """Answers the calls the importer makes and records every request."""

    def __init__(self, users, items, reject=False):
        self.users, self.items, self.reject, self.calls = users, items, reject, []

    def __call__(self, request, timeout=None):
        self.calls.append((request.get_method(), request.full_url, request.data))
        if self.reject:
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO())
        if request.get_method() != "GET":
            return FakeResponse(b"{}")
        body = self.users if request.full_url.split("?")[0].endswith("/Users") else {"Items": self.items}
        return FakeResponse(json.dumps(body).encode())

    def writes(self):
        return [(url, json.loads(data)) for method, url, data in self.calls if method != "GET"]


class ImportTests(unittest.TestCase):
    def run_import(self, emby_items, jellyfin_items, apply=True, reject_emby=False, reject_jellyfin=False):
        self.emby = FakeServer([{"Id": "e1", "Name": "ana"}], emby_items, reject_emby)
        self.jellyfin = FakeServer([{"Id": "j1", "Name": "ana"}], jellyfin_items, reject_jellyfin)
        self.out = io.StringIO()
        return importer.run(importer.Server("Emby", "http://emby", {}, self.emby),
                            importer.Server("Jellyfin", "http://jellyfin", {}, self.jellyfin),
                            None, None, apply, self.out)

    def test_watched_items_are_marked_by_identical_path_with_the_emby_date(self):
        self.run_import([emby_item("/media/movies/A (2020)/A.mkv", played=True, count=3)],
                        [jellyfin_item("ja", "/media/movies/A (2020)/A.mkv")])
        (url, body), = self.jellyfin.writes()
        self.assertIn("/UserItems/ja/UserData?userId=j1", url)
        self.assertEqual(body, {"Played": True, "PlayCount": 3, "LastPlayedDate": SEEN})

    def test_similar_name_on_another_path_is_not_a_match(self):
        code = self.run_import([emby_item("/media/movies/A (2020)/A.mkv", played=True)],
                               [jellyfin_item("ja", "/media/movies/A (2020)/A Bluray-1080p.mkv")])
        self.assertEqual(code, 0)
        self.assertEqual(self.jellyfin.writes(), [])
        self.assertIn("sem correspondência | /media/movies/A (2020)/A.mkv", self.out.getvalue())
        self.assertIn("sem correspondência: 1", self.out.getvalue())

    def test_item_in_progress_keeps_its_position_and_stays_unwatched(self):
        self.run_import([emby_item("/media/movies/B/B.mp4", ticks=43_800_000_000)],
                        [jellyfin_item("jb", "/media/movies/B/B.mp4")])
        (_, body), = self.jellyfin.writes()
        self.assertEqual(body, {"Played": False, "PlaybackPositionTicks": 43_800_000_000,
                                "LastPlayedDate": SEEN})

    def test_items_without_playback_state_are_ignored(self):
        self.run_import([emby_item("/media/movies/C/C.mkv")], [jellyfin_item("jc", "/media/movies/C/C.mkv")])
        self.assertEqual(self.jellyfin.writes(), [])
        self.assertNotIn("/media/movies/C/C.mkv", self.out.getvalue())

    def test_second_run_writes_nothing(self):
        self.run_import([emby_item("/media/a.mkv", played=True), emby_item("/media/b.mkv", ticks=500)],
                        [jellyfin_item("ja", "/media/a.mkv", played=True),
                         jellyfin_item("jb", "/media/b.mkv", ticks=500)])
        self.assertEqual(self.jellyfin.writes(), [])
        self.assertIn("escritas no Jellyfin: 0", self.out.getvalue())

    def test_dry_run_prints_decisions_and_writes_nothing(self):
        self.run_import([emby_item("/media/a.mkv", played=True), emby_item("/media/b.mkv", ticks=500),
                         emby_item("/media/gone.mkv", played=True)],
                        [jellyfin_item("ja", "/media/a.mkv"), jellyfin_item("jb", "/media/b.mkv")],
                        apply=False)
        self.assertEqual(self.jellyfin.writes(), [])
        printed = self.out.getvalue()
        for line in ("visto | /media/a.mkv", "posição | /media/b.mkv", "sem correspondência | /media/gone.mkv"):
            self.assertIn(line, printed)

    def test_emby_only_receives_get_requests(self):
        self.run_import([emby_item("/media/a.mkv", played=True)], [jellyfin_item("ja", "/media/a.mkv")])
        self.assertTrue(self.emby.calls)
        self.assertEqual({method for method, _, _ in self.emby.calls}, {"GET"})

    def test_rejected_key_names_the_server_before_any_write(self):
        for flags, name in (({"reject_emby": True}, "Emby"), ({"reject_jellyfin": True}, "Jellyfin")):
            with self.subTest(server=name):
                with self.assertRaises(importer.Rejected) as raised:
                    self.run_import([emby_item("/media/a.mkv", played=True)],
                                    [jellyfin_item("ja", "/media/a.mkv")], **flags)
                self.assertEqual(str(raised.exception), name)
                self.assertEqual(self.jellyfin.writes(), [])

    def test_missing_keys_stop_the_command_with_an_error(self):
        with mock.patch.dict(os.environ, clear=True):
            with self.assertRaises(SystemExit) as raised:
                importer.main([])
        self.assertIn("EMBY_API_KEY", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
