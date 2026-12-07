"""Connections, publishers, trend grouping, niche choice, prompt evolution and the unattended loop.
Every platform call here is a stand-in function: these tests prove our side of each exchange, not the live platforms."""
import json
import random
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from apex.factory import genetic_prompts, global_trends, viral_engine, wealth_loop
from apex import studio_publish as publishers
from apex.studio_publish import connections, instagram, tiktok, youtube


def root_with_db():
    d = tempfile.mkdtemp()
    (Path(d) / "runtime").mkdir()
    c = sqlite3.connect(Path(d) / "runtime" / "kernel.sqlite3")
    c.execute("CREATE TABLE keep (x)")
    c.commit()
    c.close()
    return d


def reply(status, body=None, headers=None):
    return status, headers or {}, json.dumps(body or {}).encode()


class Connections(unittest.TestCase):
    def setUp(self):
        self.root = root_with_db()
        self._google, connections.GOOGLE_CONFIG = connections.GOOGLE_CONFIG, Path("/nonexistent/google.json")

    def tearDown(self):
        connections.GOOGLE_CONFIG = self._google

    def connect(self, platform="tiktok", now=1000.0):
        connections.save_app(self.root, platform, "client-key-123", "app-secret-XYZ", now)
        url = connections.connect_url(self.root, platform, "ui.apexcorelab.uk", now)
        return url, parse_qs(urlsplit(url).query)["state"][0]

    def test_standby_until_an_app_is_registered_and_host_is_fixed(self):
        self.assertEqual({c["state"] for c in connections.status(self.root)}, {"STANDBY"})
        with self.assertRaises(connections.Standby):
            connections.connect_url(self.root, "instagram", "ui.apexcorelab.uk")
        connections.save_app(self.root, "instagram", "1234567890", "meta-secret-1")
        with self.assertRaises(PermissionError):
            connections.connect_url(self.root, "instagram", "evil.example.com")
        with self.assertRaises(ValueError):
            connections.save_app(self.root, "tiktok", "x", "has space inside")

    def test_callback_checks_state_once_and_stores_tokens_encrypted(self):
        url, state = self.connect()
        self.assertIn("client_key=client-key-123", url)
        self.assertIn("redirect_uri=https%3A%2F%2Fui.apexcorelab.uk%2Fapi%2Fauth%2Ftiktok%2Fcallback", url)
        send = lambda m, u, h, b: reply(200, {"access_token": "act.SECRET-ACCESS", "refresh_token": "rft.SECRET-REFRESH", "expires_in": 86400, "open_id": "abc123"})
        self.assertEqual(connections.callback(self.root, "tiktok", {"state": "wrong", "code": "c"}, "ui.apexcorelab.uk", 1001.0, send)["state"], "REJECTED")
        got = connections.callback(self.root, "tiktok", {"state": state, "code": "c"}, "ui.apexcorelab.uk", 1002.0, send)
        self.assertEqual((got["ok"], got["state"]), (True, "CONNECTED"))
        self.assertEqual(connections.callback(self.root, "tiktok", {"state": state, "code": "c"}, "ui.apexcorelab.uk", 1003.0, send)["state"], "REJECTED")   # one use only
        raw = (Path(self.root) / "runtime" / "kernel.sqlite3").read_bytes()
        for secret in (b"SECRET-ACCESS", b"SECRET-REFRESH", b"app-secret-XYZ"):
            self.assertNotIn(secret, raw)                             # nothing readable in the database file
        shown = json.dumps(connections.status(self.root))
        self.assertNotIn("SECRET", shown)
        self.assertNotIn("app-secret", shown)
        self.assertEqual(connections.access_token(self.root, "tiktok", 2000.0)["access_token"], "act.SECRET-ACCESS")

    def test_refresh_happens_without_the_owner_and_a_withdrawn_permission_asks_for_sign_in(self):
        _, state = self.connect()
        connections.callback(self.root, "tiktok", {"state": state, "code": "c"}, "ui.apexcorelab.uk", 1002.0,
                             lambda m, u, h, b: reply(200, {"access_token": "old", "refresh_token": "r1", "expires_in": 600}))
        fresh = connections.access_token(self.root, "tiktok", 5000.0, lambda m, u, h, b: reply(200, {"access_token": "new", "expires_in": 600, "refresh_token": "r2"}))
        self.assertEqual((fresh["access_token"], fresh["refresh_token"]), ("new", "r2"))
        with self.assertRaises(connections.Standby):
            connections.access_token(self.root, "tiktok", 9000.0, lambda m, u, h, b: reply(400, {"error": "invalid_grant"}))
        self.assertEqual([c["state"] for c in connections.status(self.root) if c["platform"] == "tiktok"], ["AUTH_REQUIRED"])

    def test_instagram_needs_a_linked_professional_account(self):
        _, state = self.connect("instagram")
        def send(method, url, headers, body):
            if "me/accounts" in url:
                return reply(200, {"data": [{"name": "Page", "access_token": "PAGE-TOKEN"}]})          # a Page with no Instagram account
            return reply(200, {"access_token": "user-token", "expires_in": 3600})
        got = connections.callback(self.root, "instagram", {"state": state, "code": "c"}, "ui.apexcorelab.uk", 1002.0, send)
        self.assertEqual((got["ok"], got["state"]), (False, "NEEDS_ACCOUNT"))


