"""Regression tests for the queue's failed-task reporting contract."""
import unittest

from backend.priority_queue import EmailPriorityQueue, EmailStatus, Priority


class RetryReportingTests(unittest.TestCase):
    def setUp(self):
        self.queue = EmailPriorityQueue()

    def start(self, email_id):
        self.assertTrue(self.queue.add_email(email_id, f"test-{email_id}", Priority.NORMAL))
        task = self.queue.get_next_email()
        self.assertEqual(task.email_id, email_id)
        return task

    def test_pending_retry_is_not_terminal_failure(self):
        task = self.start(1)
        self.assertTrue(self.queue.mark_completed(1, False, "temporary error"))
        self.assertEqual(task.status, EmailStatus.RETRY)
        self.assertEqual(self.queue.get_failed_tasks(), [])
        self.assertEqual(self.queue.get_queue_status()["failed_count"], 0)

    def test_two_pending_retries_do_not_break_failed_listing(self):
        self.assertTrue(self.queue.add_email(1, "test-1", Priority.NORMAL))
        self.assertTrue(self.queue.add_email(2, "test-2", Priority.NORMAL))
        first = self.queue.get_next_email()
        second = self.queue.get_next_email()
        for task in (first, second):
            self.assertTrue(self.queue.mark_completed(task.email_id, False, "temporary error"))
        self.assertEqual(self.queue.get_failed_tasks(), [])
        self.assertEqual(self.queue.get_queue_status()["queue_size"], 2)

    def test_recovered_task_is_not_reported_as_failed(self):
        task = self.start(1)
        self.assertTrue(self.queue.mark_completed(1, False, "temporary error"))
        self.assertIs(self.queue.get_next_email(), task)
        self.assertTrue(self.queue.mark_completed(1, True))
        self.assertEqual(task.status, EmailStatus.COMPLETED)
        self.assertIsNone(task.error_message)
        self.assertEqual(self.queue.get_failed_tasks(), [])
        self.assertEqual(self.queue.get_queue_status()["completed_count"], 1)

    def test_terminal_failure_is_reported_after_retry_budget(self):
        task = self.start(1)
        for _ in range(task.max_retries):
            self.assertTrue(self.queue.mark_completed(1, False, "temporary error"))
            self.assertIs(self.queue.get_next_email(), task)
        self.assertTrue(self.queue.mark_completed(1, False, "terminal error"))
        self.assertEqual(task.status, EmailStatus.FAILED)
        records = self.queue.get_failed_tasks()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["email_id"], 1)
        self.assertEqual(records[0]["error_message"], "terminal error")
        self.assertIsNotNone(records[0]["failed_at"])
        status = self.queue.get_queue_status()
        self.assertEqual(status["failed_count"], 1)
        self.assertEqual(status["statistics"]["total_failed"], task.max_retries + 1)
        self.assertEqual(status["statistics"]["total_retries"], task.max_retries)


if __name__ == "__main__":
    unittest.main()
