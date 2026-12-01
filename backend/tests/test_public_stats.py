import os
import sys
import threading
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

TEST_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'test_public_stats.db'))
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB_PATH}'
os.environ['FLASK_ENV'] = 'development'
os.environ['ENCRYPTION_KEY'] = 'gL1S6v-5D0_l3ZtIox0zVwXyZ3-4VbCdeFghIjklMno='

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import Session, api_public, create_app, engine
from app.models import (
    Base,
    NotifiedHint,
    NotifiedItem,
    TrackedRoom,
    User,
    UserRoomSubscription,
    UserTrackedSlot,
)

RECENT_DAYS = 10
STALE_DAYS = 120
BULK_NOTIFICATION_COUNT = 1005

FIXTURE_CHANGELOG = {
    'latest_version': '1.18.0',
    'app_latest_version': '1.15.2',
    'server_latest_version': '1.18.0',
    'app_releases': [],
    'server_releases': [],
    'releases': [
        {
            'version': '1.15.2',
            'component': 'app',
            'release_date': '2026-11-02',
            'title': 'Full Notification Text',
            'highlights': [
                {
                    'title': 'Full Notification Text',
                    'description': 'Expanded bodies show the whole message.',
                }
            ],
        },
        {
            'version': '1.18.0',
            'component': 'server',
            'release_date': '2026-11-01',
            'title': 'Faster Polling',
            'highlights': ['Polling: Reduced idle room overhead.'],
        },
    ],
}