class Publishers(unittest.TestCase):
    META = {"title": "Why we decide worse at night", "description": "One plain rule.", "hashtags": ["#Sleep", "#Mind", "#Habits", "#Focus", "#Daily"]}

    def film(self, root):
        path = Path(root) / "film.mp4"
        path.write_bytes(b"\x00" * 4096)
        return path

    def test_youtube_reports_what_google_set_not_what_was_asked(self):
        root = root_with_db()
        calls = []
        def send(method, url, headers, body):
            calls.append((method, url.split("?")[0]))
            if method == "POST":
                self.assertEqual(json.loads(body)["status"]["privacyStatus"], "public")
                return 200, {"location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=1"}, b""
            return reply(200, {"id": "vid1", "status": {"privacyStatus": "private", "uploadStatus": "processed"}})
        out = youtube.publish({"access_token": "t"}, self.film(root), self.META, send)
        self.assertEqual((out["state"], out["visibility"], out["url"]), ("PRIVATE_ONLY", "private", "https://www.youtube.com/shorts/vid1"))
        self.assertEqual([c[0] for c in calls], ["POST", "PUT"])
        foreign = lambda m, u, h, b: (200, {"location": "https://evil.example.com/upload"}, b"")
        self.assertEqual(youtube.publish({"access_token": "t"}, self.film(root), self.META, foreign)["state"][:6], "FAILED")   # the token is never sent to another host
        self.assertEqual(youtube.publish({"access_token": "t"}, self.film(root), self.META, lambda m, u, h, b: reply(401, {"error": {"message": "expired"}}))["state"], "AUTH_REQUIRED")

    def test_instagram_and_tiktok_exchanges(self):
        root = root_with_db()
        def ig(method, url, headers, body):
            if url.endswith("/media"):
                return reply(200, {"id": "box1", "uri": "https://rupload.facebook.com/ig-api-upload/v25.0/box1"})
            if "rupload" in url:
                self.assertEqual((headers["offset"], headers["file_size"]), ("0", "4096"))
                return reply(200, {"success": True})
            if "status_code" in url:
                return reply(200, {"status_code": "FINISHED"})
            if url.endswith("/media_publish"):
                return reply(200, {"id": "media9"})
            return reply(200, {"permalink": "https://www.instagram.com/reel/abc/"})
        out = instagram.publish({"access_token": "p", "ig_user_id": "178"}, self.film(root), self.META, ig, sleep=lambda s: None)
        self.assertEqual((out["state"], out["url"]), ("PUBLISHED_PUBLIC", "https://www.instagram.com/reel/abc/"))
        def tt(method, url, headers, body):
            if url.endswith("/creator_info/query/"):
                return reply(200, {"data": {"privacy_level_options": ["SELF_ONLY"]}})                 # what TikTok offers an app that has not passed its audit
            if url.endswith("/video/init/"):
                sent = json.loads(body)
                self.assertEqual((sent["post_info"]["privacy_level"], sent["source_info"]["total_chunk_count"], sent["source_info"]["chunk_size"]), ("SELF_ONLY", 1, 4096))
                return reply(200, {"data": {"publish_id": "p1", "upload_url": "https://open-upload.tiktokapis.com/video/?upload_id=1"}})
            if method == "PUT":
                self.assertEqual(headers["Content-Range"], "bytes 0-4095/4096")
                return reply(201)
            return reply(200, {"data": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [77]}})
        out = tiktok.publish({"access_token": "t"}, self.film(root), self.META, tt)
        self.assertEqual((out["state"], out["visibility"]), ("PRIVATE_ONLY", "SELF_ONLY"))               # never reported as public when it was posted privately

    def test_publish_all_skips_missing_tokens_never_sends_twice_and_does_not_retry_a_dropped_send(self):
        root = root_with_db()
        google, connections.GOOGLE_CONFIG = connections.GOOGLE_CONFIG, Path("/nonexistent/google.json")
        try:
            film = self.film(root)
            first = publishers.publish_all(root, "film-1", film, "sha", self.META, 100.0, lambda *a: self.fail("nothing may be sent"))
            self.assertEqual([(p["state"], p["detail"]) for p in first], [("SKIPPED", "Missing YouTube Token"), ("SKIPPED", "Missing Instagram Token"), ("SKIPPED", "Missing TikTok Token")])
            connections.save_app(root, "tiktok", "client-key-123", "app-secret-XYZ", 100.0)
            state = parse_qs(urlsplit(connections.connect_url(root, "tiktok", "ui.apexcorelab.uk", 100.0)).query)["state"][0]
            connections.callback(root, "tiktok", {"state": state, "code": "c"}, "ui.apexcorelab.uk", 101.0, lambda m, u, h, b: reply(200, {"access_token": "t", "refresh_token": "r", "expires_in": 86400}))
            off = publishers.publish_all(root, "film-1", film, "sha", self.META, 102.0, lambda *a: self.fail("switch is off"))
            self.assertEqual(off[2]["detail"], "auto-publish is off for TikTok")
            connections.set_auto(root, "tiktok", True)
            def dropped(method, url, headers, body):
                raise TimeoutError("link dropped")
            lost = publishers.publish_all(root, "film-1", film, "sha", self.META, 103.0, dropped)
            self.assertEqual(lost[2]["state"], "OUTCOME_UNKNOWN")
            again = publishers.publish_all(root, "film-1", film, "sha", self.META, 104.0, lambda *a: self.fail("an unknown outcome must not be resent"))
            self.assertEqual((again[2]["state"], again[2]["detail"]), ("OUTCOME_UNKNOWN", "already sent; not sent again"))
            (Path(root) / "runtime" / "settings" / "factory_paused").write_text("1")
            self.assertEqual(publishers.publish_all(root, "film-2", film, "sha", self.META, 105.0, lambda *a: self.fail("paused"))[2]["detail"], "the factory is paused")
        finally:
            connections.GOOGLE_CONFIG = google


