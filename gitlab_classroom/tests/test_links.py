"""Персональные ссылки бота: детерминированность и неперегадываемость по нику."""

import unittest

from gitlab_classroom import links


class LinkHash(unittest.TestCase):
    def test_same_nick_same_hash(self):
        self.assertEqual(links.link_hash("ivanov", "k"), links.link_hash("ivanov", "k"))

    def test_differs_by_nick_and_key(self):
        self.assertNotEqual(links.link_hash("ivanov", "k"), links.link_hash("petrov", "k"))
        self.assertNotEqual(links.link_hash("ivanov", "k"), links.link_hash("ivanov", "k2"))

    def test_shape(self):
        h = links.link_hash("ivanov", "k")
        self.assertEqual(len(h), 16)
        self.assertTrue(all(c.isalnum() or c in "-_" for c in h))


class Welcome(unittest.TestCase):
    def test_readme_has_link(self):
        readme = links.welcome_readme("ivanov", "k")
        self.assertIn(f"https://t.me/fintech_dl_hse_bot?start={links.link_hash('ivanov', 'k')}", readme)


if __name__ == "__main__":
    unittest.main()
