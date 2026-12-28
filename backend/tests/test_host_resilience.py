"""Per-host semaphore isolation, fail-closed gatekeeper, and circuit breaker tests."""
import asyncio
import os
import types
import unittest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web

TEST_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', 'test_host_resilience.db')
)
os.environ['DATABASE_URL'] = f'sqlite:///{TEST_DB_PATH}'
os.environ['FLASK_ENV'] = 'development'
os.environ['ENCRYPTION_KEY'] = 'gL1S6v-5D0_l3ZtIox0zVwXyZ3-4VbCdeFghIjklMno='

from app import create_app, Session, engine
from app import poller, utils
from app.models import TrackedRoom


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


async def _start_local_server(handler):
    """Serve `handler` on every path; returns (runner, 'http://127.0.0.1:port')."""
    server_app = web.Application()
    server_app.router.add_get('/{path:.*}', handler)
    runner = web.AppRunner(server_app, shutdown_timeout=0.1)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


async def _hang(request):
    await asyncio.sleep(60)


class TestFetchJsonWithStatusLogging(unittest.TestCase):
    """Runs against a real local server: the poller tests mock this function out."""

    def _fetch(self, handler, timeout=5):
        async def run():
            runner, base_url = await _start_local_server(handler)
            try:
                return await utils.fetch_json_with_status(f"{base_url}/api/room_status/r1", timeout=timeout)
            finally:
                await runner.cleanup()

        return asyncio.run(run())

    def test_timeout_logs_the_exception_name(self):
        with self.assertLogs(level='WARNING') as captured:
            self.assertEqual(self._fetch(_hang, timeout=0.2), (None, 0))
        self.assertIn('TimeoutError', '\n'.join(captured.output))

    def test_html_maintenance_page_is_no_payload_and_logged(self):
        async def maintenance(request):
            return web.Response(text='<html>maintenance</html>', content_type='text/html')

        with self.assertLogs(level='WARNING') as captured:
            self.assertEqual(self._fetch(maintenance), (None, 200))
        self.assertIn('No usable JSON', '\n'.join(captured.output))

    def test_rate_limit_logs_retry_after(self):
        async def rate_limited(request):
            return web.Response(status=429, headers={'Retry-After': '37'})

        with self.assertLogs(level='WARNING') as captured:
            self.assertEqual(self._fetch(rate_limited), (None, 429))
        self.assertIn('Retry-After: 37', '\n'.join(captured.output))


class TestSharedSessionIsolation(unittest.TestCase):
    def test_hanging_host_does_not_use_up_connections_for_healthy_host(self):
        aiohttp_default_total_limit = 100

        async def healthy(request):
            return web.json_response({'tracker': 'trk-1'})

        async def run():
            hung_runner, hung_url = await _start_local_server(_hang)
            healthy_runner, healthy_url = await _start_local_server(healthy)
            session = poller.get_aiohttp_session()
            hung_requests = [
                asyncio.create_task(utils.fetch_json_with_status(hung_url, session=session, timeout=30))
                for _ in range(aiohttp_default_total_limit + 10)
            ]
            try:
                await asyncio.sleep(0.3)
                return await utils.fetch_json_with_status(healthy_url, session=session, timeout=2)
            finally:
                for request in hung_requests:
                    request.cancel()
                await asyncio.gather(*hung_requests, return_exceptions=True)
                await poller.close_aiohttp_session()
                await hung_runner.cleanup()
                await healthy_runner.cleanup()

        self.assertEqual(asyncio.run(run()), ({'tracker': 'trk-1'}, 200))