class TrendsAndChoice(unittest.TestCase):
    ROWS = [{"term": "AI agents", "geo": "US", "lang": "en", "traffic": 200000, "news": ["OpenAI ships new AI agents"]},
            {"term": "AI 代理", "geo": "TW", "lang": "zh", "traffic": 100000, "news": []},
            {"term": "agentes de IA", "geo": "ES", "lang": "es", "traffic": 50000, "news": []},
            {"term": "Lakers vs Celtics", "geo": "US", "lang": "en", "traffic": 500000, "news": []},
            {"term": "Actor dies", "geo": "GB", "lang": "en", "traffic": 900000, "news": ["Star dead at 80"]}]

    def translate(self, system, user, n):
        return "\n".join({"AI 代理": "AI agents", "agentes de IA": "1. AI agents"}.get(t, t) for t in user.splitlines())

    def test_same_topic_in_three_languages_becomes_one_group_and_outranks_bigger_single_language_ones(self):
        groups = global_trends.cluster(global_trends.to_english(self.ROWS, self.translate))
        top = groups[0]
        self.assertEqual((top["label"], top["languages"], top["cross_language"], len(top["members"])), ("AI agents", ["en", "es", "zh"], True, 3))
        self.assertEqual({m["term"] for m in top["members"]}, {"AI agents", "AI 代理", "agentes de IA"})   # originals kept
        broken = global_trends.to_english(self.ROWS, lambda s, u, n: "two lines\nwhere one term was sent")
        self.assertEqual([r["english"] for r in broken if r["geo"] == "TW"], ["AI 代理"])                  # an unusable translation is not guessed at

    def test_only_a_clean_finance_tech_or_business_trend_is_chosen(self):
        groups = viral_engine.classify(global_trends.cluster(global_trends.to_english(self.ROWS, self.translate)), None)
        by = {g["label"]: g for g in groups}
        self.assertEqual((by["AI agents"]["niche"], by["AI agents"]["cpm_tier"], by["Lakers vs Celtics"]["cpm_tier"]), ("tech", "high", "low"))
        self.assertEqual(viral_engine.select(groups, set())["label"], "AI agents")
        self.assertIsNone(viral_engine.select(groups, {"ai agents"}))                                      # never the same topic twice
        health = [{"label": "new diet", "news": [], "sensitive": False, "short_lived": False, "niche": "health"}]
        self.assertIsNone(viral_engine.select(health, set()))
        order = [g["label"] for g in groups]
        wrong = viral_engine.classify([dict(g) for g in groups], lambda s, u, n: "\n".join(f"{i + 1}: finance" for i in range(len(order))))
        self.assertEqual({g["label"]: g["niche"] for g in wrong}["Lakers vs Celtics"], "other")            # the model cannot promote a fixture into a niche
        self.assertEqual({g["label"]: g["niche"] for g in wrong}["AI agents"], "tech")                     # nor move a topic to a niche its words do not support
        veto = viral_engine.classify([dict(g) for g in groups], lambda s, u, n: "\n".join(f"{i + 1}: other" for i in range(len(order))))
        self.assertIsNone(viral_engine.select(veto, set()))                                                # but it can lower one
        self.assertTrue(all(global_trends.global_trend_swarm.FIXTURE.search(t) for t in ("Seville versus Malaga", "Sevilla FC vs Málaga CF standings", "heat vs pacers")))

    def test_listing_text_is_checked_and_falls_back(self):
        job = {"brief": "AI agents: OpenAI ships new AI agents"}
        good = viral_engine.metadata(lambda s, u, n: "Title: What AI agents change for you\nA short look at what agents do.\n#AI #Agents #Tech #Future #Work", job, ["Line one of the script."])
        self.assertEqual((good["title"], good["hashtags"], good["source"]), ("What AI agents change for you", ["#AI", "#Agents", "#Tech", "#Future", "#Work"], "model"))
        for bad in ("one line", "T\nd\n#a", "A fine title here\nVisit https://x.example now please\n#A1 #B2 #C3 #D4 #E5"):
            self.assertEqual(viral_engine.metadata(lambda s, u, n: bad, job, ["Line one of the script."])["source"], "fallback")
        self.assertIn("call to action", viral_engine.system_prompt("en", genetic_prompts.load(tempfile.mkdtemp())["genomes"][0]["genes"]))