class TestPublicStats(unittest.TestCase):
    def setUp(self):
        api_public.reset_stats_cache()
        self.app = create_app()
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        self.client = self.app.test_client()
        self.session = Session()

    def tearDown(self):
        api_public.reset_stats_cache()
        self.session.close()
        Session.remove()
        engine.dispose()
        for suffix in ('', '-wal', '-shm'):
            path = TEST_DB_PATH + suffix
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _add_user(self, discord_id, last_activity, created_at=None):
        user = User(
            discord_id=discord_id,
            discord_username=discord_id,
            is_guest=False,
            last_activity=last_activity,
            created_at=created_at or datetime.utcnow(),
        )
        self.session.add(user)
        self.session.flush()
        return user

    def _add_room(self, uuid, last_poll=None, last_remote=None):
        room = TrackedRoom(
            room_id=uuid,
            tracker_id=f't-{uuid}',
            hostname='archipelago.gg',
            last_successful_poll=last_poll,
            last_remote_activity=last_remote,
        )
        self.session.add(room)
        self.session.flush()
        return room

    def _add_slot(self, user, room, slot_id, added_at):
        sub = self.session.get(UserRoomSubscription, (user.id, room.id))
        if sub is None:
            sub = UserRoomSubscription(user_id=user.id, room_id=room.id, alias=room.room_id)
            self.session.add(sub)
            self.session.flush()
        slot = UserTrackedSlot(
            user_id=user.id,
            room_id=room.id,
            slot_id=slot_id,
            added_at=added_at,
        )
        self.session.add(slot)
        self.session.flush()
        return slot

    def test_stats_count_only_90_day_activity(self):
        now = datetime.utcnow()
        recent = now - timedelta(days=RECENT_DAYS)
        stale = now - timedelta(days=STALE_DAYS)

        active_user = self._add_user('u-active', last_activity=recent)
        null_activity_user = self._add_user('u-null-recent', last_activity=None, created_at=recent)
        # Old last_activity must stay excluded even if created_at is recent.
        self._add_user('u-stale', last_activity=stale, created_at=now - timedelta(days=2))

        room_24h = self._add_room('room-24h', last_poll=now - timedelta(hours=6))
        room_90d = self._add_room('room-90d', last_poll=recent)
        room_remote = self._add_room('room-remote', last_poll=None, last_remote=recent)
        room_stale = self._add_room('room-stale', last_poll=stale, last_remote=stale)

        self._add_slot(active_user, room_24h, 1, added_at=recent)
        self._add_slot(active_user, room_90d, 1, added_at=stale)
        self._add_slot(null_activity_user, room_stale, 1, added_at=recent)
        self._add_slot(null_activity_user, room_stale, 2, added_at=stale)

        for idx in range(2):
            self.session.add(NotifiedItem(
                room_id=room_24h.room_id, receiving_slot_id=1, sending_slot_id=2,
                item_id=10 + idx, location_id=100 + idx, item_index=idx,
                timestamp=recent,
            ))
        self.session.add(NotifiedItem(
            room_id=room_stale.room_id, receiving_slot_id=1, sending_slot_id=2,
            item_id=99, location_id=999, item_index=0,
            timestamp=stale,
        ))
        # Retention never purges un-indexed legacy rows, so the count must filter on age.
        self.session.add(NotifiedItem(
            room_id=room_stale.room_id, receiving_slot_id=1, sending_slot_id=2,
            item_id=98, location_id=998, item_index=None,
            timestamp=stale,
        ))
        self.session.add(NotifiedHint(
            room_id=room_remote.room_id, item_owner_id=1, location_owner_id=2,
            item_id=5, location_id=50, timestamp=recent, updated_at=recent,
        ))
        for idx in range(2):
            self.session.add(NotifiedHint(
                room_id=room_stale.room_id, item_owner_id=1, location_owner_id=2,
                item_id=6, location_id=60 + idx, timestamp=stale, updated_at=stale,
            ))
        self.session.commit()

        response = self.client.get('/api/public/stats')
        self.assertEqual(response.status_code, 200)
        cache_control = response.headers.get('Cache-Control', '')
        self.assertIn('max-age=300', cache_control)
        self.assertIn('stale-while-revalidate=900', cache_control)

        self.assertEqual(response.get_json(), {
            'window_days': 90,
            'total_users': 2,
            'total_rooms': 3,
            'total_slots': 3,
            'active_games_24h': 1,
            'total_notifications': 3,
        })

    def test_stale_while_revalidate_serves_stale_without_blocking(self):
        now = datetime.utcnow()
        self._add_user('u-first', last_activity=now)
        self.session.commit()

        first = self.client.get('/api/public/stats')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()['total_users'], 1)

        self._add_user('u-second', last_activity=now)
        self.session.commit()
        api_public.stats_cache['expires'] = 0

        original_compute = api_public._compute_public_stats
        started = threading.Event()
        release = threading.Event()

        def gated_compute():
            started.set()
            release.wait(timeout=5)
            return original_compute()

        with patch('app.api_public._compute_public_stats', side_effect=gated_compute):
            stale_resp = self.client.get('/api/public/stats')
            self.assertEqual(stale_resp.status_code, 200)
            self.assertEqual(stale_resp.get_json()['total_users'], 1)
            self.assertTrue(started.wait(timeout=2), 'background refresh did not start')
            release.set()
            if api_public._refresh_thread is not None:
                api_public._refresh_thread.join(timeout=5)

        fresh_resp = self.client.get('/api/public/stats')
        self.assertEqual(fresh_resp.status_code, 200)
        self.assertEqual(fresh_resp.get_json()['total_users'], 2)

    def test_index_renders_90_day_stats_and_whats_new_without_client_fetches(self):
        now = datetime.utcnow()
        user = self._add_user('u-home', last_activity=now)
        room = self._add_room('room-home', last_poll=now)
        self._add_slot(user, room, 1, added_at=now)
        self.session.bulk_save_objects([
            NotifiedItem(
                room_id=room.room_id, receiving_slot_id=1, sending_slot_id=2,
                item_id=1000 + i, location_id=2000 + i, item_index=i,
                timestamp=now - timedelta(days=1),
            )
            for i in range(BULK_NOTIFICATION_COUNT)
        ])
        self.session.commit()
        api_public.get_public_stats_data()

        with patch('app.changelog.enrich', return_value=FIXTURE_CHANGELOG):
            response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)

        self.assertIn('Last 90 Days', html)
        self.assertIn('Active Users', html)
        self.assertIn('Rooms Tracked', html)
        self.assertIn('Slots Tracked', html)
        self.assertIn('Notifications', html)
        self.assertIn('1,005', html)

        self.assertIn('App v1.15.2', html)
        self.assertIn('Server v1.18.0', html)
        self.assertIn('Full Notification Text', html)
        self.assertIn('Reduced idle room overhead.', html)

        self.assertNotIn('id="stat-users">...<', html)
        self.assertNotIn('id="stat-notifs">...<', html)
        self.assertNotIn("fetch('/api/public/stats')", html)
        self.assertNotIn("fetch('/api/whats_new", html)


    def _assert_index_shows_fallback(self, response):
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('id="stat-users">...<', html)
        self.assertIn("fetch('/api/public/stats')", html)

    def test_cold_index_renders_fallback_without_waiting_on_the_query(self):
        self._add_user('u-cold', last_activity=datetime.utcnow())
        self.session.commit()

        original_compute = api_public._compute_public_stats
        started = threading.Event()
        release = threading.Event()

        def gated_compute():
            started.set()
            release.wait(timeout=5)
            return original_compute()

        with (
            patch('app.api_public._compute_public_stats', side_effect=gated_compute) as compute,
            patch('app.changelog.enrich', return_value=FIXTURE_CHANGELOG),
        ):
            first = self.client.get('/')
            second = self.client.get('/')
            self.assertTrue(started.wait(timeout=2), 'background refresh did not start')
            self._assert_index_shows_fallback(first)
            self._assert_index_shows_fallback(second)
            release.set()
            stats_resp = self.client.get('/api/public/stats')

        self.assertEqual(compute.call_count, 1)
        self.assertEqual(stats_resp.status_code, 200)
        self.assertEqual(stats_resp.get_json()['total_users'], 1)

    def test_cold_failure_backs_off_instead_of_retrying_per_request(self):
        with (
            patch('app.api_public._compute_public_stats', side_effect=RuntimeError('db down')) as compute,
            patch('app.changelog.enrich', return_value=FIXTURE_CHANGELOG),
        ):
            first_stats = self.client.get('/api/public/stats')
            index_resp = self.client.get('/')
            second_stats = self.client.get('/api/public/stats')

        self.assertEqual(first_stats.status_code, 500)
        self.assertEqual(second_stats.status_code, 500)
        self._assert_index_shows_fallback(index_resp)
        self.assertEqual(compute.call_count, 1)

    def test_refresh_failure_keeps_serving_stale_stats_and_backs_off(self):
        self._add_user('u-cached', last_activity=datetime.utcnow())
        self.session.commit()
        self.assertEqual(self.client.get('/api/public/stats').get_json()['total_users'], 1)
        api_public.stats_cache['expires'] = 0.0

        with patch('app.api_public._compute_public_stats', side_effect=RuntimeError('timeout')) as compute:
            stale_one = self.client.get('/api/public/stats')
            api_public._refresh_thread.join(timeout=5)
            stale_two = self.client.get('/api/public/stats')

        self.assertEqual(stale_one.get_json()['total_users'], 1)
        self.assertEqual(stale_two.status_code, 200)
        self.assertEqual(stale_two.get_json()['total_users'], 1)
        self.assertEqual(compute.call_count, 1)


if __name__ == '__main__':
    unittest.main()