class TestPollerHostResilience(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()

    @classmethod
    def tearDownClass(cls):
        engine.dispose()
        _remove_test_db()

    def setUp(self):
        poller.host_breaker.reset()
        poller._global_setup_cooldowns.clear()

    def tearDown(self):
        poller.host_breaker.reset()
        poller._global_setup_cooldowns.clear()
        Session.remove()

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
            (200, None),
            (200, ["not", "a", "dict"]),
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

    def _run_setup(self, fetch, breaker=None, db_id=11):
        async def run():
            with (
                patch.object(poller, 'host_breaker', breaker or poller.host_breaker),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json', AsyncMock(return_value=None)),
                patch.object(poller, 'fetch_json_with_status', fetch),
            ):
                await poller.run_room_setup(
                    {'db_id': db_id, 'hostname': 'selfhosted.example', 'room_uuid': 'u2'},
                    asyncio.get_running_loop(),
                )

        asyncio.run(run())

    def _half_open_breaker(self, hostname):
        clock = FakeClock()
        breaker = poller.HostCircuitBreaker(failure_threshold=1, initial_cooldown=60, clock=clock)
        breaker.record_failure(hostname)
        clock.advance(60)
        return breaker, clock

    def test_outage_never_suspends_the_only_room_on_a_host(self):
        async def static_tracker_down(url, **kwargs):
            if '/api/room_status/' in url:
                return {'tracker': 'trk-1'}, 200
            return None, 503

        for label, fetch in (
            ('status_endpoint_down', AsyncMock(return_value=(None, 0))),
            ('static_tracker_down', static_tracker_down),
        ):
            with self.subTest(label):
                poller.host_breaker.reset()
                room = TrackedRoom(room_id=label, hostname='selfhosted.example')
                Session.add(room)
                Session.commit()
                room_db_id = room.id
                Session.remove()

                for _ in range(poller.HOST_BREAKER_FAILURE_THRESHOLD):
                    self._run_setup(fetch, db_id=room_db_id)

                room = Session.get(TrackedRoom, room_db_id)
                self.assertFalse(room.is_suspended)
                self.assertEqual(room.failed_poll_count, 0)
                self.assertTrue(poller.host_breaker.is_open('selfhosted.example'))
                self.assertGreater(
                    poller._global_setup_cooldowns[room_db_id], datetime.utcnow() + timedelta(seconds=60)
                )

    def test_setup_probe_is_released_when_setup_ends_early(self):
        for label, fetch in (
            ('404', AsyncMock(return_value=(None, 404))),
            ('exception', AsyncMock(side_effect=ValueError('boom'))),
        ):
            with self.subTest(label), patch.object(poller, 'db_handle_setup_failure', MagicMock()):
                breaker, _ = self._half_open_breaker('selfhosted.example')
                self._run_setup(fetch, breaker=breaker)
                self.assertEqual(breaker.acquire('selfhosted.example'), 'probe')

    def test_poll_probe_recovers_host_only_after_tracker_answers(self):
        async def poll(breaker, tracker_response):
            async def fetch(url, **kwargs):
                if '/api/room_status/' in url:
                    return {'tracker': 'trk-1', 'last_port': 12345}, 200
                return tracker_response

            with (
                patch.object(poller, 'host_breaker', breaker),
                patch.object(poller, 'db_read_room_poll_state', return_value=self._room_data()),
                patch.object(poller, 'db_process_poll_data', return_value=None),
                patch.object(poller, 'get_aiohttp_session', return_value=MagicMock()),
                patch.object(poller, 'fetch_json_with_status', fetch),
            ):
                await poller.run_room_poll(
                    {'db_id': 1, 'hostname': 'archipelago.gg'}, asyncio.get_running_loop()
                )

        breaker, clock = self._half_open_breaker('archipelago.gg')
        asyncio.run(poll(breaker, (None, 503)))
        clock.advance(119)
        self.assertIsNone(breaker.acquire('archipelago.gg'), 'a failed probe must double the 60s cooldown')

        clock.advance(1)
        asyncio.run(poll(breaker, ({'player_status': []}, 200)))
        self.assertEqual(breaker.acquire('archipelago.gg'), 'closed')

    def test_supervisor_starts_cheese_poller_while_setup_is_deferred(self):
        room = types.SimpleNamespace(
            id=1, hostname='archipelago.gg', room_id='room-1', cheese_tracker_id='ct-1',
            cheese_updated_at=None, tracker_id=None, game_checksums_json=None,
            cached_players_json=None, is_setup=False, failed_poll_count=0,
        )

        async def supervise():
            cheese_started = asyncio.Event()

            async def fake_cheese_poll(room_info, loop):
                cheese_started.set()

            mock_setup = AsyncMock()
            with (
                patch.object(poller, 'db_get_active_rooms', return_value=[room]),
                patch.object(poller, 'db_get_missing_checksums', return_value=set()),
                patch.object(poller, 'heal_suspended_rooms', AsyncMock()),
                patch.object(poller, 'run_janitor', AsyncMock()),
                patch.object(poller, 'run_room_setup', mock_setup),
                patch.object(poller, 'poll_cheese_with_interval', fake_cheese_poll),
            ):
                supervisor = asyncio.create_task(
                    poller.poller_supervisor(self.app, asyncio.get_running_loop())
                )
                try:
                    await asyncio.wait_for(cheese_started.wait(), timeout=2)
                finally:
                    supervisor.cancel()
                    await asyncio.gather(supervisor, return_exceptions=True)
            mock_setup.assert_not_awaited()

        with self.subTest('host breaker open'):
            for _ in range(poller.HOST_BREAKER_FAILURE_THRESHOLD):
                poller.host_breaker.record_failure('archipelago.gg')
            asyncio.run(supervise())

        with self.subTest('setup cooldown running'):
            poller.host_breaker.reset()
            poller._global_setup_cooldowns[room.id] = datetime.utcnow() + timedelta(minutes=5)
            asyncio.run(supervise())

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