class Evolution(unittest.TestCase):
    def rate(self, root, genome, trace, stars):
        path = Path(root) / "runtime" / "settings" / "ratings.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as out:
            out.write(json.dumps({"kind": "film", "stars": stars, "prompt_version": genome, "trace": trace}) + "\n")

    def test_next_generation_only_after_twenty_ratings_keeps_the_best_and_stays_inside_the_reviewed_options(self):
        root = tempfile.mkdtemp()
        state = genetic_prompts.load(root)
        ids = [g["id"] for g in state["genomes"]]
        self.assertEqual(genetic_prompts.pick(root)["id"], sorted(ids)[0])
        for i in range(19):
            self.rate(root, ids[i % 3], f"film-{i}", 5 if i % 3 == 0 else 2)
        self.assertIsNone(genetic_prompts.evolve(root, random.Random(1)))
        self.rate(root, ids[0], "film-0", 5)                                                             # a re-rating of the same film is not a new rating
        self.assertIsNone(genetic_prompts.evolve(root, random.Random(1)))
        self.rate(root, ids[0], "film-19", 5)
        entry = genetic_prompts.evolve(root, random.Random(1), now=50.0)
        after = genetic_prompts.load(root)
        self.assertEqual((entry["generation"], entry["rated"], entry["best"], after["generation"]), (0, 20, ids[0], 1))
        self.assertEqual(after["genomes"][0]["genes"], state["genomes"][0]["genes"])                     # the best survives unchanged
        self.assertTrue(all(g["genes"][k] in genetic_prompts.GENES[k] for g in after["genomes"] for k in genetic_prompts.GENES))
        self.assertEqual(len(after["history"][0]["retired"]), genetic_prompts.SIZE)                      # the old generation is kept, so it can be restored
        summary = genetic_prompts.summary(root)
        self.assertEqual((summary["generation"], summary["rated_this_generation"], summary["history"][0]["mean_stars"]), (1, 0, entry["mean_stars"]))


