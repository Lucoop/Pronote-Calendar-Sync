import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from src.notify import publish


class Notify(unittest.TestCase):
    def test_publish_text_without_remote_cache(self):
        with patch('src.notify.urllib.request.urlopen') as send:
            send.return_value.__enter__.return_value.status = 200
            publish('a' * 64, 4, 'change')
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, 'https://ntfy.sh/' + 'a' * 64)
            self.assertEqual(request.get_method(), 'POST')
            self.assertEqual(request.get_header('Content-type'), 'text/plain; charset=utf-8')
            self.assertEqual(request.get_header('Priority'), '4')
            self.assertEqual(request.get_header('Cache'), 'no')
            self.assertEqual(request.get_header('Title'), 'Calendrier')
            self.assertEqual(request.get_header('Tags'), 'calendar')
            self.assertIsNone(request.get_header('Authorization'))
            self.assertEqual(request.data.decode('utf-8'), 'Votre emploi du temps Pronote a changé. Le calendrier sera actualisé lors de sa prochaine synchronisation.')
            self.assertEqual(send.call_args.kwargs['timeout'], 15)

    def test_authenticated_error_notification(self):
        with patch('src.notify.urllib.request.urlopen') as send:
            send.return_value.__enter__.return_value.status = 200
            publish('a' * 64, 3, 'error', 'test-token')
            request = send.call_args.args[0]
            self.assertEqual(request.get_header('Authorization'), 'Bearer test-token')
            self.assertEqual(request.data.decode('utf-8'), 'La synchronisation nécessite une vérification.')

    def test_http_failure_propagates(self):
        with patch('src.notify.urllib.request.urlopen', side_effect=HTTPError('https://ntfy.sh', 400, 'Bad Request', {}, None)):
            with self.assertRaises(HTTPError):
                publish('a' * 64, 3, 'error')

    def test_invalid_topic_is_not_sent(self):
        with patch('src.notify.urllib.request.urlopen') as send:
            with self.assertRaises(ValueError):
                publish('../invalid', 3, 'change')
            send.assert_not_called()
