"""Offline regression tests for the email processing queue.

From the repository root:
    python -m unittest discover -s tests -p "test_priority_queue.py" -v

Uses synthetic task IDs only; no Gmail, OpenAI, database or extra packages.
"""
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from backend.priority_queue import EmailPriorityQueue, EmailStatus, Priority


class EmailPriorityQueueTests(unittest.TestCase):
    def setUp(self):
        self.queue = EmailPriorityQueue()
        self.created = datetime(2025, 1, 1, 12, 0)

    def add(self, email_id, priority=Priority.NORMAL, created_at=None):
        self.assertTrue(
            self.queue.add_email(
                email_id, f"synthetic-{email_id}", priority,
                created_at if created_at is not None else self.created,
            )
        )

    def test_empty_queue(self):
        self.assertIsNone(self.queue.get_next_email())
        self.assertEqual(self.queue.get_queue_status()["queue_size"], 0)

    def test_priority_order_precedes_arrival_time(self):
        self.add(1, Priority.LOW, self.created)
        self.add(2, Priority.URGENT, self.created + timedelta(minutes=3))
        self.add(3, Priority.NORMAL, self.created + timedelta(minutes=1))
        self.add(4, Priority.HIGH, self.created + timedelta(minutes=2))
        self.assertEqual(
            [self.queue.get_next_email().email_id for _ in range(4)],
            [2, 4, 3, 1],
        )

    def test_oldest_first_within_same_priority(self):
        self.add(1, created_at=self.created + timedelta(minutes=1))
        self.add(2, created_at=self.created)
        self.assertEqual(self.queue.get_next_email().email_id, 2)
        self.assertEqual(self.queue.get_next_email().email_id, 1)

    def test_processing_and_completion_lifecycle(self):
        self.add(1)
        task = self.queue.get_next_email()
        self.assertEqual(task.status, EmailStatus.PROCESSING)
        self.assertIsNotNone(task.processing_started)
        self.assertEqual(self.queue.get_processing_tasks()[0]["email_id"], 1)
        self.assertTrue(self.queue.mark_completed(1))
        self.assertEqual(task.status, EmailStatus.COMPLETED)
        self.assertIsNotNone(task.processing_completed)
        status = self.queue.get_queue_status()
        self.assertEqual(status["completed_count"], 1)
        self.assertEqual(status["processing_count"], 0)
        self.assertEqual(status["statistics"]["total_processed"], 1)

    def test_unknown_completion_does_not_change_counts(self):
        self.assertFalse(self.queue.mark_completed(999))
        status = self.queue.get_queue_status()
        self.assertEqual(status["completed_count"], 0)
        self.assertEqual(status["statistics"]["total_processed"], 0)

    def test_retry_limit_preserves_task_identity(self):
        self.add(1)
        task = self.queue.get_next_email()
        for retry in range(1, task.max_retries + 1):
            self.assertTrue(self.queue.mark_completed(1, False, "synthetic failure"))
            self.assertEqual(task.status, EmailStatus.RETRY)
            self.assertEqual(task.retry_count, retry)
            self.assertEqual(self.queue.get_queue_status()["queue_size"], 1)
            self.assertIs(self.queue.get_next_email(), task)
        self.assertTrue(self.queue.mark_completed(1, False, "terminal failure"))
        self.assertEqual(task.status, EmailStatus.FAILED)
        self.assertIsNone(self.queue.get_next_email())
        status = self.queue.get_queue_status()
        self.assertEqual(status["statistics"]["total_retries"], task.max_retries)
        self.assertEqual(status["processing_count"], 0)
        self.assertEqual(status["failed_count"], 1)
        self.assertEqual(self.queue.get_failed_tasks()[0]["error_message"], "terminal failure")

    def test_priority_distribution(self):
        self.add(1, Priority.URGENT)
        self.add(2, Priority.NORMAL)
        self.add(3, Priority.NORMAL)
        self.assertEqual(
            self.queue.get_priority_distribution(),
            {"URGENT": 1, "HIGH": 0, "NORMAL": 2, "LOW": 0},
        )
        self.queue.get_next_email()
        self.assertEqual(self.queue.get_priority_distribution()["URGENT"], 0)

    def test_concurrent_producers_and_consumers_preserve_unique_tasks(self):
        ids = list(range(1, 65))
        with ThreadPoolExecutor(max_workers=8) as pool:
            added = list(pool.map(
                lambda i: self.queue.add_email(i, f"synthetic-{i}", Priority.NORMAL, self.created),
                ids,
            ))
            self.assertTrue(all(added))
            tasks = list(pool.map(lambda _: self.queue.get_next_email(), ids))
        self.assertTrue(all(task is not None for task in tasks))
        self.assertCountEqual([task.email_id for task in tasks], ids)
        self.assertEqual(self.queue.get_queue_status()["processing_count"], len(ids))
        self.assertIsNone(self.queue.get_next_email())


if __name__ == "__main__":
    unittest.main()