class WealthLoop(unittest.TestCase):
    def feed(self, *items):
        return ("<rss xmlns:ht='https://trends.google.com/trending/rss'><channel>" + "".join(
            f"<item><title>{t}</title><ht:approx_traffic>{v}</ht:approx_traffic><ht:news_item><ht:news_item_title>{n}</ht:news_item_title></ht:news_item></item>"
            for t, v, n in items) + "</channel></rss>").encode()

    def test_one_film_per_run_never_the_same_topic_and_honest_when_nothing_qualifies(self):
        root = tempfile.mkdtemp()
        fetch = lambda url: self.feed(("Nvidia chip", "200K+", "Nvidia unveils a new AI chip"), ("Lakers vs Celtics", "500K+", "Game tonight"))
        made = []
        def make(job):
            made.append(job)
            return {"status": "RENDERED", "publications": [{"platform": "youtube", "state": "SKIPPED"}]}
        record, trends, rows, film = wealth_loop.run(root, None, fetch, make, now=1000.0)
        self.assertEqual((record["status"], record["selected"]["label"], record["selected"]["niche"], len(made)), ("FILM_RENDERED", "Nvidia chip", "tech", 1))
        self.assertEqual((made[0]["brief"], made[0]["language"], made[0]["source"]), ("Nvidia chip: Nvidia unveils a new AI chip", "en", "wealth_loop"))
        self.assertEqual((record["earnings_estimate"], len(record["top"]) <= 5, trends["status"]), (None, True, "OK"))
        again, _, _, none = wealth_loop.run(root, None, fetch, make, now=1000.0 + 6 * 3600)
        self.assertEqual((again["status"], none, len(made)), ("NO_QUALIFYING_TREND", None, 1))
        (Path(root) / "runtime" / "settings" / "factory_paused").write_text("1")
        paused, _, _, _ = wealth_loop.run(tempfile.mkdtemp() and root, None, lambda url: self.feed(("OpenAI app", "100K+", "OpenAI launches an app")), make, now=90000.0)
        self.assertEqual((paused["status"], len(made)), ("PAUSED", 1))


if __name__ == "__main__":
    unittest.main()
