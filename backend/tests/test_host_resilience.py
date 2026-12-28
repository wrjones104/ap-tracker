"""Per-host semaphore isolation, fail-closed gatekeeper, and circuit breaker tests."""
import asyncio
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

TEST_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', 'test_host_resilience.db')
)
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB_PATH}'
os.environ['FLASK_ENV'] = 'development'
os.environ['ENCRYPTION_KEY'] = 'gL1S6v-5D0_l3ZtIox0zVwXyZ3-4VbCdeFghIjklMno='

from app import create_app, Session, engine
from app import poller


def _remove_test_db():
    for suffix in ('', '-wal', '-shm'):
        path = f"{TEST_DB_PATH}{suffix}"
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


class FakeClock:
    def __init__(self, start=0.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestHostCircuitBreaker(unittest.TestCase):
    def test_stays_closed_below_threshold_and_resets_on_success(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(failure_threshold=3, clock=clock)

        breaker.record_failure('archipelago.gg')
        breaker.record_failure('archipelago.gg')
        self.assertEqual(breaker.acquire('archipelago.gg'), 'closed')
        self.assertFalse(breaker.is_open('archipelago.gg'))

        breaker.record_success('archipelago.gg')
        breaker.record_failure('archipelago.gg')
        breaker.record_failure('archipelago.gg')
        self.assertEqual(breaker.acquire('archipelago.gg'), 'closed')

    def test_opens_only_for_failing_host(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(
            failure_threshold=3, initial_cooldown=60, max_cooldown=300, clock=clock
        )

        for _ in range(3):
            breaker.record_failure('Archipelago.GG')

        self.assertTrue(breaker.is_open('archipelago.gg'))
        self.assertIsNone(breaker.acquire('archipelago.gg'))
        self.assertFalse(breaker.is_open('selfhosted.example'))
        self.assertEqual(breaker.acquire('selfhosted.example'), 'closed')

    def test_late_non_probe_failures_do_not_escalate_cooldown(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(
            failure_threshold=2, initial_cooldown=60, max_cooldown=300, clock=clock
        )

        breaker.record_failure('archipelago.gg')
        breaker.record_failure('archipelago.gg')
        self.assertIsNone(breaker.acquire('archipelago.gg'))

        for _ in range(10):
            breaker.record_failure('archipelago.gg', from_probe=False)

        clock.advance(60)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')

        # A non-probe failure while the probe is in flight must not extend retry_at.
        breaker.record_failure('archipelago.gg', from_probe=False)
        self.assertTrue(breaker.is_open('archipelago.gg'))
        breaker.record_success('archipelago.gg')
        self.assertEqual(breaker.acquire('archipelago.gg'), 'closed')

    def test_single_probe_after_cooldown_and_exponential_backoff(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(
            failure_threshold=1, initial_cooldown=60, max_cooldown=180, clock=clock
        )

        breaker.record_failure('archipelago.gg')
        clock.advance(59)
        self.assertIsNone(breaker.acquire('archipelago.gg'))

        clock.advance(1)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')
        self.assertIsNone(breaker.acquire('archipelago.gg'))

        # Failed probe doubles cooldown: 60 -> 120.
        breaker.record_failure('archipelago.gg', from_probe=True)
        clock.advance(119)
        self.assertIsNone(breaker.acquire('archipelago.gg'))

        clock.advance(1)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')

        # Next failed probe caps at max_cooldown: 180.
        breaker.record_failure('archipelago.gg', from_probe=True)
        clock.advance(179)
        self.assertIsNone(breaker.acquire('archipelago.gg'))

        clock.advance(1)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')
        breaker.record_success('archipelago.gg')
        self.assertFalse(breaker.is_open('archipelago.gg'))
        self.assertEqual(breaker.acquire('archipelago.gg'), 'closed')

        # Backoff resets after recovery.
        breaker.record_failure('archipelago.gg')
        clock.advance(60)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')

    def test_release_probe_and_probe_timeout_recover_slot(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(
            failure_threshold=1, initial_cooldown=60, probe_timeout=120, clock=clock
        )

        breaker.record_failure('archipelago.gg')
        clock.advance(60)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')
        self.assertIsNone(breaker.acquire('archipelago.gg'))

        breaker.release_probe('archipelago.gg')
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')

        clock.advance(119)
        self.assertIsNone(breaker.acquire('archipelago.gg'))
        clock.advance(1)
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')


class TestPerHostSemaphores(unittest.TestCase):
    def test_case_insensitive_sharing_and_cross_host_isolation(self):
        async def run():
            sem_a1 = poller.get_ap_poll_semaphore('Archipelago.GG')
            sem_a2 = poller.get_ap_poll_semaphore('archipelago.gg')
            sem_b = poller.get_ap_poll_semaphore('selfhosted.example')
            self.assertIs(sem_a1, sem_a2)
            self.assertIsNot(sem_a1, sem_b)

            for _ in range(poller.AP_POLL_SEMAPHORE_LIMIT):
                await sem_a1.acquire()
            self.assertTrue(sem_a1.locked())
            self.assertFalse(sem_b.locked())

            await asyncio.wait_for(sem_b.acquire(), timeout=0.1)
            sem_b.release()
            for _ in range(poller.AP_POLL_SEMAPHORE_LIMIT):
                sem_a1.release()

        asyncio.run(run())

    def test_separate_event_loops_get_separate_semaphores(self):
        async def grab():
            return poller.get_ap_poll_semaphore('archipelago.gg')

        sem_1 = asyncio.run(grab())
        sem_2 = asyncio.run(grab())
        self.assertIsNot(sem_1, sem_2)


class TestPollerHostResilience(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        poller.host_breaker.reset()

    def tearDown(self):
        poller.host_breaker.reset()
        Session.remove()
        engine.dispose()
        _remove_test_db()

    def _room_data(self, room_uuid='room-1', tracker_id='trk-1'):
        return {
            'room_uuid': room_uuid,
            'tracker_id': tracker_id,
            'last_remote_activity': None,
            'cached_full_address': 'archipelago.gg:12345',
            'cached_players_json_str': '[{"slot_id": 1, "has_all_checks": false}]',
            'needs_backfill': False,
            'has_tracked_slots': True,
        }

    def test_gatekeeper_fails_closed_on_outages_and_reuses_shared_session(self):
        fake_session = MagicMock()
        for status_code, payload in (
            (0, None),
            (503, None),
            (429, None),
            (200, "<html>maintenance</html>"),
        ):
            poller.host_breaker.reset()
            with self.subTest(status_code=status_code, payload_type=type(payload).__name__):
                mock_fetch = AsyncMock(return_value=(payload, status_code))

                async def run():
                    loop = asyncio.get_running_loop()
                    with (
                        patch.object(poller, 'db_read_room_poll_state', return_value=self._room_data()),
                        patch.object(poller, 'get_aiohttp_session', return_value=fake_session),
                        patch.object(poller, 'fetch_json_with_status', mock_fetch),
                    ):
                        await poller.run_room_poll(
                            {'db_id': 1, 'hostname': 'archipelago.gg'}, loop
                        )

                asyncio.run(run())
                mock_fetch.assert_awaited_once()
                call_args, call_kwargs = mock_fetch.await_args
                self.assertIn('/api/room_status/', call_args[0])
                self.assertIs(call_kwargs['session'], fake_session)
                self.assertEqual(call_kwargs['timeout'], poller.GATEKEEPER_TIMEOUT_SECONDS)

                entry = poller.host_breaker._hosts.get('archipelago.gg')
                self.assertIsNotNone(entry)
                self.assertEqual(entry['consecutive_failures'], 1)

    def test_gatekeeper_404_suspends_room_without_tripping_breaker_and_releases_probe(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(
            failure_threshold=1, initial_cooldown=60, clock=clock
        )
        breaker.record_failure('archipelago.gg')
        clock.advance(60)

        mock_suspend = MagicMock()
        mock_fetch = AsyncMock(return_value=(None, 404))

        async def run():
            loop = asyncio.get_running_loop()
            with (
                patch.object(poller, 'host_breaker', breaker),
                patch.object(poller, 'db_read_room_poll_state', return_value=self._room_data()),
                patch.object(poller, 'db_suspend_room', mock_suspend),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', mock_fetch),
            ):
                await poller.run_room_poll(
                    {'db_id': 42, 'hostname': 'archipelago.gg'}, loop
                )

        asyncio.run(run())
        mock_suspend.assert_called_once_with(42, "404 Not Found (Gatekeeper)")
        self.assertEqual(breaker._hosts['archipelago.gg']['open_count'], 1)
        self.assertFalse(breaker._hosts['archipelago.gg']['probe_in_flight'])
        self.assertEqual(breaker.acquire('archipelago.gg'), 'probe')

    def test_open_host_skips_poll_without_db_or_http_while_other_host_polls(self):
        for _ in range(poller.HOST_BREAKER_FAILURE_THRESHOLD):
            poller.host_breaker.record_failure('archipelago.gg')

        from datetime import datetime
        other_room_data = self._room_data()
        other_room_data['cached_full_address'] = 'selfhosted.example:12345'
        other_room_data['last_remote_activity'] = datetime(2026, 12, 28, 18, 0, 0)
        mock_read = MagicMock(return_value=other_room_data)
        mock_fetch = AsyncMock(return_value=(
            {'tracker': 'trk-1', 'last_port': 12345, 'last_activity': 'Mon, 28 Dec 2026 18:00:00 GMT'},
            200,
        ))

        async def run():
            loop = asyncio.get_running_loop()
            with (
                patch.object(poller, 'db_read_room_poll_state', mock_read),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', mock_fetch),
            ):
                await poller.run_room_poll(
                    {'db_id': 1, 'hostname': 'archipelago.gg'}, loop
                )
                self.assertEqual(mock_read.call_count, 0)
                self.assertEqual(mock_fetch.await_count, 0)

                await poller.run_room_poll(
                    {'db_id': 2, 'hostname': 'selfhosted.example'}, loop
                )
                self.assertEqual(mock_read.call_count, 1)
                self.assertEqual(mock_fetch.await_count, 1)

        asyncio.run(run())

    def test_queued_tracker_fetch_bails_if_breaker_opens_while_waiting(self):
        async def run():
            loop = asyncio.get_running_loop()
            sem = poller.get_ap_poll_semaphore('archipelago.gg')
            for _ in range(poller.AP_POLL_SEMAPHORE_LIMIT):
                await sem.acquire()

            calls = []

            async def fake_fetch(url, session=None, headers=None, timeout=60):
                calls.append(url)
                return ({'tracker': 'trk-1', 'last_port': 12345}, 200)

            with (
                patch.object(poller, 'db_read_room_poll_state', return_value=self._room_data()),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', side_effect=fake_fetch),
            ):
                task = asyncio.create_task(
                    poller.run_room_poll({'db_id': 1, 'hostname': 'archipelago.gg'}, loop)
                )
                await asyncio.sleep(0.02)
                for _ in range(poller.HOST_BREAKER_FAILURE_THRESHOLD):
                    poller.host_breaker.record_failure('archipelago.gg')
                for _ in range(poller.AP_POLL_SEMAPHORE_LIMIT):
                    sem.release()
                await task

            self.assertEqual(len(calls), 1)
            self.assertIn('/api/room_status/', calls[0])

        asyncio.run(run())

    def test_setup_skips_when_open_and_does_not_penalize_probe_failure(self):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(
            failure_threshold=1, initial_cooldown=60, clock=clock
        )
        breaker.record_failure('archipelago.gg')

        mock_fail = MagicMock()
        mock_fetch = AsyncMock(return_value=(None, 0))

        async def run_open_skip():
            loop = asyncio.get_running_loop()
            with (
                patch.object(poller, 'host_breaker', breaker),
                patch.object(poller, 'db_handle_setup_failure', mock_fail),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', mock_fetch),
            ):
                await poller.run_room_setup(
                    {'db_id': 10, 'hostname': 'archipelago.gg', 'room_uuid': 'u1'}, loop
                )

        asyncio.run(run_open_skip())
        mock_fail.assert_not_called()
        mock_fetch.assert_not_awaited()

        clock.advance(60)
        asyncio.run(run_open_skip())
        mock_fail.assert_not_called()
        mock_fetch.assert_awaited_once()
        self.assertEqual(breaker._hosts['archipelago.gg']['open_count'], 2)

    def test_setup_closed_outage_still_records_setup_failure(self):
        mock_fail = MagicMock()
        mock_fetch = AsyncMock(return_value=(None, 503))

        async def run():
            loop = asyncio.get_running_loop()
            with (
                patch.object(poller, 'db_handle_setup_failure', mock_fail),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', mock_fetch),
            ):
                await poller.run_room_setup(
                    {'db_id': 11, 'hostname': 'selfhosted.example', 'room_uuid': 'u2'}, loop
                )

        asyncio.run(run())
        mock_fail.assert_called_once_with(11)
        self.assertEqual(poller.host_breaker._hosts['selfhosted.example']['consecutive_failures'], 1)

    def test_heal_suspended_rooms_skips_open_host_and_checks_healthy_host(self):
        for _ in range(poller.HOST_BREAKER_FAILURE_THRESHOLD):
            poller.host_breaker.record_failure('archipelago.gg')

        suspended = [
            {'id': 1, 'room_uuid': 'r1', 'hostname': 'archipelago.gg', 'last_remote_activity': None},
            {'id': 2, 'room_uuid': 'r2', 'hostname': 'selfhosted.example', 'last_remote_activity': None},
        ]
        fetched = []

        async def fake_fetch(url, session=None, headers=None, timeout=60):
            fetched.append(url)
            return ({'last_activity': 'Mon, 28 Dec 2026 18:00:00 GMT'}, 200)

        async def run():
            loop = asyncio.get_running_loop()
            with (
                patch.object(poller, 'db_get_suspended_rooms_for_healing', return_value=suspended),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', side_effect=fake_fetch),
                patch.object(poller, 'db_revive_suspended_room', MagicMock()),
            ):
                await poller.heal_suspended_rooms(loop)

        asyncio.run(run())
        self.assertEqual(len(fetched), 1)
        self.assertIn('selfhosted.example', fetched[0])


if __name__ == '__main__':
    unittest.main()
